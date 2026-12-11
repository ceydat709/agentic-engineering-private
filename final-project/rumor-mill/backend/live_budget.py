"""Persistent, fail-closed budgets for the public demonstration."""

from contextlib import closing
import sqlite3
from pathlib import Path

from openai import AuthenticationError

from rumor_mill.llm.base import InvalidOutput
from rumor_mill.llm.openai_client import OpenAIClient
from rumor_mill.retrieval.web import WebRetrieval

MODEL = "gpt-5.6-luna"
MAX_OUTPUT_TOKENS = 4096
# Integer microdollars. These ceilings exceed the published standard and
# long-context rates, including cache writes and regional surcharges.
OPENAI_LIMIT = 9_000_000
CALL_RESERVE = 550_000  # > 1.05M input tokens at $0.50/M + output at $2.50/M
TAVILY_SEARCH_LIMIT = 400


class DemoBudgetExhausted(RuntimeError):
    pass


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS usage (name TEXT PRIMARY KEY, total INTEGER NOT NULL)")

    def connect(self):
        return closing(sqlite3.connect(self.path, timeout=10, isolation_level=None))

    def take(self, name: str, amount: int, limit: int) -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO usage VALUES (?, 0)", (name,))
            result = db.execute(
                "UPDATE usage SET total = total + ? WHERE name = ? AND total <= ?",
                (amount, name, limit - amount),
            )
            db.commit()
            return result.rowcount == 1

    def remaining(self, name: str, limit: int) -> int:
        with self.connect() as db:
            row = db.execute("SELECT total FROM usage WHERE name = ?", (name,)).fetchone()
        return limit - (row[0] if row else 0)


class BudgetedOpenAI(OpenAIClient):
    def __init__(self, ledger: Ledger):
        super().__init__(model=MODEL, max_retries=0, timeout=30)
        self.ledger = ledger
        self.max_output_tokens = MAX_OUTPUT_TOKENS

    def settle(self, usage):
        if usage.input_tokens > 0 and usage.output_tokens >= 0:
            upper_cost = (usage.input_tokens + 1) // 2 + (5 * usage.output_tokens + 1) // 2
            if upper_cost <= CALL_RESERVE:
                self.ledger.take("openai", upper_cost - CALL_RESERVE, OPENAI_LIMIT)
            else:
                # Unexpected provider behavior: prevent all further calls.
                self.ledger.take("openai", self.ledger.remaining("openai", OPENAI_LIMIT), OPENAI_LIMIT)

    async def complete(self, request, response_model):
        if not self.ledger.take("openai", CALL_RESERVE, OPENAI_LIMIT):
            raise DemoBudgetExhausted("The public demo’s OpenAI budget is exhausted.")
        try:
            result = await super().complete(request, response_model)
        except AuthenticationError:
            # The provider rejected authentication before model execution.
            self.ledger.take("openai", -CALL_RESERVE, OPENAI_LIMIT)
            raise RuntimeError("Live investigations are temporarily unavailable because the OpenAI key was rejected.") from None
        except InvalidOutput as error:
            self.settle(error.usage)
            raise
        # A timeout or other ambiguous result leaves the full reserve charged.
        self.settle(result.usage)
        return result


class BudgetedWeb(WebRetrieval):
    def __init__(self, ledger: Ledger):
        super().__init__(max_results=3, retries=0)
        self.ledger = ledger

    async def search(self, query, *, claim_id=None):
        if not self.ledger.take("tavily", 1, TAVILY_SEARCH_LIMIT):
            raise DemoBudgetExhausted("The public demo’s search allowance is exhausted.")
        return await super().search(query, claim_id=claim_id)
