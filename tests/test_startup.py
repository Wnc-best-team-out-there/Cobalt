import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from bin import main as launcher
from bin.Engine.Utils import loader
from bin.Engine.Utils.Core.WebsiteTestingMenu import WebsiteTestingMenu


class StartupTests(unittest.TestCase):
    def test_launcher_waits_for_enter_before_opening_menu(self):
        Events = []
        with patch.object(launcher, "UseProjectInterpreter"), \
                patch.object(launcher, "EnsureDependencies"), \
                patch.object(loader, "loading_screen", side_effect=lambda **kwargs: Events.append(("splash", kwargs))), \
                patch.object(WebsiteTestingMenu, "Run", side_effect=lambda: Events.append(("menu", {}))), \
                redirect_stdout(io.StringIO()):
            launcher.main()
        self.assertEqual(Events, [
            ("splash", {"duration": 0.0, "wait_for_enter": True}),
            ("menu", {}),
        ])

    def test_splash_keeps_animating_until_enter(self):
        Output = io.StringIO()
        Output.isatty = lambda: True
        Frames = [["frame", "", "", ""], ["next frame", "", "", ""]]
        with patch.object(loader.sys, "stdout", Output), \
                patch.object(loader, "_load_frames", return_value=([], 30)), \
                patch.object(loader, "_build_braille", return_value=(Frames, "Cobalt", "Press ENTER", "")), \
                patch.object(loader, "_build", return_value=(Frames, "Cobalt", "Press ENTER", "")), \
                patch.object(loader, "_Keys") as Keys, \
                patch.object(loader.time, "sleep"), \
                patch.object(loader.os, "system"):
            Keys.return_value.__enter__.return_value.poll.side_effect = [None, None, "\r"]
            loader.loading_screen(duration=0.0, wait_for_enter=True)
        self.assertEqual(Output.getvalue().count("Press ENTER"), 3)
        self.assertIn("next frame", Output.getvalue())
        self.assertTrue(Output.getvalue().endswith(loader.ALT_OFF))


if __name__ == "__main__":
    unittest.main()
