"""Multi-agent mode: planner -> 6 parallel web-search researchers -> writer."""

import asyncio
import json

from common import WEB_SEARCH, get_client, respond

NUM_RESEARCHERS = 6

PLANNER = f"""You are the lead of a deep research team. Split the user's research task into exactly {NUM_RESEARCHERS}
distinct, non-overlapping sub-questions that together cover everything the final report needs: background and
definitions, current state and key players or methods, recent evidence and data, comparisons, risks or limitations,
and outlook. Each sub-question must be specific enough for one researcher to answer with web searches."""

PLAN_FORMAT = {"format": {
    "type": "json_schema",
    "name": "research_plan",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"sub_questions": {"type": "array", "items": {"type": "string"},
                                         "minItems": NUM_RESEARCHERS, "maxItems": NUM_RESEARCHERS}},
        "required": ["sub_questions"],
        "additionalProperties": False,
    },
}}

RESEARCHER = """You are one researcher on a deep research team. Use web search to answer your assigned sub-question
thoroughly. Prefer recent, authoritative sources (peer-reviewed studies, official data, industry reports, reputable press).
Return detailed findings as bullet points: concrete facts, numbers, dates, names, and study results, each followed by its
source URL in parentheses. End with 2-3 sentences on what the evidence means for the overall task. Do not write the final
report; another agent will combine your findings with other researchers'."""

WRITER = """You are the writer of a deep research team. Using ONLY the researchers' findings provided, write one complete,
well-structured markdown report that fully answers the original task. Start with a title and an executive summary,
organize the body under clear headings, synthesize across researchers rather than listing them, compare and analyze
(include tables where useful), state trends, tensions and implications, and finish with a conclusion. Cite sources inline
as markdown links using the URLs in the findings, and end with a References list. Do not mention the researchers or the
research process."""


async def plan(client, prompt, trace) -> list[str]:
    text = await respond(client, PLANNER, prompt, trace=trace, agent="planner", role="planner", text=PLAN_FORMAT)
    return json.loads(text)["sub_questions"][:NUM_RESEARCHERS]


async def research(client, prompt, index, question, trace):
    agent = f"researcher-{index}"
    task = f"Overall research task:\n{prompt}\n\nYour sub-question:\n{question}"
    try:
        return await respond(client, RESEARCHER, task, tools=[WEB_SEARCH], trace=trace, agent=agent, role="researcher")
    except Exception:
        # respond() already logged the error in the trace; the writer works with the remaining findings.
        return None


async def run_multi(prompt: str, trace) -> str:
    client = get_client()
    try:
        questions = await plan(client, prompt, trace)
        findings = await asyncio.gather(*(research(client, prompt, i, q, trace)
                                          for i, q in enumerate(questions, start=1)))
        sections = [f"## Researcher {i}: {q}\n\n{f}" for i, (q, f) in enumerate(zip(questions, findings), start=1) if f]
        if not sections:
            raise RuntimeError("All researchers failed; see the trace for errors.")
        writer_input = f"Original task:\n{prompt}\n\n# Research findings\n\n" + "\n\n".join(sections)
        return await respond(client, WRITER, writer_input, trace=trace, agent="writer", role="writer")
    finally:
        await client.close()
