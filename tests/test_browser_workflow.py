import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bin.Engine.Utils.Core.BrowserManager import BrowserManager
from bin.Engine.Utils.Core.LocalProjectScanner import LocalProjectScanner
from bin.Engine.Utils.Core.TestPlanExecutor import TestPlanExecutor
from bin.Engine.Utils.Core.TestPlanGenerator import TestPlanGenerator
from bin.Engine.Utils.Core.WordReportExporter import WordReportExporter


PAGE = b'''<!doctype html><html><head><title>Workflow fixture</title></head><body>
<form id="login-one"><input id="one-user" name="username" required>
<input id="one-password" name="password" type="password" required><button id="sign-one">Sign in</button>
<p class="error" role="alert" hidden></p></form>
<div><form id="login-two"><input name="username" required><input name="password" type="password" required>
<button id="sign-two">Sign in</button><p class="error" role="alert" hidden></p></form></div>
<p id="account-success" hidden>Account confirmed</p>
<form id="contact"><input id="email" type="email" required><textarea id="message" required></textarea>
<select id="category" required><option value="">Choose</option><option value="help">Help</option></select>
<button id="send">Send message</button></form><p id="contact-success" hidden>Message accepted</p>
<button id="toggle" type="button" aria-controls="details" aria-expanded="false">Details</button>
<p id="details" hidden>More information</p><a id="about" href="/about.html">About</a>
<input id="agree" type="checkbox"><select id="color"><option value="red">Red</option><option value="blue">Blue</option></select>
<input id="birthday" type="date"><input id="colour" type="color"><input id="level" type="range" min="0" max="10" step="2">
<input id="upload" type="file"><a id="new-tab" href="/about.html" target="_blank">New tab</a>
<div id="role-button" role="button" tabindex="0" aria-pressed="false">Toggle role</div>
<script>
for (const form of document.querySelectorAll('form[id^="login-"]')) {
    form.addEventListener('submit', async event => {
        event.preventDefault();
        const result = await fetch('/session', {method:'POST', headers:{'Content-Type':'application/json'},
            body:JSON.stringify({username:form.elements.username.value,password:form.elements.password.value})});
        if (result.ok) document.querySelector('#account-success').hidden = false;
        else { const error=form.querySelector('.error'); error.textContent='Invalid account'; error.hidden=false; }
    });
}
document.querySelector('#contact').addEventListener('submit', event => {
    event.preventDefault(); document.querySelector('#contact-success').hidden=false;
});
document.querySelector('#toggle').addEventListener('click', event => {
    const expanded=event.target.getAttribute('aria-expanded')==='true';
    event.target.setAttribute('aria-expanded', String(!expanded)); document.querySelector('#details').hidden=expanded;
});
document.querySelector('#role-button').addEventListener('click', event => {
    event.target.setAttribute('aria-pressed', String(event.target.getAttribute('aria-pressed')!=='true'));
});
</script></body></html>'''


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b'<html><body><h1>About fixture</h1></body></html>' if self.path == '/about.html' else PAGE)

    def do_POST(self):
        Data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        Valid = Data == {"username": "known-user", "password": "known-password"}
        self.send_response(200 if Valid else 401)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"accepted": Valid}).encode())

    def log_message(self, Format, *Args):
        pass


@unittest.skipUnless(os.environ.get("COBALT_RUN_BROWSER_TESTS") == "1", "Set COBALT_RUN_BROWSER_TESTS=1 to run real Chrome integration tests")
class BrowserWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.Server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        cls.Thread = threading.Thread(target=cls.Server.serve_forever, daemon=True)
        cls.Thread.start()
        cls.BaseUrl = "http://127.0.0.1:{}".format(cls.Server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.Server.shutdown()
        cls.Server.server_close()
        cls.Thread.join(timeout=5)

    def test_generated_matrices_and_controls_execute_with_real_selenium(self):
        with tempfile.TemporaryDirectory() as Directory:
            Root = Path(Directory)
            (Root / "index.html").write_bytes(PAGE)
            (Root / "upload.txt").write_text("Isolated upload fixture", encoding="utf-8")
            SiteMap = LocalProjectScanner().Scan(Root)
            SiteMap["base_url"] = self.BaseUrl
            for Page in SiteMap["pages"]:
                Page["url"] = self.BaseUrl + "/"
            Plan = TestPlanGenerator().Generate(SiteMap, Scope="deep")
            LoginKinds = {"empty_credentials", "username_only", "password_only", "valid_account", "invalid_account"}
            Controls = {"#toggle", "#role-button", "#about", "#agree", "#color", "#birthday", "#colour", "#level", "#upload", "#new-tab"}
            Selected = []
            for Index, Scenario in enumerate(Plan["scenarios"]):
                if Scenario.get("test_kind") in LoginKinds:
                    Selected.append(Index)
                elif Scenario.get("form_selector") == "#contact" and Scenario.get("test_kind") in ("empty_form", "valid_form", "invalid_form", "missing_field", "invalid_field"):
                    Selected.append(Index)
                elif Scenario.get("test_kind") == "control" and any(Step.get("selector") in Controls for Step in Scenario["steps"]):
                    Selected.append(Index)
            Runtime = {"username": "known-user", "password": "known-password", "timeout": 2,
                       "success_selector": "#account-success", "error_selector": ".error",
                       "files": {"#upload": str(Root / "upload.txt")},
                       "forms": {"#contact": {"success_selector": "#contact-success"}}}
            DiscoveryBrowser = BrowserManager(Headless=True)
            try:
                DiscoveryBrowser.Start(self.BaseUrl)
                Rendered = DiscoveryBrowser.MapPage()
            finally:
                DiscoveryBrowser.Close()
            MappedForms = [Form for Form in Rendered["forms"] if Form["selector"] in ("#login-one", "#login-two")]
            self.assertTrue(set(MappedForms[0]["fields"]).isdisjoint(MappedForms[1]["fields"]))
            Executor = TestPlanExecutor(BrowserManager(Headless=True), Runtime)
            Result = Executor.ExecutePlan(Plan, Selected)
            Problems = [(Item.get("scenario_name"), Item["status"], Item.get("error"),
                         [Step.get("error") for Step in Item.get("steps", []) if Step.get("error")])
                        for Item in Result["scenarios"] if not Item["success"]]
            self.assertEqual(Problems, [])
            self.assertGreaterEqual(Result["completed"], 20)
            self.assertTrue(all(Item["execution_mode"] == "selenium" for Item in Result["scenarios"]))
            self.assertNotIn("known-password", json.dumps(Result))
            Plan["results"] = [Result]
            OutputRoot = Path(os.environ.get("COBALT_BROWSER_REPORT_DIR", str(Root)))
            ReportPath = WordReportExporter().Export(Plan, OutputRoot / "selenium-fixture.docx")
            self.assertTrue(ReportPath.is_file())
            if os.environ.get("COBALT_BROWSER_REPORT_DIR"):
                (OutputRoot / "selenium-fixture.json").write_text(json.dumps(Plan, indent=2), encoding="utf-8")
                print("\nVerified {} scenarios in Chrome. Word report: {}".format(Result["completed"], ReportPath))


if __name__ == "__main__":
    unittest.main()
