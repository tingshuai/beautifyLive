"""OBS WebSocket v5 status and local recording controls."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from contextlib import closing
from typing import Any


class OBSUnavailable(RuntimeError):
    pass


class OBSWebSocketAdapter:
    def __init__(self, url: str, password: str = "", timeout: float = 2.0):
        self.url = url
        self.password = password
        self.timeout = timeout

    def _requests(self, request_types: tuple[str, ...]) -> list[dict[str, Any]]:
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

                results = []
                for request_type in request_types:
                    request_id = secrets.token_hex(12)
                    ws.send(json.dumps({"op": 6, "d": {"requestType": request_type, "requestId": request_id}}))
                    while True:
                        response = json.loads(ws.recv(timeout=self.timeout))
                        if response.get("op") != 7 or response.get("d", {}).get("requestId") != request_id:
                            continue
                        data = response["d"]
                        status = data.get("requestStatus", {})
                        if not status.get("result"):
                            comment = status.get("comment", "request rejected")
                            raise OBSUnavailable(f"OBS request {request_type} failed: {comment}")
                        results.append(data.get("responseData", {}))
                        break
                return results
        except OBSUnavailable:
            raise
        except Exception:
            raise OBSUnavailable("OBS WebSocket is unreachable or returned an invalid response") from None

    def status(self) -> dict[str, Any]:
        version, stream, recording, scene = self._requests((
            "GetVersion", "GetStreamStatus", "GetRecordStatus", "GetCurrentProgramScene",
        ))
        return {
            "state": "connected",
            "obs_version": version.get("obsVersion"),
            "websocket_version": version.get("obsWebSocketVersion"),
            "streaming": bool(stream.get("outputActive")),
            "recording": bool(recording.get("outputActive")),
            "recording_paused": bool(recording.get("outputPaused")),
            "current_scene": scene.get("currentProgramSceneName"),
        }

    def control_recording(self, action: str) -> dict[str, Any]:
        """Control local recording only; this adapter never starts or stops a public stream."""
        request_types = {
            "start": ("StartRecord",),
            "pause": ("PauseRecord",),
            "resume": ("ResumeRecord",),
            "stop": ("StopRecord",),
        }
        if action not in request_types:
            raise ValueError("unsupported recording action")
        result, = self._requests(request_types[action])
        expected_active, expected_paused = {
            "start": (True, False),
            "pause": (True, True),
            "resume": (True, False),
            "stop": (False, False),
        }[action]
        deadline = time.monotonic() + max(5.0, self.timeout)
        while True:
            record, = self._requests(("GetRecordStatus",))
            active = bool(record.get("outputActive"))
            paused = bool(record.get("outputPaused"))
            if active == expected_active and (not active or paused == expected_paused):
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OBSUnavailable("OBS recording state did not reach the requested state")
            time.sleep(min(0.1, remaining))
        status = self.status()
        return {**status, "action": action, "output_path": result.get("outputPath")}
