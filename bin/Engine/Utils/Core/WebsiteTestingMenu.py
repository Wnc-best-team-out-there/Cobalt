import os
import threading
import time
from getpass import getpass
from pathlib import Path

from colorama import Fore, Style

from bin.Engine.Utils.Core.AIPlanner import AIPlanner
from bin.Engine.Utils.Core.SequenceManager import SequenceManager
from bin.Engine.Utils.Core.WebsiteTestingManager import WebsiteTestingManager


class WebsiteTestingMenu:
    """Customisable terminal controller for the website testing modules."""

    Banner = r"""
   ____      __           __    __  __
  / ___|___ | |__   __ _ | |_  |  \/  | __ _ _ __
 | |   / _ \| '_ \ / _` || __| | |\/| |/ _` | '_ \
 | |__| (_) | |_) | (_| || |_  | |  | | (_| | | | |
  \____\___/|_.__/ \__,_| \__| |_|  |_|\__,_|_| |_|

        MODULAR SELENIUM WEBSITE TESTING SUITE
"""
    MenuOptions = (
        ("1", "Scan a live website"),
        ("2", "Scan a local website or project folder"),
        ("3", "Open and execute an existing test plan"),
        ("4", "Record interactions using Selenium"),
        ("5", "Manage recorded test sequences"),
        ("6", "Configure testing options"),
        ("7", "View saved plans and results"),
        ("8", "Export a Word test report"),
        ("0", "Exit"),
    )

    def __init__(self, Manager=None):
        self.Manager = Manager or WebsiteTestingManager()
        self.Planner = None

    def _Print(self, Message="", Colour=""):
        print("{}{}{}".format(Colour, Message, Style.RESET_ALL if Colour else ""))

    def _Prompt(self, Message, Default=""):
        try:
            Answer = input(Fore.GREEN + Message + Style.RESET_ALL).strip()
        except (EOFError, KeyboardInterrupt):
            return Default
        return Answer or Default

    def _Int(self, Message, Default, Minimum=1, Maximum=200):
        while True:
            Answer = self._Prompt(Message, str(Default))
            try:
                Value = int(Answer)
                if Minimum <= Value <= Maximum:
                    return Value
            except ValueError:
                pass
            self._Print("Enter a number from {} to {}.".format(Minimum, Maximum), Fore.RED)

    def _Mode(self):
        Answer = self._Prompt("Analysis mode [T]raditional / [A]I API / [P]aste AI plan (T): ", "t").lower()
        if Answer in ("p", "paste"):
            return "paste"
        return "ai" if Answer in ("a", "ai", "yes", "y") else "traditional"

    def _Scope(self):
        Answer = self._Prompt("Coverage scope [C]ompact / [S]tandard / [D]eep (S): ", "s").lower()
        return {"c": "compact", "compact": "compact", "d": "deep", "deep": "deep"}.get(Answer, "standard")

    def _AI(self):
        if self.Planner is None:
            self.Planner = AIPlanner()
        return self.Planner

    def _Paste(self, Label):
        self._Print("Paste {}. Finish with .end on its own line.".format(Label), Fore.CYAN)
        Lines = []
        try:
            while True:
                Line = input()
                if Line.strip() == ".end":
                    break
                Lines.append(Line)
                if sum(len(Value) for Value in Lines) > 200000:
                    raise ValueError("The pasted block is too large.")
        except (EOFError, KeyboardInterrupt):
            pass
        return "\n".join(Lines)

    def _AnalysisRequest(self, Mode):
        if Mode == "paste":
            return self._Paste("a JSON test plan")
        Request = self._Prompt("AI testing request (optional; type .paste for multiline): ", "") if Mode == "ai" else ""
        return self._Paste("your testing request") if Request == ".paste" else Request

    def Run(self):
        while True:
            self._Print("\n" + self.Banner, Fore.CYAN + Style.BRIGHT)
            self._Print("  ┌──────────────────────────────────────────────────────────────┐", Fore.BLUE)
            self._Print("  │                 TESTING CONTROL CENTRE                      │", Fore.BLUE)
            self._Print("  └──────────────────────────────────────────────────────────────┘", Fore.BLUE)
            for Number, Description in self.MenuOptions:
                Colour = Fore.RED + Style.BRIGHT if Number == "0" else Fore.YELLOW + Style.BRIGHT
                self._Print("  {}{}{}  {}".format(Colour, Number, Style.RESET_ALL, Description))
            Choice = self._Prompt("\n  Select an option: ", "0")
            try:
                if Choice == "1":
                    self.ScanLive()
                elif Choice == "2":
                    self.ScanLocal()
                elif Choice == "3":
                    self.OpenPlan()
                elif Choice == "4":
                    self.Record()
                elif Choice == "5":
                    self.ManageSequence()
                elif Choice == "6":
                    self.Configure()
                elif Choice == "7":
                    self.ShowPlans()
                elif Choice == "8":
                    Plan = self._ChoosePlan()
                    if Plan:
                        self._Print("Word report: {}".format(self.Manager.ExportWordReport(Plan)), Fore.GREEN)
                elif Choice == "0":
                    self._Print("Goodbye.", Fore.CYAN)
                    return
                else:
                    self._Print("Choose one of the listed options.", Fore.RED)
            except Exception as Error:
                self._Print("Error: {}".format(Error), Fore.RED)
            if Choice != "0":
                self._Prompt("\nPress ENTER to return to the main menu...", "")

    def _ProgressScan(self, Current, Total, Url):
        Limit = "{}".format(Total) if Total else "source"
        self._Print("  [page {} / {}] {}".format(Current, Limit, Url), Fore.BLUE)

    def ScanLive(self):
        self._Print("\nLIVE WEBSITE SCAN", Fore.CYAN + Style.BRIGHT)
        Url = self._Prompt("Website URL (http:// or https://): ")
        if not Url:
            self._Print("A URL is required.", Fore.RED)
            return
        Name = self._Prompt("Test plan name: ", "live-website-plan")
        Mode = self._Mode()
        Scope = self._Scope()
        MaxPages = self._Int("Maximum pages to inspect (1-200, 20): ", 20, 1, 200)
        Request = self._AnalysisRequest(Mode)
        self._Print("Launching a visible Selenium browser and inspecting rendered pages...", Fore.BLUE)
        Plan = self.Manager.ScanLive(Url, Name, MaxPages, Mode, Scope, self._AI() if Mode in ("ai", "paste") else None, Request, self._ProgressScan)
        self._FinishScan(Plan)

    def ScanLocal(self):
        self._Print("\nLOCAL WEBSITE / PROJECT SCAN", Fore.CYAN + Style.BRIGHT)
        ProjectPath = self._Prompt("Project folder path: ").strip('"')
        if not ProjectPath or not Path(ProjectPath).is_dir():
            self._Print("Select an existing project folder.", Fore.RED)
            return
        Name = self._Prompt("Test plan name: ", Path(ProjectPath).name + "-plan")
        Mode = self._Mode()
        Scope = self._Scope()
        Render = self._Prompt("Use Selenium to inspect rendered HTML too? [Y/n]: ", "y").lower() not in ("n", "no")
        BaseUrl = self._Prompt("Running website URL (optional; needed for runtime frameworks/backends): ", "")
        Request = self._AnalysisRequest(Mode)
        self._Print("Reading source files, including subfolders{}...".format(" and launching a visible browser" if Render else ""), Fore.BLUE)
        Plan = self.Manager.ScanLocal(ProjectPath, Name, Mode, Scope, Render, self._AI() if Mode in ("ai", "paste") else None, Request, self._ProgressScan, BaseUrl)
        self._FinishScan(Plan)

    def _FinishScan(self, Plan):
        self._ShowPlanSummary(Plan)
        self._Print("Saved to {}".format(self.Manager.MapPath(Plan["name"])), Fore.GREEN)
        self._Print("Word report: {}".format(Plan.get("report_path", "")), Fore.GREEN)
        if Plan.get("scenarios"):
            self._Print("Scenarios include submissions and button clicks; use a test environment and review the Word plan.", Fore.YELLOW)
            if self._Prompt("Run the generated tests now with Selenium? [Y/n]: ", "y").lower() not in ("n", "no"):
                self._ExecutePlan(Plan, None)
        else:
            self._Print("No executable controls were found. Start the application and scan its running URL for rendered coverage.", Fore.YELLOW)

    def _ShowPlanSummary(self, Plan):
        Source = Plan.get("source_analysis", {})
        self._Print("\nPlan: {}".format(Plan.get("name")), Fore.GREEN + Style.BRIGHT)
        self._Print("  pages: {} | routes: {} | elements: {} | forms: {}".format(
            len(Plan.get("pages", [])), len(Plan.get("routes", [])), len(Plan.get("elements", [])), len(Plan.get("forms", []))))
        self._Print("  scenarios: {} | mode: {} | scope: {}".format(
            len(Plan.get("scenarios", [])), Plan.get("scan_mode", "traditional"), Plan.get("scope", "standard")))
        if "file_count" in Source:
            self._Print("  source files: {} | subfolders: {}".format(
                Source["file_count"], Source.get("directory_count", 0)), Fore.BLUE)
        if Source.get("frameworks"):
            self._Print("  detected frameworks: {}".format(", ".join(Source["frameworks"])), Fore.BLUE)
        if Plan.get("ai_error"):
            self._Print("  AI unavailable; traditional scenarios were retained: {}".format(Plan["ai_error"]), Fore.YELLOW)
        if Source.get("browser_error"):
            self._Print("  " + Source["browser_error"], Fore.YELLOW)
        if Plan.get("ai_summary"):
            self._Print("  AI: " + Plan["ai_summary"], Fore.BLUE)
        if Plan.get("coverage", {}).get("truncated"):
            self._Print("  Optional AI scenarios exceeded the scope limit; all discovered form/control cases were retained.", Fore.YELLOW)

    def _PlanNames(self):
        Plans = self.Manager.ListMaps()
        if not Plans:
            self._Print("No saved test plans yet.", Fore.YELLOW)
            return []
        self._Print("\nSAVED TEST PLANS", Fore.CYAN + Style.BRIGHT)
        for Index, Plan in enumerate(Plans, 1):
            self._Print("  {:>2}. {:<28} scenarios: {:>3}  steps: {:>3}".format(
                Index, Plan.get("name", ""), len(Plan.get("scenarios", [])), len(Plan.get("steps", []))))
        return Plans

    def _ChoosePlan(self):
        Plans = self._PlanNames()
        if not Plans:
            return None
        Number = self._Int("Plan number (0 to cancel): ", 0, 0, len(Plans))
        return None if Number == 0 else Plans[Number - 1]

    def OpenPlan(self):
        Plan = self._ChoosePlan()
        if not Plan:
            return
        while True:
            self._Print("\nPLAN: {}".format(Plan["name"]), Fore.CYAN + Style.BRIGHT)
            self._ShowPlanSummary(Plan)
            self._Print("  1. View scenarios and results\n  2. Execute all scenarios\n  3. Execute selected scenarios\n  4. Edit plan metadata\n  5. Delete plan\n  6. Export Word report\n  7. Review source without a browser\n  0. Back")
            Choice = self._Prompt("Plan option: ", "0")
            if Choice == "1":
                self._ShowScenarios(Plan)
            elif Choice in ("2", "3"):
                self._ExecutePlan(Plan, None if Choice == "2" else self._ChooseScenarioIndexes(Plan))
                Plan = self.Manager.LoadMap(Plan["name"])
            elif Choice == "4":
                self._EditMetadata(Plan)
                Plan = self.Manager.LoadMap(Plan["name"])
            elif Choice == "6":
                self._Print("Word report: {}".format(self.Manager.ExportWordReport(Plan)), Fore.GREEN)
            elif Choice == "7":
                self._ExecutePlan(Plan, None, StaticOnly=True)
                Plan = self.Manager.LoadMap(Plan["name"])
            elif Choice == "5":
                if self._Prompt("Type DELETE to remove this plan: ", "") == "DELETE":
                    self.Manager.DeleteMap(Plan["name"])
                    self._Print("Plan deleted.", Fore.GREEN)
                    return
            elif Choice == "0":
                return

    def _ShowScenarios(self, Plan):
        Scenarios = Plan.get("scenarios", [])
        if not Scenarios:
            self._Print("This plan contains recorded steps rather than generated scenarios.", Fore.YELLOW)
        for Index, Scenario in enumerate(Scenarios, 1):
            self._Print("  {:>3}. [{:<7}] {} ({} steps)".format(Index, Scenario.get("status", "pending"), Scenario.get("name", ""), len(Scenario.get("steps", []))))
        Results = Plan.get("results", [])
        if Results:
            self._Print("\n  saved execution results: {}".format(len(Results)), Fore.BLUE)
            Latest = Results[-1]
            self._Print("  latest: {} | completed {}/{}".format(Latest.get("status"), Latest.get("completed", 0), Latest.get("total", 0)))

    def _ChooseScenarioIndexes(self, Plan):
        Count = len(Plan.get("scenarios", []))
        if not Count:
            return []
        Raw = self._Prompt("Scenario numbers separated by commas: ", "")
        try:
            return sorted({int(Value.strip()) - 1 for Value in Raw.split(",") if 1 <= int(Value.strip()) <= Count})
        except ValueError:
            self._Print("No valid scenario numbers selected.", Fore.YELLOW)
            return []

    def _ExecutePlan(self, Plan, ScenarioIndexes, StaticOnly=False):
        Runtime = {"static_only": StaticOnly}
        Selected = Plan.get("scenarios", []) if ScenarioIndexes is None else [Plan["scenarios"][Index] for Index in ScenarioIndexes]
        if not Selected and not Plan.get("steps"):
            self._Print("No scenarios selected.", Fore.YELLOW)
            return
        if not StaticOnly:
            Uploads = {Step["selector"] for Scenario in Selected for Step in Scenario.get("steps", []) if Step.get("input_type") == "file" and Step.get("value_source") != "empty"}
            if Uploads:
                Runtime["files"] = {Selector: self._Prompt("Upload fixture path for {} (blank blocks upload cases): ".format(Selector), "").strip('"') for Selector in sorted(Uploads)}
            Sources = {Step.get("value_source") for Scenario in Selected for Step in Scenario.get("steps", [])}
            if "runtime_username" in Sources and not os.environ.get("COBALT_TEST_USERNAME"):
                Runtime["username"] = self._Prompt("Valid test-account username (blank blocks account-dependent cases): ", "")
            if "runtime_password" in Sources and not os.environ.get("COBALT_TEST_PASSWORD") and (Runtime.get("username") or os.environ.get("COBALT_TEST_USERNAME")):
                Runtime["password"] = getpass("Valid test-account password (not saved): ")
            HasSubmission = any(Step.get("action") == "assert_outcome" and Step.get("expectation") == "accepted"
                                for Scenario in Selected for Step in Scenario.get("steps", []))
            if HasSubmission:
                Runtime["success_selector"] = self._Prompt("Success CSS selector for submissions (optional): ", "")
                Runtime["success_url"] = self._Prompt("Expected success URL (optional): ", "")
                Runtime["error_selector"] = self._Prompt("Validation/error CSS selector (optional; common error elements are detected): ", "")
        def Progress(ScenarioNumber, ScenarioTotal, Scenario, StepIndex, StepTotal, Step, Status):
            self._Print("  scenario {}/{} | step {}/{} | {} | {}".format(
                ScenarioNumber, ScenarioTotal, StepIndex, StepTotal, Status.upper(), Step.get("action", "unknown")), Fore.BLUE if Status != "failed" else Fore.RED)
        Result = self.Manager.ExecutePlan(Plan, ScenarioIndexes, Progress, Runtime)
        self._Print("Execution {}: {}/{} scenarios completed.".format(Result.get("status", "failed").upper(), Result.get("completed", 0), Result.get("total", 0)), Fore.GREEN if Result.get("success") else Fore.RED)
        if Result.get("counts"):
            self._Print("  " + " | ".join("{}: {}".format(Key, Value) for Key, Value in Result["counts"].items() if Value))
        self._Print("Word report: {}".format(Result.get("report_path", "")), Fore.GREEN)

    def _EditMetadata(self, Plan):
        OldName = Plan["name"]
        NewName = self._Prompt("New name (blank keeps {}): ".format(OldName), OldName)
        if NewName != OldName:
            Plan = self.Manager.RenameMap(OldName, NewName)
        Plan["base_url"] = self._Prompt("Base URL (blank keeps current): ", Plan.get("base_url", ""))
        self.Manager.SaveMap(Plan)
        self._Print("Plan metadata saved.", Fore.GREEN)

    def Record(self):
        self._Print("\nSELENIUM RECORDING / COPY MODE", Fore.CYAN + Style.BRIGHT)
        Url = self._Prompt("Website URL: ")
        if not Url:
            return
        Name = self._Prompt("Recording name: ", "recorded-sequence")
        Plan = self.Manager.CreateMap(Name, Url)
        self.Manager.StartRecording(Plan, Url)
        self._Print("Browser is ready. Interact normally; press ENTER here when finished.", Fore.GREEN)
        Finished = threading.Event()
        Thread = threading.Thread(target=lambda: (self._Prompt("", ""), Finished.set()), daemon=True)
        Thread.start()
        try:
            while not Finished.is_set():
                self.Manager.CollectRecording(Plan)
                Finished.wait(0.25)
            self.Manager.CollectRecording(Plan)
        finally:
            self.Manager.CloseBrowser()
        Plan["recorded_at"] = int(time.time())
        self.Manager.Storage.SaveRecording(Plan)
        self.Manager.SaveMap(Plan)
        self._Print("Saved {} recorded steps to {}".format(len(Plan.get("steps", [])), self.Manager.MapPath(Plan["name"])), Fore.GREEN)

    def ManageSequence(self):
        Plan = self._ChoosePlan()
        if not Plan:
            return
        if not Plan.get("steps"):
            self._Print("This plan has no recorded sequence steps. Record a sequence first.", Fore.YELLOW)
            return
        Sequence = SequenceManager(Plan["steps"])
        while True:
            self._Print("\nCOPY MODE: {}".format(Plan["name"]), Fore.CYAN + Style.BRIGHT)
            for Index, Step in enumerate(Sequence.Steps, 1):
                Marker = "x" if Index - 1 in Sequence.Selected else " "
                Detail = Step.get("selector") or Step.get("url") or Step.get("value", "")
                self._Print("  [{}] {:>3}. {:<9} {}".format(Marker, Index, Step.get("action", ""), str(Detail)[:100]))
            self._Print("  number = toggle | a all | n none | u up | d down | e edit | x delete\n  p replay selected | r reset | c clear | s save | 0 back")
            Choice = self._Prompt("Sequence option: ", "0").lower()
            try:
                if Choice.isdigit() and int(Choice) > 0:
                    Sequence.Toggle(int(Choice) - 1)
                elif Choice == "a":
                    Sequence.SelectAll()
                elif Choice == "n":
                    Sequence.SelectNone()
                elif Choice in ("u", "d"):
                    Index = self._Int("Step number: ", 1, 1, len(Sequence.Steps)) - 1
                    Sequence.Move(Index, -1 if Choice == "u" else 1)
                elif Choice == "e":
                    self._EditStep(Sequence)
                elif Choice == "x":
                    Index = self._Int("Step number to delete: ", 1, 1, len(Sequence.Steps)) - 1
                    Sequence.Delete(Index)
                elif Choice == "p":
                    self._ReplaySelected(Plan, Sequence)
                elif Choice == "r":
                    Sequence.Reset()
                elif Choice == "c":
                    if self._Prompt("Type CLEAR to clear the recording: ", "") == "CLEAR":
                        Sequence.Clear()
                elif Choice == "s":
                    Plan["steps"] = Sequence.Steps
                    Plan["recorded_actions"] = Sequence.Steps
                    self.Manager.SaveMap(Plan)
                    self._Print("Sequence saved. This changes the recording only, not prior website actions.", Fore.GREEN)
                elif Choice == "0":
                    return
            except (IndexError, ValueError) as Error:
                self._Print(str(Error), Fore.RED)

    def _EditStep(self, Sequence):
        Index = self._Int("Step number to edit: ", 1, 1, len(Sequence.Steps)) - 1
        Step = Sequence.Steps[Index]
        Changes = {}
        for Key in ("action", "selector", "url", "value", "text"):
            if Key in Step:
                Changes[Key] = self._Prompt("{} (blank keeps current): ".format(Key), str(Step.get(Key, "")))
        Sequence.Edit(Index, Changes)

    def _ReplaySelected(self, Plan, Sequence):
        SelectedIndexes = sorted(Sequence.Selected)
        if not SelectedIndexes:
            self._Print("Select at least one step first.", Fore.YELLOW)
            return
        def Progress(Index, Total, Step, Status):
            self._Print("  step {}/{} {} {}".format(Index, Total, Status.upper(), Step.get("action", "")), Fore.BLUE if Status != "failed" else Fore.RED)
        Result = self.Manager.ReplayMap(Plan, Progress, SelectedIndexes)
        self._Print("Replay {}: {}/{} steps completed.".format(Result["status"].upper(), Result["completed"], Result["total"]), Fore.GREEN if Result["success"] else Fore.RED)

    def Configure(self):
        Planner = self._AI()
        self._Print("\nTESTING OPTIONS", Fore.CYAN + Style.BRIGHT)
        self._Print("AI endpoint: {}\nAI model: {}\nWire API: {}\nTimeout: {} seconds".format(Planner.Settings.get("endpoint"), Planner.Settings.get("model") or "not configured", Planner.Settings.get("wire_api"), Planner.Settings.get("timeout")), Fore.BLUE)
        Method = self._Prompt("[P]aste Codex config.toml/JSON or [M]anual settings (P): ", "p").lower()
        if Method in ("p", "paste"):
            Planner.ImportConfig(self._Paste("your Codex configuration"))
        else:
            Endpoint = self._Prompt("API base URL (blank keeps current): ", Planner.Settings.get("endpoint", ""))
            Model = self._Prompt("Model name (blank keeps current): ", Planner.Settings.get("model", ""))
            WireApi = self._Prompt("Wire API [responses/chat] (responses): ", "responses")
            Timeout = self._Int("AI timeout seconds (5-300): ", int(Planner.Settings.get("timeout", 60)), 5, 300)
            Planner.SaveSettings(Endpoint, Model, Timeout, WireApi)
        ApiKey = getpass("Paste API key (blank uses the configured environment variable/session key): ").strip()
        if ApiKey:
            Planner.ApiKey = ApiKey
        self._Print("Configuration saved. Pasted API keys stay in memory for this session and are not written to disk.", Fore.GREEN)

    def ShowPlans(self):
        Plans = self._PlanNames()
        if Plans:
            self._Print("\nStorage root: {}".format(self.Manager.Storage.RootPath), Fore.BLUE)
            self._Print("Recordings: {} | execution results: {}".format(self.Manager.Storage.RecordingsPath, self.Manager.Storage.ResultsPath), Fore.BLUE)


def RunWebsiteTestingManager():
    WebsiteTestingMenu().Run()
