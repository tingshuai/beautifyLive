from __future__ import annotations

import asyncio
import json
import os
import platform
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator


ROOT = Path(__file__).resolve().parent.parent


def load_local_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip("\"'")
        if key and key.replace("_", "").isalnum():
            os.environ.setdefault(key, value)


load_local_env()
DATA_DIR = Path(os.getenv("DATA_DIR") or ROOT / "data").expanduser().resolve()
DB_PATH = DATA_DIR / "livestream.sqlite3"
WEB_DIR = ROOT / "web"
DATA_DIR.mkdir(parents=True, exist_ok=True)

@asynccontextmanager
async def app_lifespan(_app):
    runner = asyncio.create_task(_operations_loop())
    try:
        yield
    finally:
        runner.cancel()
        try:
            await runner
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AI Virtual Livestream Control", version="0.1.0", lifespan=app_lifespan)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")

ACTION_CATALOG = {
    "idle": {"label": "自然待机", "type": "idle", "duration_sec": 0, "priority": 0, "interruptible": True, "enter_sec": 1.2, "exit_sec": 1.2, "gift": None, "asset": None},
    "wave": {"label": "挥手欢迎", "type": "gesture", "duration_sec": 3, "priority": 3, "interruptible": True, "enter_sec": 0.4, "exit_sec": 0.5, "gift": "follow", "asset": None},
    "smile": {"label": "微笑", "type": "expression", "duration_sec": 3, "priority": 2, "interruptible": True, "enter_sec": 0.3, "exit_sec": 0.5, "gift": None, "asset": None},
    "shy": {"label": "害羞", "type": "expression", "duration_sec": 3, "priority": 2, "interruptible": True, "enter_sec": 0.4, "exit_sec": 0.5, "gift": None, "asset": None},
    "surprised": {"label": "惊讶", "type": "expression", "duration_sec": 2, "priority": 3, "interruptible": True, "enter_sec": 0.2, "exit_sec": 0.4, "gift": None, "asset": None},
    "heart": {"label": "比心", "type": "gesture", "duration_sec": 4, "priority": 4, "interruptible": True, "enter_sec": 0.5, "exit_sec": 0.6, "gift": "heart", "asset": None},
    "nod": {"label": "点头", "type": "gesture", "duration_sec": 2, "priority": 2, "interruptible": True, "enter_sec": 0.3, "exit_sec": 0.4, "gift": None, "asset": None},
    "shake": {"label": "摇头", "type": "gesture", "duration_sec": 2, "priority": 2, "interruptible": True, "enter_sec": 0.3, "exit_sec": 0.4, "gift": None, "asset": None},
    "dance_a": {"label": "舞蹈 A", "type": "dance", "duration_sec": 20, "priority": 5, "interruptible": False, "enter_sec": 1, "exit_sec": 1.2, "gift": "dance", "asset": None},
    "dance_b": {"label": "舞蹈 B", "type": "dance", "duration_sec": 20, "priority": 5, "interruptible": False, "enter_sec": 1, "exit_sec": 1.2, "gift": None, "asset": None},
}

