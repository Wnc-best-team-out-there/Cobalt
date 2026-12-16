import copy
import os
import time
from pathlib import Path
from urllib.parse import urljoin

from bin.Engine.Utils.Core.BrowserManager import BrowserManager
from bin.Engine.Utils.Core.StaticTestReviewer import StaticTestReviewer


class UnverifiedOutcome(RuntimeError):
    pass


class MissingTestData(RuntimeError):
    pass


class TestPlanExecutor:
    Assertions = {"assert", "verify", "assert_value", "assert_validation", "assert_outcome", "assert_interaction", "assert_url"}

    def __init__(self, Browser=None, Runtime=None):
        self.Browser = Browser or BrowserManager()
        self.Runtime = Runtime or {}
        self.Values = {}
        self.Before = {}
        self.UnavailableReason = ""

    def _Element(self, Selector, Timeout=None):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as Conditions
        from selenium.webdriver.support.ui import WebDriverWait
        if not Selector:
            raise ValueError("This browser step has no CSS selector.")
        return WebDriverWait(self.Browser.Driver, Timeout or self.Runtime.get("timeout", 5)).until(
            Conditions.visibility_of_element_located((By.CSS_SELECTOR, Selector)))

    def _Url(self, Step, BaseUrl):
        Url = str(Step.get("url", ""))
        if Url.startswith(("http://", "https://", "file://")):
            return Url
        return urljoin(str(BaseUrl).rstrip("/") + "/", Url) if BaseUrl and Url else ""

    def _Value(self, Step):
        Source = Step.get("value_source", "literal")
        if Source in ("literal", "generated_password") and Step.get("selector") in self.Runtime.get("values", {}):
            return str(self.Runtime["values"][Step["selector"]])
        if Source == "empty":
            return ""
        if Source in ("runtime_username", "runtime_password"):
            Key = Source.removeprefix("runtime_")
            Value = self.Runtime.get(Key) or os.environ.get("COBALT_TEST_" + Key.upper(), "")
            if not Value:
                raise MissingTestData("Supply a test-account {} for this scenario; it will not be saved.".format(Key))
            return Value
        if Source == "invalid_username":
            return self.Runtime.get("invalid_username") or ("cobalt-nonexistent-8f72@example.invalid" if Step.get("data_type") == "email" else "cobalt_nonexistent_8f72")
        if Source in ("invalid_password", "generated_password"):
            return "Cobalt_TestOnly_8f72!"
        return str(Step.get("value", ""))

    def _SafeStep(self, Step):
        Safe = copy.deepcopy(Step)
        if Safe.get("sensitive") or Safe.get("value_source", "").startswith("runtime_"):
            Safe["value"] = ""
        return Safe

    def _Error(self, Error):
        Text = str(Error)
        Secrets = [self.Runtime.get(Key) or os.environ.get("COBALT_TEST_" + Key.upper(), "") for Key in ("username", "password")]
        Secrets.extend(str(Value) for Value in self.Runtime.get("values", {}).values())
        for Secret in Secrets:
            if Secret:
                Text = Text.replace(Secret, "[redacted]")
        return Text[:2000]

    def _Rules(self, Selector):
        Rules = dict(self.Runtime)
        Rules.update(self.Runtime.get("forms", {}).get(Selector, {}))
        return Rules

    def _State(self, Selector):
        Rules = self._Rules(Selector)
        return self.Browser.Driver.execute_script("""
            const target = document.querySelector(arguments[0]);
            const form = target && (target.tagName === 'FORM' ? target : target.closest('form'));
            const visible = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
            const errorSelector = arguments[1] || '[role=alert],[aria-live=assertive],.error,.error-message,[data-testid=error]';
            const errors = [...document.querySelectorAll(errorSelector)].filter(visible).map(e => (e.innerText || '').trim()).filter(Boolean);
            const controlled = target && target.getAttribute('aria-controls');
            return {url: location.href, invalid: form ? form.querySelectorAll(':invalid,[aria-invalid=true]').length : 0,
                userInvalid: form ? form.querySelectorAll(':user-invalid').length : 0,
                errors: errors.join(' | '), dialogs: [...document.querySelectorAll('dialog[open],[role=dialog]')].filter(visible).length,
                expanded: target && target.getAttribute('aria-expanded'), pressed: target && target.getAttribute('aria-pressed'),
                selected: target && ('checked' in target ? target.checked : null),
                controlledVisible: controlled ? visible(document.getElementById(controlled)) : null};
        """, Selector, Rules.get("error_selector", ""))

    def _Wait(self, Condition, Message):
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            return WebDriverWait(self.Browser.Driver, self.Runtime.get("timeout", 5), poll_frequency=0.1).until(lambda Driver: Condition())
        except TimeoutException as Error:
            raise AssertionError(Message) from Error

    def _Visible(self, Selector, Text=""):
        from selenium.webdriver.common.by import By
        return any(Element.is_displayed() and (not Text or Text in Element.text)
                   for Element in self.Browser.Driver.find_elements(By.CSS_SELECTOR, Selector))

    def _Outcome(self, Step, BaseUrl):
        Selector = Step.get("form_selector") or Step.get("selector", "")
        Rules = self._Rules(Selector)
        Rejected = Step.get("expectation", "rejected") == "rejected" or Step["action"] == "assert_validation"
        ExpectedSelector = Step.get("expected_selector") or Rules.get("error_selector" if Rejected else "success_selector", "")
        ExpectedUrl = Step.get("expected_url") or ("" if Rejected else Rules.get("success_url", ""))
        ExpectedUrl = urljoin(BaseUrl.rstrip("/") + "/", ExpectedUrl) if ExpectedUrl and not ExpectedUrl.startswith(("http://", "https://", "file://")) else ExpectedUrl
        if not Rejected and not ExpectedSelector and not ExpectedUrl:
            raise UnverifiedOutcome("Submission was attempted. Configure a success selector or URL to verify its outcome.")
        Before = self.Before

        def Evidence():
            if ExpectedUrl and self.Browser.Driver.current_url == ExpectedUrl:
                return {"observation": "The configured success URL was reached."}
            ExpectedText = (Step.get("text", "") or Rules.get("error_text", "")) if Rejected else Step.get("text", "")
            if ExpectedSelector and self._Visible(ExpectedSelector, ExpectedText):
                return {"observation": "The configured {} indicator is visible.".format("rejection" if Rejected else "success")}
            if Rejected:
                State = self._State(Selector)
                if State.get("invalid", 0):
                    return {"observation": "The form reports invalid or missing fields."}
                if State.get("errors") and State.get("errors") != Before.get("errors"):
                    return {"observation": "A new visible validation/error message appeared after submission."}
            return False
        return self._Wait(Evidence, "The expected {} outcome was not observed.".format("rejection" if Rejected else "success"))

    def _Interaction(self, Step):
        def Evidence():
            State = self._State(Step["selector"])
            for Key in ("url", "expanded", "pressed", "selected", "controlledVisible", "dialogs", "userInvalid"):
                if State.get(Key) != self.Before.get(Key):
                    return {"observation": "An observable control response changed {}.".format(Key)}
            if State.get("invalid", 0) > self.Before.get("invalid", 0):
                return {"observation": "The control triggered form validation."}
            if State.get("errors") and State.get("errors") != self.Before.get("errors"):
                return {"observation": "The control displayed a validation message."}
            return False
        try:
            return self._Wait(Evidence, "No observable control response was detected.")
        except AssertionError as Error:
            raise UnverifiedOutcome("The control was clicked; configure a specific outcome to verify its behavior.") from Error

    def ApplyStep(self, Step, BaseUrl="", Index=1, Total=1):
        Action = str(Step.get("action", "")).lower()
        Url = self._Url(Step, BaseUrl)
        if Action == "navigate":
            if not Url:
                raise MissingTestData("A running website URL is required for this source component.")
            # Reload on every scenario so an empty-field case cannot inherit old input.
            self.Browser.Open(Url)
            return {"action": Action, "observation": "The page was opened."}
        if Action in ("wait", "pause"):
            time.sleep(min(max(float(Step.get("seconds", 0.5)), 0), 30))
            return {"action": Action}
        if Action == "scroll":
            self.Browser.Driver.execute_script("window.scrollTo(arguments[0], arguments[1]);", Step.get("x", 0), Step.get("y", 600))
            return {"action": Action}
        if Action in ("assert_outcome", "assert_validation"):
            return self._Outcome(Step, BaseUrl)
        if Action == "assert_interaction":
            return self._Interaction(Step)
        if Action == "assert_url":
            Expected = self._Url({"url": Step.get("expected_url", "")}, BaseUrl)
            if not Expected:
                raise UnverifiedOutcome("No expected link destination was discovered.")
            if len(self.Browser.Driver.window_handles) > 1:
                self.Browser.Driver.switch_to.window(self.Browser.Driver.window_handles[-1])
            return self._Wait(lambda: {"observation": "The expected link destination was reached."}
                              if self.Browser.Driver.current_url == Expected else False,
                              "The link did not reach its expected destination.")
        if Url and Step.get("url") and self.Browser.Driver.current_url != Url:
            self.Browser.Open(Url)
        Element = self._Element(Step.get("selector", ""))
        if Action in ("assert", "verify"):
            ExpectedText = str(Step.get("text", ""))
            if ExpectedText:
                self._Wait(lambda: ExpectedText in self._Element(Step["selector"]).text, "Expected text was not present.")
            return {"observation": "The expected element/text is visible."}
        if Action == "assert_value":
            if Step["selector"] not in self.Values:
                raise UnverifiedOutcome("No previous input value is available to compare.")
            Actual = Element.is_selected() if Element.get_attribute("type") in ("checkbox", "radio") else Element.get_property("value")
            if Actual != self.Values[Step["selector"]]:
                raise AssertionError("The input did not retain the entered value.")
            return {"observation": "The control retained the test input."}
        if Action in ("fill", "input", "type", "select", "check"):
            Value = self._Value(Step)
            if Action == "select":
                from selenium.webdriver.support.ui import Select
                Control = Select(Element)
                if Step.get("value_source") == "empty":
                    self.Browser.Driver.execute_script("arguments[0].selectedIndex = -1; arguments[0].dispatchEvent(new Event('change', {bubbles:true}));", Element)
                elif Value:
                    Control.select_by_value(Value)
                else:
                    Option = next((Option for Option in Control.options if Option.get_attribute("value") and Option.is_enabled()), None)
                    if Option is None:
                        raise MissingTestData("This select control has no usable option.")
                    Control.select_by_value(Option.get_attribute("value"))
                Value = Element.get_property("value")
            elif Action == "check" or Element.get_attribute("type") in ("checkbox", "radio"):
                Desired = Step.get("value_source") != "empty"
                if Element.is_selected() != Desired:
                    if not Desired and Element.get_attribute("type") == "radio":
                        self.Browser.Driver.execute_script("arguments[0].checked = false; arguments[0].dispatchEvent(new Event('change', {bubbles:true}));", Element)
                    else:
                        Element.click()
                Value = Desired
            else:
                Type = Element.get_attribute("type")
                if Type == "file":
                    if Step.get("value_source") == "empty":
                        Element.clear()
                        self.Values[Step["selector"]] = ""
                        return {"observation": "The upload input was left empty."}
                    FilePath = self.Runtime.get("files", {}).get(Step["selector"])
                    if not FilePath or not Path(FilePath).is_file():
                        raise MissingTestData("File-upload tests require a supplied fixture file for {}.".format(Step["selector"]))
                    Element.send_keys(str(Path(FilePath).resolve()))
                    self.Values[Step["selector"]] = Element.get_property("value")
                    return {"observation": "The supplied upload fixture was selected."}
                if Type in ("date", "datetime-local", "month", "week", "time", "color", "range"):
                    self.Browser.Driver.execute_script("const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; set.call(arguments[0], arguments[1]); arguments[0].dispatchEvent(new Event('input',{bubbles:true})); arguments[0].dispatchEvent(new Event('change',{bubbles:true}));", Element, str(Value))
                    self.Values[Step["selector"]] = Value
                    return {"observation": "The typed control received the test value."}
                Element.clear()
                if Value:
                    Element.send_keys(str(Value))
            self.Values[Step["selector"]] = Value
        elif Action in ("click", "submit"):
            self.Before = self._State(Step.get("selector", ""))
            if Action == "submit" and Element.tag_name.lower() == "form":
                if Step.get("submit_selector"):
                    self._Element(Step["submit_selector"]).click()
                else:
                    self.Browser.Driver.execute_script("arguments[0].requestSubmit();", Element)
            else:
                Element.click()
        else:
            raise ValueError("Unsupported browser action: {}".format(Action))
        return {"action": Action, "selector": Step.get("selector", ""), "observation": "The browser action completed."}

    def ExecuteSteps(self, Steps, BaseUrl="", Progress=None, KeepBrowser=False):
        if not Steps:
            raise ValueError("No steps were selected.")
        Results = []
        self.Values = {}
        self.Before = {}
        try:
            self.Browser.Start()
        except Exception as Error:
            self.UnavailableReason = "Selenium could not start: " + self._Error(Error)
            return {"status": "unavailable", "success": False, "steps": [], "completed": 0,
                    "total": len(Steps), "error": self.UnavailableReason, "execution_mode": "not_run"}
        try:
            Status = "passed"
            for Index, Step in enumerate(Steps, 1):
                if Progress:
                    Progress(Index, len(Steps), Step, "started")
                Started = time.time()
                try:
                    Detail = self.ApplyStep(Step, BaseUrl, Index, len(Steps))
                    Result = {"index": Index, "step": self._SafeStep(Step), "status": "passed", "detail": Detail, "error": ""}
                except Exception as Error:
                    Status = "blocked" if isinstance(Error, MissingTestData) else "unverified" if isinstance(Error, UnverifiedOutcome) else "failed"
                    Result = {"index": Index, "step": self._SafeStep(Step), "status": Status, "detail": {}, "error": self._Error(Error)}
                Result["duration"] = round(time.time() - Started, 3)
                Results.append(Result)
                if Progress:
                    Progress(Index, len(Steps), Step, Result["status"])
                if Result["status"] != "passed":
                    break
            return {"status": Status, "success": Status == "passed", "execution_mode": "selenium", "steps": Results,
                    "completed": sum(Result["status"] == "passed" for Result in Results), "total": len(Steps), "finished_at": int(time.time())}
        finally:
            self.Values = {}
            if not KeepBrowser:
                self.Browser.Close()

    def ExecuteScenario(self, Scenario, BaseUrl="", Progress=None, Plan=None):
        if not Scenario.get("enabled", True):
            return {"scenario_id": Scenario.get("id", ""), "status": "skipped", "success": False, "steps": [], "execution_mode": "not_run"}
        Steps = Scenario.get("steps", [])
        SourceOnly = Scenario.get("requires_server") and not BaseUrl
        MissingUrl = any(Step.get("action") == "navigate" and not self._Url(Step, BaseUrl) for Step in Steps)
        if self.UnavailableReason or SourceOnly or MissingUrl or self.Runtime.get("static_only"):
            Reason = self.UnavailableReason or ("Source review was requested." if self.Runtime.get("static_only") else "A running website URL was not supplied for this source file.")
            return StaticTestReviewer().Review(Scenario, Plan or {}, Reason)
        try:
            for Step in Steps:
                if Step.get("value_source") in ("runtime_username", "runtime_password"):
                    self._Value(Step)
        except MissingTestData as Error:
            return {"scenario_id": Scenario.get("id", ""), "scenario_name": Scenario.get("name", ""),
                    "status": "blocked", "success": False, "steps": [], "error": str(Error), "execution_mode": "not_run"}
        Result = self.ExecuteSteps(Steps, BaseUrl, Progress)
        if Result["status"] == "unavailable":
            return StaticTestReviewer().Review(Scenario, Plan or {}, Result["error"])
        if Result["success"] and (not Steps or Steps[-1].get("action") not in self.Assertions):
            Result.update({"status": "unverified", "success": False,
                           "error": "Actions completed, but this scenario has no final outcome assertion."})
        Result.update({"scenario_id": Scenario.get("id", ""), "scenario_name": Scenario.get("name", "")})
        return Result

    def ExecutePlan(self, Plan, ScenarioIndexes=None, Progress=None):
        Scenarios = Plan.get("scenarios", [])
        if ScenarioIndexes is not None:
            Scenarios = [Scenarios[Index] for Index in sorted(set(ScenarioIndexes)) if 0 <= Index < len(Scenarios)]
        if not Scenarios:
            raise ValueError("Select at least one executable scenario.")
        Results = []
        for Number, Scenario in enumerate(Scenarios, 1):
            def ScenarioProgress(Index, Total, Step, Status, Number=Number, Scenario=Scenario):
                if Progress:
                    Progress(Number, len(Scenarios), Scenario, Index, Total, Step, Status)
            Results.append(self.ExecuteScenario(Scenario, Plan.get("base_url", ""), ScenarioProgress, Plan))
        Counts = {Status: sum(Result["status"] == Status for Result in Results)
                  for Status in ("passed", "failed", "blocked", "reviewed", "unverified", "skipped")}
        Status = next((Status for Status in ("failed", "blocked", "unverified", "reviewed", "skipped") if Counts[Status]), "passed")
        return {"status": Status, "success": all(Result["success"] for Result in Results), "scenarios": Results,
                "completed": Counts["passed"], "total": len(Results), "counts": Counts, "finished_at": int(time.time())}
