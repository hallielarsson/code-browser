#!/usr/bin/env python3
"""Serves the code browser for a folder, and keeps the comments made on it.

    python3 serve.py ROOT [PORT]          (PORT defaults to 8766; only this computer can reach it)

Comments are saved in comments/<folder name>.json next to this script. That file is how Claude reads them.
Every write needs the header X-Code-Browser: 1, so a web page from somewhere else cannot add comments.
Claude replies with the same API:  curl -s -X POST -H 'X-Code-Browser: 1' -H 'Content-Type: application/json' \\
    -d '{"by":"claude","body":"..."}' http://127.0.0.1:8766/comments/<id>/replies
"""
import json, os, re, sys, threading, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import build

HERE = Path(__file__).parent
LOCK = threading.Lock()
MAX_BODY_CHARS, MAX_QUOTE_CHARS, MAX_REQUEST_BYTES = 4000, 2000, 20_000
PEOPLE = {"you", "claude"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    """Comments in one JSON file, written whole and moved into place so a reader never sees half a file."""
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(exist_ok=True)

    def read(self):
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def write(self, comments):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(comments, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)


def make_handler(root: Path, store: Store, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, kind="application/json"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def fail(self, status, message):
            self.send(status, json.dumps({"error": message}))

        def allowed(self, writing):
            if self.headers.get("Host") not in allowed_hosts:
                self.fail(403, "Unknown host.")
                return False
            if writing and self.headers.get("X-Code-Browser") != "1":
                self.fail(403, "Missing X-Code-Browser header.")
                return False
            return True

        def read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_REQUEST_BYTES:
                self.fail(413, "Too large.")
                return None
            try:
                value = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self.fail(400, "Not JSON.")
                return None
            if not isinstance(value, dict):
                self.fail(400, "Expected an object.")
                return None
            return value

        def do_GET(self):
            if not self.allowed(False):
                return
            if self.path in ("/", "/index.html"):
                page, _, _ = build.render(root)   # rebuilt on every load, so the page always shows the code as it is now
                return self.send(200, page, "text/html")
            if self.path == "/comments":
                with LOCK:
                    return self.send(200, json.dumps(store.read(), ensure_ascii=False))
            self.fail(404, "Not found.")

        def do_POST(self):
            if not self.allowed(True):
                return
            body = self.read_json()
            if body is None:
                return
            text = str(body.get("body", "")).strip()
            with LOCK:
                comments = store.read()
                if self.path == "/comments":
                    _, files, _ = build.render(root)
                    by_path = {f["path"]: f for f in files}
                    file = by_path.get(body.get("file"))
                    start, end = body.get("startLine"), body.get("endLine")
                    if file is None:
                        return self.fail(400, "Unknown file.")
                    count = len(file["text"].split("\n"))
                    if not (isinstance(start, int) and isinstance(end, int) and 1 <= start <= end <= count):
                        return self.fail(400, "Lines are outside the file.")
                    if not text or len(text) > MAX_BODY_CHARS:
                        return self.fail(400, f"A comment needs 1 to {MAX_BODY_CHARS} characters.")
                    comment = {
                        "id": uuid.uuid4().hex[:8], "file": file["path"], "startLine": start, "endLine": end,
                        "quote": "\n".join(file["text"].split("\n")[start - 1:end])[:MAX_QUOTE_CHARS],
                        "body": text, "by": "you", "at": now(), "status": "open", "replies": [],
                    }
                    comments.append(comment)
                    store.write(comments)
                    return self.send(201, json.dumps(comment, ensure_ascii=False))
                match = re.fullmatch(r"/comments/([0-9a-f]{8})/replies", self.path)
                if match:
                    comment = next((c for c in comments if c["id"] == match.group(1)), None)
                    by = body.get("by")
                    if comment is None:
                        return self.fail(404, "No such comment.")
                    if by not in PEOPLE or not text or len(text) > MAX_BODY_CHARS:
                        return self.fail(400, "A reply needs a known sender and 1 to 4000 characters.")
                    comment["replies"].append({"by": by, "body": text, "at": now()})
                    store.write(comments)
                    return self.send(201, json.dumps(comment, ensure_ascii=False))
                match = re.fullmatch(r"/comments/([0-9a-f]{8})/status", self.path)
                if match:
                    comment = next((c for c in comments if c["id"] == match.group(1)), None)
                    if comment is None:
                        return self.fail(404, "No such comment.")
                    if body.get("status") not in ("open", "resolved"):
                        return self.fail(400, "Status is open or resolved.")
                    comment["status"] = body["status"]
                    store.write(comments)
                    return self.send(200, json.dumps(comment, ensure_ascii=False))
            self.fail(404, "Not found.")

        def do_DELETE(self):
            if not self.allowed(True):
                return
            match = re.fullmatch(r"/comments/([0-9a-f]{8})", self.path)
            if not match:
                return self.fail(404, "Not found.")
            with LOCK:
                comments = store.read()
                kept = [c for c in comments if c["id"] != match.group(1)]
                if len(kept) == len(comments):
                    return self.fail(404, "No such comment.")
                store.write(kept)
            self.send(200, "{}")

    return Handler


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    root = Path(sys.argv[1]).resolve()
    port = int(sys.argv[2]) if len(sys.argv) == 3 else 8766
    store = Store(HERE / "comments" / f"{root.name}.json")
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(root, store, port))
    print(f"Code browser for {root}\nhttp://127.0.0.1:{port}/   comments: {store.path}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
