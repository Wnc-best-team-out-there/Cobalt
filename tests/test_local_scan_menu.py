import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from bin.Engine.Utils.Core.WebsiteTestingManager import WebsiteTestingManager
from bin.Engine.Utils.Core.WebsiteTestingMenu import WebsiteTestingMenu


class LocalScanMenuTests(unittest.TestCase):
    def test_menu_scans_nested_sources_and_displays_inventory(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            Project = Root / "website"
            Page = Project / "pages" / "account" / "index.html"
            Page.parent.mkdir(parents=True)
            Page.write_text('<input id="email" type="email" required>', encoding="utf-8")
            Manager = WebsiteTestingManager(Root / "plans")
            Menu = WebsiteTestingMenu(Manager)
            Output = io.StringIO()
            with patch("builtins.input", side_effect=[str(Project), "nested-plan", "t", "s", "n", "", "n"]), redirect_stdout(Output):
                Menu.ScanLocal()
            Plan = Manager.LoadMap("nested-plan")
            self.assertIn("/pages/account", Plan["routes"])
            self.assertEqual(Plan["source_analysis"]["files"], ["pages/account/index.html"])
            self.assertEqual(Plan["source_analysis"]["directory_count"], 2)
            self.assertTrue(Plan["scenarios"])
            self.assertIn("including subfolders", Output.getvalue())
            self.assertIn("source files: 1 | subfolders: 2", Output.getvalue())
            self.assertTrue(Path(Plan["report_path"]).is_file())
            self.assertIn("Word report:", Output.getvalue())


if __name__ == "__main__":
    unittest.main()
