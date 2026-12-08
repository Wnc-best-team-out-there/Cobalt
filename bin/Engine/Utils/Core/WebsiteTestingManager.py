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
        AIPlan = None
        AIError = ""
        if str(Mode).lower() == "ai" and AIPlanner:
            try:
                AIPlan = AIPlanner.PlanTests(SiteMap, "", Request or "Generate useful UI tests for the discovered pages.")
            except Exception as Error:
                AIError = str(Error)
        return self.SaveMap(self.Generator.Generate(SiteMap, Mode=Mode, Scope=Scope, AIPlan=AIPlan, AIError=AIError))

    def ScanLocal(self, ProjectPath, Name, Mode="traditional", Scope="standard", Render=True, AIPlanner=None, Request="", Progress=None):
        Browser = BrowserManager() if Render else None
        try:
            if Browser:
                Browser.Start()
            SiteMap = LocalProjectScanner().Scan(ProjectPath, Browser=Browser, Render=Render, Progress=Progress)
        finally:
            if Browser:
                Browser.Close()
        SiteMap["name"] = self.ValidateName(Name)
        self.ProjectPath, self.Routes = SiteMap["project_path"], SiteMap["routes"]
        AIPlan = None
        AIError = ""
        if str(Mode).lower() == "ai" and AIPlanner:
            try:
                AIPlan = AIPlanner.PlanTests(SiteMap, "", Request or "Generate useful UI tests for the discovered local website.")
            except Exception as Error:
                AIError = str(Error)
        return self.SaveMap(self.Generator.Generate(SiteMap, Mode=Mode, Scope=Scope, AIPlan=AIPlan, AIError=AIError))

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

    def ExecutePlan(self, Plan, ScenarioIndexes=None, Progress=None):
        Executor = TestPlanExecutor(BrowserManager())
        if Plan.get("scenarios"):
            return Executor.ExecutePlan(Plan, ScenarioIndexes, Progress)
        if Plan.get("steps"):
            def StepProgress(Index, Total, Step, Status):
                if Progress:
                    Progress(1, 1, Plan, Index, Total, Step, Status)
            return Executor.ExecuteSteps(Plan["steps"], Plan.get("base_url", ""), StepProgress)
        raise ValueError("This test plan has no executable scenarios or recorded steps.")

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
