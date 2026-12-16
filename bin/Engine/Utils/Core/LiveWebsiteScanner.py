import time
import urllib.request
from collections import deque
from urllib.parse import urlparse, urlunparse

from bin.Engine.Utils.Core.BrowserManager import BrowserManager
from bin.Engine.Utils.Core.LocalProjectScanner import _HtmlPageParser


class LiveWebsiteScanner:
    def __init__(self, Browser=None):
        self.Browser = Browser or BrowserManager()

    def _Canonical(self, Url):
        Parsed = urlparse(Url)
        return urlunparse((Parsed.scheme, Parsed.netloc, Parsed.path or "/", "", Parsed.query, ""))

    def Scan(self, Url, Name="website-test-plan", MaxPages=20, Progress=None):
        Url = str(Url).strip()
        if not Url.startswith(("http://", "https://")):
            raise ValueError("Enter a website URL starting with http:// or https://")
        MaxPages = max(1, min(int(MaxPages), 200))
        Origin = urlparse(Url).netloc.lower()
        Pending = deque([self._Canonical(Url)])
        Visited = set()
        Pages = []
        try:
            self.Browser.Start()
        except Exception as Error:
            self.Browser.Close()
            return self._StaticScan(Url, Name, MaxPages, Progress, str(Error))
        try:
            while Pending and len(Visited) < MaxPages:
                PageUrl = self._Canonical(Pending.popleft())
                Parsed = urlparse(PageUrl)
                if PageUrl in Visited or Parsed.netloc.lower() != Origin:
                    continue
                Visited.add(PageUrl)
                if Progress:
                    Progress(len(Visited), MaxPages, PageUrl)
                try:
                    self.Browser.Open(PageUrl)
                    Page = self.Browser.MapPage()
                    Page["route"] = Parsed.path or "/"
                    Page["rendered"] = True
                    Page["scan_error"] = ""
                except Exception as Error:
                    Page = {"url": PageUrl, "route": Parsed.path or "/", "title": "", "elements": [], "forms": [], "links": [], "rendered": False, "scan_error": str(Error)}
                Pages.append(Page)
                for Link in Page.get("links", []):
                    LinkData = urlparse(Link)
                    if LinkData.scheme in ("http", "https") and LinkData.netloc.lower() == Origin:
                        Candidate = self._Canonical(Link)
                        if Candidate not in Visited:
                            Pending.append(Candidate)
        finally:
            self.Browser.Close()
        Routes = sorted({Page.get("route", "/") for Page in Pages}, key=lambda Route: (Route != "/", Route))
        Elements = [Element for Page in Pages for Element in Page.get("elements", [])]
        Forms = [Form for Page in Pages for Form in Page.get("forms", [])]
        return {
            "name": Name,
            "base_url": Url.rstrip("/"),
            "project_path": "",
            "scan_date": int(time.time()),
            "routes": Routes,
            "pages": Pages,
            "elements": Elements,
            "forms": Forms,
            "source_analysis": {
                "mode": "rendered-live",
                "pages_scanned": len(Pages),
                "failed_pages": sum(1 for Page in Pages if Page.get("scan_error")),
            },
        }

    def _StaticScan(self, Url, Name, MaxPages, Progress, Reason):
        """Keep an HTML inventory when Chrome cannot start; never infer execution."""
        Origin = urlparse(Url).netloc.lower()
        Pending, Visited, Pages = deque([Url]), set(), []
        while Pending and len(Visited) < MaxPages:
            PageUrl = self._Canonical(Pending.popleft())
            if PageUrl in Visited or urlparse(PageUrl).netloc.lower() != Origin:
                continue
            Visited.add(PageUrl)
            if Progress:
                Progress(len(Visited), MaxPages, PageUrl)
            Page = {"url": PageUrl, "route": urlparse(PageUrl).path or "/", "title": "",
                    "elements": [], "forms": [], "links": [], "rendered": False, "scan_error": ""}
            try:
                Request = urllib.request.Request(PageUrl, headers={"User-Agent": "Cobalt website test scanner", "Accept": "text/html"})
                with urllib.request.urlopen(Request, timeout=15) as Response:
                    Text = Response.read(3_000_001).decode("utf-8", errors="replace")
                Parser = _HtmlPageParser(PageUrl)
                Parser.feed(Text[:3_000_000])
                Page.update({"elements": Parser.Elements, "forms": Parser.Forms, "links": Parser.Links})
            except Exception as Error:
                Page["scan_error"] = str(Error)
            Pages.append(Page)
            for Link in Page["links"]:
                Parsed = urlparse(Link)
                if Parsed.scheme in ("http", "https") and Parsed.netloc.lower() == Origin:
                    Pending.append(Link)
        return {"name": Name, "base_url": Url.rstrip("/"), "project_path": "", "scan_date": int(time.time()),
                "routes": sorted({Page["route"] for Page in Pages}), "pages": Pages,
                "elements": [Element for Page in Pages for Element in Page["elements"]],
                "forms": [Form for Page in Pages for Form in Page["forms"]],
                "source_analysis": {"mode": "static-live", "pages_scanned": len(Pages),
                                    "failed_pages": sum(bool(Page["scan_error"]) for Page in Pages),
                                    "browser_error": "Selenium unavailable; fetched HTML for source review: " + Reason}}
