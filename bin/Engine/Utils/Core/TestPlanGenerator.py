import copy
import time
from datetime import date
from urllib.parse import urljoin

from bin.Engine.Utils.Core.DataTypeDetector import DataTypeDetector


class TestPlanGenerator:
    def __init__(self, Detector=None):
        self.Detector = Detector or DataTypeDetector()

    def _Limit(self, Scope):
        return {"compact": 20, "standard": 60, "deep": 200}.get(str(Scope).lower(), 60)

    def _Scenario(self, Number, Name, Steps, RequiredData, ExpectedResults, Risk="low"):
        return {
            "id": "scenario-{:03d}".format(Number), "name": Name, "description": Name,
            "steps": Steps, "required_data": RequiredData, "expected_results": ExpectedResults,
            "risk": Risk, "enabled": True, "status": "pending", "errors": [], "recorded_actions": [],
        }

    def _PageUrl(self, Page, SiteMap):
        if Page.get("source_only") and not Page.get("rendered") and not Page.get("url"):
            return ""
        return Page.get("url") or SiteMap.get("base_url", "")

    def _InputElements(self, Page):
        return [Element for Element in Page.get("elements", [])
                if str(Element.get("tag", "")).lower() in ("input", "textarea", "select")
                and str(Element.get("type", "")).lower() not in ("hidden", "submit", "button", "reset", "image")
                and not Element.get("disabled") and not Element.get("readonly")]

    def _FillStep(self, Element, Invalid=False, Empty=False):
        Detected = self.Detector.Detect(Element)
        Action = "select" if Element.get("tag") == "select" else "check" if Element.get("type") in ("checkbox", "radio") else "fill"
        Source = "empty" if Empty or (Invalid and Action in ("check", "select")) else ("generated_password" if Detected["sensitive"] else "literal")
        Value = self.Detector.GenerateValue(Detected, Invalid=Invalid, Empty=Empty)
        if Element.get("tag") == "select":
            Value = ""
        if not Empty and not Invalid and Element.get("type") in ("number", "range"):
            Value = str(Element.get("min") or Element.get("max") or "1")
        if not Empty and not Invalid and Element.get("type") in ("date", "datetime-local", "time", "month", "week", "color"):
            Samples = {"date": date.today().isoformat(), "datetime-local": date.today().isoformat() + "T10:30",
                       "time": "10:30", "month": date.today().strftime("%Y-%m"), "week": date.today().strftime("%G-W%V"), "color": "#336699"}
            Value = Element.get("min") or Samples[Element["type"]]
        if not Empty and not Invalid and Detected["data_type"] in ("text", "name"):
            try:
                Minimum, Maximum = max(0, int(Element.get("minlength") or 0)), max(0, int(Element.get("maxlength") or 2000))
            except ValueError:
                Minimum, Maximum = 0, 2000
            Value = (Value + "x" * min(Minimum, 2000))[:max(len(Value), Minimum)][:Maximum]
        return {
            "action": Action,
            "selector": Element.get("selector", ""), "data_type": Detected["data_type"],
            "input_type": Element.get("type", ""),
            "sensitive": Detected["sensitive"], "value_source": Source,
            "value": Value,
        }, {"selector": Element.get("selector", ""), **Detected}

    def _FormScenarios(self, Page, Form, SiteMap):
        Fields = [Element for Element in self._InputElements(Page) if Element.get("selector") in Form.get("fields", [])]
        if not Fields:
            return []
        Password = next((Field for Field in Fields if self.Detector.Detect(Field)["data_type"] == "password"), None)
        Username = next((Field for Field in Fields if Field is not Password
                         and Field.get("type", "").lower() not in ("checkbox", "radio", "file")), None)
        Purpose = " ".join(str(Form.get(Key, "")) for Key in ("selector", "action")) + " " + str(Page.get("title", ""))
        UsernameHint = " ".join(str((Username or {}).get(Key, "")) for Key in ("name", "id", "type", "autocomplete"))
        Login = Password is not None and Username is not None and any(Word in (Purpose + " " + UsernameHint).lower() for Word in ("login", "sign-in", "signin", "user", "email")) and not any(Word in Purpose.lower() for Word in ("register", "signup", "sign-up", "registration", "reset", "change-password"))
        Label = "{} / {}".format(Page.get("source_file") or Page.get("title") or Page.get("route", "/"), Form.get("selector", "form"))
        if Login:
            Cases = [
                ("empty_credentials", "Reject login with no username and no password", "empty", "empty", "rejected"),
                ("username_only", "Combination: reject login with username only", "invalid_username", "empty", "rejected"),
                ("password_only", "Combination: reject login with password only", "empty", "invalid_password", "rejected"),
                ("valid_account", "Login with a valid test account", "runtime_username", "runtime_password", "accepted"),
                ("invalid_account", "Reject login with a nonexistent account", "invalid_username", "invalid_password", "rejected"),
            ]
        else:
            HasValidation = any(Field.get("required") or any(Field.get(Key) for Key in ("pattern", "minlength", "min", "max"))
                                or Field.get("type") in ("email", "url", "number", "date") for Field in Fields)
            Cases = [
                ("empty_form", "Submit form with all fields empty", "empty", "empty", "rejected" if any(Field.get("required") for Field in Fields) else "accepted"),
                ("valid_form", "Submit form with valid data", "literal", "literal", "accepted"),
                ("invalid_form", "Submit form with invalid data", "invalid", "invalid", "rejected" if HasValidation else "accepted"),
            ]
        # Apply the example to every discovered field, not just account fields.
        for Field in Fields:
            Selector = Field["selector"]
            if self.Detector.Detect(Field)["required"]:
                Cases.append(("missing_field", "Omit required field {}".format(Selector), "omit:" + Selector, "", "rejected"))
            if len(Fields) > 1:
                Cases.append(("single_field", "Combination: fill only {}".format(Selector), "only:" + Selector, "", "rejected" if any(Other is not Field and self.Detector.Detect(Other)["required"] for Other in Fields) else "accepted"))
            if Field.get("type") in ("email", "url", "number", "date") or Field.get("pattern") or Field.get("minlength"):
                Cases.append(("invalid_field", "Try invalid data in {}".format(Selector), "invalid:" + Selector, "", "rejected"))
        Scenarios = []
        for Kind, Name, UserSource, PasswordSource, Expectation in Cases:
            Url = self._PageUrl(Page, SiteMap)
            Steps = [{"action": "navigate", "url": Url}]
            RequiredData = []
            for Field in Fields:
                Selector = Field["selector"]
                Empty = UserSource == "empty" or UserSource == "omit:" + Selector or (UserSource.startswith("only:") and UserSource != "only:" + Selector)
                Invalid = UserSource == "invalid" or UserSource == "invalid:" + Selector
                Step, Data = self._FillStep(Field, Invalid=Invalid, Empty=Empty)
                if Login and not any(UserSource.startswith(Prefix) for Prefix in ("omit:", "only:", "invalid:")):
                    if Field is Username:
                        Step["value_source"] = UserSource
                        Step["data_type"] = "email" if Field.get("type") == "email" else "text"
                        Step["value"] = ""
                    elif Field is Password:
                        Step["value_source"] = PasswordSource
                        Step["value"] = ""
                Steps.append(Step)
                RequiredData.append(Data)
            Steps.append({"action": "submit", "selector": Form["selector"],
                          "submit_selector": Form.get("submit_selector", "")})
            MissingCase = Kind in ("empty_credentials", "username_only", "password_only", "empty_form", "missing_field", "single_field", "invalid_field") and Expectation == "rejected"
            Steps.append({"action": "assert_validation" if MissingCase else "assert_outcome",
                          "selector": Form["selector"], "form_selector": Form["selector"], "expectation": Expectation})
            Scenario = self._Scenario(0, "{}: {}".format(Label, Name), Steps, RequiredData,
                                      ["The form rejects the missing/invalid input with observable validation" if Expectation == "rejected"
                                       else "A configured success selector or URL confirms the expected successful result"], "mutating")
            Scenario.update({"test_kind": Kind, "form_selector": Form["selector"], "source_file": Page.get("source_file", ""),
                             "page_url": Url, "requires_server": Page.get("source_only", False) and not SiteMap.get("base_url"), "origin": "generated"})
            Scenarios.append(Scenario)
        return Scenarios

    def _ControlScenarios(self, Page, SiteMap):
        Url = self._PageUrl(Page, SiteMap)
        Label = Page.get("source_file") or Page.get("title") or Url
        Scenarios = []
        for Element in Page.get("elements", []):
            Selector = Element.get("selector", "")
            if not Selector or Element.get("type") == "hidden":
                continue
            Tag, Type, Role = Element.get("tag", ""), Element.get("type", ""), Element.get("role", "")
            Steps = [{"action": "navigate", "url": Url}]
            Expected = "The control is visible."
            if Element.get("disabled") or Element.get("readonly"):
                Steps.append({"action": "assert", "selector": Selector})
                Name = "Inspect disabled/read-only control {}".format(Selector)
            elif Element in self._InputElements(Page):
                Fill, _ = self._FillStep(Element)
                Steps.extend([Fill, {"action": "assert_value", "selector": Selector}])
                Name = "Enter data in {} {}".format(Type or Tag, Selector)
                Expected = "The control retains the entered test value."
            elif Tag in ("a", "button") or Role in ("button", "link", "tab", "switch", "checkbox") or (Tag == "input" and Type in ("button", "submit", "reset", "image")):
                Steps.append({"action": "click", "selector": Selector})
                Href = Element.get("href", "")
                Destination = urljoin(Url, Href) if Href and not Href.startswith(("javascript:", "mailto:", "tel:")) else ""
                if Tag == "a" and Destination:
                    Steps.append({"action": "assert_url", "selector": Selector, "expected_url": Destination})
                    Expected = "The link reaches its discovered destination."
                else:
                    Steps.append({"action": "assert_interaction", "selector": Selector})
                    Expected = "An observable navigation, dialog, validation, or control-state change follows the click."
                Name = "Interact with {} {}".format(Tag, Selector)
            else:
                continue
            Scenario = self._Scenario(0, "{}: {}".format(Label, Name), Steps, [], [Expected], "mutating")
            Scenario.update({"test_kind": "control", "source_file": Page.get("source_file", ""), "page_url": Url,
                             "requires_server": Page.get("source_only", False) and not SiteMap.get("base_url")})
            Scenarios.append(Scenario)
        return Scenarios

    def Generate(self, SiteMap, Mode="traditional", Scope="standard", AIPlan=None, AIError=""):
        Pages = SiteMap.get("pages", [])
        Scenarios = []
        # Keep the essential per-form matrix even when AI adds extra journeys.
        for Page in Pages:
            for Form in Page.get("forms", []):
                Scenarios.extend(self._FormScenarios(Page, Form, SiteMap))
        for Page in Pages:
            Scenarios.extend(self._ControlScenarios(Page, SiteMap))
            Url = self._PageUrl(Page, SiteMap)
            Label = Page.get("source_file") or Page.get("title") or Page.get("route") or Url
            Scenario = self._Scenario(0, "{} page loads and exposes its interactive structure".format(Label),
                                      [{"action": "navigate", "url": Url}, {"action": "assert", "selector": "body", "text": ""}],
                                      [], ["The page loads and the body is visible"])
            Scenario.update({"source_file": Page.get("source_file", ""), "page_url": Url,
                             "requires_server": Page.get("source_only", False) and not SiteMap.get("base_url")})
            Scenarios.append(Scenario)
        MandatoryCount = len(Scenarios)
        if AIPlan:
            Scenarios.extend(self._ConvertAIPlan(AIPlan, len(Scenarios)))
        Names = set()
        Unique = []
        for Scenario in Scenarios:
            Identity = (Scenario["name"], Scenario.get("source_file", ""), Scenario.get("page_url", ""))
            if Identity not in Names:
                Names.add(Identity)
                Unique.append(Scenario)
        # Scope caps optional AI additions, never removes discovered controls/forms.
        Limit = MandatoryCount + self._Limit(Scope)
        Selected = Unique[:Limit]
        for Number, Scenario in enumerate(Selected, 1):
            Scenario["id"] = "scenario-{:03d}".format(Number)
        Plan = {
            "version": 3, "name": SiteMap.get("name", "website-test-plan"),
            "base_url": SiteMap.get("base_url", ""), "project_path": SiteMap.get("project_path", ""),
            "scan_date": int(time.time()), "scan_mode": Mode, "scope": Scope,
            "scenarios": Selected, "steps": [], "results": [],
            "coverage": {"generated": len(Unique), "included": len(Selected), "limit": Limit,
                         "truncated": len(Unique) > Limit},
        }
        for Key in ("routes", "pages", "elements", "forms", "source_analysis"):
            Default = {} if Key == "source_analysis" else []
            Plan[Key] = copy.deepcopy(SiteMap.get(Key, Default))
        if AIPlan:
            Plan["ai_summary"] = AIPlan.get("summary", "")
        if AIError:
            Plan["ai_error"] = AIError
        return Plan

    def _ConvertAIPlan(self, AIPlan, StartingNumber):
        Scenarios = []
        for Raw in AIPlan.get("scenarios", []):
            Scenario = self._Scenario(0, Raw["name"], copy.deepcopy(Raw["steps"]), [],
                                      Raw.get("expected_results", []), "mutating")
            Scenario.update({"description": Raw.get("description", Raw["name"]), "origin": "ai",
                             "enabled": Raw.get("enabled", True)})
            Scenarios.append(Scenario)
        for Command in AIPlan.get("commands", []):
            Action = Command.get("action", "assert")
            Scenario = self._Scenario(0, Command.get("description", "AI {} test".format(Action)),
                                      [dict(Command)], [], ["The AI-specified condition is satisfied"])
            Scenario.update({"origin": "ai", "enabled": Command.get("enabled", True) and Action != "api_request"})
            Scenarios.append(Scenario)
        return Scenarios

    def PlanFromSteps(self, Name, BaseUrl, Steps, ProjectPath=""):
        return {
            "version": 3, "name": Name, "base_url": BaseUrl, "project_path": ProjectPath,
            "scan_date": int(time.time()), "scan_mode": "recorded", "scope": "recorded", "routes": [],
            "pages": [], "elements": [], "forms": [], "scenarios": [], "steps": copy.deepcopy(Steps),
            "results": [], "recorded_actions": copy.deepcopy(Steps),
        }
