import asyncio
import base64
import binascii
import json
import uuid
from typing import Any, AsyncGenerator

from dotenv import load_dotenv

load_dotenv()

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from agent.executor import file_complaint_sse
from agent.intake import process_message
from agent.router import route_complaint

app = FastAPI()
templates = Jinja2Templates(directory="templates")
runs: dict[str, dict[str, Any]] = {}


class ChatRequest(BaseModel):
    message: str
    previous_response_id: str | None = None


class ComplaintPayload(BaseModel):
    complainant_name: str | None = None
    complainant_email: str | None = None
    complainant_phone: str | None = None
    complaint_against: str | None = None
    complaint_type: str | None = None
    incident_date: str | None = None
    incident_description: str | None = None
    desired_outcome: str | None = None
    reference_number: str | None = None


def _is_terminal_event(event: dict[str, Any]) -> bool:
    event_type = str(event.get("type", "")).upper()
    status = str(event.get("status", "")).upper()
    terminal_types = {"COMPLETE", "COMPLETED", "FAILED", "ERROR"}
    terminal_statuses = {"COMPLETED", "FAILED", "ERROR"}
    return event_type in terminal_types or status in terminal_statuses


def _append_run_event(run_id: str, event: dict[str, Any]) -> None:
    run = runs.get(run_id)
    if run is None:
        return
    run["events"].append(f"data: {json.dumps(event)}\n\n")
    if _is_terminal_event(event):
        run["done"] = True


def _parse_sse_event(event_string: str) -> dict[str, Any]:
    if not event_string.startswith("data: "):
        return {}
    payload = event_string[6:].strip()
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


async def _run_tinyfish_for_run(run_id: str) -> None:
    run = runs.get(run_id)
    if run is None:
        return

    try:
        async for event_string in file_complaint_sse(run["complaint_data"], run["portal_url"]):
            active_run = runs.get(run_id)
            if active_run is None:
                return
            active_run["events"].append(event_string)
            event = _parse_sse_event(event_string)
            if _is_terminal_event(event):
                active_run["done"] = True
    except Exception as error:
        _append_run_event(
            run_id,
            {
                "type": "FAILED",
                "status": "FAILED",
                "message": f"TinyFish execution failed: {error}",
            },
        )

    final_run = runs.get(run_id)
    if final_run is not None and not final_run["done"]:
        _append_run_event(
            run_id,
            {
                "type": "FAILED",
                "status": "FAILED",
                "message": "TinyFish stream ended before completion.",
            },
        )


async def _status_event_stream(run_id: str) -> AsyncGenerator[str, None]:
    index = 0
    while True:
        run = runs.get(run_id)
        if run is None:
            error = {"type": "ERROR", "status": "FAILED", "message": "Run not found"}
            yield f"data: {json.dumps(error)}\n\n"
            return

        while index < len(run["events"]):
            yield run["events"][index]
            index += 1

        if run["done"]:
            return
        await asyncio.sleep(0.5)


@app.get("/")
async def index(request: Request) -> object:
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, object | None]:
    return await process_message(payload.message, payload.previous_response_id)


@app.get("/verify")
async def verify(request: Request, data: str) -> object:
    try:
        decoded = base64.b64decode(data).decode("utf-8")
        complaint_data = json.loads(decoded)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=400, detail="Invalid complaint data") from error

    if not isinstance(complaint_data, dict):
        raise HTTPException(status_code=400, detail="Invalid complaint data")

    fields = {
        "complainant_name": complaint_data.get("complainant_name", ""),
        "complainant_email": complaint_data.get("complainant_email", ""),
        "complainant_phone": complaint_data.get("complainant_phone", ""),
        "complaint_against": complaint_data.get("complaint_against", ""),
        "complaint_type": complaint_data.get("complaint_type", ""),
        "incident_date": complaint_data.get("incident_date", ""),
        "incident_description": complaint_data.get("incident_description", ""),
        "desired_outcome": complaint_data.get("desired_outcome", ""),
        "reference_number": complaint_data.get("reference_number", ""),
        "nric": complaint_data.get("nric", ""),
    }
    return templates.TemplateResponse("verify.html", {"request": request, **fields})


@app.post("/api/file")
async def file_complaint(
    payload: ComplaintPayload, background_tasks: BackgroundTasks
) -> dict[str, str]:
    complaint_data = payload.model_dump()
    route = route_complaint(complaint_data)
    run_id = str(uuid.uuid4())
    runs[run_id] = {
        "events": [],
        "done": False,
        "complaint_data": complaint_data,
        "portal_url": route.get("portal_url"),
    }

    if route.get("method") == "browser" and route.get("portal_url"):
        _append_run_event(
            run_id,
            {
                "type": "STARTED",
                "status": "STARTED",
                "message": "TinyFish filing started.",
            },
        )
        background_tasks.add_task(_run_tinyfish_for_run, run_id)
        return {"status": "started", "run_id": run_id, "method": "browser"}

    _append_run_event(
        run_id,
        {
            "type": "COMPLETE",
            "status": "COMPLETED",
            "message": "Non-browser route selected. Filing requires manual email flow.",
        },
    )
    return {"status": "started", "run_id": run_id, "method": str(route.get("method"))}


@app.get("/api/status/{run_id}")
async def api_status(run_id: str) -> StreamingResponse:
    if run_id not in runs:
        raise HTTPException(status_code=404, detail="Run not found")
    return StreamingResponse(_status_event_stream(run_id), media_type="text/event-stream")


@app.get("/status")
async def status_page(request: Request) -> object:
    return templates.TemplateResponse("status.html", {"request": request})
