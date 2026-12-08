import copy
import json
import re
import time
from pathlib import Path


class TestPlanStorage:
    def __init__(self, RootPath=None):
        self.RootPath = Path(RootPath or Path.cwd() / "bin" / "SavedMaps")
        self.RootPath.mkdir(parents=True, exist_ok=True)
        self.TestPlansPath = self.RootPath / "test_plans"
        self.RecordingsPath = self.RootPath / "recordings"
        self.ResultsPath = self.RootPath / "results"
        for Folder in (self.TestPlansPath, self.RecordingsPath, self.ResultsPath):
            Folder.mkdir(parents=True, exist_ok=True)

    def ValidateName(self, Name):
        Name = str(Name).strip()
        if not Name or Name in (".", "..") or any(Character in Name for Character in '\\/:*?"<>|'):
            raise ValueError("Test plan name must be a non-empty filename.")
        return Name

    def PlanPath(self, Name):
        Name = self.ValidateName(Name)
        LegacyPath = self.RootPath / (Name + ".json")
        if LegacyPath.exists():
            return LegacyPath
        return self.TestPlansPath / (Name + ".json")

    def _Normalise(self, Plan):
        if not isinstance(Plan, dict):
            raise ValueError("Test plan must be a JSON object.")
        Plan = copy.deepcopy(Plan)
        Plan["name"] = self.ValidateName(Plan.get("name", ""))
        Plan.setdefault("version", 1)
        Plan.setdefault("created_at", int(time.time()))
        Plan["updated_at"] = int(time.time())
        Plan.setdefault("pages", [])
        Plan.setdefault("routes", [])
        Plan.setdefault("elements", [])
        Plan.setdefault("forms", [])
        Plan.setdefault("scenarios", [])
        Plan.setdefault("steps", [])
        Plan.setdefault("results", [])
        return Plan

    def _WriteAtomic(self, PathName, Data):
        PathName.parent.mkdir(parents=True, exist_ok=True)
        TemporaryPath = PathName.with_suffix(".tmp")
        with TemporaryPath.open("w", encoding="utf-8") as File:
            json.dump(Data, File, indent=4, ensure_ascii=False)
            File.write("\n")
        TemporaryPath.replace(PathName)

    def SavePlan(self, Plan):
        Plan = self._Normalise(Plan)
        self._WriteAtomic(self.PlanPath(Plan["name"]), Plan)
        return Plan

    def SaveRecording(self, Plan):
        Plan = self._Normalise(Plan)
        RecordingPath = self.RecordingsPath / (Plan["name"] + ".json")
        self._WriteAtomic(RecordingPath, Plan)
        return RecordingPath

    def SaveResult(self, Plan, Result):
        Plan = self._Normalise(Plan)
        Plan.setdefault("results", []).append(Result)
        self.SavePlan(Plan)
        ResultPath = self.ResultsPath / ("{}-{}.json".format(Plan["name"], int(time.time())))
        self._WriteAtomic(ResultPath, Result)
        return ResultPath

    def ListPlans(self):
        Plans = []
        Seen = set()
        Paths = list(self.RootPath.glob("*.json")) + list(self.TestPlansPath.glob("*.json"))
        for PlanPath in sorted(Paths, key=lambda Value: Value.name.lower()):
            try:
                with PlanPath.open("r", encoding="utf-8") as File:
                    Plan = json.load(File)
                if not isinstance(Plan, dict) or not Plan.get("name") or Plan["name"] in Seen:
                    continue
                Plan.setdefault("steps", [])
                Plan.setdefault("scenarios", [])
                Plans.append(Plan)
                Seen.add(Plan["name"])
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        return Plans

    def LoadPlan(self, Name):
        PathName = self.PlanPath(Name)
        if not PathName.exists():
            raise FileNotFoundError("Test plan '{}' was not found.".format(Name))
        with PathName.open("r", encoding="utf-8") as File:
            Plan = json.load(File)
        return self._Normalise(Plan)

    def DeletePlan(self, Name):
        PathName = self.PlanPath(Name)
        if not PathName.exists():
            raise FileNotFoundError("Test plan '{}' was not found.".format(Name))
        PathName.unlink()
        for Candidate in (self.RecordingsPath / (self.ValidateName(Name) + ".json"),):
            if Candidate.exists():
                Candidate.unlink()

    def RenamePlan(self, OldName, NewName):
        Plan = self.LoadPlan(OldName)
        Plan["name"] = self.ValidateName(NewName)
        self.SavePlan(Plan)
        OldPath = self.PlanPath(OldName)
        NewPath = self.PlanPath(NewName)
        if OldPath != NewPath and OldPath.exists():
            OldPath.unlink()
        return Plan

    def EditPlan(self, Name, Changes):
        Plan = self.LoadPlan(Name)
        Plan.update(copy.deepcopy(Changes or {}))
        return self.SavePlan(Plan)
