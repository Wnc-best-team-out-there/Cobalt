import time

from bin.Engine.Utils.Core.BrowserManager import BrowserManager
from bin.Engine.Utils.Core.DataTypeDetector import DataTypeDetector


class RecordingManager:
    def __init__(self, Browser=None, Detector=None):
        self.Browser = Browser or BrowserManager()
        self.Detector = Detector or DataTypeDetector()
        self.LastUrl = ""
        self.ScriptInstalled = False

    def _RecorderScript(self):
        return """(() => {
            if (window.__cobaltRecorder) return;
            window.__cobaltRecorder = [];
            const selector = element => {
                if (!element) return '';
                if (element.id) return '#' + CSS.escape(element.id);
                for (const attribute of ['data-testid','data-test','name','aria-label','placeholder']) {
                    const value = element.getAttribute(attribute);
                    if (value) return '[' + attribute + '=' + JSON.stringify(value) + ']';
                }
                const parts = [];
                while (element && element.nodeType === 1 && element !== document.body) {
                    let part = element.tagName.toLowerCase();
                    if (element.parentElement) {
                        const siblings = [...element.parentElement.children].filter(child => child.tagName === element.tagName);
                        if (siblings.length > 1) part += ':nth-of-type(' + (siblings.indexOf(element) + 1) + ')';
                    }
                    parts.unshift(part); element = element.parentElement;
                }
                return parts.join(' > ');
            };
            const add = event => window.__cobaltRecorder.push(event);
            document.addEventListener('click', event => {
                const element = event.target.closest('a,button,input[type=button],input[type=submit],[role=button]');
                if (!element) return;
                add({event:'click', selector:selector(element), tag:element.tagName, type:element.type||'', text:(element.innerText||element.value||'').trim().slice(0,120), url:location.href});
            }, true);
            document.addEventListener('change', event => {
                const element = event.target;
                if (!element.matches('input,textarea,select')) return;
                add({event: element.matches('select') ? 'select' : 'input', selector:selector(element), tag:element.tagName, type:element.type||element.tagName.toLowerCase(), name:element.name||'', value:element.type==='password'?'':element.value, checked:!!element.checked, url:location.href});
            }, true);
            document.addEventListener('submit', event => add({event:'submit', selector:selector(event.target), tag:'FORM', url:location.href}), true);
            document.addEventListener('scroll', () => { clearTimeout(window.__cobaltScrollTimer); window.__cobaltScrollTimer = setTimeout(() => add({event:'scroll', x:window.scrollX, y:window.scrollY, url:location.href}), 250); }, {passive:true});
        })()"""

    def _Install(self):
        if self.ScriptInstalled:
            return
        Script = self._RecorderScript()
        self.Browser.Driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": Script})
        self.Browser.Driver.execute_script(Script)
        self.ScriptInstalled = True

    def Start(self, Url):
        self.Browser.Start(Url)
        self._Install()
        self.LastUrl = self.Browser.Driver.current_url
        return self.Browser.Driver

    def _Step(self, Event):
        Action = Event.get("event", "")
        Element = {"type": Event.get("type", ""), "name": Event.get("name", ""), "tag": Event.get("tag", "")}
        Step = {"action": Action, "selector": Event.get("selector", ""), "url": Event.get("url", self.Browser.Driver.current_url), "tag": str(Event.get("tag", "")).lower()}
        if Action in ("input", "select"):
            Step["value"] = self.Detector.SanitiseRecordedValue(Element, Event.get("value", ""))
            Detected = self.Detector.Detect(Element)
            Step["input_type"] = Detected["data_type"]
            Step["sensitive"] = Detected["sensitive"]
            if Detected["sensitive"]:
                Step["value_source"] = "prompt_at_runtime"
        elif Action == "click":
            Step["text"] = str(Event.get("text", ""))[:120]
        elif Action == "scroll":
            Step.update({"x": int(Event.get("x", 0)), "y": int(Event.get("y", 0))})
        return Step

    def Poll(self):
        if not self.Browser.Driver:
            return []
        Events = self.Browser.Driver.execute_script("const events=window.__cobaltRecorder||[];window.__cobaltRecorder=[];return events;") or []
        Steps = [self._Step(Event) for Event in Events if Event.get("event") in ("click", "input", "select", "submit", "scroll") and Event.get("selector", "") or Event.get("event") == "scroll"]
        CurrentUrl = self.Browser.Driver.current_url
        if CurrentUrl and CurrentUrl != self.LastUrl:
            Steps.insert(0, {"action": "navigate", "selector": "", "url": CurrentUrl, "tag": ""})
            self.LastUrl = CurrentUrl
        return Steps

    def Stop(self):
        self.Browser.Close()
        self.LastUrl = ""
        self.ScriptInstalled = False
