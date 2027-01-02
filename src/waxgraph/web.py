"""Local single-column workbench server for WaxGraph (pure stdlib).

Routes
------
GET  /                 single-file HTML workbench (token is read client-side from ?token=)
GET  /map?token=...    the build-time honeycomb_map.html (static in this milestone)
GET  /api/state        pulse / stats / write_enabled / human_actors
GET  /api/search?q=    structured search -> answer cards (zero-LLM)
GET  /api/review       pending hypothesis edges
GET  /api/note?path=   raw note text (read-only "查看原文")
POST /api/feedback     human review vote (requires --allow-write, token, Origin/Host)

Security: bound to 127.0.0.1 only, local token in ``X-Wax-Token`` (or ``?token=``),
Host/Origin checks against DNS rebinding + cross-site POST, no note edits, no
note deletions.  Writes are limited to feedback votes (human_actors allow-list)
and retrieval logging.
"""
from __future__ import annotations

import hmac
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, cartography, core, llm, sleep

TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "workbench.html")
MAX_BODY = 64 * 1024


class WorkbenchHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class _Ctx:
    def __init__(self, db_path: str, vault_dir: str | None, cfg_path: str, token: str,
                 allow_write: bool):
        self.db_path = db_path
        self.vault_dir = vault_dir
        self.cfg_path = cfg_path
        self.token = token
        self.allow_write = allow_write
        self.state_dir = os.path.dirname(os.path.abspath(db_path))
        self.map_lock = threading.Lock()
        self.map_cache: dict = {"key": None, "html": None}


def _load_html() -> str:
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        return f.read()


def _allowed_hosts(port: int) -> set[str]:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    if port == 80:
        hosts |= {"127.0.0.1", "localhost", "[::1]"}
    return hosts


def _allowed_origins(port: int) -> set[str]:
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"}
    if port == 80:
        origins |= {"http://127.0.0.1", "http://localhost", "http://[::1]"}
    return origins


