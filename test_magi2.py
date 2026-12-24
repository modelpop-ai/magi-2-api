"""Offline unit tests for magi2.py (guards, auth-strip, transient retry, explicit timeout)."""

from __future__ import annotations

import unittest
from unittest import mock

import magi2


class Magi2SDKTests(unittest.TestCase):
    def test_download_headers_strip_auth_on_third_party_or_http(self) -> None:
        self.assertIn("Authorization", magi2.build_download_headers("https://modelpop.dev/v1/videos/t1/content", "sk-secret"))
        self.assertIn("Authorization", magi2.build_download_headers("https://cdn.modelpop.dev/out.mp4", "sk-secret"))
        self.assertNotIn("Authorization", magi2.build_download_headers("https://r2.cloudflarestorage.com/out.mp4", "sk-secret"))
        self.assertNotIn("Authorization", magi2.build_download_headers("http://modelpop.dev/out.mp4", "sk-secret"))
        self.assertNotIn("Authorization", magi2.build_download_headers("https://evil-modelpop.dev/out.mp4", "sk-secret"))

    def test_payload_and_preflight_guards(self) -> None:
        body = magi2.build_magi2_payload(
            prompt="  Neon wok sizzle  ",
            duration=6,
            ratio="16:9",
            generate_audio=True,
            first_frame="https://example.com/start.png",
            last_frame="https://example.com/end.png",
            refs=["https://example.com/r1.png"],
        )
        self.assertEqual(body["model"], "magi-2")
        self.assertEqual(body["resolution"], "1080P")
        self.assertEqual(body["duration"], 6)
        self.assertEqual(body["seconds"], "6")
        self.assertEqual(len(body["images"]), 3)
        self.assertEqual(body["images"][0], {"url": "https://example.com/start.png", "role": "first_frame"})

        for bad_dur in (-1, 3, 31, True):
            with self.assertRaises(ValueError):
                magi2.build_magi2_payload(prompt="test", duration=bad_dur)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            magi2.build_magi2_payload(prompt="test", duration=5, first_frame="http://example.com/a.png")
        with self.assertRaises(ValueError):
            magi2.build_magi2_payload(prompt="test", duration=5, first_frame="data:image/png;base64,AAA")
        with self.assertRaises(ValueError):
            magi2.build_magi2_payload(prompt="test", duration=5, refs=[f"https://example.com/{i}.png" for i in range(11)])

    def test_transient_poll_error_retries_and_succeeds(self) -> None:
        responses = [
            {"id": "magi_1", "status": "queued"},
            magi2.TransientAPIError("Transient HTTP 502"),
            {"id": "magi_1", "status": "completed", "video": {"url": "https://modelpop.dev/v1/media/magi_1.mp4"}},
        ]

        def fake_request(*args, **kwargs):
            nxt = responses.pop(0)
            if isinstance(nxt, Exception):
                raise nxt
            return nxt

        with mock.patch.object(magi2, "_request_json", side_effect=fake_request), mock.patch.object(magi2.time, "sleep"):
            out = magi2.generate_magi2_video(prompt="Neon alley", duration=5, api_key="sk-test", poll_interval=1, timeout_seconds=30)
        self.assertEqual(out["task_id"], "magi_1")
        self.assertEqual(out["video_url"], "https://modelpop.dev/v1/media/magi_1.mp4")
        self.assertEqual(out["estimated_cost_usd"], 0.36)

    def test_timeout_raises_explicit_timeout_error_never_silent_success(self) -> None:
        clock = iter([1000.0, 1000.0, 1001.0, 1002.0, 1005.0, 1006.0])

        def fake_request(method, *args, **kwargs):
            return {"id": "magi_slow", "status": "in_progress"}

        with mock.patch.object(magi2, "_request_json", side_effect=fake_request), \
             mock.patch.object(magi2.time, "sleep"), \
             mock.patch.object(magi2.time, "time", side_effect=lambda: next(clock, 2000.0)):
            with self.assertRaises(TimeoutError) as ctx:
                magi2.generate_magi2_video(prompt="Slow scene", duration=5, api_key="sk-test", poll_interval=1, timeout_seconds=3)
        self.assertIn("magi_slow", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
