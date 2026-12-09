"""A stand-in for the Anthropic Messages API that transcribes one known PDF.

The OCR tutorial runs in CI without an API key: this server answers vision
requests for the pages of ``tests/fixtures/pdf/scanned.pdf`` with their true
text, so everything around the model call (rendering, litellm, caching,
provenance) runs for real. Point litellm at it with
``ANTHROPIC_API_BASE=http://127.0.0.1:PORT``.

Usage:
    python scripts/fake_vision.py PORT
"""

from __future__ import annotations

import base64
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from knowledge.ocr import render_pages  # noqa: E402

SCANNED = ROOT / "tests" / "fixtures" / "pdf" / "scanned.pdf"
#: What each page of scanned.pdf says (the scan of running-header.pdf).
PAGES = {
    1: "# Manual",
    2: "## Chapter 1\n\nContent of chapter 1.",
    3: "## Chapter 2\n\nContent of chapter 2.",
    4: "## Chapter 3\n\nContent of chapter 3.",
    5: "## Chapter 4\n\nContent of chapter 4.",
}


def answers() -> dict[bytes, str]:
    images = render_pages(SCANNED.read_bytes(), list(PAGES), str(SCANNED))
    return {image: PAGES[number] for number, image in images.items() if image}


ANSWERS = answers()


def images_in(request: dict[str, Any]) -> list[bytes]:
    found = []
    for message in request.get("messages", []):
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            source = block.get("source", {}) if isinstance(block, dict) else {}
            if block.get("type") == "image" and source.get("type") == "base64":
                found.append(base64.b64decode(source["data"]))
    return found


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - the http.server hook name
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
        known = [ANSWERS[image] for image in images_in(body) if image in ANSWERS]
        if not known:
            self.reply(
                400,
                {
                    "type": "error",
                    "error": {"type": "invalid_request_error", "message": "unknown page image"},
                },
            )
            return
        self.reply(
            200,
            {
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": body.get("model", "fake"),
                "content": [{"type": "text", "text": known[0]}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    def do_GET(self) -> None:  # noqa: N802 - readiness probe
        self.reply(200, {"ok": True})

    def reply(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        del format, args


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
