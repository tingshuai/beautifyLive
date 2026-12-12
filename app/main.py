from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "livestream.sqlite3"
WEB_DIR = ROOT / "web"
DATA_DIR.mkdir(exist_ok=True)

app = FastAPI(title="AI Virtual Livestream Control", version="0.1.0")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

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

state = {"running": False, "paused": False, "emergency_stopped": False, "current_action": "idle", "last_event_at": None, "viewer_count": None, "renderer": "disconnected", "speech": "disconnected", "stream": "disconnected"}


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
        """)
        db.commit()


init_db()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EventInput(BaseModel):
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
    source: Literal["operator", "gift_rule"] = "operator"


def add_behavior(action: str, source: str, detail: str) -> dict:
    with closing(connect_db()) as db:
        db.execute("INSERT INTO behavior_log(created_at,action,source,detail) VALUES(?,?,?,?)", (now_iso(), action, source, detail[:500]))
        db.commit()
    state["current_action"] = action
    return {"action": action, "source": source, "detail": detail, "at": now_iso()}


def event_decision(ev: EventInput) -> dict:
    action = None
    reason = "logged; no speech engine or model is connected"
    if ev.kind == "gift":
        content = ev.content.casefold()
        if any(word in content for word in ("舞蹈", "dance", "火箭", "嘉年华")):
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
        add_behavior(action, "gift_rule" if ev.kind == "gift" else "operator", reason)
    return {"action": action, "speech": None, "reason": reason}


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "local-control-plane", "at": now_iso()}


@app.get("/api/status")
def get_status():
    with closing(connect_db()) as db:
        fans = db.execute("SELECT COUNT(*) n FROM fans").fetchone()["n"]
        events = db.execute("SELECT COUNT(*) n FROM event_log").fetchone()["n"]
    return {**state, "fans_remembered": fans, "events_recorded": events, "llm": "disconnected", "voice_disclosure": "AI-generated voice when connected", "ai_disclosure": "This is an AI virtual host.", "data_dir": str(DATA_DIR)}


@app.get("/api/actions/catalog")
def catalog():
    return {"actions": ACTION_CATALOG, "renderer_connected": False}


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


@app.post("/api/events")
def ingest_event(ev: EventInput):
    if not state["running"] or state["paused"] or state["emergency_stopped"]:
        raise HTTPException(409, "The session is not accepting events")
    if not ev.simulated:
        # Live platform sources must be registered adapters; clients cannot impersonate them.
        raise HTTPException(403, "Live events can only come from a registered platform adapter")
    if ev.kind != "viewer_count" and not ev.user_id:
        raise HTTPException(422, "user_id is required for audience events")
    created = now_iso()
    decision = event_decision(ev)
    state["last_event_at"] = created
    if ev.kind == "viewer_count":
        state["viewer_count"] = ev.viewer_count
    with closing(connect_db()) as db:
        db.execute("INSERT INTO event_log(created_at,kind,user_id,nickname,content,simulated,decision) VALUES(?,?,?,?,?,?,?)", (created, ev.kind, ev.user_id, ev.nickname, ev.content, int(ev.simulated), json.dumps(decision, ensure_ascii=False)))
        if ev.user_id:
            db.execute("""INSERT INTO fans(user_id,nickname,first_seen,last_seen,interaction_count)
                VALUES(?,?,?,?,1) ON CONFLICT(user_id) DO UPDATE SET nickname=excluded.nickname,last_seen=excluded.last_seen,interaction_count=fans.interaction_count+1""", (ev.user_id, ev.nickname or ev.user_id, created, created))
        db.commit()
    return {"accepted": True, "simulated": ev.simulated, "decision": decision, "speech_generated": False}


@app.post("/api/actions")
def trigger_action(req: ActionInput):
    if state["emergency_stopped"]:
        raise HTTPException(409, "Emergency stop is active")
    if req.action not in ACTION_CATALOG:
        raise HTTPException(422, "Action is not allowlisted")
    return add_behavior(req.action, req.source, "operator selected action; renderer disconnected")


@app.post("/api/control/{command}")
def control(command: str):
    if command == "start":
        state.update(running=True, paused=False, emergency_stopped=False)
    elif command == "pause":
        if not state["running"]: raise HTTPException(409, "Session is not running")
        state["paused"] = True
    elif command == "resume":
        if not state["running"] or state["emergency_stopped"]: raise HTTPException(409, "Session cannot resume")
        state["paused"] = False
    elif command == "stop":
        state.update(running=False, paused=False, current_action="idle")
    elif command == "emergency-stop":
        state.update(running=False, paused=False, emergency_stopped=True, current_action="idle")
        add_behavior("idle", "operator", "emergency stop")
    else:
        raise HTTPException(404, "Unknown control command")
    return get_status()


@app.get("/api/config")
def get_config():
    return {"host": os.getenv("HOST", "127.0.0.1"), "port": int(os.getenv("PORT", "8765")), "openai_configured": bool(os.getenv("OPENAI_API_KEY")), "renderer_url_configured": bool(os.getenv("AVATAR_RENDERER_URL")), "stream_output_configured": bool(os.getenv("STREAM_OUTPUT_URL"))}
