"""Read-only OBS WebSocket v5 status adapter."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
from contextlib import closing
from typing import Any


class OBSUnavailable(RuntimeError):
    pass


class OBSWebSocketAdapter:
    def __init__(self, url: str, password: str = "", timeout: float = 2.0):
        self.url = url
        self.password = password
        self.timeout = timeout

    def status(self) -> dict[str, Any]:
        try:
            from websockets.sync.client import connect

            with closing(connect(self.url, open_timeout=self.timeout, close_timeout=self.timeout)) as ws:
                hello = json.loads(ws.recv(timeout=self.timeout))
                if hello.get("op") != 0:
                    raise OBSUnavailable("OBS sent an invalid WebSocket greeting")
                identify: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
                auth = hello.get("d", {}).get("authentication")
                if auth:
                    if not self.password:
                        raise OBSUnavailable("OBS WebSocket authentication is configured but no password was supplied")
                    secret = base64.b64encode(hashlib.sha256((self.password + auth["salt"]).encode()).digest()).decode()
                    identify["authentication"] = base64.b64encode(hashlib.sha256((secret + auth["challenge"]).encode()).digest()).decode()
                ws.send(json.dumps({"op": 1, "d": identify}))
                identified = json.loads(ws.recv(timeout=self.timeout))
                if identified.get("op") != 2:
                    raise OBSUnavailable("OBS WebSocket authentication failed")

                def request(request_type: str) -> dict[str, Any]:
                    request_id = secrets.token_hex(12)
                    ws.send(json.dumps({"op": 6, "d": {"requestType": request_type, "requestId": request_id}}))
                    while True:
                        response = json.loads(ws.recv(timeout=self.timeout))
                        if response.get("op") != 7 or response.get("d", {}).get("requestId") != request_id:
                            continue
                        data = response["d"]
                        status = data.get("requestStatus", {})
                        if not status.get("result"):
                            raise OBSUnavailable(f"OBS request {request_type} failed")
                        return data.get("responseData", {})

                version = request("GetVersion")
                stream = request("GetStreamStatus")
                recording = request("GetRecordStatus")
                scene = request("GetCurrentProgramScene")
                return {
                    "state": "connected",
                    "obs_version": version.get("obsVersion"),
                    "websocket_version": version.get("obsWebSocketVersion"),
                    "streaming": bool(stream.get("outputActive")),
                    "recording": bool(recording.get("outputActive")),
                    "current_scene": scene.get("currentProgramSceneName"),
                }
        except OBSUnavailable:
            raise
        except Exception:
            raise OBSUnavailable("OBS WebSocket is unreachable or returned an invalid response") from None
