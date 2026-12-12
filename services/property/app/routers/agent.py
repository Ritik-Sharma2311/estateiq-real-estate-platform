import base64
import time
import uuid
from typing import Annotated, Literal

from estateiq_common.errors import AppError, NotFoundError, UpstreamError
from estateiq_common.security import CurrentUser, require_roles
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.models import AgentCall, KnowledgeGap
from app.voice import VoiceError

router = APIRouter(prefix="/api/v1/agent", tags=["sales assistant"])
AgentOrAdmin = Annotated[CurrentUser, Depends(require_roles("AGENT", "ADMIN"))]


class MessageIn(BaseModel):
    call_id: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=600)
    channel: Literal["VOICE", "CHAT"] = "CHAT"


class TurnOut(BaseModel):
    call_id: uuid.UUID
    reply: str
    results: list[dict]
    handoff: bool
    lead_saved: bool
    source: Literal["model", "rules"]
    took_ms: int
    search_ms: int | None
    matches: int | None
    tools: list[str]


@router.get("/channels", summary="Which ways of reaching the assistant are switched on")
async def channels(request: Request):
    s = request.app.state.settings
    return {
        "whatsapp_number": s.whatsapp_number or None,
        "voice": bool(s.deepgram_api_key),
        "model": bool(s.xai_api_key),
    }


@router.post("/message", response_model=TurnOut, summary="One customer message in, Maya's reply out (text)")
async def message(body: MessageIn, request: Request):
    result = await request.app.state.maya.turn(body.call_id, body.text, body.channel)
    return TurnOut(**result.__dict__)


class VoiceUnavailable(AppError):
    status_code = 501
    code = "voice_unavailable"


class VoiceTurnOut(TurnOut):
    transcript: str
    audio_base64: str | None = None
    audio_mime: str | None = None
    stt_ms: int = 0
    tts_ms: int = 0


@router.post("/voice-turn", response_model=VoiceTurnOut, summary="One spoken utterance in, Maya's spoken reply out")
async def voice_turn(request: Request, call_id: uuid.UUID | None = None):
    """The body is the raw recorded audio. Speech-to-text, the assistant and text-to-speech run in sequence."""
    state = request.app.state
    if not state.voice.configured:
        raise VoiceUnavailable("Voice is not switched on for this server")
    audio = await request.body()
    if len(audio) < 800:
        raise AppError("That recording was too short", code="audio_too_short")
    started = time.perf_counter()
    try:
        transcript = await state.voice.transcribe(
            audio, request.headers.get("content-type", "audio/webm"), await state.maya.keyterms()
        )
    except VoiceError as exc:
        raise UpstreamError(str(exc), code="speech_to_text_failed") from exc
    stt_ms = int((time.perf_counter() - started) * 1000)
    if not transcript:
        return VoiceTurnOut(
            call_id=call_id or uuid.uuid4(), reply="", results=[], handoff=False, lead_saved=False, source="rules",
            took_ms=0, search_ms=None, matches=None, tools=[], transcript="", stt_ms=stt_ms,
        )  # fmt: skip
    result = await state.maya.turn(call_id, transcript, "VOICE")
    out = VoiceTurnOut(**result.__dict__, transcript=transcript, stt_ms=stt_ms)
    started = time.perf_counter()
    try:
        speech = await state.voice.speak(result.reply)
        out.audio_base64, out.audio_mime = base64.b64encode(speech.audio).decode(), speech.mime
    except VoiceError:
        pass  # the page falls back to the browser's own voice
    out.tts_ms = int((time.perf_counter() - started) * 1000)
    return out


@router.post("/calls/{call_id}/end", status_code=204, summary="Hang up")
async def end_call(call_id: uuid.UUID, request: Request):
    if not await request.app.state.maya.end(call_id):
        raise NotFoundError("Call not found")


