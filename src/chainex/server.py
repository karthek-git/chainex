"""The HTTP service: the six calls of the interface, plus a few for the user interface.

    python -m chainex.server

Environment: DB_PATH, PORT, OPENAI_API_KEY (read only from here), OPENAI_MODEL.
"""

from __future__ import annotations

import json
import mimetypes
import os
import shutil
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SRC = Path(__file__).resolve().parents[1]
KIT = SRC.parent / "challenge"  # the starter kit: planner/, tests/, data/
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

def load_env_file(path: Path) -> None:
    """Read KEY=value lines of a local .env file into the environment. Variables that are already set win,
    so in the final test the real environment (OPENAI_API_KEY) is what counts. Empty values are skipped."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value and key.strip() not in os.environ:
            os.environ[key.strip()] = value


load_env_file(SRC.parent / ".env")  # before the modules below read their settings

from chainex.interpreter import Interpreter, OpenAIInterpreter  # noqa: E402
from chainex.bonus.service import BonusError, BonusService  # noqa: E402
from chainex.bonus.signals import Analyst, OpenAIAnalyst  # noqa: E402
from chainex.session import Session  # noqa: E402

FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR", SRC / "web" / "dist"))


def make_handler(session: Session, bonus: BonusService):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        # --- responses -------------------------------------------------------------------------------------

        def reply(self, body, status: int = 200) -> None:
            payload = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(payload)

        def serve_static(self, path: str) -> bool:
            if not FRONTEND_DIR.is_dir():
                return False
            target = (FRONTEND_DIR / path.lstrip("/")).resolve()
            if path in ("", "/") or not target.is_file():
                target = FRONTEND_DIR / "index.html"
            if not target.is_file() or FRONTEND_DIR.resolve() not in [target.resolve(), *target.resolve().parents]:
                return False
            payload = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return True

        def read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("The body must be a JSON object.")
            return body

        # --- routes ----------------------------------------------------------------------------------------

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/health":
                return self.reply({"status": "ok"}) if session.ready else self.reply({"status": "starting"}, 503)
            if not session.ready:
                return self.reply({"error": "starting"}, 503)
            try:
                if path == "/plan":
                    return self.reply(session.plan())
                if path == "/rules":
                    return self.reply(session.rules())
                if path == "/api/state":
                    return self.reply(session.state())
                if path == "/api/plan/summary":
                    return self.reply(session.plan_summary())
                if path == "/api/history":
                    return self.reply(session.history())
                if path == "/api/bonus/state":
                    return self.reply(bonus.state())
            except Exception as error:
                traceback.print_exc()
                return self.reply({"error": str(error)}, 500)
            if not self.serve_static(path):
                self.reply({"error": "unknown path"}, 404)

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            if not session.ready:
                return self.reply({"error": "starting"}, 503)
            try:
                body = self.read_json()
                if path == "/reset":
                    session.reset()
                    return self.reply({"status": "ok"})
                if path == "/message":
                    text, files = body.get("text", ""), body.get("files") or []
                    if not isinstance(text, str) or not isinstance(files, list):
                        return self.reply({"error": "text must be a string and files a list"}, 400)
                    return self.reply(session.message(text, files))
                if path == "/approve":
                    return self.reply(session.approve())
                if path == "/api/reject":
                    return self.reply(session.reject())
                if path == "/api/bonus/news":
                    return self.reply(bonus.run_news())
                if path == "/api/bonus/inquiries":
                    ids = body.get("supplier_ids") or []
                    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
                        return self.reply({"error": "supplier_ids must be a list of numbers"}, 400)
                    return self.reply(bonus.run_inquiries(ids))
                if path == "/api/bonus/replies":
                    return self.reply(bonus.run_replies())
                if path == "/api/bonus/review":
                    return self.reply(bonus.review(str(body.get("id", ""))))
                self.reply({"error": "unknown path"}, 404)
            except BonusError as error:
                self.reply({"error": str(error)}, 400)
            except (ValueError, json.JSONDecodeError) as error:
                self.reply({"error": f"bad request: {error}"}, 400)
            except Exception as error:
                traceback.print_exc()
                self.reply({"error": str(error)}, 500)

        def log_message(self, format: str, *arguments) -> None:
            print(f"{self.command} {self.path}", flush=True)

    return Handler


def serve(session: Session, port: int, bonus: BonusService) -> ThreadingHTTPServer:
    """Listen first, so that /health answers (503) while the basic plan is prepared; then become ready."""
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(session, bonus))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session.start()
    return server


def locate_state() -> tuple[str, str | None]:
    """Where the working database and the saved state are.

    The final test sets DB_PATH and never sets STATE_DIR: it uses that database and saves nothing. A local run sets
    neither, and keeps the working database and the saved state in state/persist/ at the repository root; the
    starter kit's own files in challenge/ are never written.
    """
    if os.environ.get("DB_PATH"):
        return os.environ["DB_PATH"], os.environ.get("STATE_DIR") or None
    state_dir = Path(os.environ.get("STATE_DIR") or SRC.parent / "state" / "persist")
    state_dir.mkdir(parents=True, exist_ok=True)
    database_path = state_dir / "db.sqlite"
    if not database_path.exists():
        shutil.copyfile(KIT / "data" / "db.sqlite", database_path)
    return str(database_path), str(state_dir)


def main(interpreter: Interpreter | None = None, analyst: Analyst | None = None) -> None:
    database_path, state_dir = locate_state()
    port = int(os.environ.get("PORT", "8000"))
    session = Session(database_path, interpreter or OpenAIInterpreter(), state_dir=state_dir)
    bonus = BonusService(session, KIT, analyst or OpenAIAnalyst(), state_dir=state_dir)
    print(f"Preparing the basic plan ...", flush=True)
    server = serve(session, port, bonus)
    print(f"Ready on port {port}.", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
