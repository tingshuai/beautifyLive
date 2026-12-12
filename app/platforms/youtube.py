"""Official YouTube live-chat polling adapter using the Data API v3."""
from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Awaitable, Callable
from typing import Any


class YouTubeAPIError(RuntimeError):
    pass


class YouTubeLiveChatClient:
    endpoint = "https://www.googleapis.com/youtube/v3/liveChat/messages"

    def __init__(self, api_key: str, live_chat_id: str, timeout: float = 12.0):
        self.api_key = api_key
        self.live_chat_id = live_chat_id
        self.timeout = timeout

    def list_messages(self, page_token: str | None = None) -> dict[str, Any]:
        params = {
            "key": self.api_key,
            "liveChatId": self.live_chat_id,
            "part": "id,snippet,authorDetails",
            "maxResults": "200",
        }
        if page_token:
            params["pageToken"] = page_token
        request = urllib.request.Request(
            f"{self.endpoint}?{urllib.parse.urlencode(params)}",
            headers={"Accept": "application/json", "User-Agent": "beautifyLive/0.1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            # Never include the request URL: it contains the API key.
            try:
                error = json.loads(exc.read()).get("error", {})
                reason = error.get("errors", [{}])[0].get("reason", "request_failed")
            except (ValueError, IndexError, AttributeError):
                reason = "request_failed"
            raise YouTubeAPIError(f"YouTube Live Chat request failed ({exc.code}, {reason})") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise YouTubeAPIError("YouTube Live Chat request failed or returned invalid JSON") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
            raise YouTubeAPIError("YouTube Live Chat returned an invalid response")
        return payload


def normalize_message(item: dict[str, Any]) -> dict[str, str] | None:
    """Convert supported audience messages into the local event schema."""
    snippet = item.get("snippet") or {}
    author = item.get("authorDetails") or {}
    user_id = author.get("channelId") or snippet.get("authorChannelId")
    if not item.get("id") or not isinstance(user_id, str) or not user_id:
        return None
    message_type = snippet.get("type")
    details = snippet.get("textMessageDetails") or {}
    kind = "chat"
    content = details.get("messageText", "")
    if message_type == "superChatEvent":
        kind, content = "gift", "YouTube Super Chat"
    elif message_type == "superStickerEvent":
        sticker = (snippet.get("superStickerEventDetails") or {}).get("superStickerMetadata") or {}
        kind, content = "gift", f"YouTube Super Sticker {sticker.get('altText', '')}".strip()
    elif message_type == "memberMilestoneChatEvent":
        milestone = snippet.get("memberMilestoneChatEventDetails") or {}
        content = milestone.get("userComment", "")
        if not content:
            kind, content = "follow", "YouTube Membership Milestone"
    elif message_type in ("newSponsorEvent", "giftMembershipReceivedEvent"):
        kind, content = "follow", "YouTube Channel Membership"
    elif message_type == "membershipGiftingEvent":
        kind, content = "gift", "YouTube Gift Membership"
    elif message_type != "textMessageEvent":
        return None
    if not isinstance(content, str) or not content.strip():
        return None
    return {
        "event_id": f"youtube:{item['id']}",
        "kind": kind,
        "user_id": user_id[:128],
        "nickname": str(author.get("displayName") or user_id)[:64],
        "content": content.strip()[:500],
    }


class YouTubeLiveChatPoller:
    """Poll new events only; the initial page is used to establish a cursor, not replay chat."""

    def __init__(self, client: YouTubeLiveChatClient):
        self.client = client
        self.state = "stopped"
        self.error: str | None = None
        self._task: asyncio.Task | None = None
        self._page_token: str | None = None
        self._interval = 5.0
        self._initial_message_ids: set[str] = set()

    async def start(
        self,
        on_event: Callable[[dict[str, Any]], Awaitable[None]],
        should_continue: Callable[[], bool],
    ) -> dict[str, Any]:
        if self._task and not self._task.done():
            return self.status()
        self.state, self.error = "connecting", None
        initial = await asyncio.to_thread(self.client.list_messages)
        self._page_token = initial.get("nextPageToken")
        self._initial_message_ids = {str(item["id"]) for item in initial.get("items", []) if item.get("id")}
        self._interval = self._poll_interval(initial)
        self._task = asyncio.create_task(self._run(on_event, should_continue))
        self.state = "connected"
        return self.status()

    @staticmethod
    def _poll_interval(payload: dict[str, Any]) -> float:
        try:
            milliseconds = int(payload.get("pollingIntervalMillis", 5000))
        except (ValueError, TypeError):
            milliseconds = 5000
        return max(1.0, min(120.0, milliseconds / 1000))

    async def _run(
        self,
        on_event: Callable[[dict[str, Any]], Awaitable[None]],
        should_continue: Callable[[], bool],
    ) -> None:
        while should_continue():
            await asyncio.sleep(self._interval)
            if not should_continue():
                break
            try:
                payload = await asyncio.to_thread(self.client.list_messages, self._page_token)
                self._page_token = payload.get("nextPageToken", self._page_token)
                self._interval = self._poll_interval(payload)
                self.error = None
                if payload.get("offlineAt"):
                    self.state = "offline"
                    return
                for item in payload.get("items", []):
                    message_id = str(item.get("id", ""))
                    if message_id and message_id in self._initial_message_ids:
                        continue
                    normalized = normalize_message(item)
                    if normalized:
                        try:
                            await on_event(normalized)
                        except Exception:
                            self.error = "A live event could not be processed"
                            self.state = "error"
                            return
                self._initial_message_ids.clear()
            except YouTubeAPIError as exc:
                self.error = str(exc)
                self.state = "error"
                await asyncio.sleep(min(30.0, max(5.0, self._interval)))
                if should_continue():
                    self.state = "connected"
        if self.state not in ("offline", "error"):
            self.state = "stopped"

    async def stop(self) -> dict[str, str | bool]:
        task = self._task
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._task = None
        if self.state != "offline":
            self.state = "stopped"
        return self.status()

    def status(self) -> dict[str, str | bool]:
        return {"state": self.state, "active": bool(self._task and not self._task.done()), "error": self.error}
