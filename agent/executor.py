import json
import os
from typing import AsyncGenerator

import httpx

TINYFISH_URL = "https://agent.tinyfish.ai/v1/automation/run-sse"


def _value(complaint_data: dict, key: str) -> str:
    value = complaint_data.get(key, "")
    return "" if value is None else str(value)


def build_goal(complaint_data: dict ) -> str:
    return f"""Go to http://crdcomplaints.azurewebsites.net/ and file a consumer complaint using the information below.

Here is the complainant's information:
- Salutation: {complaint_data.get('complainant_salutation', '' )}
- Given name: {complaint_data.get('complainant_given_name', '')}
- Family name: {complaint_data.get('complainant_family_name', '')}
- NRIC (last 3 digits and 1 letter only, e.g. 567A): {complaint_data.get('nric', '')}
- Gender: {complaint_data.get('complainant_gender', '')}
- Year of birth: {complaint_data.get('complainant_year_of_birth', '')}
- Email: {complaint_data.get('complainant_email', '')}
- Mobile phone (digits only, no + or spaces): {complaint_data.get('complainant_phone', '')}
- Block/house number: {complaint_data.get('complainant_block', '')}
- Street: {complaint_data.get('complainant_street', '')}
- Postal code: {complaint_data.get('complainant_postal_code', '')}

Company being complained about: {complaint_data.get('complaint_against', '')}

Complaint details:
- What happened: {complaint_data.get('incident_description', '')}
- Transaction date (DD/MM/YYYY): {complaint_data.get('incident_date', '')}
- Transaction type: {complaint_data.get('transaction_type', 'Purchase')}
- Desired outcome: {complaint_data.get('desired_outcome', 'Others')}

Instructions:
1. Navigate to the complaint form and fill in all the fields using the information above.
2. For the vendor/company address fields, search online for the company's address. If you cannot find it, use block 1, street Unknown, postal code 000000.
3. For dropdown fields like Nature of Complaints and Industry, select the option that best matches the complaint.
4. Fill the complaint summary with the description of what happened.
5. On the Declaration page, check the consent checkbox that says 'I agree that by submitting my complaint, I consent to the use of my personal data' — this is required.
6. Click Submit.
7. After submission, read and return the confirmation/case number from the confirmation page.

Important notes:
- NRIC field only accepts last 3 digits and 1 letter (e.g. 567A). Do not enter a full NRIC number.
- Phone must be digits only. Remove any + prefix or spaces.
- Transaction date must be in DD/MM/YYYY format. If a date picker appears, close it and type the date manually.
- For year of birth, type the year directly. If a date picker appears, close it and type manually."""


async def file_complaint_sse(
    complaint_data: dict, portal_url: str
) -> AsyncGenerator[str, None]:
    api_key = os.getenv("TINYFISH_API_KEY")
    if not api_key:
        error = {"type": "FAILED", "status": "FAILED", "message": "Missing TINYFISH_API_KEY"}
        yield f"data: {json.dumps(error)}\n\n"
        return

    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    payload = {"url": portal_url, "goal": build_goal(complaint_data)}

    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("POST", TINYFISH_URL, headers=headers, json=payload) as response:
                if response.status_code >= 400:
                    message = f"TinyFish request failed with status {response.status_code}"
                    error = {"type": "FAILED", "status": "FAILED", "message": message}
                    yield f"data: {json.dumps(error)}\n\n"
                    return

                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    raw = line[6:]
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        event = {"type": "PROGRESS", "message": raw}
                    yield f"data: {json.dumps(event)}\n\n"
    except Exception as error:
        failure = {"type": "FAILED", "status": "FAILED", "message": f"TinyFish stream error: {error}"}
        yield f"data: {json.dumps(failure)}\n\n"
