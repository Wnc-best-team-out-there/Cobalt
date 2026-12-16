import time


class StaticTestReviewer:
    """Describe source evidence without treating it as an executed test."""

    def Review(self, Scenario, Plan, Reason):
        Pages = Plan.get("pages", [])
        Matching = [Page for Page in Pages
                    if (Scenario.get("source_file") and Page.get("source_file") == Scenario["source_file"])
                    or (Scenario.get("page_url") and Page.get("url") == Scenario["page_url"])]
        if not Matching:
            Urls = {Step.get("url") for Step in Scenario.get("steps", []) if Step.get("action") == "navigate"}
            Matching = [Page for Page in Pages if Page.get("url") in Urls]
        Selectors = {Item.get("selector") for Page in Matching
                     for Item in Page.get("elements", []) + Page.get("forms", [])}
        Found, Missing = [], []
        for Step in Scenario.get("steps", []):
            Selector = Step.get("selector")
            if not Selector:
                continue
            if Selector in Selectors or (Selector == "body" and any(not Page.get("scan_error") for Page in Matching)):
                Found.append(Selector)
            else:
                Missing.append(Selector)
        Required = [Element["selector"] for Page in Matching for Element in Page.get("elements", [])
                    if Element.get("required") and Element.get("selector") in Found]
        Notes = ["Inspected {} mapped page(s); {} referenced selector(s) found.".format(len(Matching), len(set(Found)))]
        if Required:
            Notes.append("Required-field declarations found: {}.".format(", ".join(sorted(set(Required)))))
        if Missing:
            Notes.append("Selectors not confirmed in the source inventory: {}.".format(", ".join(sorted(set(Missing)))))
        Notes.append("Source review cannot verify rendered behavior, server validation, account validity, or a successful submission.")
        return {
            "scenario_id": Scenario.get("id", ""), "scenario_name": Scenario.get("name", ""),
            "status": "reviewed", "success": False, "execution_mode": "static_review",
            "steps": [], "completed": 0, "total": len(Scenario.get("steps", [])),
            "error": Reason, "evidence": Notes, "finished_at": int(time.time()),
        }
