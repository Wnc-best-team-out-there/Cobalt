import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse


class _HtmlPageParser(HTMLParser):
    def __init__(self, SourceUrl):
        super().__init__(convert_charrefs=True)
        self.SourceUrl = SourceUrl
        self.Elements = []
        self.Forms = []
        self.Links = []
        self.FormStack = []
        self.TextStack = []
        self._Counts = {}

    def _Selector(self, Tag, Attributes):
        if Attributes.get("id"):
            return "#{}".format(Attributes["id"])
        if Attributes.get("name"):
            return '{}[name="{}"]'.format(Tag, Attributes["name"].replace('"', '\\"'))
        self._Counts[Tag] = self._Counts.get(Tag, 0) + 1
        return "{}:nth-of-type({})".format(Tag, self._Counts[Tag])

    def handle_starttag(self, Tag, AttributesList):
        Attributes = {str(Key): str(Value or "") for Key, Value in AttributesList}
        Tag = Tag.lower()
        if Tag == "form":
            Form = {
                "selector": self._Selector(Tag, Attributes),
                "action": Attributes.get("action", ""),
                "method": Attributes.get("method", "get").upper(),
                "fields": [],
                "submit_selector": "",
            }
            self.Forms.append(Form)
            self.FormStack.append(Form)
        Interactive = Tag in ("a", "button", "input", "textarea", "select") or "button" in Attributes.get("role", "").lower()
        if Interactive:
            Selector = self._Selector(Tag, Attributes)
            Element = {
                "selector": Selector,
                "tag": Tag,
                "type": Attributes.get("type", ""),
                "name": Attributes.get("name", ""),
                "id": Attributes.get("id", ""),
                "placeholder": Attributes.get("placeholder", ""),
                "aria-label": Attributes.get("aria-label", ""),
                "required": "required" in Attributes or Attributes.get("aria-required", "").lower() == "true",
                "href": Attributes.get("href", ""),
                "text": "",
            }
            self.Elements.append(Element)
            if self.FormStack and Tag in ("input", "textarea", "select"):
                self.FormStack[-1]["fields"].append(Selector)
            if self.FormStack and Tag == "button" and Attributes.get("type", "submit").lower() in ("submit", "button"):
                self.FormStack[-1]["submit_selector"] = Selector
            if Tag == "a" and Attributes.get("href"):
                self.Links.append(urljoin(self.SourceUrl, Attributes["href"]))
            self.TextStack.append((len(self.Elements) - 1, Tag))

    def handle_startendtag(self, Tag, Attributes):
        self.handle_starttag(Tag, Attributes)
        self.handle_endtag(Tag)

    def handle_endtag(self, Tag):
        Tag = Tag.lower()
        if self.TextStack and self.TextStack[-1][1] == Tag:
            self.TextStack.pop()
        if Tag == "form" and self.FormStack:
            self.FormStack.pop()

    def handle_data(self, Data):
        if self.TextStack:
            Index, _ = self.TextStack[-1]
            self.Elements[Index]["text"] = (self.Elements[Index]["text"] + " " + Data).strip()[:120]


