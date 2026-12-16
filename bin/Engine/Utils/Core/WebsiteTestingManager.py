import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin

from bin.Engine.Utils.Core.BrowserManager import BrowserManager
from bin.Engine.Utils.Core.DataTypeDetector import DataTypeDetector
from bin.Engine.Utils.Core.LiveWebsiteScanner import LiveWebsiteScanner
from bin.Engine.Utils.Core.LocalProjectScanner import LocalProjectScanner
from bin.Engine.Utils.Core.RecordingManager import RecordingManager
from bin.Engine.Utils.Core.TestPlanExecutor import TestPlanExecutor
from bin.Engine.Utils.Core.TestPlanGenerator import TestPlanGenerator
from bin.Engine.Utils.Core.TestPlanStorage import TestPlanStorage
from bin.Engine.Utils.Core.WordReportExporter import WordReportExporter


class WebsiteTestingManager:
    def __init__(self, MapsPath=None):
        self.Storage = TestPlanStorage(MapsPath)
        self.MapsPath = self.Storage.RootPath
        self.ProjectPath = None
        self.Routes = []
        self.SeleniumDriver = None
        self.Browser = None
        self.Recorder = None
        self.Detector = DataTypeDetector()
        self.Generator = TestPlanGenerator(self.Detector)

    def DiscoverRoutes(self, ProjectPath):
        SiteMap = LocalProjectScanner().Scan(ProjectPath)
        self.ProjectPath = SiteMap["project_path"]
        self.Routes = SiteMap["routes"]
        return self.Routes

    def CreateMap(self, Name, BaseUrl=""):
        Name = self.Storage.ValidateName(Name)
        return {
            "version": 2,
            "name": Name,
            "base_url": BaseUrl.rstrip("/"),
            "project_path": self.ProjectPath or "",
            "routes": list(self.Routes),
            "pages": [], "elements": [], "forms": [], "scenarios": [], "steps": [], "results": [],
            "created_at": int(time.time()), "updated_at": int(time.time()),
        }

    def ValidateName(self, Name):
        return self.Storage.ValidateName(Name)

    def MapPath(self, Name):
        return self.Storage.PlanPath(Name)

    def ListMaps(self):
        return self.Storage.ListPlans()

    def SaveMap(self, TestMap):
        return self.Storage.SavePlan(TestMap)

    def LoadMap(self, Name):
        return self.Storage.LoadPlan(Name)

    def RenameMap(self, OldName, NewName):
        return self.Storage.RenamePlan(OldName, NewName)

    def DeleteMap(self, Name):
        return self.Storage.DeletePlan(Name)

    def ScanLive(self, BaseUrl, Name, MaxPages=20, Mode="traditional", Scope="standard", AIPlanner=None, Request="", Progress=None):
        SiteMap = LiveWebsiteScanner(BrowserManager()).Scan(BaseUrl, Name, MaxPages, Progress)
        SiteMap["name"] = self.ValidateName(Name)
        return self._GeneratePlan(SiteMap, Mode, Scope, AIPlanner, Request)

    def ScanLocal(self, ProjectPath, Name, Mode="traditional", Scope="standard", Render=True, AIPlanner=None, Request="", Progress=None, BaseUrl=""):
        if BaseUrl and not BaseUrl.startswith(("http://", "https://")):
            raise ValueError("The running website URL must start with http:// or https://.")
        SiteMap = LocalProjectScanner().Scan(ProjectPath, Progress=Progress)
        SiteMap["base_url"] = BaseUrl.rstrip("/")
        if BaseUrl:
            for Page in SiteMap["pages"]:
                if Page.get("source_only"):
                    continue
                Page["source_url"] = Page["url"]
                Page["url"] = urljoin(BaseUrl.rstrip("/") + "/", Page.get("route", "").lstrip("/")) if Page.get("route", "") not in ("", "/") else BaseUrl
        Browser = BrowserManager() if Render else None
        try:
            if Browser:
                try:
                    Browser.Start()
                except Exception as Error:
                    SiteMap["source_analysis"]["browser_error"] = "Selenium unavailable; source inspection retained: {}".format(Error)
                else:
                    if BaseUrl:
                        try:
                            Browser.Open(BaseUrl)
                            Rendered = Browser.MapPage()
                            Rendered.update({"route": "/", "rendered": True, "source_only": False})
                            SiteMap["pages"].append(Rendered)
                        except Exception as Error:
                            SiteMap["source_analysis"]["render_error"] = str(Error)
                    for Page in SiteMap["pages"]:
                        if Page.get("rendered"):
                            continue
                        if not Page.get("url"):
                            continue
                        try:
                            Browser.Open(Page["url"])
                            Page.update(Browser.MapPage())
                            Page["rendered"] = True
                        except Exception as Error:
                            Page["render_error"] = str(Error)
        finally:
            if Browser:
                Browser.Close()
        SiteMap["elements"] = [Element for Page in SiteMap["pages"] for Element in Page.get("elements", [])]
        SiteMap["forms"] = [Form for Page in SiteMap["pages"] for Form in Page.get("forms", [])]
        SiteMap["source_analysis"]["rendered_pages"] = sum(bool(Page.get("rendered")) for Page in SiteMap["pages"])
        SiteMap["name"] = self.ValidateName(Name)
        self.ProjectPath, self.Routes = SiteMap["project_path"], SiteMap["routes"]
        return self._GeneratePlan(SiteMap, Mode, Scope, AIPlanner, Request)

    def _GeneratePlan(self, SiteMap, Mode, Scope, Planner, Request):
        AIPlan, AIError = None, ""
        if str(Mode).lower() == "paste":
            if Planner is None:
                raise ValueError("A planner is required to validate a pasted plan.")
            AIPlan = Planner.ParsePlan(Request)
        elif str(Mode).lower() == "ai":
            try:
                if Planner is None:
                    raise RuntimeError("Configure the AI endpoint and model before using AI mode.")
                AIPlan = Planner.PlanTests(SiteMap, "", Request or "Test every discovered form, button, link, and input; include valid, invalid, missing, and combination cases.")
            except Exception as Error:
                AIError = str(Error)
        Plan = self.SaveMap(self.Generator.Generate(SiteMap, Mode=Mode, Scope=Scope, AIPlan=AIPlan, AIError=AIError))
        Plan["report_path"] = str(self.ExportWordReport(Plan))
        return self.SaveMap(Plan)

    def ExportWordReport(self, Plan, Destination=None):
        Name = self.ValidateName(Plan["name"])
        Destination = Destination or self.Storage.RootPath / "reports" / (Name + ".docx")
        return WordReportExporter().Export(Plan, Destination)

    def ScanWebsite(self, BaseUrl, Name="Automatic UI map", MaxPages=50, Progress=None):
        return self.ScanLive(BaseUrl, Name, MaxPages, "traditional", "standard", None, "", Progress)

    def StartBrowser(self, BaseUrl="", Headless=False):
        self.Browser = BrowserManager(Headless=Headless)
        self.SeleniumDriver = self.Browser.Start(BaseUrl)
        return self.SeleniumDriver

    def MapPage(self, Driver=None):
        Browser = self.Browser or BrowserManager()
        if Driver is not None:
            Browser.Driver = Driver
        return Browser.MapPage()

    def StartRecording(self, TestMap, BaseUrl=""):
        self.Recorder = RecordingManager(BrowserManager(), self.Detector)
        self.SeleniumDriver = self.Recorder.Start(BaseUrl or TestMap.get("base_url", ""))
        if not TestMap.get("base_url"):
            TestMap["base_url"] = self.SeleniumDriver.current_url
        return self.SeleniumDriver

    def CollectRecording(self, TestMap):
        if not self.Recorder:
            return 0
        Steps = self.Recorder.Poll()
        TestMap.setdefault("steps", []).extend(Steps)
        for Step in Steps:
            self.AddRoute(TestMap, Step.get("url", ""))
        return len(Steps)

    def CloseBrowser(self):
        if self.Recorder:
            self.Recorder.Stop()
            self.Recorder = None
        elif self.Browser:
            self.Browser.Close()
        self.SeleniumDriver = None
        self.Browser = None

    def ExecutePlan(self, Plan, ScenarioIndexes=None, Progress=None, Runtime=None):
        Executor = TestPlanExecutor(BrowserManager(), Runtime)
        if Plan.get("scenarios"):
            Result = Executor.ExecutePlan(Plan, ScenarioIndexes, Progress)
        elif Plan.get("steps") and (Runtime or {}).get("static_only"):
            Scenario = {"id": "recorded-steps", "name": Plan["name"], "steps": Plan["steps"]}
            Review = Executor.ExecuteScenario(Scenario, Plan.get("base_url", ""), Plan=Plan)
            Result = {"status": "reviewed", "success": False, "scenarios": [Review], "completed": 0,
                      "total": 1, "counts": {"reviewed": 1}, "finished_at": int(time.time())}
        elif Plan.get("steps"):
            def StepProgress(Index, Total, Step, Status):
                if Progress:
                    Progress(1, 1, Plan, Index, Total, Step, Status)
            Result = Executor.ExecuteSteps(Plan["steps"], Plan.get("base_url", ""), StepProgress)
        else:
            raise ValueError("This test plan has no executable scenarios or recorded steps.")
        for ScenarioResult in Result.get("scenarios", []):
            for Scenario in Plan.get("scenarios", []):
                if Scenario.get("id") == ScenarioResult.get("scenario_id"):
                    Scenario["status"] = ScenarioResult["status"]
                    Scenario["errors"] = [Step["error"] for Step in ScenarioResult.get("steps", []) if Step.get("error")]
        # Persist results for both programmatic and terminal callers.
        Preview = dict(Plan)
        Preview["results"] = list(Plan.get("results", [])) + [Result]
        Result["report_path"] = str(self.ExportWordReport(Preview))
        self.Storage.SaveResult(Plan, Result)
        Plan.setdefault("results", []).append(Result)
        return Result

    def ReplayMap(self, TestMap, Progress=None, StepIndexes=None):
        Steps = TestMap.get("steps", [])
        if StepIndexes is not None:
            Steps = [Steps[Index] for Index in StepIndexes if 0 <= Index < len(Steps)]
        return TestPlanExecutor(BrowserManager()).ExecuteSteps(Steps, TestMap.get("base_url", ""), Progress)

    def BuildStep(self, Event):
        return RecordingManager(Detector=self.Detector)._Step(Event)

    def AddRoute(self, TestMap, Url):
        from urllib.parse import urlparse
        if Url:
            Route = urlparse(Url).path or "/"
            if Route not in TestMap.setdefault("routes", []):
                TestMap["routes"].append(Route)

    def AddMappedPage(self, TestMap, Page):
        TestMap.setdefault("pages", []).append(Page)
        self.AddRoute(TestMap, Page.get("url", ""))

    def RunBackendCommand(self, BackendUrl, Command):
        Method = str(Command.get("method", "GET")).upper()
        Route = str(Command.get("path", ""))
        if Method not in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE") or not Route.startswith("/") or ".." in Route.split("/"):
            raise ValueError("Backend commands require a supported method and local absolute path.")
        Headers = {"Accept": "application/json, text/plain, */*"}
        Body = Command.get("body")
        Data = None
        if Body is not None:
            Data = json.dumps(Body).encode("utf-8")
            Headers["Content-Type"] = "application/json"
        ApiKey = os.environ.get("COBALT_BACKEND_API_KEY", "")
        if ApiKey:
            Headers["Authorization"] = "Bearer " + ApiKey
        Request = urllib.request.Request(urljoin(BackendUrl.rstrip("/") + "/", Route.lstrip("/")), data=Data, headers=Headers, method=Method)
        try:
            with urllib.request.urlopen(Request, timeout=20) as Response:
                Status, ResponseBody = Response.status, Response.read(8000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as Error:
            Status, ResponseBody = Error.code, Error.read(8000).decode("utf-8", errors="replace")
        ExpectedStatus = int(Command.get("expected_status", 200))
        if Status != ExpectedStatus:
            raise RuntimeError("Backend {} returned HTTP {} (expected {}).".format(Route, Status, ExpectedStatus))
        ExpectedText = str(Command.get("expected_text", ""))
        if ExpectedText and ExpectedText not in ResponseBody:
            raise RuntimeError("Backend response did not contain {!r}.".format(ExpectedText))
        return {"status": Status, "body": ResponseBody, "url": Request.full_url}
