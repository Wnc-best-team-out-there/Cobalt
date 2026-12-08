import copy
import itertools
import time

from bin.Engine.Utils.Core.DataTypeDetector import DataTypeDetector


class TestPlanGenerator:
    def __init__(self, Detector=None):
        self.Detector = Detector or DataTypeDetector()

    def _Limit(self, Scope):
        return {"compact": 20, "standard": 60, "deep": 200}.get(str(Scope).lower(), 60)

    def _Scenario(self, Number, Name, Steps, RequiredData, ExpectedResults, Risk="low"):
        return {
            "id": "scenario-{:03d}".format(Number),
            "name": Name,
            "description": Name,
            "steps": Steps,
            "required_data": RequiredData,
            "expected_results": ExpectedResults,
            "risk": Risk,
            "enabled": True,
            "status": "pending",
            "errors": [],
            "recorded_actions": [],
        }

    def _PageUrl(self, Page, SiteMap):
        return Page.get("url") or SiteMap.get("base_url", "")

    def _InputElements(self, Page):
        return [Element for Element in Page.get("elements", []) if str(Element.get("tag", "")).lower() in ("input", "textarea", "select") and str(Element.get("type", "")).lower() not in ("hidden", "submit", "button")]

    def _FillStep(self, Element, Invalid=False, Empty=False):
        Detected = self.Detector.Detect(Element)
        Step = {
            "action": "select" if str(Element.get("tag", "")).lower() == "select" else "fill",
            "selector": Element.get("selector", ""),
            "data_type": Detected["data_type"],
            "sensitive": Detected["sensitive"],
            "value": self.Detector.GenerateValue(Detected, Invalid=Invalid, Empty=Empty),
        }
        if Detected["sensitive"]:
            Step["value_source"] = "generated_at_runtime"
            Step["value"] = ""
        return Step, {
            "selector": Element.get("selector", ""),
            "data_type": Detected["data_type"],
            "required": Detected["required"],
            "sensitive": Detected["sensitive"],
        }

    def _Add(self, Scenarios, Names, Scenario, Limit):
        if len(Scenarios) >= Limit or Scenario["name"] in Names:
            return False
        Scenarios.append(Scenario)
        Names.add(Scenario["name"])
        return True

    def Generate(self, SiteMap, Mode="traditional", Scope="standard", AIPlan=None, AIError=""):
        Limit = self._Limit(Scope)
        Pages = SiteMap.get("pages", [])
        Scenarios = []
        Names = set()
        Number = 0

        def Add(Name, Steps, RequiredData, Expected, Risk="low"):
            nonlocal Number
            Number += 1
            return self._Add(Scenarios, Names, self._Scenario(Number, Name, Steps, RequiredData, Expected, Risk), Limit)

        for Page in Pages:
            Url = self._PageUrl(Page, SiteMap)
            Label = Page.get("title") or Page.get("route") or Url
            Add("{} page loads and exposes its interactive structure".format(Label),
                [{"action": "navigate", "url": Url}, {"action": "assert", "selector": "body", "text": ""}],
                [], ["The page loads and the body is visible"])
            for Element in self._InputElements(Page):
                Detected = self.Detector.Detect(Element)
                Step, Data = self._FillStep(Element)
                Add("Enter valid {} data in {}".format(Detected["data_type"], Element.get("selector", "field")),
                    [{"action": "navigate", "url": Url}, Step, {"action": "assert", "selector": Element.get("selector", "")}],
                    [Data], ["The field accepts an appropriate value"])
                if Detected["required"]:
                    EmptyStep, EmptyData = self._FillStep(Element, Empty=True)
                    Add("Required field validation for {}".format(Element.get("selector", "field")),
                        [{"action": "navigate", "url": Url}, EmptyStep], [EmptyData], ["The required-field validation is shown or submission remains blocked"])
                elif Scope.lower() == "deep":
                    InvalidStep, InvalidData = self._FillStep(Element, Invalid=True)
                    Add("Reject invalid {} data in {}".format(Detected["data_type"], Element.get("selector", "field")),
                        [{"action": "navigate", "url": Url}, InvalidStep], [InvalidData], ["The invalid value is rejected or a validation message is shown"])
            for Element in [Element for Element in Page.get("elements", []) if str(Element.get("tag", "")).lower() in ("button", "a")]:
                Risk = "mutating" if str(Element.get("type", "")).lower() in ("submit", "button") else "low"
                Add("Interact with {} {}".format(Element.get("tag", "element"), Element.get("text") or Element.get("selector", "")),
                    [{"action": "navigate", "url": Url}, {"action": "click", "selector": Element.get("selector", ""), "text": Element.get("text", "")}],
                    [], ["The element is visible and responds without an unexpected browser error"], Risk)
            for Form in Page.get("forms", []):
                RequiredData = []
                Steps = [{"action": "navigate", "url": Url}]
                for Selector in Form.get("fields", []):
                    Element = next((Candidate for Candidate in Page.get("elements", []) if Candidate.get("selector") == Selector), {"selector": Selector})
                    FillStep, Data = self._FillStep(Element)
                    Steps.append(FillStep)
                    RequiredData.append(Data)
                if Form.get("submit_selector"):
                    Steps.append({"action": "click", "selector": Form["submit_selector"]})
                Add("Submit form {} with valid data".format(Form.get("selector", "form")), Steps, RequiredData,
                    ["The form accepts valid fields and displays its success or navigation result"], "mutating")

        CombinationPairs = []
        for Page in Pages:
            Forms = Page.get("forms", [])
            Buttons = [Element for Element in Page.get("elements", []) if str(Element.get("tag", "")).lower() == "button"]
            for Form, Button in itertools.islice(itertools.product(Forms, Buttons), 4):
                CombinationPairs.append((Page, Form, Button))
        for Page, Form, Button in CombinationPairs:
            Url = self._PageUrl(Page, SiteMap)
            Add("Combination: complete {} then use {}".format(Form.get("selector", "form"), Button.get("selector", "button")),
                [{"action": "navigate", "url": Url}, {"action": "click", "selector": Form.get("submit_selector") or Button.get("selector", "")}],
                [], ["The form-to-button journey produces a predictable response"], "mutating")

        if AIPlan:
            AIPlanScenarios = self._ConvertAIPlan(AIPlan, len(Scenarios))
            Scenarios = AIPlanScenarios[:Limit]
        Plan = {
            "version": 2,
            "name": SiteMap.get("name", "website-test-plan"),
            "base_url": SiteMap.get("base_url", ""),
            "project_path": SiteMap.get("project_path", ""),
            "scan_date": int(time.time()),
            "scan_mode": Mode,
            "scope": Scope,
            "routes": copy.deepcopy(SiteMap.get("routes", [])),
            "pages": copy.deepcopy(Pages),
            "elements": copy.deepcopy(SiteMap.get("elements", [Element for Page in Pages for Element in Page.get("elements", [])])),
            "forms": copy.deepcopy(SiteMap.get("forms", [Form for Page in Pages for Form in Page.get("forms", [])])),
            "source_analysis": copy.deepcopy(SiteMap.get("source_analysis", {})),
            "scenarios": Scenarios,
            "steps": [],
            "results": [],
        }
        if AIError:
            Plan["ai_error"] = AIError
        return Plan

    def _ConvertAIPlan(self, AIPlan, StartingNumber):
        Scenarios = []
        for Number, Command in enumerate(AIPlan.get("commands", []), StartingNumber + 1):
            Action = Command.get("action", "assert")
            Steps = [dict(Command)]
            Scenarios.append(self._Scenario(
                Number,
                Command.get("description", "AI generated {} test".format(Action)),
                Steps,
                [],
                ["The AI-specified condition is satisfied"],
                "mutating" if Action == "api_request" and Command.get("method") not in ("GET", "HEAD") else "low",
            ))
        return Scenarios

    def PlanFromSteps(self, Name, BaseUrl, Steps, ProjectPath=""):
        return {
            "version": 2,
            "name": Name,
            "base_url": BaseUrl,
            "project_path": ProjectPath,
            "scan_date": int(time.time()),
            "scan_mode": "recorded",
            "scope": "recorded",
            "routes": [],
            "pages": [],
            "elements": [],
            "forms": [],
            "scenarios": [],
            "steps": copy.deepcopy(Steps),
            "results": [],
            "recorded_actions": copy.deepcopy(Steps),
        }
