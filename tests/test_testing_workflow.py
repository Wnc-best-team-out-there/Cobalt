import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from bin.Engine.Utils.Core.AIPlanner import AIPlanner
from bin.Engine.Utils.Core.LocalProjectScanner import LocalProjectScanner
from bin.Engine.Utils.Core.LiveWebsiteScanner import LiveWebsiteScanner
from bin.Engine.Utils.Core.TestPlanExecutor import TestPlanExecutor
from bin.Engine.Utils.Core.TestPlanGenerator import TestPlanGenerator
from bin.Engine.Utils.Core.WebsiteTestingManager import WebsiteTestingManager
from bin.Engine.Utils.Core.WebsiteTestingMenu import WebsiteTestingMenu
from bin.Engine.Utils.Core.WordReportExporter import WordReportExporter


class TestingWorkflowTests(unittest.TestCase):
    Login = '<form id="{}"><input name="username" required><input name="password" type="password" required><button>Sign in</button></form>'

    def test_each_form_gets_its_own_login_matrix_and_empty_password_stays_empty(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            (Root / "index.html").write_text(self.Login.format("one") + self.Login.format("two"))
            Plan = TestPlanGenerator().Generate(LocalProjectScanner().Scan(Root))
            for Form in ("#one", "#two"):
                Scenarios = [Scenario for Scenario in Plan["scenarios"] if Scenario.get("form_selector") == Form]
                for Kind in ("empty_credentials", "username_only", "password_only", "valid_account", "invalid_account"):
                    self.assertTrue(any(Scenario["test_kind"] == Kind for Scenario in Scenarios), (Form, Kind))
                Empty = next(Scenario for Scenario in Scenarios if Scenario["test_kind"] == "empty_credentials")
                Fill = [Step for Step in Empty["steps"] if Step["action"] == "fill"]
                self.assertTrue(all(Step["value_source"] == "empty" for Step in Fill))
            OneFields, TwoFields = [Page["fields"] for Page in Plan["forms"]]
            self.assertTrue(set(OneFields).isdisjoint(TwoFields))

    def test_non_login_forms_and_all_buttons_links_inputs_are_automatically_included(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Buttons = ''.join('<button id="button-{}" type="button">Click</button>'.format(Number) for Number in range(30))
            (Root / "index.html").write_text('<form id="contact"><input id="email" type="email" required><textarea id="message" required></textarea><button id="send">Send</button></form><a id="help" href="help.html">Help</a><select id="choice"><option>A</option></select>' + Buttons)
            Plan = TestPlanGenerator().Generate(LocalProjectScanner().Scan(Root), Scope="compact")
            Steps = [Step for Scenario in Plan["scenarios"] for Step in Scenario["steps"]]
            for Selector in ["#email", "#message", "#help", "#send", "#choice"] + ["#button-{}".format(Number) for Number in range(30)]:
                self.assertTrue(any(Step.get("selector") == Selector for Step in Steps), Selector)
            Names = [Scenario["name"] for Scenario in Plan["scenarios"]]
            self.assertTrue(any("Omit required field #email" in Name for Name in Names))
            self.assertTrue(any("fill only #message" in Name for Name in Names))
            self.assertGreater(len(Plan["scenarios"]), 20)
            self.assertFalse(Plan["coverage"]["truncated"])

    def test_framework_source_forms_are_found_but_need_a_live_url(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            (Root / "Contact.tsx").write_text('export default () => <form id="contact"><input id="email" type="email" required/><button>Send</button></form>;')
            SiteMap = LocalProjectScanner().Scan(Root)
            self.assertEqual(SiteMap["forms"][0]["selector"], "#contact")
            Plan = TestPlanGenerator().Generate(SiteMap)
            Browser = Mock()
            Result = TestPlanExecutor(Browser).ExecutePlan(Plan)
            self.assertEqual(Result["status"], "reviewed")
            self.assertFalse(Result["success"])
            Browser.Start.assert_not_called()

    def test_live_scan_can_inventory_html_when_selenium_is_unavailable(self):
        Browser = Mock()
        Browser.Start.side_effect = RuntimeError("No Chrome")
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b'<form id="search"><input id="term"><button>Search</button></form>')):
            SiteMap = LiveWebsiteScanner(Browser).Scan("https://example.test/", MaxPages=1)
        self.assertFalse(SiteMap["pages"][0]["rendered"])
        self.assertEqual(SiteMap["forms"][0]["selector"], "#search")
        self.assertIn("No Chrome", SiteMap["source_analysis"]["browser_error"])

    def test_optional_forms_do_not_assume_empty_values_must_be_rejected(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            (Root / "index.html").write_text('<form id="filter"><input id="query"><button>Filter</button></form>')
            Plan = TestPlanGenerator().Generate(LocalProjectScanner().Scan(Root))
            Empty = next(Scenario for Scenario in Plan["scenarios"] if Scenario.get("test_kind") == "empty_form")
            self.assertEqual(Empty["steps"][-1]["expectation"], "accepted")

    def test_shared_titles_keep_distinct_page_tests_and_large_baselines_keep_ai_additions(self):
        Pages = [{"url": "https://example.test/" + Route, "title": "Shared title", "elements": [
            {"tag": "button", "selector": "#button-{}".format(Number)} for Number in range(25)], "forms": []}
                 for Route in ("first", "second")]
        AIPlan = {"scenarios": [{"name": "AI custom check", "steps": [{"action": "assert", "selector": "#special"}]}]}
        Plan = TestPlanGenerator().Generate({"pages": Pages}, Scope="compact", AIPlan=AIPlan)
        self.assertEqual(sum(Scenario.get("test_kind") == "control" for Scenario in Plan["scenarios"]), 50)
        self.assertTrue(any(Scenario["name"] == "AI custom check" for Scenario in Plan["scenarios"]))

    def test_running_url_does_not_replace_unresolved_source_component_forms(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Site = Root / "site"
            Site.mkdir()
            (Site / "Contact.tsx").write_text('export default () => <form id="contact"><input id="email" required/><button>Send</button></form>;')
            Manager = WebsiteTestingManager(Root / "saved")
            BrowserPath = "bin.Engine.Utils.Core.WebsiteTestingManager.BrowserManager"
            with patch(BrowserPath) as Browser:
                Browser.return_value.MapPage.return_value = {"url": "https://example.test/", "title": "Home", "elements": [], "forms": [], "links": []}
                Plan = Manager.ScanLocal(Site, "framework", Render=True, BaseUrl="https://example.test/")
            Component = next(Page for Page in Plan["pages"] if Page.get("source_file") == "Contact.tsx")
            self.assertEqual(Component["forms"][0]["selector"], "#contact")
            self.assertEqual(Component["url"], "")
            self.assertTrue(any(Page.get("rendered") for Page in Plan["pages"]))
            Scenario = next(Scenario for Scenario in Plan["scenarios"] if Scenario.get("source_file") == "Contact.tsx")
            Result = TestPlanExecutor(Mock()).ExecuteScenario(Scenario, Plan["base_url"], Plan=Plan)
            self.assertEqual(Result["status"], "reviewed")

    def test_browser_failure_preserves_source_plan_and_exports_honest_word_results(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Site = Root / "site"
            Site.mkdir()
            (Site / "index.html").write_text('<button id="open">Open & inspect</button>', encoding="utf-8")
            Manager = WebsiteTestingManager(Root / "saved")
            with patch("bin.Engine.Utils.Core.WebsiteTestingManager.BrowserManager") as Browser:
                Browser.return_value.Start.side_effect = RuntimeError("No Chrome driver")
                Plan = Manager.ScanLocal(Site, "sample", Render=True)
                Result = Manager.ExecutePlan(Plan)
            self.assertIn("No Chrome driver", Plan["source_analysis"]["browser_error"])
            self.assertEqual(Result["status"], "reviewed")
            self.assertFalse(Result["success"])
            Saved = Manager.LoadMap("sample")
            self.assertEqual(len(Saved["results"]), 1)
            with zipfile.ZipFile(Result["report_path"]) as Package:
                self.assertIsNone(Package.testzip())
                Document = ET.fromstring(Package.read("word/document.xml"))
                Text = " ".join(Document.itertext())
                for Header in ("Test ID", "Test name", "Test description", "Overall test"):
                    self.assertIn(Header, Text)
                self.assertIn("REVIEWED", Text)
                self.assertIn("Source review cannot verify", Text)
            self.assertEqual(len(list((Root / "saved" / "results").glob("*.json"))), 1)

    def test_assertion_failures_are_not_hidden_by_static_fallback(self):
        Browser = Mock()
        Executor = TestPlanExecutor(Browser)
        Scenario = {"id": "test-1", "name": "Expected message", "steps": [{"action": "assert", "selector": "#message", "text": "Success"}]}
        with patch.object(Executor, "ApplyStep", side_effect=AssertionError("The expected text was absent")):
            Result = Executor.ExecutePlan({"scenarios": [Scenario]})
        self.assertEqual(Result["status"], "failed")
        self.assertEqual(Result["scenarios"][0]["execution_mode"], "selenium")

    def test_actions_without_an_outcome_assertion_are_unverified(self):
        Executor = TestPlanExecutor(Mock())
        with patch.object(Executor, "ApplyStep", return_value={"action": "click"}):
            Result = Executor.ExecutePlan({"scenarios": [{"id": "test", "steps": [{"action": "click", "selector": "#save"}]}]})
        self.assertEqual(Result["status"], "unverified")
        self.assertFalse(Result["success"])

    def test_missing_test_credentials_block_only_the_account_case(self):
        Browser = Mock()
        Scenario = {"id": "valid", "steps": [{"action": "fill", "selector": "#password", "value_source": "runtime_password"}]}
        with patch.dict("os.environ", {}, clear=True):
            Result = TestPlanExecutor(Browser).ExecutePlan({"scenarios": [Scenario]})
        self.assertEqual(Result["status"], "blocked")
        Browser.Start.assert_not_called()

    def test_source_review_of_recorded_steps_never_starts_a_browser(self):
        with tempfile.TemporaryDirectory() as Directory:
            Manager = WebsiteTestingManager(Directory)
            Plan = Manager.SaveMap({"name": "recorded", "steps": [{"action": "click", "selector": "#delete"}]})
            with patch("bin.Engine.Utils.Core.WebsiteTestingManager.BrowserManager") as Browser:
                Result = Manager.ExecutePlan(Plan, Runtime={"static_only": True})
            Browser.return_value.Start.assert_not_called()
            self.assertEqual(Result["status"], "reviewed")

    def test_empty_upload_case_does_not_attach_the_supplied_file(self):
        Browser = Mock()
        Element = Mock()
        Element.get_attribute.return_value = "file"
        Executor = TestPlanExecutor(Browser, {"files": {"#upload": "should-not-be-used.txt"}})
        with patch.object(Executor, "_Element", return_value=Element):
            Executor.ApplyStep({"action": "fill", "selector": "#upload", "value_source": "empty"})
        Element.clear.assert_called_once()
        Element.send_keys.assert_not_called()
        self.assertEqual(Executor.Values["#upload"], "")

    def test_runtime_passwords_are_redacted_in_errors_and_result_steps(self):
        Executor = TestPlanExecutor(Mock(), {"password": "private-test-password"})
        Scenario = {"id": "valid", "steps": [{"action": "fill", "selector": "#password", "value_source": "runtime_password", "sensitive": True}]}
        with patch.object(Executor, "ApplyStep", side_effect=RuntimeError("Failed private-test-password")):
            Result = Executor.ExecutePlan({"scenarios": [Scenario]})
        self.assertNotIn("private-test-password", json.dumps(Result))
        self.assertIn("[redacted]", json.dumps(Result))

    def test_ai_outage_keeps_generated_tests_and_paste_mode_merges_extra_tests(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Site = Root / "site"
            Site.mkdir()
            (Site / "index.html").write_text('<button id="open">Open</button>')
            Manager = WebsiteTestingManager(Root / "saved")
            Planner = AIPlanner(Root / "AI.json")
            with patch.object(Planner, "PlanTests", side_effect=RuntimeError("Provider unavailable")):
                Plan = Manager.ScanLocal(Site, "offline", Mode="ai", Render=False, AIPlanner=Planner)
            self.assertTrue(Plan["scenarios"])
            self.assertIn("Provider unavailable", Plan["ai_error"])
            Paste = json.dumps({"scenarios": [{"name": "AI checks open button", "description": "Inspect open control", "steps": [{"action": "assert", "selector": "#open"}]}]})
            Plan = Manager.ScanLocal(Site, "pasted", Mode="paste", Render=False, AIPlanner=Planner, Request=Paste)
            self.assertTrue(any(Scenario.get("origin") == "ai" for Scenario in Plan["scenarios"]))
            self.assertTrue(any(Scenario.get("test_kind") == "control" for Scenario in Plan["scenarios"]))

    def test_word_export_escapes_text_and_does_not_print_password_values(self):
        with tempfile.TemporaryDirectory() as Directory:
            Plan = {"name": "Contact & résumé", "scenarios": [{"id": "TC-1", "name": "A < B", "description": "Input & output\x01", "steps": [{"action": "fill", "selector": "#password", "sensitive": True, "value": "hidden-secret"}]}]}
            PathName = WordReportExporter().Export(Plan, Path(Directory) / "test.docx")
            with zipfile.ZipFile(PathName) as Package:
                Document = ET.fromstring(Package.read("word/document.xml"))
            Text = " ".join(Document.itertext())
            self.assertIn("Contact & résumé", Text)
            self.assertIn("A < B", Text)
            self.assertNotIn("hidden-secret", Text)

    def test_scan_menu_can_immediately_run_the_generated_plan(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Site = Root / "site"
            Site.mkdir()
            (Site / "index.html").write_text('<button id="open">Open</button>')
            Menu = WebsiteTestingMenu(WebsiteTestingManager(Root / "saved"))
            with patch("builtins.input", side_effect=[str(Site), "sample", "t", "s", "n", "", "y"]), patch.object(Menu, "_ExecutePlan") as Execute, redirect_stdout(io.StringIO()):
                Menu.ScanLocal()
            self.assertEqual(Execute.call_count, 1)
            self.assertTrue(Execute.call_args.args[0]["scenarios"])


if __name__ == "__main__":
    unittest.main()
