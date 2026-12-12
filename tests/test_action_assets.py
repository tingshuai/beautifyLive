import json
import struct
import unittest
from pathlib import Path


ASSET = Path(__file__).resolve().parents[1] / "assets" / "actions" / "evonx" / "evonx-blank-12-animations.glb"


class ActionAssetTests(unittest.TestCase):
    def test_cc0_sample_is_valid_gltf_with_expected_clips(self):
        payload = ASSET.read_bytes()
        self.assertGreater(len(payload), 20)
        magic, version, total_length = struct.unpack_from("<4sII", payload)
        self.assertEqual((magic, version, total_length), (b"glTF", 2, len(payload)))

        json_length, json_type = struct.unpack_from("<I4s", payload, 12)
        self.assertEqual(json_type, b"JSON")
        document = json.loads(payload[20 : 20 + json_length].decode("utf-8"))

        self.assertEqual(len(document.get("skins", [])), 1)
        clip_names = {clip.get("name") for clip in document.get("animations", [])}
        self.assertTrue(
            {"Idle", "Wave", "Dance"}.issubset(clip_names),
            f"Expected basic full-body actions; got {sorted(clip_names)}",
        )
        self.assertEqual(len(clip_names), 12)


if __name__ == "__main__":
    unittest.main()
