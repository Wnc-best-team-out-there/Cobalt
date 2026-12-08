import re
from datetime import date, timedelta


class DataTypeDetector:
    Samples = {
        "email": "test@example.com",
        "phone": "+1 202-555-0147",
        "name": "Alex Tester",
        "password": "",
        "date": "2026-01-15",
        "number": "42",
        "address": "123 Test Street",
        "url": "https://example.com",
        "text": "Test input",
        "search": "website test",
    }

    InvalidSamples = {
        "email": "not-an-email",
        "phone": "abc-phone",
        "date": "not-a-date",
        "number": "not-a-number",
        "url": "not-a-url",
        "text": "",
    }

    def Detect(self, Field):
        Field = Field or {}
        Type = str(Field.get("type", "")).lower().strip()
        Name = " ".join(str(Field.get(Key, "")) for Key in ("name", "id", "placeholder", "aria-label", "autocomplete")).lower()
        DataType = "text"
        Confidence = "low"
        if Type in ("password",):
            DataType, Confidence = "password", "high"
        elif Type in ("email",):
            DataType, Confidence = "email", "high"
        elif Type in ("tel", "telephone"):
            DataType, Confidence = "phone", "high"
        elif Type in ("date", "datetime-local", "month"):
            DataType, Confidence = "date", "high"
        elif Type in ("number", "range"):
            DataType, Confidence = "number", "high"
        elif Type in ("url",):
            DataType, Confidence = "url", "high"
        elif Type in ("search",):
            DataType, Confidence = "search", "high"
        else:
            for Candidate, Words in (
                ("email", ("email", "e-mail")),
                ("phone", ("phone", "mobile", "telephone", "tel")),
                ("name", ("name", "first", "last", "surname")),
                ("address", ("address", "street", "postcode", "zip", "city")),
                ("url", ("url", "website", "link")),
                ("date", ("date", "birth", "dob")),
                ("number", ("number", "amount", "quantity", "age")),
                ("password", ("password", "passcode", "secret")),
            ):
                if any(Word in Name for Word in Words):
                    DataType, Confidence = Candidate, "medium"
                    break
        Sensitive = DataType == "password" or bool(Field.get("sensitive", False))
        return {
            "data_type": DataType,
            "confidence": Confidence,
            "required": bool(Field.get("required", False) or str(Field.get("aria-required", "")).lower() == "true"),
            "sensitive": Sensitive,
        }

    def GenerateValue(self, Field, Invalid=False, Empty=False):
        Detected = Field if "data_type" in (Field or {}) else self.Detect(Field)
        DataType = Detected.get("data_type", "text")
        if Empty or Detected.get("sensitive"):
            return ""
        if Invalid:
            return self.InvalidSamples.get(DataType, "!!! invalid input !!!")
        if DataType == "date":
            return (date.today() + timedelta(days=7)).isoformat()
        return self.Samples.get(DataType, self.Samples["text"])

    def Describe(self, Field):
        Detected = Field if "data_type" in (Field or {}) else self.Detect(Field)
        return "{} ({}, {} confidence)".format(
            Detected.get("data_type", "text"),
            "required" if Detected.get("required") else "optional",
            Detected.get("confidence", "low"),
        )

    def IsLikelyInput(self, Element):
        return str(Element.get("tag", "")).lower() in ("input", "textarea", "select")

    def SanitiseRecordedValue(self, Element, Value):
        Field = self.Detect(Element)
        if Field.get("sensitive") or str(Element.get("type", "")).lower() == "password":
            return ""
        return str(Value or "")[:2000]
