import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import main


class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_db_path = main.DB_PATH
        main.DB_PATH = Path(self.tempdir.name) / "test.sqlite3"
        main.init_db()
        main.state.update(running=False, paused=False, emergency_stopped=False, current_action="idle", last_event_at=None, viewer_count=None)
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.DB_PATH = self.original_db_path
        self.tempdir.cleanup()

    def test_simulated_gift_uses_rule_and_persists_memory(self):
        self.client.post("/api/control/start").raise_for_status()
        response = self.client.post("/api/events", json={
            "kind": "gift", "user_id": "viewer-1", "nickname": "小星",
            "content": "舞蹈礼物", "simulated": True,
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["decision"]["action"], "dance_a")
        self.assertFalse(payload["speech_generated"])
        fan = self.client.get("/api/fans/viewer-1").json()
        self.assertEqual(fan["interaction_count"], 1)
        self.assertEqual(fan["nickname"], "小星")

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


if __name__ == "__main__":
    unittest.main()
