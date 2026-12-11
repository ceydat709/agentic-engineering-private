"""Offline contract checks; no Docker, credentials, or API requests."""
import asyncio
import importlib
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'system'))
from agent import TeamAgent, SYSTEM_FILES
from harbor.models.agent.context import AgentContext
import common
import multi_agent


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    def test_common_import_at_sandbox_root(self):
        scope = {'__file__': '/installed-agent/common.py', '__name__': 'sandbox_common'}
        exec(compile((ROOT / 'system/common.py').read_text(), 'common.py', 'exec'), scope)
        self.assertTrue(callable(scope['get_client']))

    async def test_upload_allowlist_and_shell_quoting(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = TeamAgent(logs_dir=Path(tmp), model_name='openai/test-model')
            environment = SimpleNamespace(upload_file=AsyncMock(), download_file=AsyncMock())
            agent.exec_as_agent = AsyncMock()
            await agent.install(environment)
            uploaded = [call.args[0].name for call in environment.upload_file.call_args_list]
            self.assertEqual(uploaded, list(SYSTEM_FILES))
            self.assertTrue(all((ROOT / 'system' / name).is_file() for name in uploaded))
            async def download(remote, local):
                Path(local).write_text(json.dumps({'openai': {'input_tokens': 12, 'output_tokens': 7}}))
            environment.download_file.side_effect = download
            question = "What's the answer?\n$(touch /tmp/should-not-run); `echo no`"
            context = AgentContext()
            await agent.run(question, environment, context)
            command = shlex.split(agent.exec_as_agent.call_args.kwargs['command'])
            self.assertEqual(command[command.index('--question') + 1], question)
            self.assertEqual(command[command.index('--model') + 1], 'test-model')
            self.assertEqual(context.n_input_tokens, 12)
            self.assertEqual(context.n_output_tokens, 7)

    async def test_cli_preserves_eight_call_workflow_and_outputs(self):
        calls = []
        class Responses:
            async def create(self, **kwargs):
                calls.append(kwargs)
                if kwargs['instructions'] == multi_agent.PLANNER:
                    text = json.dumps({'sub_questions': [f'subquestion {i}' for i in range(6)]})
                elif kwargs['instructions'] == multi_agent.WRITER:
                    text = '# Answer\n\nKnown answer.\n\n## References\nhttps://example.org/source'
                else:
                    text = 'Verified finding (https://example.org/source)'
                return SimpleNamespace(output_text=text, output=[],
                    usage=SimpleNamespace(input_tokens=10, output_tokens=5))
        client = SimpleNamespace(responses=Responses(), close=AsyncMock())
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'STUDIO09_MODEL': 'test-model'}):
            importlib.reload(common)
            runner = importlib.import_module('run')
            args = SimpleNamespace(question='An arbitrary question', model='test-model',
                output=Path(tmp)/'answer.md', usage_output=Path(tmp)/'usage.json')
            with patch.object(multi_agent, 'get_client', return_value=client):
                await runner.run(args)
            self.assertEqual(len(calls), 8)
            self.assertTrue(all(call['model'] == 'test-model' for call in calls))
            self.assertEqual(sum(bool(call['tools']) for call in calls), 6)
            self.assertIn('https://example.org/source', args.output.read_text())
            usage = json.loads(args.usage_output.read_text())
            self.assertEqual(usage['openai'], {'input_tokens': 80, 'output_tokens': 40})
            client.close.assert_awaited_once()

    async def test_empty_answer_is_an_error(self):
        runner = importlib.import_module('run')
        with tempfile.TemporaryDirectory() as tmp:
            args = SimpleNamespace(question='Question', model='test-model',
                output=Path(tmp)/'answer.md', usage_output=Path(tmp)/'usage.json')
            with patch.object(multi_agent, 'run_multi', new=AsyncMock(return_value=' ')):
                with self.assertRaisesRegex(RuntimeError, 'empty answer'):
                    await runner.run(args)
            self.assertFalse(args.output.exists())

if __name__ == '__main__':
    unittest.main()
