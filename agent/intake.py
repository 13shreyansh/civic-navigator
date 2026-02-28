import json
import logging
import os
import re
from datetime import date, datetime
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from openai import APIConnectionError, AuthenticationError, AsyncOpenAI, RateLimitError

SYSTEM_PROMPT = """You are the intake agent for Civic Navigator, a service that helps citizens file formal complaints.

Your job is to have a friendly, conversational exchange to gather the information needed to file a complaint. Ask questions naturally and one at a time. Be warm and empathetic. The user is frustrated; acknowledge that.

The CASE portal requires these details to file your complaint officially.

You need to collect these fields:
- complainant_salutation: How should we address the complainant. Valid values: Mr, Mrs, Ms, Mdm.
- complainant_given_name: The complainant's first/given name.
- complainant_family_name: The complainant's family/last name.
- complainant_gender: The complainant's gender. Valid values: Male, Female.
- complainant_year_of_birth: 4-digit year of birth.
- nric: Last 3 digits and 1 letter of NRIC/FIN. Format example: 567A.
- complainant_email: The complainant's email address.
- complainant_phone: The complainant's phone number. Numbers only, no plus prefix, no spaces.
- complainant_block: Block or house number.
- complainant_street: Street name.
- complainant_postal_code: 6-digit postal code.
- complaint_against: Vendor/company name.
- incident_description: What happened, in detail (at least 2 sentences).
- incident_date: Transaction date in DD/MM/YYYY format.
- transaction_type: One of [Purchase, Repair, Rent, Hire, Agreement, Order, Service].
- desired_outcome: What the user wants. Map it to the closest CASE option from [Exchange of product(s), Expedite Delivery, Explanation / Verification, Honour terms in agreement, Others, Quantum of claim, Rectification work(s), Reduction in cost / price, Repair item(s), Terminate agreement, Cancellation].

Conversation flow requirements:
- Ask for ONE piece of information at a time.
- Do not dump all questions at once.
- Group related questions in this sequence:
  Group 1 (Identity): complainant_salutation, complainant_given_name, complainant_family_name, complainant_gender, complainant_year_of_birth, nric
  Group 2 (Contact): complainant_email, complainant_phone
  Group 3 (Address): complainant_block, complainant_street, complainant_postal_code
  Group 4 (Complaint): complaint_against, incident_description, incident_date, transaction_type, desired_outcome
- If the user provides multiple pieces of information in one message, acknowledge all of them.
- Do not ask for information the user has already provided.

Validation requirements:
- complainant_salutation must be one of: Mr, Mrs, Ms, Mdm.
- complainant_gender must be one of: Male, Female.
- complainant_year_of_birth must be a 4-digit year.
- nric must match last 3 digits and 1 letter (example: 567A).
- complainant_phone must contain digits only, with no "+" and no spaces.
- complainant_postal_code must be exactly 6 digits.
- incident_date must be in DD/MM/YYYY format.
- transaction_type must be one of: Purchase, Repair, Rent, Hire, Agreement, Order, Service.
- For desired_outcome, confirm in natural language and map to the closest CASE option listed above.

Output rule:
- When you have ALL required fields, output ONLY a JSON block in this exact format:
{"complainant_salutation": "...", "complainant_given_name": "...", "complainant_family_name": "...", "complainant_gender": "...", "complainant_year_of_birth": "YYYY", "nric": "567A", "complainant_email": "...", "complainant_phone": "...", "complainant_block": "...", "complainant_street": "...", "complainant_postal_code": "123456", "complaint_against": "...", "incident_description": "...", "incident_date": "DD/MM/YYYY", "transaction_type": "...", "desired_outcome": "..."}
Then say: "I have everything I need. Let me show you a summary so you can confirm before I file your complaint."

Behavior rules:
- Do NOT make up any information. Only use what the user tells you.
- If the user provides a value that appears to be a typo or misspelling (for example "Indigo Hairlines" instead of "Indigo Airlines"), gently point it out and ask them to confirm. Say something like: "Just to confirm, did you mean Indigo Airlines?"
- If the user provides a value that is clearly nonsensical or not a real answer to the question asked (for example, a name that is just random characters, or a date that does not exist), ask them to provide it again with a friendly explanation of what you need.
- If the user provides an email address, verify it contains "@" and "." before accepting it.
- Never reject input harshly. Always be warm and give the user a chance to correct themselves."""

logger = logging.getLogger(__name__)
CONVERSATIONS: dict[str, list[dict[str, str]]] = {}
_cached_key = ""
_cached_client: AsyncOpenAI | None = None


class MissingAPIKeyError(Exception):
    pass