class WorkbenchHandler(BaseHTTPRequestHandler):
    server_version = "WaxGraphWorkbench/" + __version__
    protocol_version = "HTTP/1.1"

    # -- helpers -----------------------------------------------------------
    @property
    def ctx(self) -> _Ctx:
        return self.server.ctx  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args) -> None:  # keep terminal quiet
        pass

    def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: object) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        return host in _allowed_hosts(self.server.server_address[1])

    def _origin_ok(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True  # non-browser clients still need the token
        return origin in _allowed_origins(self.server.server_address[1])

    def _token_ok(self, qs: dict[str, list[str]]) -> bool:
        given = self.headers.get("X-Wax-Token") or (qs.get("token") or [""])[0]
        return bool(given) and hmac.compare_digest(str(given), self.ctx.token)

    def _deny_if_bad_host(self) -> bool:
        if not self._host_ok():
            self._json(403, {"ok": False, "error": "forbidden Host header (localhost only)"})
            return True
        return False

    # -- GET ----------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        if self._deny_if_bad_host():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            try:
                html = _load_html()
            except OSError as e:
                self._json(500, {"ok": False, "error": f"workbench template missing: {e}"})
                return
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return

        # every other route is protected by the local token
        if not self._token_ok(qs):
            self._json(403, {"ok": False, "error": "missing or invalid local token (use the URL printed by `waxgraph init`)"})
            return

        if path == "/map":
            analysis_path = os.path.join(self.ctx.state_dir, "analysis.json")
            if os.path.exists(analysis_path):
                try:
                    st = os.stat(analysis_path)
                    key = (st.st_mtime_ns, st.st_size)
                    with self.ctx.map_lock:
                        cached = self.ctx.map_cache.get("html") if self.ctx.map_cache.get("key") == key else None
                    if cached is None:
                        with open(analysis_path, encoding="utf-8") as f:
                            analysis = json.load(f)
                        cached = cartography.render_honeycomb_html(analysis)
                        with self.ctx.map_lock:
                            self.ctx.map_cache = {"key": key, "html": cached}
                    self._send(200, cached.encode("utf-8"), "text/html; charset=utf-8")
                    return
                except Exception as e:
                    self._json(500, {"ok": False, "error": f"map render failed: {e}"})
                    return
            map_path = os.path.join(self.ctx.state_dir, "honeycomb_map.html")
            if not os.path.exists(map_path):
                self._json(404, {"ok": False, "error": "honeycomb_map.html not found — run `waxgraph build` or `waxgraph init` first"})
                return
            with open(map_path, "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
            return

        if path == "/api/state":
            try:
                st = core.state(self.ctx.db_path, cfg_path=self.ctx.cfg_path)
                cfg = sleep.load_config(self.ctx.cfg_path)
            except Exception as e:  # missing DB etc.
                self._json(503, {"ok": False, "error": str(e)})
                return
            humans = cfg.get("human_actors") or []
            llm_on = llm.llm_configured(cfg)
            self._json(200, {
                "ok": True,
                "version": __version__,
                "vault_name": os.path.basename(os.path.abspath(self.ctx.vault_dir)) if self.ctx.vault_dir else "",
                "stats": st["stats"],
                "pending_hypotheses": st["pending_hypotheses"],
                "last_nrem_at": st["last_nrem_at"],
                "metabolism_enabled": st["metabolism_enabled"],
                "write_enabled": bool(self.ctx.allow_write),
                "human_actors": humans if isinstance(humans, list) else [],
                "weekly": st.get("weekly"),
                "distill_week": st.get("distill_week"),
                "llm_enabled": llm_on,
                "llm_model": (cfg.get("llm_model") if llm_on else ""),
                "distill_backend": cfg.get("distill_backend", "extractive"),
            })
            return

        if path == "/api/search":
            q = (qs.get("q") or [""])[0].strip()
            if not q:
                self._json(400, {"ok": False, "error": "q is required"})
                return
            try:
                k = max(1, min(30, int((qs.get("k") or ["8"])[0])))
                hops = max(0, min(4, int((qs.get("hops") or ["2"])[0])))
                res = core.op_search_with_synthesis(
                    self.ctx.db_path, q, k=k, hops=hops, log=True, vault_dir=self.ctx.vault_dir,
                    cfg_path=self.ctx.cfg_path,
                )
            except ValueError:
                self._json(400, {"ok": False, "error": "k/hops must be integers"})
                return
            except Exception as e:
                self._json(500, {"ok": False, "error": str(e)})
                return
            self._json(200, {"ok": True, "search": res})
            return

        if path == "/api/review":
            try:
                items = core.review_queue(self.ctx.db_path)
            except Exception as e:
                self._json(500, {"ok": False, "error": str(e)})
                return
            self._json(200, {"ok": True, "items": items})
            return

        if path in ("/api/distill", "/api/weekly"):
            week = (qs.get("week") or [None])[0]
            try:
                data = core.distill_cards(self.ctx.db_path, week=week)
                st = core.state(self.ctx.db_path, cfg_path=self.ctx.cfg_path)
            except Exception as e:
                self._json(500, {"ok": False, "error": str(e)})
                return
            self._json(200, {"ok": True, **data, "weekly": st.get("weekly")})
            return

        if path == "/api/note":
            rel = (qs.get("path") or [""])[0]
            if not rel or not self.ctx.vault_dir:
                self._json(404, {"ok": False, "error": "vault directory unavailable"})
                return
            root = os.path.realpath(self.ctx.vault_dir)
            full = os.path.realpath(os.path.join(root, rel))
            try:
                inside = os.path.commonpath([root, full]) == root
            except ValueError:
                inside = False
            if not inside or not os.path.isfile(full):
                self._json(404, {"ok": False, "error": "note not found"})
                return
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    text = f.read(400_000)
            except OSError as e:
                self._json(500, {"ok": False, "error": str(e)})
                return
            self._json(200, {"ok": True, "path": rel, "text": text})
            return

        self._json(404, {"ok": False, "error": "not found"})

    # -- POST ---------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        if self._deny_if_bad_host():
            return
        parsed = urlparse(self.path)
        if parsed.path not in ("/api/feedback", "/api/distill/review", "/api/sleep"):
            self._json(404, {"ok": False, "error": "not found"})
            return
        if not self._origin_ok():
            self._json(403, {"ok": False, "error": "forbidden Origin"})
            return
        if not self._token_ok(parse_qs(parsed.query)):
            self._json(403, {"ok": False, "error": "missing or invalid local token"})
            return
        if not self.ctx.allow_write:
            self._json(403, {"ok": False, "error": "workbench is read-only; start with --allow-write (and consent) to enable human review"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self._json(413 if length > MAX_BODY else 400, {"ok": False, "error": "invalid Content-Length"})
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("JSON object expected")
        except Exception as e:
            self._json(400, {"ok": False, "error": f"invalid JSON body: {e}"})
            return
        if parsed.path == "/api/feedback":
            verdict = str(data.get("verdict") or "").strip().lower()
            if verdict not in ("accepted", "rejected"):
                self._json(400, {"ok": False, "error": "verdict must be accepted or rejected"})
                return
            try:
                edge_id = int(data.get("edge_id"))
            except (TypeError, ValueError):
                self._json(400, {"ok": False, "error": "edge_id (integer) is required"})
                return
            actor = str(data.get("actor") or "").strip()
            if not actor:
                self._json(400, {"ok": False, "error": "actor is required (must be listed in human_actors)"})
                return
            res = core.op_feedback(
                self.ctx.db_path, verdict=verdict, edge_id=edge_id, note=str(data.get("note") or ""),
                cfg_path=self.ctx.cfg_path, actor=actor, evidence=str(data.get("evidence") or ""),
                via="web",
            )
            status = 200 if res.get("ok") else 403
            self._json(status, res)
            return

        if parsed.path == "/api/distill/review":
            card_id = str(data.get("card_id") or "").strip()
            actor = str(data.get("actor") or "").strip()
            if not card_id:
                self._json(400, {"ok": False, "error": "card_id is required"})
                return
            if not actor:
                self._json(400, {"ok": False, "error": "actor is required (must be listed in human_actors)"})
                return
            res = core.mark_distill_reviewed(self.ctx.db_path, card_id, actor=actor,
                                             cfg_path=self.ctx.cfg_path, via="web")
            self._json(200 if res.get("ok") else 403, res)
            return

        # /api/sleep
        dry_run = data.get("dry_run", True)
        if not isinstance(dry_run, bool):
            self._json(400, {"ok": False, "error": "dry_run must be a boolean"})
            return
        if (not dry_run) and (data.get("confirm") is not True):
            self._json(400, {"ok": False, "error": "apply requires confirm=true (preview first with dry_run=true)"})
            return
        try:
            res = core.op_sleep(self.ctx.db_path, vault_dir=self.ctx.vault_dir,
                                cfg_path=self.ctx.cfg_path, dry_run=dry_run)
        except Exception as e:
            self._json(500, {"ok": False, "error": str(e)})
            return
        ok = res.get("status") in ("ok", "paused")
        self._json(200 if ok else 500, {"ok": ok, "report": res, "backup": res.get("backup")})


def create_server(
    db_path: str,
    vault_dir: str | None = None,
    cfg_path: str | None = None,
    port: int = 8765,
    allow_write: bool = False,
    host: str = "127.0.0.1",
) -> WorkbenchHTTPServer:
    """Create (but do not start) a local workbench server.  Call serve_forever()."""
    db_path = os.path.abspath(db_path)
    state_dir = os.path.dirname(db_path)
    cfg_path = cfg_path or os.path.join(state_dir, "waxgraph.json")
    sleep.ensure_config(cfg_path)
    cfg = sleep.load_config(cfg_path)
    token = str(cfg.get("web_token_hex") or "")
    if not token:
        token = sleep.ensure_config(cfg_path) and str(sleep.load_config(cfg_path).get("web_token_hex") or "")
    ctx = _Ctx(db_path, vault_dir, cfg_path, token, allow_write)
    server = WorkbenchHTTPServer((host, port), WorkbenchHandler)
    server.ctx = ctx  # type: ignore[attr-defined]
    return server


def serve_workbench(
    db_path: str,
    vault_dir: str | None = None,
    cfg_path: str | None = None,
    port: int = 8765,
    allow_write: bool = False,
) -> None:
    """Blocking local workbench server."""
    server = create_server(db_path, vault_dir=vault_dir, cfg_path=cfg_path, port=port, allow_write=allow_write)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


def start_workbench(
    db_path: str,
    vault_dir: str | None = None,
    cfg_path: str | None = None,
    port: int = 8765,
    allow_write: bool = False,
) -> tuple[WorkbenchHTTPServer, threading.Thread]:
    """Start the workbench in a daemon thread (used by tests and dual-mode serve)."""
    server = create_server(db_path, vault_dir=vault_dir, cfg_path=cfg_path, port=port, allow_write=allow_write)
    thread = threading.Thread(target=server.serve_forever, name="waxgraph-workbench", daemon=True)
    thread.start()
    return server, thread


def workbench_url(port: int, token: str) -> str:
    return f"http://127.0.0.1:{port}/?token={token}"
