def route_complaint(complaint_data: dict) -> dict:
    _ = complaint_data
    return {
        "portal_url": "https://ecaseline.case.org.sg",
        "portal_name": "CASE Singapore",
        "method": "browser",
    }
