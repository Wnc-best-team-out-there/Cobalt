import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET


class WordReportExporter:
    """Write a native .docx report using standard-library Open XML packaging."""

    Namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

    def _Tag(self, Name):
        return "{{{}}}{}".format(self.Namespace, Name)

    def _Paragraph(self, Parent, Text, Bold=False, Size=None):
        Paragraph = ET.SubElement(Parent, self._Tag("p"))
        for Index, Line in enumerate(str(Text).splitlines() or [""]):
            Run = ET.SubElement(Paragraph, self._Tag("r"))
            if Bold or Size:
                Properties = ET.SubElement(Run, self._Tag("rPr"))
                if Bold:
                    ET.SubElement(Properties, self._Tag("b"))
                if Size:
                    ET.SubElement(Properties, self._Tag("sz"), {self._Tag("val"): str(Size)})
            if Index:
                ET.SubElement(Run, self._Tag("br"))
            TextNode = ET.SubElement(Run, self._Tag("t"), {"{http://www.w3.org/XML/1998/namespace}space": "preserve"})
            TextNode.text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", Line)
        return Paragraph

    def Export(self, Plan, Destination):
        Destination = Path(Destination)
        Destination.parent.mkdir(parents=True, exist_ok=True)
        Document = ET.Element(self._Tag("document"))
        Body = ET.SubElement(Document, self._Tag("body"))
        self._Paragraph(Body, "Cobalt Website Test Report", Bold=True, Size=32)
        self._Paragraph(Body, Plan.get("name", "Website test plan"), Bold=True, Size=26)
        self._Paragraph(Body, "Generated: " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
        self._Paragraph(Body, "Target: " + str(Plan.get("base_url") or Plan.get("project_path") or "Not supplied"))
        self._Paragraph(Body, "Passed = observed assertions succeeded in Selenium. Reviewed = source inspection only. "
                        "Unverified = no observable outcome was configured. Blocked = required test data was unavailable.")
        Coverage = Plan.get("coverage", {})
        if Coverage.get("truncated"):
            self._Paragraph(Body, "Coverage limit: {} of {} generated scenarios included. Use a larger scope or split the project.".format(
                Coverage.get("included"), Coverage.get("generated")))
        for Warning in (Plan.get("ai_error"), Plan.get("source_analysis", {}).get("browser_error")):
            if Warning:
                self._Paragraph(Body, "Planning note: " + str(Warning))
        Results = {}
        # Preserve the latest result for each scenario even after a selected rerun.
        for Run in Plan.get("results", []):
            for Result in Run.get("scenarios", []):
                Results[Result.get("scenario_id")] = Result
        Table = ET.SubElement(Body, self._Tag("tbl"))
        Properties = ET.SubElement(Table, self._Tag("tblPr"))
        Borders = ET.SubElement(Properties, self._Tag("tblBorders"))
        for Edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            ET.SubElement(Borders, self._Tag(Edge), {self._Tag("val"): "single", self._Tag("sz"): "4", self._Tag("color"): "AAAAAA"})
        Grid = ET.SubElement(Table, self._Tag("tblGrid"))
        for Width in (1200, 2200, 4300, 2500):
            ET.SubElement(Grid, self._Tag("gridCol"), {self._Tag("w"): str(Width)})
        Header = ET.SubElement(Table, self._Tag("tr"))
        HeaderProperties = ET.SubElement(Header, self._Tag("trPr"))
        ET.SubElement(HeaderProperties, self._Tag("tblHeader"))
        for Label in ("Test ID", "Test name", "Test description", "Overall test"):
            self._Paragraph(ET.SubElement(Header, self._Tag("tc")), Label, Bold=True)
        for Scenario in Plan.get("scenarios", []):
            Result = Results.get(Scenario.get("id"), {})
            Description = [Scenario.get("description", Scenario.get("name", ""))]
            for Number, Step in enumerate(Scenario.get("steps", []), 1):
                Target = Step.get("selector") or Step.get("url", "")
                Source = Step.get("value_source", "")
                # Describe data categories, never password or runtime credential values.
                Detail = "{} {}".format(Step.get("action", ""), Target).strip()
                if Source:
                    Detail += " [{}]".format(Source)
                Description.append("{}. {}".format(Number, Detail))
            Description.extend("Expected: " + str(Text) for Text in Scenario.get("expected_results", []))
            Status = Result.get("status", Scenario.get("status", "pending"))
            Outcome = [Status.upper(), Result.get("execution_mode", "Not run")]
            if Result.get("error"):
                Outcome.append(str(Result["error"]))
            Outcome.extend(Result.get("evidence", []))
            for StepResult in Result.get("steps", []):
                if StepResult.get("error"):
                    Outcome.append(str(StepResult["error"]))
                if StepResult.get("step", {}).get("action", "").startswith("assert") and StepResult.get("detail", {}).get("observation"):
                    Outcome.append(StepResult["detail"]["observation"])
            Row = ET.SubElement(Table, self._Tag("tr"))
            for Value in (Scenario.get("id", ""), Scenario.get("name", ""), "\n".join(Description), "\n".join(Outcome)):
                self._Paragraph(ET.SubElement(Row, self._Tag("tc")), Value)
        if not Plan.get("scenarios"):
            self._Paragraph(Body, "No generated scenarios. Recorded steps require a separate replay; no test outcome is inferred.")
        Section = ET.SubElement(Body, self._Tag("sectPr"))
        ET.SubElement(Section, self._Tag("pgSz"), {self._Tag("w"): "16838", self._Tag("h"): "11906", self._Tag("orient"): "landscape"})
        ET.SubElement(Section, self._Tag("pgMar"), {self._Tag(Key): "720" for Key in ("top", "right", "bottom", "left")})
        ContentTypes = ('<?xml version="1.0" encoding="UTF-8"?>'
                        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                        '<Default Extension="xml" ContentType="application/xml"/>'
                        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                        '</Types>')
        Relationships = ('<?xml version="1.0" encoding="UTF-8"?>'
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                         '</Relationships>')
        Temporary = Destination.with_suffix(".docx.tmp")
        with zipfile.ZipFile(Temporary, "w", zipfile.ZIP_DEFLATED) as Package:
            Package.writestr("[Content_Types].xml", ContentTypes)
            Package.writestr("_rels/.rels", Relationships)
            Package.writestr("word/document.xml", ET.tostring(Document, encoding="utf-8", xml_declaration=True))
        Temporary.replace(Destination)
        return Destination