state = {"running": False, "paused": False, "emergency_stopped": False, "current_action": "idle", "current_action_priority": 0, "current_action_interruptible": True, "action_until": None, "last_event_at": None, "viewer_count": None, "renderer": "disconnected", "speech": "disconnected", "stream": "disconnected"}
state_lock = threading.RLock()
youtube_poller = None
autonomous_topic_busy = threading.Lock()
output_preview_queue: list[dict[str, Any]] = []
output_preview_latest_id = 0


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(connect_db()) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS fans (
                user_id TEXT PRIMARY KEY,
                nickname TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                interaction_count INTEGER NOT NULL DEFAULT 0,
                interests TEXT NOT NULL DEFAULT '[]',
                summary TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS event_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE,
                created_at TEXT NOT NULL,
                kind TEXT NOT NULL,
                user_id TEXT,
                nickname TEXT,
                content TEXT NOT NULL,
                simulated INTEGER NOT NULL,
                decision TEXT
            );
            CREATE TABLE IF NOT EXISTS behavior_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                action TEXT NOT NULL,
                source TEXT NOT NULL,
                detail TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ai_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                model TEXT NOT NULL,
                request_id TEXT,
                input_tokens INTEGER,
                output_tokens INTEGER
            );
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS gift_rules (
                gift_name TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS action_cooldowns (
                user_id TEXT NOT NULL,
                event_kind TEXT NOT NULL,
                action TEXT NOT NULL,
                last_at REAL NOT NULL,
                PRIMARY KEY(user_id,event_kind,action)
            );
        """)
        event_columns = {row["name"] for row in db.execute("PRAGMA table_info(event_log)")}
        if "event_id" not in event_columns:
            db.execute("ALTER TABLE event_log ADD COLUMN event_id TEXT")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS event_log_event_id_unique ON event_log(event_id)")
        db.commit()


init_db()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EventInput(BaseModel):
    event_id: str | None = Field(default=None, max_length=128)
    kind: Literal["chat", "gift", "follow", "viewer_count"]
    user_id: str | None = Field(default=None, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)
    content: str = Field(default="", max_length=500)
    simulated: bool
    viewer_count: int | None = Field(default=None, ge=0, le=10_000_000)

    @field_validator("user_id", "nickname", "content")
    @classmethod
    def strip_values(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class ActionInput(BaseModel):
    action: str
    source: Literal["operator"] = "operator"
    priority: int | None = Field(default=None, ge=0, le=5)


class FanMemoryUpdate(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=20)
    summary: str = Field(default="", max_length=500)

    @field_validator("interests")
    @classmethod
    def clean_interests(cls, values: list[str]) -> list[str]:
        return [value.strip()[:80] for value in values if value.strip()][:20]


class HostProfileInput(BaseModel):
    display_name: str = Field(default="", max_length=64)
    persona: str = Field(default="", max_length=4000)
    voice_provider: Literal["unconfigured", "openai_realtime", "open_source", "windows_sapi"] = "unconfigured"
    voice_id: str = Field(default="", max_length=128)

    @field_validator("display_name", "persona", "voice_id")
    @classmethod
    def trim_profile_values(cls, value: str) -> str:
        return value.strip()


class GiftRulesInput(BaseModel):
    mappings: dict[str, str] = Field(max_length=100)

    @field_validator("mappings")
    @classmethod
    def clean_gift_names(cls, values: dict[str, str]) -> dict[str, str]:
        return {name.strip()[:80]: action for name, action in values.items() if name.strip()}


class PrivacySettingsInput(BaseModel):
    retention_days: int = Field(default=0, ge=0, le=3650)


class OperationsSettingsInput(BaseModel):
    autonomous_topics_enabled: bool = False
    idle_after_seconds: int = Field(default=120, ge=30, le=3600)
    topic_cooldown_seconds: int = Field(default=300, ge=60, le=7200)


class SpeechPreviewInput(BaseModel):
    text: str = Field(min_length=1, max_length=240)

    @field_validator("text")
    @classmethod
    def trim_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Speech text cannot be blank")
        return value


class OutputPreviewInput(BaseModel):
    filename: str = Field(pattern=r"^[0-9a-f]{32}\.wav$")


class OBSRecordingInput(BaseModel):
    action: Literal["start", "pause", "resume", "stop"]


def add_behavior(action: str, source: str, detail: str, priority: int | None = None, interruptible: bool | None = None, cooldown: tuple[str, str, int] | None = None) -> dict:
    requested_priority = ACTION_CATALOG[action]["priority"] if priority is None else max(0, min(5, priority))
    requested_interruptible = ACTION_CATALOG[action]["interruptible"] if interruptible is None else interruptible
    with state_lock:
        if state["emergency_stopped"] and action != "idle":
            return {"accepted": False, "action": action, "source": source, "detail": "emergency stop is active", "current_action": "idle"}
        current_action = state["current_action"]
        action_until = state["action_until"]
        active = current_action != "idle" and (action_until is None or action_until > time.time())
        if active and requested_priority < state["current_action_priority"]:
            return {"accepted": False, "action": action, "source": source, "detail": "deferred by higher-priority action", "current_action": current_action}
        if active and not state["current_action_interruptible"] and requested_priority <= state["current_action_priority"]:
            return {"accepted": False, "action": action, "source": source, "detail": "blocked by non-interruptible action", "current_action": current_action}
        if cooldown:
            user_id, event_kind, cooldown_sec = cooldown
            now = time.time()
            with closing(connect_db()) as db:
                row = db.execute("SELECT last_at FROM action_cooldowns WHERE user_id=? AND event_kind=? AND action=?", (user_id, event_kind, action)).fetchone()
                if row and now - row["last_at"] < cooldown_sec:
                    remaining = int(cooldown_sec - (now - row["last_at"])) + 1
                    return {"accepted": False, "action": action, "source": source, "detail": f"same-user {event_kind} action cooldown ({remaining}s remaining)", "current_action": current_action}
                db.execute("INSERT INTO action_cooldowns(user_id,event_kind,action,last_at) VALUES(?,?,?,?) ON CONFLICT(user_id,event_kind,action) DO UPDATE SET last_at=excluded.last_at", (user_id, event_kind, action, now))
                db.commit()
        duration = ACTION_CATALOG[action]["duration_sec"]
        action_until = time.time() + duration if duration else None
        with closing(connect_db()) as db:
            db.execute("INSERT INTO behavior_log(created_at,action,source,detail) VALUES(?,?,?,?)", (now_iso(), action, source, detail[:500]))
            db.commit()
        state.update(current_action=action, current_action_priority=requested_priority, current_action_interruptible=requested_interruptible, action_until=action_until)
        return {"accepted": True, "action": action, "source": source, "priority": requested_priority, "interruptible": requested_interruptible, "detail": detail, "at": now_iso()}


def expire_action() -> None:
    with state_lock:
        if state["current_action"] != "idle" and state["action_until"] is not None and state["action_until"] <= time.time():
            state.update(current_action="idle", current_action_priority=0, current_action_interruptible=True, action_until=None)


def _read_cpu_times() -> tuple[int, int] | None:
    if platform.system() == "Windows":
        import ctypes

        class FileTime(ctypes.Structure):
            _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

        idle, kernel, user = FileTime(), FileTime(), FileTime()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        total = lambda item: (item.high << 32) | item.low
        return total(kernel) + total(user), total(idle)
    try:
        fields = Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:]
        values = [int(value) for value in fields]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return sum(values), idle
    except (OSError, ValueError, IndexError):
        return None


def _read_memory() -> tuple[int, int] | None:
    if platform.system() == "Windows":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_uint32), ("memory_load", ctypes.c_uint32),
                ("total_phys", ctypes.c_uint64), ("avail_phys", ctypes.c_uint64),
                ("total_page_file", ctypes.c_uint64), ("avail_page_file", ctypes.c_uint64),
                ("total_virtual", ctypes.c_uint64), ("avail_virtual", ctypes.c_uint64),
                ("avail_extended_virtual", ctypes.c_uint64),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return int(status.total_phys), int(status.avail_phys)
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, value, *_ = line.replace(":", "").split()
            values[key] = int(value) * 1024
        return values["MemTotal"], values["MemAvailable"]
    except (OSError, ValueError, KeyError):
        return None


def collect_metrics() -> dict:
    before = _read_cpu_times()
    time.sleep(0.12)
    after = _read_cpu_times()
    cpu_percent = None
    if before and after:
        total_delta = after[0] - before[0]
        idle_delta = after[1] - before[1]
        if total_delta > 0:
            cpu_percent = round(max(0.0, min(100.0, (total_delta - idle_delta) * 100 / total_delta)), 1)
    memory = _read_memory()
    total, available = memory if memory else (None, None)
    return {
        "cpu_percent": cpu_percent,
        "memory_total_bytes": total,
        "memory_available_bytes": available,
        "memory_used_percent": round((total - available) * 100 / total, 1) if total else None,
        "gpu_status": "renderer_disconnected",
        "gpu_name": None,
        "gpu_memory_total_bytes": None,
        "gpu_memory_used_bytes": None,
    }


def event_decision(ev: EventInput) -> dict:
    action = None
    reason = "logged; no speech engine or model is connected"
    if ev.kind == "gift":
        content = ev.content.casefold()
        with closing(connect_db()) as db:
            custom = db.execute("SELECT action FROM gift_rules WHERE gift_name=? COLLATE NOCASE", (ev.content.strip(),)).fetchone()
        if custom and custom["action"] in ACTION_CATALOG:
            action = custom["action"]
        elif any(word in content for word in ("舞蹈", "dance", "火箭", "嘉年华")):
            action = "dance_a"
        elif any(word in content for word in ("爱心", "玫瑰", "heart")):
            action = "heart"
        elif content:
            action = "smile"
        reason = "deterministic local gift rule; simulated event" if ev.simulated else "deterministic local gift rule"
    elif ev.kind == "follow":
        action, reason = "wave", "follow acknowledgement rule; no generated speech"
    elif ev.kind == "chat":
        reason = "chat recorded; LLM and TTS are not connected"
    if action:
        cooldown_sec = 180 if ev.kind == "follow" else 5 if ev.kind == "gift" else 0
        cooldown = (ev.user_id, ev.kind, cooldown_sec) if ev.user_id and cooldown_sec else None
        scheduled = add_behavior(action, "gift_rule" if ev.kind == "gift" else "event_rule", reason, cooldown=cooldown)
        if not scheduled["accepted"]:
            reason = scheduled["detail"]
            action = None
    return {"action": action, "speech": None, "reason": reason}


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/output")
def audio_output_page():
    return FileResponse(WEB_DIR / "output.html")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "local-control-plane", "at": now_iso()}


@app.get("/api/metrics")
def metrics():
    return collect_metrics()


@app.get("/api/obs/status")
def obs_status():
    url = os.getenv("OBS_WEBSOCKET_URL", "").strip()
    if not url:
        return {"state": "not_configured", "streaming": False, "recording": False}
    from .obs import OBSUnavailable, OBSWebSocketAdapter

    try:
        return OBSWebSocketAdapter(url, os.getenv("OBS_WEBSOCKET_PASSWORD", "")).status()
    except OBSUnavailable:
        return {"state": "unreachable", "streaming": False, "recording": False}


@app.post("/api/obs/recording")
def obs_recording_control(payload: OBSRecordingInput):
    url = os.getenv("OBS_WEBSOCKET_URL", "").strip()
    if not url:
        raise HTTPException(status_code=409, detail="OBS WebSocket is not configured")
    from .obs import OBSUnavailable, OBSWebSocketAdapter

    try:
        return OBSWebSocketAdapter(url, os.getenv("OBS_WEBSOCKET_PASSWORD", "")).control_recording(payload.action)
    except OBSUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/platforms/youtube/status")
def youtube_status():
    configured = bool(os.getenv("YOUTUBE_API_KEY", "").strip() and os.getenv("YOUTUBE_LIVE_CHAT_ID", "").strip())
    if youtube_poller is None:
        return {"configured": configured, "state": "stopped" if configured else "not_configured", "active": False, "error": None}
    return {"configured": configured, **youtube_poller.status()}


@app.post("/api/platforms/youtube/start")
async def youtube_start():
    global youtube_poller
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    live_chat_id = os.getenv("YOUTUBE_LIVE_CHAT_ID", "").strip()
    if not api_key or not live_chat_id:
        raise HTTPException(409, "YOUTUBE_API_KEY and YOUTUBE_LIVE_CHAT_ID must be configured in the server environment")
    with state_lock:
        if not state["running"] or state["paused"] or state["emergency_stopped"]:
            raise HTTPException(409, "Start an active local session before connecting YouTube Live Chat")
    from .platforms.youtube import YouTubeAPIError, YouTubeLiveChatClient, YouTubeLiveChatPoller

    if youtube_poller and youtube_poller.status()["active"]:
        return {"configured": True, **youtube_poller.status()}
    poller = YouTubeLiveChatPoller(YouTubeLiveChatClient(api_key, live_chat_id))

    def should_continue() -> bool:
        with state_lock:
            return state["running"] and not state["paused"] and not state["emergency_stopped"]

    async def on_message(message: dict) -> None:
        await _ingest_event(EventInput(**message, simulated=False), registered_adapter=True)

    try:
        result = await poller.start(on_message, should_continue)
    except YouTubeAPIError as exc:
        raise HTTPException(503, str(exc)) from exc
    youtube_poller = poller
    return {"configured": True, **result}


@app.post("/api/platforms/youtube/stop")
async def youtube_stop():
    if youtube_poller is None:
        return {"configured": bool(os.getenv("YOUTUBE_API_KEY", "").strip() and os.getenv("YOUTUBE_LIVE_CHAT_ID", "").strip()), "state": "stopped", "active": False, "error": None}
    return {"configured": True, **await youtube_poller.stop()}


@app.get("/api/status")
def get_status():
    expire_action()
    purge_expired_memory()
    with closing(connect_db()) as db:
        fans = db.execute("SELECT COUNT(*) n FROM fans").fetchone()["n"]
        events = db.execute("SELECT COUNT(*) n FROM event_log").fetchone()["n"]
        usage = db.execute("SELECT COALESCE(SUM(input_tokens),0) input, COALESCE(SUM(output_tokens),0) output, COUNT(*) calls FROM ai_usage").fetchone()
    llm_configured = bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_DECISION_MODEL"))
    voice_profile = get_profile()
    voice_provider = voice_profile.get("voice_provider", "unconfigured")
    speech_configured = voice_provider == "windows_sapi" or (voice_provider == "openai_realtime" and bool(os.getenv("OPENAI_API_KEY")))
    with state_lock:
        current_state = dict(state)
    return {**current_state, "speech_provider": voice_provider, "speech_configured": speech_configured, "fans_remembered": fans, "events_recorded": events, "llm": "configured_unverified" if llm_configured else "not_configured", "ai_usage": dict(usage), "voice_disclosure": "AI-generated voice when connected", "ai_disclosure": "This is an AI virtual host.", "data_dir": str(DATA_DIR)}


@app.get("/api/actions/catalog")
def catalog():
    return {"actions": ACTION_CATALOG, "renderer_connected": False}


@app.get("/api/settings/profile")
def get_profile():
    with closing(connect_db()) as db:
        row = db.execute("SELECT value FROM app_settings WHERE key='host_profile'").fetchone()
    return json.loads(row["value"]) if row else {"display_name": "", "persona": "", "voice_provider": "unconfigured", "voice_id": ""}


@app.post("/api/speech/preview")
def speech_preview(request: SpeechPreviewInput):
    profile = get_profile()
    from .speech import SpeechUnavailable, synthesize_openai_realtime, synthesize_windows_sapi

    try:
        if profile.get("voice_provider") == "windows_sapi":
            filename = synthesize_windows_sapi(request.text, profile.get("voice_id", ""))
        elif profile.get("voice_provider") == "openai_realtime":
            filename = synthesize_openai_realtime(request.text, profile.get("voice_id", ""))
        else:
            raise HTTPException(409, "Select an available speech provider first")
    except SpeechUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    with state_lock:
        state["speech"] = "ready"
    return {"audio_url": f"/api/audio/{filename}", "provider": profile["voice_provider"], "format": "wav", "text": request.text}


@app.get("/api/audio/{filename}")
def get_audio(filename: str):
    if len(filename) != 36 or not filename.endswith(".wav") or any(char not in "0123456789abcdef-" for char in filename[:-4]):
        raise HTTPException(404, "Audio file not found")
    from .speech import AUDIO_DIR

    path = AUDIO_DIR / filename
    if not path.is_file():
        raise HTTPException(404, "Audio file not found")
    return FileResponse(path, media_type="audio/wav", headers={"Content-Disposition": "inline"})


@app.get("/api/output/audio")
def output_audio(after_id: int = 0, limit: int = 50, include_simulated: bool = False):
    """Queue generated speech for a local OBS browser source; never exposes event text."""
    after_id = max(0, after_id)
    limit = max(1, min(limit, 100))
    with state_lock:
        accepting = state["running"] and not state["paused"] and not state["emergency_stopped"]
    with closing(connect_db()) as db:
        if not accepting:
            latest = db.execute("SELECT COALESCE(MAX(id), 0) AS latest FROM event_log").fetchone()["latest"]
            return {"accepting": False, "next_after_id": latest, "items": []}
        rows = db.execute(
            "SELECT id,simulated,decision FROM event_log WHERE id>? ORDER BY id ASC LIMIT ?",
            (after_id, limit),
        ).fetchall()
    from .speech import AUDIO_DIR

    items = []
    for row in rows:
        if row["simulated"] and not include_simulated:
            continue
        try:
            decision = json.loads(row["decision"])
        except (TypeError, json.JSONDecodeError):
            continue
        audio_url = decision.get("audio_url")
        if not isinstance(audio_url, str) or not audio_url.startswith("/api/audio/"):
            continue
        filename = audio_url.removeprefix("/api/audio/")
        if len(filename) != 36 or not filename.endswith(".wav") or any(char not in "0123456789abcdef-" for char in filename[:-4]):
            continue
        if (AUDIO_DIR / filename).is_file():
            items.append({"id": row["id"], "audio_url": audio_url})
    return {"accepting": True, "next_after_id": rows[-1]["id"] if rows else after_id, "items": items}


@app.post("/api/output/preview")
def queue_speech_preview(request: OutputPreviewInput):
    """Queue a clearly identified local voice preview without fabricating a viewer event."""
    from .speech import AUDIO_DIR

    if not (AUDIO_DIR / request.filename).is_file():
        raise HTTPException(404, "Audio preview not found")
    with state_lock:
        if not state["running"] or state["paused"] or state["emergency_stopped"]:
            raise HTTPException(409, "Start an active local session before sending a voice preview to OBS")
        global output_preview_latest_id
        output_preview_latest_id += 1
        item = {"id": output_preview_latest_id, "audio_url": f"/api/audio/{request.filename}", "preview": True}
        output_preview_queue.append(item)
        del output_preview_queue[:-50]
        return {"queued": True, "preview_id": item["id"], "audio_url": item["audio_url"]}


@app.get("/api/output/previews")
def output_previews(after_id: int = 0, limit: int = 50):
    after_id = max(0, after_id)
    limit = max(1, min(limit, 100))
    with state_lock:
        accepting = state["running"] and not state["paused"] and not state["emergency_stopped"]
        latest = output_preview_latest_id
        if not accepting:
            return {"accepting": False, "next_after_id": latest, "items": []}
        items = [item.copy() for item in output_preview_queue if item["id"] > after_id][:limit]
    return {"accepting": True, "next_after_id": items[-1]["id"] if items else after_id, "items": items}


@app.get("/api/output/cursor")
def output_audio_cursor():
    with closing(connect_db()) as db:
        latest = db.execute("SELECT COALESCE(MAX(id), 0) AS latest FROM event_log").fetchone()["latest"]
    with state_lock:
        preview_latest = output_preview_latest_id
    return {"after_id": latest, "preview_after_id": preview_latest}


def read_privacy_settings() -> dict:
    with closing(connect_db()) as db:
        row = db.execute("SELECT value FROM app_settings WHERE key='privacy_settings'").fetchone()
    return json.loads(row["value"]) if row else {"retention_days": 0}


def read_operations_settings() -> dict:
    with closing(connect_db()) as db:
        row = db.execute("SELECT value FROM app_settings WHERE key='operations_settings'").fetchone()
    return OperationsSettingsInput.model_validate_json(row["value"]).model_dump() if row else OperationsSettingsInput().model_dump()


async def run_autonomous_operation_tick() -> dict:
    settings = read_operations_settings()
    if not settings["autonomous_topics_enabled"]:
        return {"created": False, "reason": "disabled"}
    if not os.getenv("OPENAI_API_KEY", "").strip() or not os.getenv("OPENAI_DECISION_MODEL", "").strip():
        return {"created": False, "reason": "decision credentials are not configured"}
    profile = get_profile()
    voice_provider = profile.get("voice_provider")
    voice_ready = (voice_provider == "windows_sapi" and platform.system() == "Windows") or (voice_provider == "openai_realtime" and bool(os.getenv("OPENAI_API_KEY", "").strip()))
    if not voice_ready:
        return {"created": False, "reason": "a working speech provider is not configured"}
    if not autonomous_topic_busy.acquire(blocking=False):
        return {"created": False, "reason": "a topic decision is already in progress"}

    try:
        with state_lock:
            if not state["running"] or state["paused"] or state["emergency_stopped"]:
                return {"created": False, "reason": "session is not accepting autonomous speech"}
            idle_since = state.get("last_event_at")
        if not idle_since:
            return {"created": False, "reason": "session idle timer has not started"}
        now = time.time()
        idle_age = now - datetime.fromisoformat(idle_since).timestamp()
        if idle_age < settings["idle_after_seconds"]:
            return {"created": False, "reason": "room has not been quiet long enough"}

        with closing(connect_db()) as db:
            recent_rows = db.execute("SELECT created_at,content FROM event_log WHERE kind='host_topic' ORDER BY id DESC LIMIT 5").fetchall()
        if recent_rows:
            last_topic_at = datetime.fromisoformat(recent_rows[0]["created_at"]).timestamp()
            if now - last_topic_at < settings["topic_cooldown_seconds"]:
                return {"created": False, "reason": "autonomous topic cooldown is active"}

        from .decision_engine import decide

        model_decision, usage_data = await decide({
            "kind": "host_topic",
            "content": "",
            "nickname": "AI 主播",
            "current_action": state["current_action"],
            "viewer_count": state["viewer_count"],
            "recent_topics": [row["content"] for row in reversed(recent_rows)],
        }, None, profile)
        with closing(connect_db()) as db:
            db.execute("INSERT INTO ai_usage(created_at,model,request_id,input_tokens,output_tokens) VALUES(?,?,?,?,?)", (now_iso(), usage_data["model"], usage_data["request_id"], usage_data["input_tokens"], usage_data["output_tokens"]))
            db.commit()
        if not model_decision.speech.strip():
            return {"created": False, "reason": "decision contained no speech"}
        if model_decision.action not in ("idle", "smile", "nod", "wave"):
            model_decision = model_decision.model_copy(update={"action": "idle", "priority": 0, "interruptible": True})

        with state_lock:
            session_still_idle = state["running"] and not state["paused"] and not state["emergency_stopped"] and state.get("last_event_at") == idle_since
        if not session_still_idle:
            return {"created": False, "reason": "audience activity resumed during topic generation"}

        from .speech import AUDIO_DIR, SpeechUnavailable, synthesize_openai_realtime, synthesize_windows_sapi

        try:
            synthesize = synthesize_windows_sapi if voice_provider == "windows_sapi" else synthesize_openai_realtime
            audio_filename = await asyncio.to_thread(synthesize, model_decision.speech, profile.get("voice_id", ""))
        except SpeechUnavailable as exc:
            return {"created": False, "reason": f"speech synthesis failed: {exc}"}

        audio_url = f"/api/audio/{audio_filename}"
        created = now_iso()
        event_id = f"host-topic:{uuid.uuid4().hex}"
        decision = {**model_decision.model_dump(), "audio_url": audio_url, "reason": "autonomous topic after configured quiet period; renderer disconnected"}
        with state_lock:
            session_still_idle = state["running"] and not state["paused"] and not state["emergency_stopped"] and state.get("last_event_at") == idle_since
            if not session_still_idle:
                action_result = None
            else:
                action_result = add_behavior(model_decision.action, "autonomous_topic", "AI opened a quiet-room topic", model_decision.priority, model_decision.interruptible)
                if not action_result["accepted"]:
                    decision.update(action=None, reason=f"topic spoken; action omitted: {action_result['detail']}")
                with closing(connect_db()) as db:
                    db.execute("INSERT INTO event_log(event_id,created_at,kind,user_id,nickname,content,simulated,decision) VALUES(?,?,?,?,?,?,?,?)", (event_id, created, "host_topic", None, profile.get("display_name") or "AI 虚拟主播", model_decision.speech, 0, json.dumps(decision, ensure_ascii=False)))
                    db.commit()
                state["last_event_at"] = created
                state["speech"] = "ready"
        if not session_still_idle:
            try:
                (AUDIO_DIR / audio_filename).unlink(missing_ok=True)
            except OSError:
                pass
            return {"created": False, "reason": "audience activity resumed during speech synthesis"}
        return {"created": True, "event_id": event_id, "speech": model_decision.speech, "audio_url": audio_url}
    finally:
        autonomous_topic_busy.release()


async def _operations_loop() -> None:
    while True:
        await asyncio.sleep(2)
        try:
            await run_autonomous_operation_tick()
        except Exception:
            # Never let the background task terminate or expose provider details in operator status.
            continue


def purge_expired_memory(force: bool = False) -> dict:
    retention_days = read_privacy_settings()["retention_days"]
    if retention_days == 0:
        return {"deleted_fans": 0, "deleted_events": 0, "retention_disabled": True}
    with closing(connect_db()) as db:
        last = db.execute("SELECT value FROM app_settings WHERE key='retention_last_run'").fetchone()
        last_run = float(json.loads(last["value"])) if last else 0
        now = time.time()
        if not force and now - last_run < 24 * 60 * 60:
            return {"deleted_fans": 0, "deleted_events": 0, "retention_disabled": False, "skipped": "already checked in the last 24 hours"}
        cutoff = datetime.fromtimestamp(now - retention_days * 86400, timezone.utc).isoformat(timespec="seconds")
        events_deleted = db.execute("DELETE FROM event_log WHERE created_at < ?", (cutoff,)).rowcount
        fans_deleted = db.execute("DELETE FROM fans WHERE last_seen < ?", (cutoff,)).rowcount
        db.execute("DELETE FROM action_cooldowns WHERE last_at < ?", (now - retention_days * 86400,))
        db.execute("INSERT INTO app_settings(key,value,updated_at) VALUES('retention_last_run',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (json.dumps(now), now_iso()))
        db.commit()
    return {"deleted_fans": fans_deleted, "deleted_events": events_deleted, "retention_disabled": False, "cutoff": cutoff}


@app.put("/api/settings/profile")
def save_profile(profile: HostProfileInput):
    payload = profile.model_dump()
    with closing(connect_db()) as db:
        db.execute("INSERT INTO app_settings(key,value,updated_at) VALUES('host_profile',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (json.dumps(payload, ensure_ascii=False), now_iso()))
        db.commit()
    with state_lock:
        ready_to_configure = profile.voice_provider == "windows_sapi" or (profile.voice_provider == "openai_realtime" and bool(os.getenv("OPENAI_API_KEY")))
        state["speech"] = "configured" if ready_to_configure else "disconnected"
    return payload


@app.get("/api/settings/gifts")
def get_gift_rules():
    with closing(connect_db()) as db:
        rows = db.execute("SELECT gift_name,action FROM gift_rules ORDER BY gift_name COLLATE NOCASE").fetchall()
    return {"mappings": {row["gift_name"]: row["action"] for row in rows}}


@app.put("/api/settings/gifts")
def save_gift_rules(rules: GiftRulesInput):
    invalid = sorted({action for action in rules.mappings.values() if action not in ACTION_CATALOG})
    if invalid:
        raise HTTPException(422, f"Unknown action IDs: {', '.join(invalid)}")
    with closing(connect_db()) as db:
        db.execute("DELETE FROM gift_rules")
        db.executemany("INSERT INTO gift_rules(gift_name,action,updated_at) VALUES(?,?,?)", [(name, action, now_iso()) for name, action in rules.mappings.items()])
        db.commit()
    return get_gift_rules()


@app.get("/api/settings/privacy")
def get_privacy():
    return read_privacy_settings()


@app.put("/api/settings/privacy")
def save_privacy(settings: PrivacySettingsInput):
    with closing(connect_db()) as db:
        db.execute("INSERT INTO app_settings(key,value,updated_at) VALUES('privacy_settings',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (json.dumps(settings.model_dump()), now_iso()))
        db.commit()
    return settings.model_dump()


@app.get("/api/settings/operations")
def get_operations():
    return read_operations_settings()


@app.put("/api/settings/operations")
def save_operations(settings: OperationsSettingsInput):
    payload = settings.model_dump()
    with closing(connect_db()) as db:
        db.execute("INSERT INTO app_settings(key,value,updated_at) VALUES('operations_settings',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (json.dumps(payload), now_iso()))
        db.commit()
    return payload


@app.get("/api/operations/status")
def operations_status():
    settings = read_operations_settings()
    profile = get_profile()
    with state_lock:
        running = state["running"] and not state["paused"] and not state["emergency_stopped"]
        last_event = state.get("last_event_at")
    voice_provider = profile.get("voice_provider")
    voice_ready = (voice_provider == "windows_sapi" and platform.system() == "Windows") or (voice_provider == "openai_realtime" and bool(os.getenv("OPENAI_API_KEY", "").strip()))
    decision_ready = bool(os.getenv("OPENAI_API_KEY", "").strip() and os.getenv("OPENAI_DECISION_MODEL", "").strip())
    quiet_for = max(0, int(time.time() - datetime.fromisoformat(last_event).timestamp())) if last_event else 0
    with closing(connect_db()) as db:
        latest_topic = db.execute("SELECT created_at FROM event_log WHERE kind='host_topic' ORDER BY id DESC LIMIT 1").fetchone()
    cooldown_remaining = max(0, int(settings["topic_cooldown_seconds"] - (time.time() - datetime.fromisoformat(latest_topic["created_at"]).timestamp()))) if latest_topic else 0
    if not settings["autonomous_topics_enabled"]:
        reason = "disabled"
    elif not running:
        reason = "session is not running"
    elif not decision_ready:
        reason = "decision credentials are not configured"
    elif not voice_ready:
        reason = "a working speech provider is not configured"
    elif quiet_for < settings["idle_after_seconds"]:
        reason = "waiting for the quiet period"
    elif cooldown_remaining:
        reason = "autonomous topic cooldown is active"
    else:
        reason = "ready to open a quiet-room topic"
    return {**settings, "session_running": running, "decision_ready": decision_ready, "voice_ready": voice_ready, "quiet_for_seconds": quiet_for, "cooldown_remaining_seconds": cooldown_remaining, "reason": reason}


@app.post("/api/maintenance/purge")
def run_retention_purge():
    return purge_expired_memory(force=True)


@app.get("/api/logs")
def logs(limit: int = 50):
    limit = max(1, min(limit, 200))
    with closing(connect_db()) as db:
        events = [dict(row) for row in db.execute("SELECT * FROM event_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
        behaviors = [dict(row) for row in db.execute("SELECT * FROM behavior_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
    return {"events": events, "behaviors": behaviors}


@app.get("/api/fans/{user_id}")
def get_fan(user_id: str):
    with closing(connect_db()) as db:
        row = db.execute("SELECT * FROM fans WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "No stored interaction for this user ID")
    result = dict(row)
    result["interests"] = json.loads(result["interests"])
    return result


@app.put("/api/fans/{user_id}/memory")
def update_fan_memory(user_id: str, update: FanMemoryUpdate):
    with closing(connect_db()) as db:
        cursor = db.execute("UPDATE fans SET interests=?,summary=? WHERE user_id=?", (json.dumps(update.interests, ensure_ascii=False), update.summary.strip(), user_id))
        db.commit()
    if cursor.rowcount == 0:
        raise HTTPException(404, "No stored interaction for this user ID")
    return get_fan(user_id)


@app.delete("/api/fans/{user_id}")
def forget_fan(user_id: str):
    with closing(connect_db()) as db:
        cursor = db.execute("DELETE FROM fans WHERE user_id=?", (user_id,))
        if cursor.rowcount:
            db.execute("DELETE FROM event_log WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM action_cooldowns WHERE user_id=?", (user_id,))
        db.commit()
    if cursor.rowcount == 0:
        raise HTTPException(404, "No stored interaction for this user ID")
    return {"forgotten": True, "user_id": user_id}


@app.post("/api/events")
async def ingest_event(ev: EventInput):
    return await _ingest_event(ev, registered_adapter=False)


async def _ingest_event(ev: EventInput, registered_adapter: bool) -> dict:
    with state_lock:
        if not state["running"] or state["paused"] or state["emergency_stopped"]:
            raise HTTPException(409, "The session is not accepting events")
    if not ev.simulated and not registered_adapter:
        # Live platform sources must be registered adapters; clients cannot impersonate them.
        raise HTTPException(403, "Live events can only come from a registered platform adapter")
    if ev.kind != "viewer_count" and not ev.user_id:
        raise HTTPException(422, "user_id is required for audience events")
    created = now_iso()
    if ev.kind != "viewer_count":
        # Reset the quiet-room timer as soon as accepted audience activity arrives.
        with state_lock:
            state["last_event_at"] = created
    if ev.event_id:
        try:
            with closing(connect_db()) as db:
                db.execute("INSERT INTO event_log(event_id,created_at,kind,user_id,nickname,content,simulated,decision) VALUES(?,?,?,?,?,?,?,?)", (ev.event_id, now_iso(), ev.kind, ev.user_id, ev.nickname, ev.content, int(ev.simulated), "{}"))
                db.commit()
        except sqlite3.IntegrityError:
            with closing(connect_db()) as db:
                existing = db.execute("SELECT decision,created_at FROM event_log WHERE event_id=?", (ev.event_id,)).fetchone()
            prior_decision = json.loads(existing["decision"])
            return {"accepted": True, "duplicate": True, "simulated": ev.simulated, "decision": prior_decision, "speech_generated": bool(prior_decision.get("audio_url")), "original_at": existing["created_at"]}
    decision = event_decision(ev)
    if ev.kind == "chat" and (ev.simulated or registered_adapter) and os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_DECISION_MODEL"):
        try:
            from .decision_engine import decide
            with closing(connect_db()) as db:
                fan_row = db.execute("SELECT user_id,nickname,first_seen,last_seen,interaction_count,interests,summary FROM fans WHERE user_id=?", (ev.user_id,)).fetchone()
                if ev.event_id:
                    recent_rows = db.execute("SELECT kind,content,created_at FROM event_log WHERE user_id=? AND (event_id IS NULL OR event_id != ?) ORDER BY id DESC LIMIT 5", (ev.user_id, ev.event_id)).fetchall()
                else:
                    recent_rows = db.execute("SELECT kind,content,created_at FROM event_log WHERE user_id=? ORDER BY id DESC LIMIT 5", (ev.user_id,)).fetchall()
            fan_memory = None
            if fan_row:
                fan_memory = dict(fan_row)
                fan_memory["interests"] = json.loads(fan_memory["interests"])
                fan_memory["recent_interactions"] = [dict(row) for row in reversed(recent_rows)]
            profile = get_profile()
            model_decision, usage_data = await decide({
                "kind": ev.kind, "content": ev.content, "nickname": ev.nickname,
                "current_action": state["current_action"], "viewer_count": state["viewer_count"],
            }, fan_memory, profile)
            decision = {**model_decision.model_dump(), "reason": "OpenAI structured decision passed local validation; renderer disconnected"}
            with state_lock:
                emergency_active = state["emergency_stopped"]
            if emergency_active:
                decision.update(action=None, speech=None, reason="emergency stop became active before speech synthesis")
            elif profile.get("voice_provider") in ("windows_sapi", "openai_realtime"):
                from .speech import SpeechUnavailable, synthesize_openai_realtime, synthesize_windows_sapi

                try:
                    synthesize = synthesize_windows_sapi if profile["voice_provider"] == "windows_sapi" else synthesize_openai_realtime
                    audio_filename = await asyncio.to_thread(synthesize, model_decision.speech, profile.get("voice_id", ""))
                    decision["audio_url"] = f"/api/audio/{audio_filename}"
                    with state_lock:
                        state["speech"] = "ready"
                except SpeechUnavailable as exc:
                    decision["speech_error"] = str(exc)
            cooldown = (ev.user_id, "chat", 8) if ev.user_id else None
            scheduled = add_behavior(model_decision.action, "llm", f"emotion={model_decision.emotion}; priority={model_decision.priority}", model_decision.priority, model_decision.interruptible, cooldown)
            if not scheduled["accepted"]:
                decision["action"] = None
                decision["reason"] = scheduled["detail"]
            with closing(connect_db()) as db:
                db.execute("INSERT INTO ai_usage(created_at,model,request_id,input_tokens,output_tokens) VALUES(?,?,?,?,?)", (now_iso(), usage_data["model"], usage_data["request_id"], usage_data["input_tokens"], usage_data["output_tokens"]))
                db.commit()
        except Exception as exc:
            # Fail closed: don't execute unvalidated model output or fabricate a reply.
            from .decision_engine import DecisionUnavailable
            reason = str(exc) if isinstance(exc, DecisionUnavailable) else "decision request failed"
            decision = {"action": None, "speech": None, "reason": reason}
    if ev.kind == "viewer_count":
        state["viewer_count"] = ev.viewer_count
    with closing(connect_db()) as db:
        if ev.event_id:
            db.execute("UPDATE event_log SET decision=? WHERE event_id=?", (json.dumps(decision, ensure_ascii=False), ev.event_id))
        else:
            db.execute("INSERT INTO event_log(created_at,kind,user_id,nickname,content,simulated,decision) VALUES(?,?,?,?,?,?,?)", (created, ev.kind, ev.user_id, ev.nickname, ev.content, int(ev.simulated), json.dumps(decision, ensure_ascii=False)))
        if ev.user_id:
            db.execute("""INSERT INTO fans(user_id,nickname,first_seen,last_seen,interaction_count)
                VALUES(?,?,?,?,1) ON CONFLICT(user_id) DO UPDATE SET nickname=excluded.nickname,last_seen=excluded.last_seen,interaction_count=fans.interaction_count+1""", (ev.user_id, ev.nickname or ev.user_id, created, created))
        db.commit()
    return {"accepted": True, "simulated": ev.simulated, "decision": decision, "speech_generated": bool(decision.get("audio_url"))}


@app.post("/api/actions")
def trigger_action(req: ActionInput):
    if state["emergency_stopped"]:
        raise HTTPException(409, "Emergency stop is active")
    if req.action not in ACTION_CATALOG:
        raise HTTPException(422, "Action is not allowlisted")
    return add_behavior(req.action, req.source, "operator selected action intent; renderer disconnected", req.priority, True)


@app.post("/api/control/{command}")
async def control(command: str):
    disconnect_youtube = False
    with state_lock:
        if command == "start":
            state.update(running=True, paused=False, emergency_stopped=False, last_event_at=now_iso())
        elif command == "pause":
            if not state["running"]: raise HTTPException(409, "Session is not running")
            state["paused"] = True
            disconnect_youtube = True
        elif command == "resume":
            if not state["running"] or state["emergency_stopped"]: raise HTTPException(409, "Session cannot resume")
            state.update(paused=False, last_event_at=now_iso())
        elif command == "stop":
            state.update(running=False, paused=False, current_action="idle", current_action_priority=0, current_action_interruptible=True, action_until=None)
            disconnect_youtube = True
        elif command == "emergency-stop":
            state.update(running=False, paused=False, emergency_stopped=True, current_action="idle", current_action_priority=0, current_action_interruptible=True, action_until=None)
            add_behavior("idle", "operator", "emergency stop")
            disconnect_youtube = True
        else:
            raise HTTPException(404, "Unknown control command")
    if disconnect_youtube and youtube_poller is not None:
        await youtube_poller.stop()
    return get_status()


@app.get("/api/config")
def get_config():
    return {"host": os.getenv("HOST", "127.0.0.1"), "port": int(os.getenv("PORT", "8765")), "openai_configured": bool(os.getenv("OPENAI_API_KEY")), "renderer_url_configured": bool(os.getenv("AVATAR_RENDERER_URL")), "stream_output_configured": bool(os.getenv("STREAM_OUTPUT_URL")), "obs_websocket_configured": bool(os.getenv("OBS_WEBSOCKET_URL"))}
