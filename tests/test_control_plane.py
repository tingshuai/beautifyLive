import asyncio
import tempfile
import unittest
import os
import base64
import hashlib
import json
import sys
import types
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main


class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_db_path = main.DB_PATH
        main.DB_PATH = Path(self.tempdir.name) / "test.sqlite3"
        main.init_db()
        main.output_preview_queue.clear()
        main.output_preview_latest_id = 0
        main.state.update(running=False, paused=False, emergency_stopped=False, current_action="idle", current_action_priority=0, current_action_interruptible=True, action_until=None, last_event_at=None, viewer_count=None)
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.DB_PATH = self.original_db_path
        self.tempdir.cleanup()

    def test_simulated_gift_uses_rule_and_persists_memory(self):
        self.client.post("/api/control/start").raise_for_status()
        response = self.client.post("/api/events", json={
            "event_id": "gift-1", "kind": "gift", "user_id": "viewer-1", "nickname": "小星",
            "content": "舞蹈礼物", "simulated": True,
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["decision"]["action"], "dance_a")
        self.assertFalse(payload["speech_generated"])
        fan = self.client.get("/api/fans/viewer-1").json()
        self.assertEqual(fan["interaction_count"], 1)
        self.assertEqual(fan["nickname"], "小星")
        duplicate = self.client.post("/api/events", json={
            "event_id": "gift-1", "kind": "gift", "user_id": "viewer-1", "nickname": "小星",
            "content": "舞蹈礼物", "simulated": True,
        }).json()
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(self.client.get("/api/fans/viewer-1").json()["interaction_count"], 1)

    def test_unregistered_live_event_and_unknown_action_are_rejected(self):
        self.client.post("/api/control/start").raise_for_status()
        event = self.client.post("/api/events", json={
            "kind": "chat", "user_id": "viewer-2", "content": "hello", "simulated": False,
        })
        forged_count = self.client.post("/api/events", json={
            "kind": "viewer_count", "viewer_count": 999, "content": "", "simulated": False,
        })
        action = self.client.post("/api/actions", json={"action": "run_shell", "source": "operator"})
        self.assertEqual(event.status_code, 403)
        self.assertEqual(forged_count.status_code, 403)
        self.assertEqual(action.status_code, 422)

    def test_emergency_stop_rejects_new_events(self):
        self.client.post("/api/control/start").raise_for_status()
        self.client.post("/api/control/emergency-stop").raise_for_status()
        event = self.client.post("/api/events", json={
            "kind": "chat", "user_id": "viewer-3", "content": "after stop", "simulated": True,
        })
        self.assertEqual(event.status_code, 409)
        self.assertTrue(self.client.get("/api/status").json()["emergency_stopped"])

    def test_fan_memory_can_be_updated_and_forgotten(self):
        self.client.post("/api/control/start").raise_for_status()
        self.client.post("/api/events", json={
            "kind": "chat", "user_id": "viewer-4", "nickname": "小月",
            "content": "我喜欢旅行", "simulated": True,
        }).raise_for_status()
        updated = self.client.put("/api/fans/viewer-4/memory", json={
            "interests": ["旅行"], "summary": "观众主动提到喜欢旅行",
        })
        self.assertEqual(updated.json()["interests"], ["旅行"])
        self.assertEqual(self.client.delete("/api/fans/viewer-4").status_code, 200)
        self.assertEqual(self.client.get("/api/fans/viewer-4").status_code, 404)
        self.assertNotIn("viewer-4", str(self.client.get("/api/logs").json()))

    def test_action_scheduler_blocks_lower_priority_during_dance(self):
        self.client.post("/api/control/start").raise_for_status()
        dance = self.client.post("/api/events", json={
            "kind": "gift", "user_id": "viewer-5", "content": "舞蹈礼物", "simulated": True,
        }).json()
        blocked = self.client.post("/api/actions", json={"action": "wave", "source": "operator"}).json()
        status = self.client.get("/api/status").json()
        self.assertEqual(dance["decision"]["action"], "dance_a")
        self.assertFalse(blocked["accepted"])
        self.assertEqual(status["current_action"], "dance_a")
        self.assertFalse(status["current_action_interruptible"])

    def test_repeat_follow_action_is_cooled_down_for_same_viewer(self):
        self.client.post("/api/control/start").raise_for_status()
        first = self.client.post("/api/events", json={
            "event_id": "follow-1", "kind": "follow", "user_id": "viewer-cooldown",
            "nickname": "回访观众", "simulated": True,
        }).json()
        second = self.client.post("/api/events", json={
            "event_id": "follow-2", "kind": "follow", "user_id": "viewer-cooldown",
            "nickname": "回访观众", "simulated": True,
        }).json()
        self.assertEqual(first["decision"]["action"], "wave")
        self.assertIsNone(second["decision"]["action"])
        self.assertIn("cooldown", second["decision"]["reason"])

    def test_persona_and_gift_rules_are_persistent_and_allowlisted(self):
        profile = self.client.put("/api/settings/profile", json={
            "display_name": "小云", "persona": "亲切、简短，不索取礼物。",
            "voice_provider": "unconfigured", "voice_id": "",
        })
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(self.client.get("/api/settings/profile").json()["display_name"], "小云")
        valid = self.client.put("/api/settings/gifts", json={"mappings": {"星星礼物": "nod"}})
        self.assertEqual(valid.status_code, 200)
        invalid = self.client.put("/api/settings/gifts", json={"mappings": {"危险礼物": "run_shell"}})
        self.assertEqual(invalid.status_code, 422)
        self.client.post("/api/control/start").raise_for_status()
        event = self.client.post("/api/events", json={
            "kind": "gift", "user_id": "viewer-6", "content": "星星礼物", "simulated": True,
        }).json()
        self.assertEqual(event["decision"]["action"], "nod")

    @unittest.skipUnless(os.name == "nt", "Windows SAPI is only available on Windows")
    def test_windows_sapi_preview_generates_and_serves_chinese_wav(self):
        from app import speech

        original_audio_dir = speech.AUDIO_DIR
        speech.AUDIO_DIR = Path(self.tempdir.name) / "audio"
        try:
            saved = self.client.put("/api/settings/profile", json={
                "display_name": "小云", "persona": "", "voice_provider": "windows_sapi",
                "voice_id": "Microsoft Huihui Desktop",
            })
            self.assertEqual(saved.status_code, 200)
            preview = self.client.post("/api/speech/preview", json={"text": "你好，欢迎来到直播间。"})
            self.assertEqual(preview.status_code, 200, preview.text)
            audio = self.client.get(preview.json()["audio_url"])
            self.assertEqual(audio.status_code, 200)
            self.assertEqual(audio.headers["content-type"], "audio/wav")
            self.assertEqual(audio.headers["content-disposition"], "inline")
            self.assertTrue(audio.content.startswith(b"RIFF"))
            self.assertEqual(self.client.get("/api/audio/../livestream.sqlite3").status_code, 404)
            cursor = self.client.get("/api/output/cursor").json()["after_id"]
            with closing(main.connect_db()) as db:
                db.execute("INSERT INTO event_log(created_at,kind,content,simulated,decision) VALUES(?,?,?,?,?)", ("2026-12-12T10:00:00+00:00", "chat", "Windows SAPI output integration test", 0, json.dumps({"audio_url": preview.json()["audio_url"]})))
                db.commit()
            self.client.post("/api/control/start").raise_for_status()
            queue = self.client.get(f"/api/output/audio?after_id={cursor}").json()
            self.assertEqual(queue["items"][0]["audio_url"], preview.json()["audio_url"])
            self.client.post("/api/control/stop").raise_for_status()
        finally:
            speech.AUDIO_DIR = original_audio_dir

    def test_openai_realtime_speech_adapter_builds_wav_from_stream_events(self):
        from app import speech

        audio_bytes = b"\x00\x00\x01\x00\x02\x00\x03\x00"

        class FakeWebSocket:
            def __init__(self):
                self.sent = []
                self.events = [
                    {"type": "session.created"},
                    {"type": "session.updated"},
                    {"type": "response.output_audio.delta", "delta": base64.b64encode(audio_bytes).decode("ascii")},
                    {"type": "response.done", "response": {"status": "completed"}},
                ]

            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def send(self, value): self.sent.append(json.loads(value))
            def recv(self, timeout=None): return json.dumps(self.events.pop(0))

        fake_ws = FakeWebSocket()
        fake_websockets = types.ModuleType("websockets")
        fake_sync = types.ModuleType("websockets.sync")
        fake_client = types.ModuleType("websockets.sync.client")
        fake_client.connect = lambda *_args, **_kwargs: fake_ws
        original_audio_dir = speech.AUDIO_DIR
        speech.AUDIO_DIR = Path(self.tempdir.name) / "realtime-audio"
        try:
            with patch.dict(sys.modules, {"websockets": fake_websockets, "websockets.sync": fake_sync, "websockets.sync.client": fake_client}), patch.dict("os.environ", {"OPENAI_API_KEY": "test-only", "OPENAI_VOICE_MODEL": "gpt-realtime-2.1-mini"}):
                filename = speech.synthesize_openai_realtime("你好呀，欢迎回来。", "marin")
            import wave
            with wave.open(str(speech.AUDIO_DIR / filename), "rb") as wav_file:
                self.assertEqual(wav_file.getframerate(), 24000)
                self.assertEqual(wav_file.getnchannels(), 1)
                self.assertEqual(wav_file.readframes(wav_file.getnframes()), audio_bytes)
            self.assertIn("gpt-realtime-2.1-mini", fake_ws.sent[0]["session"]["model"])
            self.assertEqual(fake_ws.sent[1]["item"]["content"][0]["text"], "你好呀，欢迎回来。")
            self.assertEqual(fake_ws.sent[2]["response"]["output_modalities"], ["audio"])
        finally:
            speech.AUDIO_DIR = original_audio_dir

    def test_local_metrics_are_real_and_unavailable_gpu_is_not_fabricated(self):
        response = self.client.get("/api/metrics")
        self.assertEqual(response.status_code, 200)
        metrics = response.json()
        self.assertIsNotNone(metrics["memory_total_bytes"])
        self.assertGreater(metrics["memory_total_bytes"], 0)
        self.assertIn(metrics["gpu_status"], ["renderer_disconnected", "connected"])
        if metrics["gpu_status"] == "renderer_disconnected":
            self.assertIsNone(metrics["gpu_memory_total_bytes"])

    def test_original_avatar_source_is_served_as_a_static_image(self):
        response = self.client.get("/assets/avatars/original_host.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertTrue(response.content.startswith(b"\x89PNG\r\n\x1a\n"))
        sample = self.client.get("/assets/avatars/offline_lipsync_sample.mp4")
        self.assertEqual(sample.status_code, 200)
        self.assertEqual(sample.headers["content-type"], "video/mp4")
        page = self.client.get("/").text
        self.assertIn("静态角色源图 · 未动画", page)
        self.assertIn("离线口型测试片", page)

    def test_obs_audio_output_page_is_available_and_discloses_audio_only(self):
        page = self.client.get("/output")
        self.assertEqual(page.status_code, 200)
        self.assertIn("OBS 音频浏览器源", page.text)
        self.assertIn("不包含数字人视频", page.text)

    def test_operator_voice_preview_reaches_audio_queue_without_creating_viewer_event(self):
        audio_dir = Path(self.tempdir.name) / "audio"
        audio_dir.mkdir()
        filename = "a" * 32 + ".wav"
        (audio_dir / filename).write_bytes(b"RIFF-test-preview")
        with patch("app.speech.AUDIO_DIR", audio_dir):
            inactive = self.client.post("/api/output/preview", json={"filename": filename})
            self.assertEqual(inactive.status_code, 409)
            self.client.post("/api/control/start").raise_for_status()
            queued = self.client.post("/api/output/preview", json={"filename": filename})
            self.assertEqual(queued.status_code, 200)
            self.assertTrue(queued.json()["queued"])
            self.assertEqual(self.client.get("/api/output/previews?after_id=0").json()["items"], [
                {"id": 1, "audio_url": f"/api/audio/{filename}", "preview": True}
            ])
            cursor = self.client.get("/api/output/cursor").json()
            self.assertEqual(cursor["preview_after_id"], 1)
            self.assertEqual(self.client.get("/api/status").json()["events_recorded"], 0)
            self.client.post("/api/control/pause").raise_for_status()
            muted = self.client.get("/api/output/previews?after_id=0").json()
            self.assertFalse(muted["accepting"])
            self.assertEqual(muted["items"], [])

    def test_obs_status_reports_unconfigured_without_credentials(self):
        with patch.dict(os.environ, {"OBS_WEBSOCKET_URL": ""}):
            response = self.client.get("/api/obs/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["state"], "not_configured")

    def test_obs_websocket_status_authenticates_and_reports_output_state(self):
        from app.obs import OBSWebSocketAdapter

        class FakeWebSocket:
            def __init__(self):
                self.incoming = [json.dumps({"op": 0, "d": {"authentication": {"salt": "salt", "challenge": "challenge"}}}), json.dumps({"op": 2})]
                self.sent = []

            def recv(self, timeout=None):
                return self.incoming.pop(0)

            def send(self, raw):
                message = json.loads(raw)
                self.sent.append(message)
                if message["op"] == 6:
                    payloads = {
                        "GetVersion": {"obsVersion": "33.0.3", "obsWebSocketVersion": "5.7.6"},
                        "GetStreamStatus": {"outputActive": False},
                        "GetRecordStatus": {"outputActive": True, "outputPaused": False},
                        "GetCurrentProgramScene": {"currentProgramSceneName": "scene"},
                    }
                    self.incoming.append(json.dumps({"op": 7, "d": {"requestId": message["d"]["requestId"], "requestStatus": {"result": True}, "responseData": payloads[message["d"]["requestType"]]}}))

            def close(self):
                pass

        fake_ws = FakeWebSocket()
        fake_websockets = types.ModuleType("websockets")
        fake_sync = types.ModuleType("websockets.sync")
        fake_client = types.ModuleType("websockets.sync.client")
        fake_client.connect = lambda *_args, **_kwargs: fake_ws
        with patch.dict(sys.modules, {"websockets": fake_websockets, "websockets.sync": fake_sync, "websockets.sync.client": fake_client}):
            status = OBSWebSocketAdapter("ws://127.0.0.1:4455", "password").status()
        identify = fake_ws.sent[0]["d"]
        secret = base64.b64encode(hashlib.sha256(b"passwordsalt").digest()).decode()
        expected_auth = base64.b64encode(hashlib.sha256((secret + "challenge").encode()).digest()).decode()
        self.assertEqual(identify["authentication"], expected_auth)
        self.assertEqual(status, {"state": "connected", "obs_version": "33.0.3", "websocket_version": "5.7.6", "streaming": False, "recording": True, "recording_paused": False, "current_scene": "scene"})

    def test_obs_recording_control_is_allowlisted_and_reports_status(self):
        from app.obs import OBSWebSocketAdapter

        with patch.dict(os.environ, {"OBS_WEBSOCKET_URL": "ws://127.0.0.1:4455", "OBS_WEBSOCKET_PASSWORD": "secret"}), patch.object(OBSWebSocketAdapter, "control_recording", return_value={"state": "connected", "recording": True, "recording_paused": True, "action": "pause"}) as control:
            response = self.client.post("/api/obs/recording", json={"action": "pause"})
            invalid = self.client.post("/api/obs/recording", json={"action": "stream"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["recording_paused"])
        control.assert_called_once_with("pause")
        self.assertEqual(invalid.status_code, 422)

        with patch.dict(os.environ, {"OBS_WEBSOCKET_URL": ""}):
            unconfigured = self.client.post("/api/obs/recording", json={"action": "start"})
        self.assertEqual(unconfigured.status_code, 409)

    def test_obs_recording_adapter_sends_only_the_selected_local_command(self):
        from app.obs import OBSWebSocketAdapter

        requests = []

        class FakeWebSocket:
            def __init__(self):
                self.incoming = [json.dumps({"op": 0, "d": {}})]

            def recv(self, timeout=None):
                return self.incoming.pop(0)

            def send(self, raw):
                message = json.loads(raw)
                if message["op"] == 1:
                    self.incoming.append(json.dumps({"op": 2, "d": {}}))
                    return
                request_type = message["d"]["requestType"]
                requests.append(request_type)
                payloads = {
                    "StartRecord": {"outputPath": "local-test.mp4"},
                    "GetVersion": {"obsVersion": "33.0.3", "obsWebSocketVersion": "5.7.6"},
                    "GetStreamStatus": {"outputActive": False},
                    "GetRecordStatus": {"outputActive": True, "outputPaused": False},
                    "GetCurrentProgramScene": {"currentProgramSceneName": "scene"},
                }
                self.incoming.append(json.dumps({"op": 7, "d": {"requestId": message["d"]["requestId"], "requestStatus": {"result": True}, "responseData": payloads[request_type]}}))

            def close(self):
                pass

        fake_websockets = types.ModuleType("websockets")
        fake_sync = types.ModuleType("websockets.sync")
        fake_client = types.ModuleType("websockets.sync.client")
        fake_client.connect = lambda *_args, **_kwargs: FakeWebSocket()
        with patch.dict(sys.modules, {"websockets": fake_websockets, "websockets.sync": fake_sync, "websockets.sync.client": fake_client}):
            result = OBSWebSocketAdapter("ws://127.0.0.1:4455").control_recording("start")
        self.assertEqual(requests, ["StartRecord", "GetRecordStatus", "GetVersion", "GetStreamStatus", "GetRecordStatus", "GetCurrentProgramScene"])
        self.assertEqual(result["action"], "start")
        self.assertTrue(result["recording"])
        self.assertFalse(result["streaming"])

    def test_obs_recording_control_waits_for_delayed_state_transition(self):
        from app.obs import OBSWebSocketAdapter

        adapter = OBSWebSocketAdapter("ws://127.0.0.1:4455", timeout=0.01)
        status_reads = iter([
            ({"outputActive": False, "outputPaused": False},),
            ({"outputActive": True, "outputPaused": False},),
        ])
        with patch.object(adapter, "_requests", side_effect=[({},), *status_reads]), patch.object(
            adapter, "status", return_value={"state": "connected", "recording": True, "recording_paused": False, "streaming": False}
        ) as status, patch("app.obs.time.sleep"):
            result = adapter.control_recording("start")
        self.assertTrue(result["recording"])
        self.assertEqual(result["action"], "start")
        status.assert_called_once_with()

    def test_youtube_adapter_normalizes_supported_public_chat_events(self):
        from app.platforms.youtube import normalize_message

        base = {"id": "event-1", "snippet": {"type": "textMessageEvent", "textMessageDetails": {"messageText": "你好"}}, "authorDetails": {"channelId": "UC123", "displayName": "观众甲"}}
        self.assertEqual(normalize_message(base), {"event_id": "youtube:event-1", "kind": "chat", "user_id": "UC123", "nickname": "观众甲", "content": "你好"})
        gift = {"id": "gift-1", "snippet": {"type": "superChatEvent"}, "authorDetails": {"channelId": "UC123", "displayName": "观众甲"}}
        self.assertEqual(normalize_message(gift)["kind"], "gift")
        system = {"id": "sys-1", "snippet": {"type": "tombstone"}, "authorDetails": {"channelId": "UC123"}}
        self.assertIsNone(normalize_message(system))

    def test_youtube_poller_discards_initial_history_and_deduplicates_live_events(self):
        from app.platforms.youtube import YouTubeLiveChatPoller

        class FakeClient:
            def __init__(self):
                self.tokens = []

            def list_messages(self, page_token=None):
                self.tokens.append(page_token)
                if len(self.tokens) == 1:
                    return {"items": [{"id": "old", "snippet": {"type": "textMessageEvent", "textMessageDetails": {"messageText": "不要重播"}}, "authorDetails": {"channelId": "UC1"}}], "nextPageToken": "cursor-1", "pollingIntervalMillis": 1000}
                return {"items": [
                    {"id": "old", "snippet": {"type": "textMessageEvent", "textMessageDetails": {"messageText": "不要重播"}}, "authorDetails": {"channelId": "UC1"}},
                    {"id": "new", "snippet": {"type": "textMessageEvent", "textMessageDetails": {"messageText": "新弹幕"}}, "authorDetails": {"channelId": "UC1", "displayName": "观众"}},
                ], "nextPageToken": "cursor-2", "pollingIntervalMillis": 1000}

        async def scenario():
            real_sleep = asyncio.sleep

            async def no_wait(_seconds):
                await real_sleep(0)

            messages = []
            received = asyncio.Event()
            checks = 0

            def should_continue():
                nonlocal checks
                checks += 1
                return checks <= 2

            async def on_event(message):
                messages.append(message)
                received.set()

            poller = YouTubeLiveChatPoller(FakeClient())
            with patch("app.platforms.youtube.asyncio.sleep", new=no_wait):
                await poller.start(on_event, should_continue)
                await asyncio.wait_for(received.wait(), timeout=2)
                await real_sleep(0)
                await poller.stop()
            return messages, poller

        messages, poller = asyncio.run(scenario())
        self.assertEqual([message["event_id"] for message in messages], ["youtube:new"])
        self.assertEqual(poller.state, "stopped")

    def test_youtube_live_connection_requires_server_credentials(self):
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": "", "YOUTUBE_LIVE_CHAT_ID": ""}):
            status = self.client.get("/api/platforms/youtube/status")
            response = self.client.post("/api/platforms/youtube/start")
        self.assertEqual(status.json()["state"], "not_configured")
        self.assertEqual(response.status_code, 409)

    def test_registered_live_chat_can_use_configured_decision_adapter(self):
        from app.main import EventInput, _ingest_event
        from app.decision_engine import BehaviorDecision

        called = []

        async def fake_decide(event, fan, profile):
            called.append((event["content"], profile["persona"]))
            return BehaviorDecision(speech="你好，欢迎来玩", emotion="happy", expression="smile", action="smile", voice_style="gentle", priority=1, interruptible=True), {"model": "test", "request_id": "req-test", "input_tokens": 1, "output_tokens": 1}

        async def scenario():
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_DECISION_MODEL": "test-model"}), patch("app.decision_engine.decide", new=fake_decide), patch("app.main.get_profile", return_value={"voice_provider": "unconfigured", "persona": "友好但不索要礼物"}):
                return await _ingest_event(EventInput(event_id="yt-chat-1", kind="chat", user_id="UC123", nickname="回访观众", content="我又来了", simulated=False), registered_adapter=True)

        self.client.post("/api/control/start").raise_for_status()
        result = asyncio.run(scenario())
        self.assertEqual(called, [("我又来了", "友好但不索要礼物")])
        self.assertEqual(result["decision"]["speech"], "你好，欢迎来玩")
        self.assertFalse(result["simulated"])

    def test_pausing_or_stopping_session_disconnects_youtube_poller(self):
        class FakePoller:
            def __init__(self):
                self.stops = 0

            def status(self):
                return {"active": True}

            async def stop(self):
                self.stops += 1
                return {"state": "stopped", "active": False, "error": None}

        poller = FakePoller()
        with patch.object(main, "youtube_poller", poller):
            self.client.post("/api/control/start").raise_for_status()
            self.client.post("/api/control/pause").raise_for_status()
            self.client.post("/api/control/resume").raise_for_status()
            self.client.post("/api/control/stop").raise_for_status()
        self.assertEqual(poller.stops, 2)

    def test_obs_audio_output_queues_only_new_live_speech_and_mutes_when_paused(self):
        import uuid

        audio_dir = Path(self.tempdir.name) / "audio"
        audio_dir.mkdir()
        filename = f"{uuid.uuid4().hex}.wav"
        (audio_dir / filename).write_bytes(b"RIFF-test")
        with patch("app.speech.AUDIO_DIR", audio_dir):
            cursor = self.client.get("/api/output/cursor").json()["after_id"]
            with closing(main.connect_db()) as db:
                db.execute("INSERT INTO event_log(created_at,kind,content,simulated,decision) VALUES(?,?,?,?,?)", ("2026-12-12T10:00:00+00:00", "chat", "不应播放模拟弹幕", 1, "{}"))
                db.execute("INSERT INTO event_log(created_at,kind,content,simulated,decision) VALUES(?,?,?,?,?)", ("2026-12-12T10:00:01+00:00", "chat", "仅输出语音", 0, json.dumps({"audio_url": f"/api/audio/{filename}"})))
                db.commit()
            self.client.post("/api/control/start").raise_for_status()
            queued = self.client.get(f"/api/output/audio?after_id={cursor}").json()
            self.assertTrue(queued["accepting"])
            self.assertEqual(len(queued["items"]), 1)
            self.assertEqual(queued["items"][0]["audio_url"], f"/api/audio/{filename}")
            self.client.post("/api/control/pause").raise_for_status()
            muted = self.client.get(f"/api/output/audio?after_id={queued['next_after_id']}").json()
            self.assertFalse(muted["accepting"])
            self.assertEqual(muted["items"], [])

    def test_autonomous_topic_requires_opt_in_and_speaks_only_after_quiet_period(self):
        from app.decision_engine import BehaviorDecision

        self.assertFalse(self.client.get("/api/settings/operations").json()["autonomous_topics_enabled"])
        disabled = asyncio.run(main.run_autonomous_operation_tick())
        self.assertEqual(disabled["reason"], "disabled")
        self.client.post("/api/control/start").raise_for_status()
        self.client.put("/api/settings/profile", json={"voice_provider": "windows_sapi", "voice_id": "test", "persona": "友好、简短"}).raise_for_status()
        self.client.put("/api/settings/operations", json={"autonomous_topics_enabled": True, "idle_after_seconds": 30, "topic_cooldown_seconds": 60}).raise_for_status()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "", "OPENAI_DECISION_MODEL": ""}):
            self.assertEqual(self.client.get("/api/operations/status").json()["reason"], "decision credentials are not configured")
        main.state["last_event_at"] = (datetime.now(timezone.utc) - timedelta(seconds=180)).isoformat()
        calls = []
        audio_dir = Path(self.tempdir.name) / "audio"
        audio_dir.mkdir()

        async def fake_decide(event, fan, profile):
            calls.append(event)
            return BehaviorDecision(speech="最近天气转凉了，大家喜欢什么季节呢？", emotion="calm", expression="smile", action="smile", voice_style="gentle", priority=1, interruptible=True), {"model": "unit-test", "request_id": "req-topic", "input_tokens": 10, "output_tokens": 12}

        def fake_synthesize(_text, _voice):
            filename = "a" * 32 + ".wav"
            (audio_dir / filename).write_bytes(b"RIFF-topic-test")
            return filename

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_DECISION_MODEL": "test-model"}), patch("app.main.platform.system", return_value="Windows"), patch("app.decision_engine.decide", new=fake_decide), patch("app.speech.AUDIO_DIR", audio_dir), patch("app.speech.synthesize_windows_sapi", side_effect=fake_synthesize):
            result = asyncio.run(main.run_autonomous_operation_tick())
            main.state["last_event_at"] = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
            cooldown = asyncio.run(main.run_autonomous_operation_tick())

        self.assertTrue(result["created"])
        self.assertEqual(result["speech"], "最近天气转凉了，大家喜欢什么季节呢？")
        self.assertEqual(calls[0]["kind"], "host_topic")
        self.assertEqual(cooldown["reason"], "autonomous topic cooldown is active")
        with closing(main.connect_db()) as db:
            topic = db.execute("SELECT kind,user_id,simulated,content,decision FROM event_log WHERE kind='host_topic'").fetchone()
        self.assertIsNone(topic["user_id"])
        self.assertFalse(topic["simulated"])
        self.assertIn("audio_url", json.loads(topic["decision"]))

    def test_autonomous_topic_is_discarded_when_audience_activity_returns(self):
        from app.decision_engine import BehaviorDecision

        self.client.post("/api/control/start").raise_for_status()
        self.client.put("/api/settings/profile", json={"voice_provider": "windows_sapi", "voice_id": "test", "persona": ""}).raise_for_status()
        self.client.put("/api/settings/operations", json={"autonomous_topics_enabled": True, "idle_after_seconds": 30, "topic_cooldown_seconds": 60}).raise_for_status()
        main.state["last_event_at"] = (datetime.now(timezone.utc) - timedelta(seconds=180)).isoformat()
        started = asyncio.Event()
        release = asyncio.Event()
        synth_called = []

        async def fake_decide(_event, _fan, _profile):
            started.set()
            await release.wait()
            return BehaviorDecision(speech="来聊聊最近喜欢的电影吧。", emotion="calm", expression="smile", action="smile", voice_style="gentle", priority=1, interruptible=True), {"model": "unit-test", "request_id": "req-stale", "input_tokens": 1, "output_tokens": 1}

        def fake_synthesize(*_args):
            synth_called.append(True)
            return "b" * 32 + ".wav"

        async def scenario():
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_DECISION_MODEL": "test-model"}), patch("app.main.platform.system", return_value="Windows"), patch("app.decision_engine.decide", new=fake_decide), patch("app.speech.synthesize_windows_sapi", side_effect=fake_synthesize):
                task = asyncio.create_task(main.run_autonomous_operation_tick())
                await started.wait()
                main.state["last_event_at"] = main.now_iso()
                release.set()
                return await task

        result = asyncio.run(scenario())
        self.assertFalse(result["created"])
        self.assertEqual(result["reason"], "audience activity resumed during topic generation")
        self.assertEqual(synth_called, [])
        with closing(main.connect_db()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM event_log WHERE kind='host_topic'").fetchone()["n"], 0)

    def test_retention_is_opt_in_and_purges_expired_memory(self):
        old = "2000-01-01T00:00:00+00:00"
        with closing(main.connect_db()) as db:
            db.execute("INSERT INTO fans(user_id,nickname,first_seen,last_seen,interaction_count) VALUES(?,?,?,?,?)", ("old-viewer", "旧观众", old, old, 1))
            db.execute("INSERT INTO event_log(created_at,kind,user_id,nickname,content,simulated,decision) VALUES(?,?,?,?,?,?,?)", (old, "chat", "old-viewer", "旧观众", "old", 1, "{}"))
            db.commit()
        disabled = self.client.post("/api/maintenance/purge").json()
        self.assertTrue(disabled["retention_disabled"])
        self.assertEqual(self.client.get("/api/fans/old-viewer").status_code, 200)
        saved = self.client.put("/api/settings/privacy", json={"retention_days": 30})
        self.assertEqual(saved.json()["retention_days"], 30)
        purged = self.client.post("/api/maintenance/purge").json()
        self.assertEqual(purged["deleted_fans"], 1)
        self.assertEqual(purged["deleted_events"], 1)
        self.assertEqual(self.client.get("/api/fans/old-viewer").status_code, 404)

    def test_openai_adapter_validates_structured_decision(self):
        from app import decision_engine

        response = {
            "id": "resp-test",
            "status": "completed",
            "output": [{"type": "message", "content": [{
                "type": "output_text",
                "text": '{"speech":"晚上好，很高兴见到你。","emotion":"happy","expression":"smile","action":"wave","voice_style":"gentle","priority":2,"interruptible":true}',
            }]}],
            "usage": {"input_tokens": 75, "output_tokens": 22},
        }

        async def run():
            with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only", "OPENAI_DECISION_MODEL": "unit-test-model"}), patch.object(decision_engine, "_post_response", return_value=response) as post:
                result = await decision_engine.decide({"kind": "chat", "content": "晚上好"}, {"known": False, "recent_interactions": [{"kind": "chat", "content": "喜欢旅行"}]}, {"persona": "温和亲切，回答简短。"})
                self.assertIn("温和亲切", post.call_args.args[3])
                self.assertIn("喜欢旅行", post.call_args.args[2])
                host, _ = await decision_engine.decide({"kind": "host_topic", "recent_topics": ["大家喜欢春天还是秋天？"]}, None, {"persona": "温和亲切"})
                host_prompt = post.call_args.args[2]
                self.assertIn("大家喜欢春天还是秋天", host_prompt)
                self.assertIn("不要假装观众说过话", host_prompt)
                return result

        import asyncio
        decision, usage = asyncio.run(run())
        self.assertEqual(decision.action, "wave")
        self.assertEqual(decision.priority, 2)
        self.assertEqual(usage["input_tokens"], 75)

    def test_openai_adapter_rejects_action_outside_whitelist(self):
        from app import decision_engine

        response = {
            "status": "completed",
            "output": [{"content": [{"type": "output_text", "text":
                '{"speech":"你好","emotion":"happy","expression":"smile","action":"execute_shell","voice_style":"gentle","priority":2,"interruptible":true}',
            }]}],
        }

        async def run():
            with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only", "OPENAI_DECISION_MODEL": "unit-test-model"}), patch.object(decision_engine, "_post_response", return_value=response):
                return await decision_engine.decide({"kind": "chat", "content": "你好"})

        import asyncio
        with self.assertRaises(decision_engine.DecisionUnavailable):
            asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
