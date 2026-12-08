import time

from bin.Engine.Utils.Core.BrowserManager import BrowserManager


class TestPlanExecutor:
    def __init__(self, Browser=None):
        self.Browser = Browser or BrowserManager()

    def _Element(self, Selector, Timeout=15):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as Conditions
        from selenium.webdriver.support.ui import WebDriverWait
        if not Selector:
            raise ValueError("This browser step has no CSS selector.")
        return WebDriverWait(self.Browser.Driver, Timeout).until(Conditions.visibility_of_element_located((By.CSS_SELECTOR, Selector)))

    def _Url(self, Step, BaseUrl):
        from urllib.parse import urljoin
        Url = str(Step.get("url", ""))
        if not Url:
            return ""
        if Url.startswith(("http://", "https://", "file://")):
            return Url
        return urljoin(str(BaseUrl).rstrip("/") + "/", Url.lstrip("/"))

    def ApplyStep(self, Step, BaseUrl="", Index=1, Total=1):
        Action = str(Step.get("action", "")).lower()
        Url = self._Url(Step, BaseUrl)
        if Url and (Action == "navigate" or not Step.get("selector")) and self.Browser.Driver.current_url != Url:
            self.Browser.Open(Url)
        if Action == "navigate":
            return {"action": Action, "url": self.Browser.Driver.current_url}
        if Action in ("wait", "pause"):
            time.sleep(min(max(float(Step.get("seconds", 0.5)), 0), 30))
            return {"action": Action}
        if Action == "scroll":
            self.Browser.Driver.execute_script("window.scrollTo(arguments[0], arguments[1]);", Step.get("x", 0), Step.get("y", 600))
            return {"action": Action, "url": self.Browser.Driver.current_url}
        Element = self._Element(Step.get("selector", ""))
        if Action in ("assert", "verify"):
            ExpectedText = str(Step.get("text", ""))
            if ExpectedText and ExpectedText not in Element.text:
                raise AssertionError("Expected text {!r} was not present.".format(ExpectedText))
            return {"action": Action, "selector": Step.get("selector", "")}
        if Action in ("fill", "input", "type"):
            Value = Step.get("value", "")
            if Step.get("sensitive") and not Value:
                from getpass import getpass
                Value = getpass("Enter a password for step {} (not saved): ".format(Index))
            Element.clear()
            Element.send_keys(str(Value))
        elif Action == "select":
            from selenium.webdriver.support.ui import Select
            Select(Element).select_by_visible_text(str(Step.get("value", "")))
        elif Action in ("click", "submit"):
            Element.click()
        else:
            raise ValueError("Unsupported browser action: {}".format(Action))
        return {"action": Action, "selector": Step.get("selector", ""), "url": self.Browser.Driver.current_url}

    def ExecuteSteps(self, Steps, BaseUrl="", Progress=None, KeepBrowser=False):
        Results = []
        self.Browser.Start()
        try:
            for Index, Step in enumerate(Steps, 1):
                if Progress:
                    Progress(Index, len(Steps), Step, "started")
                Started = time.time()
                try:
                    Detail = self.ApplyStep(Step, BaseUrl, Index, len(Steps))
                    Result = {"index": Index, "step": Step, "status": "passed", "detail": Detail, "duration": round(time.time() - Started, 3), "error": ""}
                    if Progress:
                        Progress(Index, len(Steps), Step, "passed")
                except Exception as Error:
                    Result = {"index": Index, "step": Step, "status": "failed", "detail": {}, "duration": round(time.time() - Started, 3), "error": str(Error)}
                    Results.append(Result)
                    if Progress:
                        Progress(Index, len(Steps), Step, "failed")
                    break
                Results.append(Result)
            Success = bool(Results) and all(Result["status"] == "passed" for Result in Results) and len(Results) == len(Steps)
            return {"status": "passed" if Success else "failed", "success": Success, "steps": Results, "completed": sum(Result["status"] == "passed" for Result in Results), "total": len(Steps), "finished_at": int(time.time())}
        finally:
            if not KeepBrowser:
                self.Browser.Close()

    def ExecuteScenario(self, Scenario, BaseUrl="", Progress=None):
        Result = self.ExecuteSteps(Scenario.get("steps", []), BaseUrl, Progress)
        Result["scenario_id"] = Scenario.get("id", "")
        Result["scenario_name"] = Scenario.get("name", "")
        return Result

    def ExecutePlan(self, Plan, ScenarioIndexes=None, Progress=None):
        Scenarios = Plan.get("scenarios", [])
        if ScenarioIndexes is not None:
            Scenarios = [Scenarios[Index] for Index in ScenarioIndexes if 0 <= Index < len(Scenarios)]
        Results = []
        for Number, Scenario in enumerate(Scenarios, 1):
            def ScenarioProgress(Index, Total, Step, Status, Number=Number, Scenario=Scenario):
                if Progress:
                    Progress(Number, len(Scenarios), Scenario, Index, Total, Step, Status)
            Results.append(self.ExecuteScenario(Scenario, Plan.get("base_url", ""), ScenarioProgress))
        return {"status": "passed" if Results and all(Result["success"] for Result in Results) else "failed", "success": bool(Results) and all(Result["success"] for Result in Results), "scenarios": Results, "completed": sum(Result["success"] for Result in Results), "total": len(Results), "finished_at": int(time.time())}