class LocalProjectScanner:
    SupportedExtensions = {".html", ".htm", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".php", ".css"}
    SkipFolders = {".git", "node_modules", ".next", "dist", "build", "coverage", ".venv", "venv", "__pycache__"}

    def _Read(self, FilePath):
        try:
            if FilePath.stat().st_size > 3_000_000:
                return ""
            return FilePath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""

    def _RouteFromPath(self, RelativePath):
        RelativePath = RelativePath.replace(os.sep, "/")
        PathName = Path(RelativePath)
        if PathName.suffix.lower() in (".html", ".htm"):
            if PathName.stem.lower() in ("index", "home"):
                Parent = str(PathName.parent).replace("\\", "/")
                return "/" if Parent in ("", ".") else "/" + Parent.strip("/")
            return "/" + str(PathName.with_suffix("")).replace("\\", "/").strip("/")
        return ""

    def _SourceRoutes(self, Text):
        Patterns = (
            r"(?:path|route|href|to)\s*[:=]\s*['\"`]([^'\"`]+)['\"`]",
            r"(?:router\.(?:get|push|replace)|navigate)\s*\(\s*['\"`]([^'\"`]+)",
        )
        Routes = set()
        for Pattern in Patterns:
            for Match in re.findall(Pattern, Text):
                if Match.startswith("/") and not Match.startswith("//"):
                    Routes.add(Match.split("#", 1)[0].rstrip("/") or "/")
        return Routes

    def _Frameworks(self, ProjectPath):
        Frameworks = set()
        PackagePath = ProjectPath / "package.json"
        if PackagePath.exists():
            try:
                Package = json.loads(PackagePath.read_text(encoding="utf-8"))
                if not isinstance(Package, dict):
                    return []
                Dependencies = {}
                for Section in ("dependencies", "devDependencies"):
                    Values = Package.get(Section, {})
                    if isinstance(Values, dict):
                        Dependencies.update(Values)
                for Name, Label in (("react", "React"), ("next", "Next.js"), ("vue", "Vue"), ("svelte", "Svelte"), ("angular", "Angular")):
                    if Name in Dependencies:
                        Frameworks.add(Label)
            except (OSError, ValueError, TypeError):
                pass
        return sorted(Frameworks)

    def Scan(self, ProjectPath, Browser=None, Render=False, Progress=None):
        """Inspect supported website sources throughout a folder and its subfolders."""
        ProjectPath = Path(ProjectPath).expanduser().resolve()
        if not ProjectPath.is_dir():
            raise ValueError("Select a valid website project folder.")
        Pages = []
        SourceRoutes = set()
        SourceFiles = []
        SourceDirectories = []
        Frameworks = set()
        for Root, Directories, Files in os.walk(ProjectPath):
            Directories[:] = sorted(Name for Name in Directories if Name not in self.SkipFolders)
            RelativeDirectory = Path(Root).relative_to(ProjectPath)
            if RelativeDirectory != Path("."):
                SourceDirectories.append(RelativeDirectory.as_posix())
            if "package.json" in Files:
                Frameworks.update(self._Frameworks(Path(Root)))
            for FileName in sorted(Files):
                FilePath = Path(Root) / FileName
                if FilePath.suffix.lower() not in self.SupportedExtensions:
                    continue
                Text = self._Read(FilePath)
                if not Text:
                    continue
                RelativePath = FilePath.relative_to(ProjectPath).as_posix()
                SourceFiles.append(RelativePath)
                SourceRoutes.update(self._SourceRoutes(Text))
                if FilePath.suffix.lower() not in (".html", ".htm"):
                    continue
                Route = self._RouteFromPath(RelativePath)
                if not Route:
                    continue
                FileUrl = FilePath.as_uri()
                Parser = _HtmlPageParser(FileUrl)
                Parser.feed(Text)
                Page = {
                    "url": FileUrl,
                    "route": Route,
                    "title": FilePath.stem,
                    "source_file": RelativePath,
                    "elements": Parser.Elements,
                    "forms": Parser.Forms,
                    "links": Parser.Links,
                    "rendered": False,
                }
                if Render and Browser:
                    try:
                        Browser.Open(FileUrl)
                        Rendered = Browser.MapPage()
                        Page.update(Rendered)
                        Page["source_file"] = RelativePath
                        Page["route"] = Route
                        Page["rendered"] = True
                    except Exception as Error:
                        Page["render_error"] = str(Error)
                Pages.append(Page)
                if Progress:
                    Progress(len(Pages), 0, FileUrl)
        Pages.sort(key=lambda Page: (Page.get("route") != "/", Page.get("route", "")))
        Routes = set(SourceRoutes)
        Routes.update(Page["route"] for Page in Pages)
        if not Pages and not Routes:
            Routes.add("/")
        return {
            "project_path": str(ProjectPath),
            "base_url": "",
            "routes": sorted(Routes, key=lambda Route: (Route != "/", Route)),
            "pages": Pages,
            "elements": [Element for Page in Pages for Element in Page.get("elements", [])],
            "forms": [Form for Page in Pages for Form in Page.get("forms", [])],
            "source_analysis": {
                "directories": SourceDirectories,
                "directory_count": len(SourceDirectories),
                "files": SourceFiles,
                "file_count": len(SourceFiles),
                "frameworks": sorted(Frameworks),
                "rendered_pages": sum(1 for Page in Pages if Page.get("rendered")),
            },
        }