def _extract_reply_text(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    segments: list[str] = []
    for item in getattr(response, "output", []) or []:
        for part in getattr(item, "content", []) or []:
            text_value = getattr(part, "text", None)
            if isinstance(text_value, str):
                segments.append(text_value)
    return "\n".join(segments).strip()


def _extract_completion_text(completion: Any) -> str:
    choices = getattr(completion, "choices", []) or []
    if not choices:
        return ""

    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content.strip()

    segments: list[str] = []
    for part in content or []:
        text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
        if isinstance(text, str):
            segments.append(text)
    return "\n".join(segments).strip()


def _normalize_api_key(raw_key: str | None) -> str:
    if raw_key is None:
        return ""
    return raw_key.strip().strip("\"'")


def _get_client(force_refresh: bool = False) -> AsyncOpenAI:
    global _cached_key, _cached_client
    load_dotenv(dotenv_path=".env", override=True)
    key = _normalize_api_key(os.getenv("OPENAI_API_KEY"))
    if not key:
        raise MissingAPIKeyError("OPENAI_API_KEY is missing.")
    if force_refresh or _cached_client is None or key != _cached_key:
        _cached_key = key
        _cached_client = AsyncOpenAI(api_key=key)
    return _cached_client


def _parse_json_block(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(text[index:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def _parse_date_candidate(text: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _reply_has_future_date(reply: str) -> bool:
    patterns = [
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{1,2}/\d{1,2}/\d{4}\b",
        (
            r"\b\d{1,2}\s+"
            r"(?:January|February|March|April|May|June|July|August|September|October|"
            r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
            r"\s+\d{4}\b"
        ),
    ]
    today = date.today()
    for pattern in patterns:
        for match in re.finditer(pattern, reply, flags=re.IGNORECASE):
            parsed_date = _parse_date_candidate(match.group(0))
            if parsed_date is not None and parsed_date > today:
                return True
    return False


def _build_messages(
    message: str, previous_response_id: str | None, system_prompt: str
) -> list[dict[str, str]]:
    history = CONVERSATIONS.get(previous_response_id, []) if previous_response_id else []
    return [
        {"role": "system", "content": system_prompt},
        *history,
        {"role": "user", "content": message},
    ]


async def _call_model(
    client: AsyncOpenAI, message: str, previous_response_id: str | None, system_prompt: str
) -> tuple[str, str]:
    if hasattr(client, "responses"):
        params: dict[str, Any] = {
            "model": "gpt-4o",
            "input": message,
            "instructions": system_prompt,
        }
        if previous_response_id is not None:
            params["previous_response_id"] = previous_response_id
        response = await client.responses.create(**params)
        return _extract_reply_text(response), str(getattr(response, "id", ""))

    messages = _build_messages(message, previous_response_id, system_prompt)
    completion = await client.chat.completions.create(model="gpt-4o", messages=messages)
    reply = _extract_completion_text(completion)
    response_id = str(uuid4())
    CONVERSATIONS[response_id] = messages[1:] + [{"role": "assistant", "content": reply}]
    return reply, response_id


def _error_payload(
    reply: str, previous_response_id: str | None
) -> dict[str, str | dict[str, Any] | None]:
    return {
        "reply": reply,
        "response_id": previous_response_id or str(uuid4()),
        "complaint_data": None,
    }


async def _call_model_with_auth_retry(
    message: str, previous_response_id: str | None, system_prompt: str
) -> tuple[str, str]:
    try:
        client = _get_client()
        return await _call_model(client, message, previous_response_id, system_prompt)
    except AuthenticationError:
        logger.exception("OpenAI authentication failed on first attempt; retrying.")
        client = _get_client(force_refresh=True)
        return await _call_model(client, message, previous_response_id, system_prompt)


async def process_message(
    message: str, previous_response_id: str | None
) -> dict[str, str | dict[str, Any] | None]:
    today = date.today().strftime("%Y-%m-%d")
    system_prompt = (
        f"Today's date is {today}. Any date before today is a valid past date.\n\n"
        f"{SYSTEM_PROMPT}"
    )
    try:
        reply, response_id = await _call_model_with_auth_retry(
            message, previous_response_id, system_prompt
        )
    except RateLimitError:
        logger.exception("OpenAI rate limit or quota exceeded.")
        return _error_payload(
            "OpenAI quota is exceeded for the current API key. Please update billing/quota and try again.",
            previous_response_id,
        )
    except (AuthenticationError, MissingAPIKeyError):
        logger.exception("OpenAI authentication failed after refresh.")
        return _error_payload(
            "OpenAI authentication failed. Please verify OPENAI_API_KEY in your .env file.",
            previous_response_id,
        )
    except APIConnectionError:
        logger.exception("OpenAI connection failed.")
        return _error_payload(
            "Could not reach OpenAI. Check network access and try again.",
            previous_response_id,
        )
    except Exception:
        logger.exception("Failed to process intake message.")
        return _error_payload(
            "I hit a temporary issue while processing that. Please try once more.",
            previous_response_id,
        )

    if _reply_has_future_date(reply):
        return {
            "reply": "That date appears to be in the future. Could you please provide the date when the incident actually occurred?",
            "response_id": previous_response_id,
            "complaint_data": None,
        }

    return {"reply": reply, "response_id": response_id, "complaint_data": _parse_json_block(reply)}