def _call_row(c: AgentCall) -> dict:
    return {
        "id": str(c.id),
        "channel": c.channel,
        "status": c.status,
        "turns": c.turns,
        "handoff": c.handoff,
        "handoff_reason": c.handoff_reason,
        "handoff_resolved": c.handoff_resolved,
        "caller_name": c.caller_name,
        "caller_phone": c.caller_phone,
        "lead_enquiry_id": str(c.lead_enquiry_id) if c.lead_enquiry_id else None,
        "started_at": c.started_at.isoformat(),
        "ended_at": c.ended_at.isoformat() if c.ended_at else None,
        "last_message": (c.transcript[-2]["text"] if len(c.transcript) >= 2 else None),
    }


def _sessionmaker(request: Request):
    return request.app.state.sessionmaker


@router.get("/admin/overview", summary="Numbers for the sales dashboard")
async def overview(request: Request, _: AgentOrAdmin):
    async with _sessionmaker(request)() as s:
        calls = (await s.execute(select(func.count()).select_from(AgentCall))).scalar_one()
        leads = (await s.execute(select(func.count()).where(AgentCall.lead_enquiry_id.is_not(None)))).scalar_one()
        queue = (
            await s.execute(select(func.count()).where(AgentCall.handoff, ~AgentCall.handoff_resolved))
        ).scalar_one()
        gaps = (await s.execute(select(func.count()).where(~KnowledgeGap.resolved))).scalar_one()
        voice = (await s.execute(select(func.count()).where(AgentCall.channel == "VOICE"))).scalar_one()
    return {"calls": calls, "voice_calls": voice, "leads": leads, "human_queue": queue, "open_gaps": gaps}


@router.get("/admin/calls", summary="Call log")
async def calls(
    request: Request,
    _: AgentOrAdmin,
    queue: Annotated[bool, Query(description="Only calls waiting for a human")] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    stmt = select(AgentCall).order_by(AgentCall.started_at.desc()).limit(limit)
    if queue:
        stmt = stmt.where(AgentCall.handoff, ~AgentCall.handoff_resolved)
    async with _sessionmaker(request)() as s:
        return [_call_row(c) for c in (await s.execute(stmt)).scalars()]


@router.get("/admin/calls/{call_id}", summary="One call with its transcript")
async def call_detail(call_id: uuid.UUID, request: Request, _: AgentOrAdmin):
    async with _sessionmaker(request)() as s:
        call = await s.get(AgentCall, call_id)
        if call is None:
            raise NotFoundError("Call not found")
        gaps = (await s.execute(select(KnowledgeGap).where(KnowledgeGap.call_id == call_id))).scalars().all()
        return {
            **_call_row(call),
            "transcript": call.transcript,
            "gaps": [{"id": str(g.id), "question": g.question, "reason": g.reason} for g in gaps],
        }


@router.post("/admin/calls/{call_id}/resolve", status_code=204, summary="A human has followed up")
async def resolve_call(call_id: uuid.UUID, request: Request, _: AgentOrAdmin):
    async with _sessionmaker(request)() as s, s.begin():
        call = await s.get(AgentCall, call_id)
        if call is None:
            raise NotFoundError("Call not found")
        call.handoff_resolved = True


@router.get("/admin/gaps", summary="Questions Maya could not answer")
async def gaps(request: Request, _: AgentOrAdmin, resolved: bool = False):
    stmt = (
        select(KnowledgeGap)
        .where(KnowledgeGap.resolved == resolved)
        .order_by(KnowledgeGap.created_at.desc())
        .limit(100)
    )
    async with _sessionmaker(request)() as s:
        return [
            {
                "id": str(g.id),
                "call_id": str(g.call_id) if g.call_id else None,
                "question": g.question,
                "reason": g.reason,
                "created_at": g.created_at.isoformat(),
            }
            for g in (await s.execute(stmt)).scalars()
        ]


@router.post("/admin/gaps/{gap_id}/resolve", status_code=204, summary="Mark a gap as answered")
async def resolve_gap(gap_id: uuid.UUID, request: Request, _: AgentOrAdmin):
    async with _sessionmaker(request)() as s, s.begin():
        gap = await s.get(KnowledgeGap, gap_id)
        if gap is None:
            raise NotFoundError("Gap not found")
        gap.resolved = True
