"""Harbor adapter for the team's Studio 06 multi-agent system."""
import json
import shlex
from pathlib import Path
from harbor.agents.installed.base import BaseInstalledAgent, with_prompt_template
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

SYSTEM_FILES = ("common.py", "multi_agent.py", "run.py", "requirements.txt")

class TeamAgent(BaseInstalledAgent):
    @staticmethod
    def name() -> str:
        return "studio-06-gigglers-jnc"

    async def install(self, environment: BaseEnvironment) -> None:
        for name in SYSTEM_FILES:
            await environment.upload_file(Path(__file__).parent / "system" / name,
                                          f"/installed-agent/{name}")
        await self.exec_as_agent(environment,
            command="uv pip install --system -r /installed-agent/requirements.txt")

    @with_prompt_template
    async def run(self, instruction: str, environment: BaseEnvironment,
                  context: AgentContext) -> None:
        if not self.model_name:
            raise ValueError("Select the approved OpenAI model explicitly with -m")
        model = self.model_name.removeprefix("openai/")
        command = ("python /installed-agent/run.py"
                   f" --question {shlex.quote(instruction)}"
                   f" --model {shlex.quote(model)}"
                   " --output /app/answer.md --usage-output /app/usage.json")
        await self.exec_as_agent(environment, command=command, cwd="/app")
        usage_path = self.logs_dir / "usage.json"
        await environment.download_file("/app/usage.json", usage_path)
        usage = json.loads(usage_path.read_text())["openai"]
        context.n_input_tokens = usage["input_tokens"]
        context.n_output_tokens = usage["output_tokens"]
