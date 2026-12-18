#!/usr/bin/env python3
"""Zero-dependency Python SDK & CLI for Sand AI Magi-2 via ModelPop AI (/v1/videos)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

DEFAULT_BASE_URL = "https://modelpop.dev"
DONE_STATUSES = {"completed", "succeeded", "success", "done"}
FAIL_STATUSES = {"failed", "fail", "failure", "error", "expired", "cancelled", "canceled"}


def validate_magi2_inputs(
    prompt: str,
    duration: int,
    first_frame: str = "",
    last_frame: str = "",
    refs: list[str] | None = None,
) -> None:
    if not prompt.strip():
        raise ValueError("Prompt must be non-empty.")
    if isinstance(duration, bool) or not isinstance(duration, int) or duration < 4 or duration > 30:
        raise ValueError(f"magi-2 requires integer duration in 4..30 seconds (got {duration!r}).")
    all_urls = [u for u in [first_frame, last_frame, *(refs or [])] if u]
    if len(all_urls) > 10:
        raise ValueError(f"magi-2 supports at most 10 total images (got {len(all_urls)}).")
    for url in all_urls:
        if not url.lower().startswith("https://"):
            raise ValueError(f"magi-2 requires public https:// image URLs (rejecting {url[:40]!r}).")


def build_magi2_payload(
    *,
    prompt: str,
    duration: int = 5,
    ratio: str = "16:9",
    generate_audio: bool = True,
    first_frame: str = "",
    last_frame: str = "",
    refs: list[str] | None = None,
) -> dict[str, Any]:
    validate_magi2_inputs(prompt, duration, first_frame, last_frame, refs)
    body: dict[str, Any] = {
        "model": "magi-2",
        "prompt": prompt.strip(),
        "duration": duration,
        "seconds": str(duration),
        "resolution": "1080P",
        "ratio": ratio,
        "generate_audio": bool(generate_audio),
    }
    images: list[dict[str, str]] = []
    if first_frame:
        images.append({"url": first_frame.strip(), "role": "first_frame"})
    if last_frame:
        images.append({"url": last_frame.strip(), "role": "last_frame"})
    for ref in (refs or []):
        if ref.strip():
            images.append({"url": ref.strip(), "role": "reference_image"})
    if images:
        body["images"] = images
    return body


def _request_json(
    method: str,
    url: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "magi-2-api-python/1.0.0",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def extract_video_url(obj: Any) -> str:
    if isinstance(obj, dict):
        for key in ("url", "video_url", "output_url"):
            val = obj.get(key)
            if isinstance(val, str) and val.startswith("https://"):
                return val
        for nested in ("video", "output", "result", "data", "file"):
            found = extract_video_url(obj.get(nested))
            if found:
                return found
    return ""


def generate_magi2_video(
    *,
    prompt: str,
    duration: int = 5,
    ratio: str = "16:9",
    generate_audio: bool = True,
    first_frame: str = "",
    last_frame: str = "",
    refs: list[str] | None = None,
    api_key: str = "",
    base_url: str = "",
    idempotency_key: str = "",
    poll_interval: int = 8,
    timeout_seconds: int = 600,
    out_path: str = "",
) -> dict[str, Any]:
    key = (api_key or os.environ.get("MODELPOP_API_KEY") or "").strip()
    if not key:
        raise ValueError("Set MODELPOP_API_KEY or pass --api-key (get a key at https://modelpop.dev).")
    root = (base_url or os.environ.get("MODELPOP_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    payload = build_magi2_payload(
        prompt=prompt,
        duration=duration,
        ratio=ratio,
        generate_audio=generate_audio,
        first_frame=first_frame,
        last_frame=last_frame,
        refs=refs,
    )
    idem = idempotency_key.strip() or f"magi2-{uuid.uuid4().hex[:16]}"
    created = _request_json("POST", f"{root}/v1/videos", key, payload=payload, idempotency_key=idem)
    task_id = str(created.get("id") or created.get("task_id") or (created.get("data") or {}).get("id") or "").strip()
    if not task_id:
        raise RuntimeError(f"No task id returned: {created}")

    deadline = time.time() + timeout_seconds
    status_data: dict[str, Any] = created
    while time.time() < deadline:
        status = str(status_data.get("status") or (status_data.get("data") or {}).get("status") or "").lower()
        if status in DONE_STATUSES:
            break
        if status in FAIL_STATUSES:
            raise RuntimeError(f"Task {task_id} failed (auto $0 refunded): {status_data}")
        time.sleep(poll_interval)
        status_data = _request_json("GET", f"{root}/v1/videos/{urllib.parse.quote(task_id, safe='')}", key)

    video_url = extract_video_url(status_data) or f"{root}/v1/videos/{urllib.parse.quote(task_id, safe='')}/content"
    if out_path:
        req = urllib.request.Request(
            video_url,
            headers={"Authorization": f"Bearer {key}", "User-Agent": "magi-2-api-python/1.0.0"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp, open(out_path, "wb") as fh:
            fh.write(resp.read())

    return {
        "task_id": task_id,
        "idempotency_key": idem,
        "video_url": video_url,
        "saved_to": out_path or None,
        "estimated_cost_usd": round(duration * 0.072, 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sand AI Magi-2 1080P Audio-Video CLI ($0.072/s via ModelPop AI)")
    parser.add_argument("--prompt", required=True, help="Scene + optional Audio: description")
    parser.add_argument("--duration", type=int, default=5, help="Integer seconds 4..30 (default: 5)")
    parser.add_argument("--ratio", default="16:9", choices=["16:9", "9:16", "1:1", "4:3", "3:4"])
    parser.add_argument("--no-audio", action="store_true", help="Disable native stereo audio")
    parser.add_argument("--first-frame", default="", help="Public https:// first frame image URL")
    parser.add_argument("--last-frame", default="", help="Public https:// last frame image URL")
    parser.add_argument("--ref", action="append", default=[], help="Public https:// reference image URL (repeatable)")
    parser.add_argument("--idempotency-key", default="", help="Optional deterministic Idempotency-Key")
    parser.add_argument("--out", default="", help="Optional local .mp4 path to save result")
    parser.add_argument("--api-key", default="", help="ModelPop API key (or set MODELPOP_API_KEY)")
    args = parser.parse_args()

    result = generate_magi2_video(
        prompt=args.prompt,
        duration=args.duration,
        ratio=args.ratio,
        generate_audio=not args.no_audio,
        first_frame=args.first_frame,
        last_frame=args.last_frame,
        refs=args.ref,
        api_key=args.api_key,
        idempotency_key=args.idempotency_key,
        out_path=args.out,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
