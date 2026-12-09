import json
import tempfile
import unittest
from pathlib import Path

from bin.Engine.Utils.Core.DataTypeDetector import DataTypeDetector
from bin.Engine.Utils.Core.LocalProjectScanner import LocalProjectScanner
from bin.Engine.Utils.Core.SequenceManager import SequenceManager
from bin.Engine.Utils.Core.TestPlanGenerator import TestPlanGenerator
from bin.Engine.Utils.Core.TestPlanStorage import TestPlanStorage


class WebsiteTestingTests(unittest.TestCase):
    def test_data_type_detection_marks_password_as_sensitive(self):
        Detector = DataTypeDetector()
        Result = Detector.Detect({"type": "password", "name": "password", "required": True})
        self.assertEqual(Result["data_type"], "password")
        self.assertTrue(Result["sensitive"])
        self.assertEqual(Detector.GenerateValue(Result), "")

    def test_local_scanner_reads_html_routes_and_interactive_elements(self):
        with tempfile.TemporaryDirectory() as Directory:
            ProjectPath = Path(Directory)
            (ProjectPath / "index.html").write_text(
                '<form id="login"><input type="email" name="email" required>'
                '<button type="submit">Sign in</button></form>'
                '<a href="/about.html">About</a>',
                encoding="utf-8",
            )
            (ProjectPath / "about.html").write_text("<h1>About</h1>", encoding="utf-8")
            Result = LocalProjectScanner().Scan(ProjectPath)
            self.assertIn("/", Result["routes"])
            self.assertIn("/about", Result["routes"])
            self.assertEqual(len(Result["pages"]), 2)
            self.assertTrue(Result["pages"][0]["elements"])
            self.assertTrue(Result["forms"])

    def test_local_scanner_detects_frameworks_in_nested_projects(self):
        with tempfile.TemporaryDirectory() as Directory:
            ProjectPath = Path(Directory)
            NestedProject = ProjectPath / "apps" / "website"
            NestedProject.mkdir(parents=True)
            (ProjectPath / "package.json").write_text(
                json.dumps({"dependencies": {"vue": "3"}}), encoding="utf-8"
            )
            (NestedProject / "package.json").write_text(
                json.dumps({"dependencies": {"react": "19"}, "devDependencies": {"next": "15"}}),
                encoding="utf-8",
            )
            (NestedProject / "index.html").write_text('<button id="go">Go</button>', encoding="utf-8")
            Result = LocalProjectScanner().Scan(ProjectPath)
            self.assertEqual(Result["source_analysis"]["frameworks"], ["Next.js", "React", "Vue"])
            self.assertIn("/apps/website", Result["routes"])
            self.assertEqual(Result["pages"][0]["elements"][0]["selector"], "#go")

    def test_local_scanner_reports_recursive_folder_inventory(self):
        with tempfile.TemporaryDirectory() as Directory:
            ProjectPath = Path(Directory)
            for Folder in ("z-site", "a-site/pages", "empty", "a-site/node_modules/dependency"):
                (ProjectPath / Folder).mkdir(parents=True)
            for FileName, Content in {
                "z-site/index.html": '<a href="/help">Help</a>',
                "a-site/pages/contact.html": '<input id="email" type="email">',
                "a-site/router.ts": 'const route = "/nested-route";',
                "a-site/node_modules/dependency/index.html": "<button>Ignore me</button>",
                "a-site/node_modules/dependency/package.json": '{"dependencies":{"svelte":"5"}}',
            }.items():
                (ProjectPath / FileName).write_text(Content, encoding="utf-8")
            Result = LocalProjectScanner().Scan(ProjectPath)
            Source = Result["source_analysis"]
            self.assertEqual(Source.get("directories"), ["a-site", "a-site/pages", "empty", "z-site"])
            self.assertEqual(Source["directory_count"], 4)
            self.assertEqual(Source["files"], [
                "a-site/router.ts", "a-site/pages/contact.html", "z-site/index.html"
            ])
            self.assertEqual(Source["file_count"], 3)
            self.assertEqual(Source["frameworks"], [])
            self.assertEqual(Result["routes"], ["/a-site/pages/contact", "/help", "/nested-route", "/z-site"])
            self.assertEqual(len(Result["pages"]), 2)
            self.assertEqual(len(Result["elements"]), 2)

    def test_local_scanner_keeps_scanning_after_invalid_nested_manifests(self):
        for Manifest in ('not json', '[]', '{"dependencies": []}', '{"devDependencies": null}'):
            with self.subTest(manifest=Manifest), tempfile.TemporaryDirectory() as Directory:
                ProjectPath = Path(Directory)
                NestedProject = ProjectPath / "nested"
                NestedProject.mkdir()
                (NestedProject / "package.json").write_text(Manifest, encoding="utf-8")
                (NestedProject / "index.html").write_text('<button id="ok">OK</button>', encoding="utf-8")
                Result = LocalProjectScanner().Scan(ProjectPath)
                self.assertEqual(Result["source_analysis"]["frameworks"], [])
                self.assertEqual(Result["routes"], ["/nested"])
                self.assertEqual(len(Result["pages"]), 1)

    def test_plan_generator_creates_validation_and_combination_scenarios(self):
        SiteMap = {
            "name": "example",
            "base_url": "https://example.test",
            "routes": ["/"],
            "pages": [{
                "url": "https://example.test/",
                "title": "Example",
                "elements": [
                    {"selector": "#email", "tag": "input", "type": "email", "name": "email", "required": True},
                    {"selector": "#submit", "tag": "button", "type": "submit", "text": "Submit"},
                ],
                "forms": [{"selector": "#form", "fields": ["#email"], "submit_selector": "#submit"}],
                "links": [],
            }],
        }
        Plan = TestPlanGenerator().Generate(SiteMap, Scope="deep")
        Names = [Scenario["name"].lower() for Scenario in Plan["scenarios"]]
        self.assertTrue(any("valid" in Name for Name in Names))
        self.assertTrue(any("invalid" in Name or "required" in Name for Name in Names))
        self.assertTrue(any("combination" in Name or "form" in Name for Name in Names))
        self.assertTrue(all("status" in Scenario for Scenario in Plan["scenarios"]))

    def test_storage_round_trip_and_delete(self):
        with tempfile.TemporaryDirectory() as Directory:
            Storage = TestPlanStorage(Directory)
            Plan = {"name": "round-trip", "base_url": "https://example.test", "scenarios": []}
            Storage.SavePlan(Plan)
            Loaded = Storage.LoadPlan("round-trip")
            self.assertEqual(Loaded["base_url"], "https://example.test")
            self.assertEqual(Storage.ListPlans()[0]["name"], "round-trip")
            Storage.DeletePlan("round-trip")
            self.assertEqual(Storage.ListPlans(), [])

    def test_sequence_manager_supports_selection_reorder_and_reset(self):
        Steps = [{"action": "navigate", "url": "https://example.test"}, {"action": "click", "selector": "#go"}]
        Manager = SequenceManager(Steps)
        Manager.SelectNone()
        Manager.Select(1)
        Manager.Move(1, -1)
        self.assertEqual(Manager.Steps[0]["action"], "click")
        Manager.Reset()
        self.assertEqual(Manager.Steps, Steps)
        self.assertEqual(Manager.Selected, {0, 1})


if __name__ == "__main__":
    unittest.main()
