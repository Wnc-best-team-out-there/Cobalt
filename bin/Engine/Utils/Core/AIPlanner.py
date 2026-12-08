import json, os, urllib.error, urllib.request
from pathlib import Path


class AIPlanner:
    def __init__(self, SettingsPath=None):
        self.SettingsPath = Path(SettingsPath or os.path.join(os.getcwd(), "bin", "Log", "Settings", "AI.json"))
        self.SettingsPath.parent.mkdir(parents=True, exist_ok=True)
        self.Settings = self.LoadSettings()

    def LoadSettings(self):
        if not self.SettingsPath.exists():
            return {"endpoint": "http://localhost:11434/v1", "model": "", "timeout": 60}
        try:
            with self.SettingsPath.open("r", encoding="utf-8") as File:
                Settings = json.load(File)
            return {
                "endpoint": Settings.get("endpoint", "http://localhost:11434/v1").rstrip("/"),
                "model": Settings.get("model", ""),
                "timeout": int(Settings.get("timeout", 60)),
            }
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as Error:
            raise ValueError("Could not read AI settings: {}".format(Error)) from Error

    def SaveSettings(self, Endpoint, Model, Timeout=60):
        if not Endpoint.startswith(("http://", "https://")):
            raise ValueError("AI endpoint must start with http:// or https://")
        if not Model.strip():
            raise ValueError("Enter the AI model name.")
        self.Settings = {"endpoint": Endpoint.rstrip("/"), "model": Model.strip(), "timeout": max(5, min(int(Timeout), 300))}
        with self.SettingsPath.open("w", encoding="utf-8") as File:
            json.dump(self.Settings, File, indent=4)
        return self.Settings

    def ValidatePlan(self, Plan):
        if not isinstance(Plan, dict) or not isinstance(Plan.get("commands"), list):
            raise ValueError("AI response must contain a commands list.")
        if len(Plan["commands"]) > 200:
            raise ValueError("AI plan has too many commands (maximum 200).")
        Commands = []
        AllowedActions = {"navigate", "assert", "api_request"}
        AllowedMethods = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
        for Number, RawCommand in enumerate(Plan["commands"], 1):
            if not isinstance(RawCommand, dict) or RawCommand.get("action") not in AllowedActions:
                raise ValueError("Command {} uses an unsupported action.".format(Number))
            Command = dict(RawCommand)
            Command["description"] = str(Command.get("description", Command["action"]))[:180]
            if Command["action"] == "navigate":
                Url = str(Command.get("url", ""))
                if not Url.startswith(("http://", "https://")):
                    raise ValueError("Navigation command {} needs an http(s) URL.".format(Number))
                Command["url"] = Url
                DefaultEnabled = True
            elif Command["action"] == "assert":
                if not str(Command.get("selector", "")).strip():
                    raise ValueError("Assertion command {} needs a CSS selector.".format(Number))
                Command["selector"] = str(Command["selector"])[:500]
                Command["url"] = str(Command.get("url", ""))
                Command["text"] = str(Command.get("text", ""))[:180]
                DefaultEnabled = True
            else:
                Method = str(Command.get("method", "GET")).upper()
                Route = str(Command.get("path", ""))
                if Method not in AllowedMethods:
                    raise ValueError("Backend method {!r} is not supported.".format(Method))
                if not Route.startswith("/") or Route.startswith("//") or ".." in Route.split("/"):
                    raise ValueError("Backend command {} needs a local absolute path.".format(Number))
                Command["method"] = Method
                Command["path"] = Route[:1000]
                Command["body"] = Command.get("body")
                Command["expected_status"] = int(Command.get("expected_status", 200))
                Command["expected_text"] = str(Command.get("expected_text", ""))[:300]
                DefaultEnabled = Method in ("GET", "HEAD")
            Command["enabled"] = bool(Command.get("enabled", DefaultEnabled)) and (Command["action"] != "api_request" or Command["method"] in ("GET", "HEAD"))
            Commands.append(Command)
        return {"summary": str(Plan.get("summary", "AI generated website test plan"))[:300], "commands": Commands}

    def SetCommandEnabled(self, Plan, Index, Enabled):
        if Index < 0 or Index >= len(Plan.get("commands", [])):
            raise IndexError("Command number is outside this plan.")
        Plan["commands"][Index]["enabled"] = bool(Enabled)

    def GetEnabledCommands(self, Plan):
        return [Command for Command in Plan.get("commands", []) if Command.get("enabled", False)]

    def BuildPrompt(self, TestMap, BackendUrl, Request):
        Pages = []
        for Page in TestMap.get("pages", []):
            Pages.append({
                "url": Page.get("url", ""),
                "title": Page.get("title", ""),
                "elements": Page.get("elements", [])[:60],
            })
        SafeSteps = []
        for Step in TestMap.get("steps", [])[:100]:
            SafeSteps.append({Key: Step.get(Key, "") for Key in ("action", "selector", "url", "tag", "input_type") if Key in Step})
        Context = {
            "website_url": TestMap.get("base_url", ""),
            "backend_url": BackendUrl,
            "routes": TestMap.get("routes", [])[:100],
            "pages": Pages[:50],
            "existing_steps": SafeSteps,
            "user_request": Request[:2000],
        }
        return "Plan safe, relevant UI and backend API tests from this website map. Return ONLY JSON shaped as {summary:string,commands:[...]}. Allowed command actions: navigate {url}, assert {url,selector,text,description}, api_request {method,path,body,expected_status,expected_text,description}. Use backend API paths beginning with /. Never create shell commands, code, destructive requests, or credentials. GET/HEAD commands are enabled by default; all mutating methods must remain unselected. Context: " + json.dumps(Context, ensure_ascii=False)

    def PlanTests(self, TestMap, BackendUrl, Request):
        if not self.Settings.get("model"):
            raise RuntimeError("Configure an AI model first. Choose an OpenAI-compatible local or hosted endpoint.")
        Endpoint = self.Settings["endpoint"].rstrip("/") + "/chat/completions"
        Payload = {
            "model": self.Settings["model"],
            "temperature": 0.2,
            "messages": [{"role": "user", "content": self.BuildPrompt(TestMap, BackendUrl, Request)}],
            "response_format": {"type": "json_object"},
        }
        Headers = {"Content-Type": "application/json"}
        ApiKey = os.environ.get("COBALT_AI_API_KEY", "")
        if ApiKey:
            Headers["Authorization"] = "Bearer " + ApiKey
        RequestData = urllib.request.Request(Endpoint, data=json.dumps(Payload).encode("utf-8"), headers=Headers, method="POST")
        try:
            with urllib.request.urlopen(RequestData, timeout=self.Settings.get("timeout", 60)) as Response:
                Result = json.loads(Response.read().decode("utf-8"))
            Content = Result["choices"][0]["message"]["content"]
            return self.ValidatePlan(json.loads(Content))
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, json.JSONDecodeError) as Error:
            raise RuntimeError("AI planning request failed: {}".format(Error)) from Error
