import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bin.Engine.Utils.Core.AIPlanner import AIPlanner


class AIPlannerTests(unittest.TestCase):
    def plan(self):
        return {"summary": "Inspect the contact form", "scenarios": [{
            "name": "Contact validation", "description": "Submit without an email",
            "expected_results": ["A validation message appears"],
            "steps": [{"action": "navigate", "url": "https://example.test/contact"},
                      {"action": "fill", "selector": "#email", "value_source": "empty"},
                      {"action": "submit", "selector": "#contact"},
                      {"action": "assert_validation", "selector": "#contact"}],
        }]}

    def test_pasted_codex_provider_uses_responses_and_never_saves_bearer_token(self):
        with tempfile.TemporaryDirectory() as Directory:
            SettingsPath = Path(Directory) / "AI.json"
            Planner = AIPlanner(SettingsPath)
            Settings = Planner.ImportConfig('\n'.join([
                'model = "my-codex-model"', 'model_provider = "custom"',
                '[model_providers.custom]', 'base_url = "https://example.test/v1/responses"',
                'wire_api = "responses"', 'env_key = "CUSTOM_AI_KEY"',
                'experimental_bearer_token = "private-session-token"',
            ]))
            self.assertEqual(Settings["endpoint"], "https://example.test/v1")
            self.assertEqual(Settings["wire_api"], "responses")
            self.assertEqual(Planner.ApiKey, "private-session-token")
            self.assertNotIn("private-session-token", SettingsPath.read_text())
            Reloaded = AIPlanner(SettingsPath)
            self.assertEqual(Reloaded.Settings["env_key"], "CUSTOM_AI_KEY")
            self.assertEqual(Reloaded.ApiKey, "")

    def test_responses_request_and_output_blocks_are_parsed(self):
        with tempfile.TemporaryDirectory() as Directory:
            Planner = AIPlanner(Path(Directory) / "AI.json")
            Planner.SaveSettings("https://example.test/v1", "my-codex-model")
            Planner.ApiKey = "session-key"
            Reply = {"status": "completed", "output": [
                {"type": "reasoning", "summary": []},
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps(self.plan())}]},
            ]}
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(Reply).encode())) as Send:
                Result = Planner.PlanTests({"pages": [], "routes": []}, "", "Test all controls")
            Request = Send.call_args.args[0]
            Payload = json.loads(Request.data)
            self.assertEqual(Request.full_url, "https://example.test/v1/responses")
            self.assertFalse(Payload["store"])
            self.assertEqual(Payload["model"], "my-codex-model")
            self.assertIn("every discovered form", Payload["input"])
            self.assertEqual(Request.get_header("Authorization"), "Bearer session-key")
            self.assertEqual(len(Result["scenarios"][0]["steps"]), 4)

    def test_existing_chat_configuration_still_works(self):
        with tempfile.TemporaryDirectory() as Directory:
            SettingsPath = Path(Directory) / "AI.json"
            SettingsPath.write_text(json.dumps({"endpoint": "http://localhost:11434/v1", "model": "local-model"}))
            Planner = AIPlanner(SettingsPath)
            Reply = {"choices": [{"message": {"content": json.dumps(self.plan())}}]}
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(Reply).encode())) as Send:
                Planner.PlanTests({}, "", "Test the form")
            self.assertEqual(Send.call_args.args[0].full_url, "http://localhost:11434/v1/chat/completions")

    def test_fenced_plan_paste_and_password_placeholders(self):
        with tempfile.TemporaryDirectory() as Directory:
            Planner = AIPlanner(Path(Directory) / "AI.json")
            Plan = self.plan()
            Plan["scenarios"][0]["steps"][1] = {"action": "fill", "selector": "#password", "value": "do-not-save"}
            Parsed = Planner.ParsePlan("\x60\x60\x60json\n" + json.dumps(Plan) + "\n\x60\x60\x60")
            Step = Parsed["scenarios"][0]["steps"][1]
            self.assertEqual(Step["value_source"], "runtime_password")
            self.assertNotIn("do-not-save", json.dumps(Parsed))

    def test_rejects_unexecutable_plan_actions_and_incomplete_responses(self):
        with tempfile.TemporaryDirectory() as Directory:
            Planner = AIPlanner(Path(Directory) / "AI.json")
            Plan = self.plan()
            Plan["scenarios"][0]["steps"] = [{"action": "shell", "value": "echo unsafe"}]
            with self.assertRaisesRegex(ValueError, "unsupported action"):
                Planner.ValidatePlan(Plan)
            Planner.SaveSettings("https://example.test/v1", "model")
            with patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"status":"incomplete","output":[]}')):
                with self.assertRaisesRegex(RuntimeError, "did not complete"):
                    Planner.PlanTests({}, "", "Test it")


if __name__ == "__main__":
    unittest.main()
