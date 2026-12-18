"""Local server for the reader's taps and Settings page (spec.md section 7.5).

Serves public/ at http://localhost:8788/ and turns Less / More / Undo / Settings
form posts into changes to config/me.yaml and data/. Binds 127.0.0.1 only.

    uv run --env-file .env scripts/server.py
"""

import html
import logging
import subprocess
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from jinja2 import Environment, FileSystemLoader

import desk
import research
import insights
import health
import history
import sqlite3
import ingest
import places
import reader
from ingest import (
    CENTRAL,
    ROOT,
    TEMPLATES,
    WINDOW,
    BuildError,
    FrontpagePayload,
    load_config,
    load_state,
    reassemble,
)

HOST, PORT = "127.0.0.1", 8788
MAX_BODY = 10_000
MAX_INTERESTS = 2_000
STATIC = {"/about.html": "text/html", "/feed.xml": "application/rss+xml"}

ENV = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True, trim_blocks=True, lstrip_blocks=True)
log = logging.getLogger("server")


def render_settings(**ctx) -> str:
    return ENV.get_template("settings.html.j2").render(**ctx)


def stamp(d: datetime) -> str:
    t = d.astimezone(CENTRAL)
    return f"{t:%a %b} {t.day}, {t.hour % 12 or 12}:{t:%M %p %Z}"


class Server(ThreadingHTTPServer):
    """A thread per connection, so an idle browser preconnect can't stall the rest.
    Actions still run one at a time: each holds the data/.lock flock."""

    daemon_threads = True

    def __init__(self, root: Path, port: int):
        super().__init__((HOST, port), Handler)
        self.root = root
        self.flash: str | None = None
        self.undo: str | None = None  # feedback key the banner's Undo button sends
        self.anchor: str | None = None  # story to land on after the redirect, so a tap keeps your place
        self.proc: subprocess.Popen | None = None
        self.clock = lambda: datetime.now(UTC)

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start_build(self, rerate: bool) -> bool:
        """Start a refresh in the background, through refresh.sh like the schedule (spec 7.4):
        its PATH finds pdftotext, and it takes the daily snapshot. False when one is already running."""
        if self.running():
            return False
        args = ["/bin/zsh", str(Path(__file__).with_name("refresh.sh"))] + (["--rerate"] if rerate else [])
        self.proc = subprocess.Popen(args, cwd=self.root)
        return True

    def say(self, text: str, undo: str | None = None, anchor: str | None = None) -> None:
        self.flash, self.undo, self.anchor = text, undo, anchor

    def take_banner(self) -> tuple[str | None, str | None]:
        out = (self.flash, self.undo)
        self.flash = self.undo = None
        return out


def make_server(root: Path = ROOT, port: int = PORT) -> Server:
    return Server(root, port)


# --- Actions (each runs under reader.locked) ------------------------------


def vote(srv: Server, story_id: str, v: str) -> None:
    root = srv.root
    order = [s.id for s in load_state(root / "data" / "frontpage.json")]
    story = next((s for s in load_state(root / "data" / "frontpage.json") if s.id == story_id), None)
    if story is None or v not in ("less", "more"):
        return srv.say("Already hidden or gone")
    rec = reader.add_vote(root, story, v, srv.clock())
    if v == "more":
        return srv.say(f'Noted: more like "{story.headline}"', rec["key"], story.id)
    k = order.index(story.id)
    neighbour = order[k + 1] if k + 1 < len(order) else (order[k - 1] if k else None)
    reader.stash(root, [story], "less", key=rec["key"])
    try:
        reassemble(root, srv.clock())
    except BuildError:
        reader.remove_vote(root, rec["key"])
        reader.unstash(root, {story.id})
        return srv.say("Can't hide the last reported story")
    srv.say(f'Hidden: "{story.headline}"', rec["key"], neighbour)


def undo(srv: Server, key: str) -> None:
    root = srv.root
    if not load_state(root / "data" / "frontpage.json"):
        # nothing is changed, so the vote and the hidden story are still there to undo later
        return srv.say("Can't undo right now: the page file is unreadable. Try again after the next build")
    rec = reader.remove_vote(root, key)
    if rec is None:
        return srv.say("Nothing to undo")
    if rec["vote"] != "less":
        return srv.say("Undone", anchor=rec["id"])
    back = [s for s in reader.unstash(root, {rec["id"]}) if s.published_at >= srv.clock() - WINDOW]
    if not back:
        return srv.say("Too old to restore; vote removed")
    reassemble(root, srv.clock(), restore=back)
    if not any(s.id == rec["id"] for s in load_state(root / "data/frontpage.json")):
        # Preserve a source-off stash so enabling it can restore the item.
        if not reader.load_me(root)["sources"].get(back[0].source_name, True):
            reader.stash(root, back, "source_off")
        return srv.say("Vote removed. This story is excluded by current settings")
    srv.say("Restored", anchor=rec["id"])


def toggle_source(srv: Server, name: str, on: bool) -> None:
    root = srv.root
    if name not in {s["name"] for s in load_config(root)[0]}:
        return srv.say("Unknown source")
    me = reader.load_me(root)
    me["sources"][name] = on
    if on:
        reader.save_me(root, me)
        ids = {i for i, e in reader.load_hidden(root).items()
               if e.get("reason") == "source_off" and e["story"].get("source_name") == name}
        back = [s for s in reader.unstash(root, ids) if s.published_at >= srv.clock() - WINDOW]
        if back:
            reassemble(root, srv.clock(), restore=back)
        if not srv.start_build(False):
            return srv.say(f"Turned on {name}. Refresh after the current build finishes")
        return srv.say(f"Turned on {name}. Fetching its stories…")
    stories = [s for s in load_state(root / "data" / "frontpage.json") if s.source_name == name]
    old = reader.load_me(root)
    reader.save_me(root, me)  # first, so the rebuilt footer leaves it out
    reader.stash(root, stories, "source_off")
    try:
        reassemble(root, srv.clock())
    except BuildError:
        reader.save_me(root, old)
        reader.unstash(root, {s.id for s in stories})
        return srv.say(f"Can't turn off {name}: it has the only reported story to lead with")
    srv.say(f"Turned off {name}")


def save_interests(srv: Server, text: str) -> None:
    me = reader.load_me(srv.root)
    me["interests"] = text.strip()[:MAX_INTERESTS]
    reader.save_me(srv.root, me)
    srv.say("Saved. Applies to the next build or Re-rate")


def rerate(srv: Server) -> None:
    srv.say("Re-rating… refresh in a minute" if srv.start_build(True) else "A build is already running")


# --- HTTP -----------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server: Server

    def log_message(self, fmt, *args):
        log.info("%s %s", self.address_string(), getattr(self, "path", "").partition("?")[0])

    def send(self, status: int, body: bytes = b"", ctype: str = "text/html; charset=utf-8", **headers) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")  # no clickjacking onto paid or destructive buttons
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def local_host(self) -> bool:
        """False for a DNS-rebound page: its requests carry its own hostname."""
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"localhost:{port}", f"127.0.0.1:{port}")

    def do_GET(self):
        if not self.local_host():
            return self.send(403, b"Forbidden", "text/plain")
        srv, path = self.server, self.path.split("?")[0]
        if path == "/sample":
            return self.send(200, sample_page(srv.clock()).encode())
        with reader.locked(srv.root, readonly=True):
            if path in research.PATHS + insights.PATHS:
                dashboard = path in insights.PATHS
                params = {k: v[0] for k, v in parse_qs(self.path.partition("?")[2]).items()}
                try:
                    context = (insights if dashboard else research).view(srv.root, path, params, srv.clock())
                except (ValueError, sqlite3.Error, OSError):
                    context = dict(error="Check history status with arb doctor. Resume paused history with arb history-on.")
                body = ENV.get_template("insights.html.j2" if dashboard else "research.html.j2").render(**context).encode()
                ctype = "text/html"
            elif path in desk.PATHS:
                params = {k: v[0] for k,v in parse_qs(self.path.partition("?")[2]).items()}
                try:
                    context = desk.view(srv.root, path, params, srv.clock())
                except (ValueError, OverflowError, sqlite3.Error, OSError):
                    context = dict(error="Check your dates and filters. Run arb doctor if the problem persists.")
                if path == "/week.txt" and "week" in context:
                    body = html.unescape(ENV.get_template("weekly.txt.j2").render(**context)).encode()
                    ctype = "text/plain"
                else:
                    body = ENV.get_template("desk.html.j2").render(**context).encode()
                    ctype = "text/html"
            elif path in ("/history", "/directory", "/changes", "/saved", "/event"):
                params = {k: v[0] for k, v in parse_qs(self.path.partition("?")[2]).items()}
                try:
                    context = history.view(srv.root, path, params)
                except (ValueError, sqlite3.Error, OSError):
                    context = dict(error="Check the event link or run arb doctor to inspect history.")
                body = ENV.get_template("history.html.j2").render(**context).encode()
                ctype = "text/html"
            elif path in ("/", "/index.html"):
                try:
                    payload = FrontpagePayload.model_validate_json((srv.root / "data/frontpage.json").read_bytes())
                    page = (srv.root / "public/index.html").read_text()
                    summary = health.summary(health.read(srv.root), payload.generated_at, srv.clock())
                    notice = '<p class="meta">' + html.escape(summary) + '</p>'
                    page = page.replace("<main>", "<main>" + notice + banner(*srv.take_banner()), 1)
                except (OSError, ValueError):
                    page = recovery_page(srv)
                body, ctype = page.encode(), "text/html"
            elif path in STATIC and (srv.root / "public" / path[1:]).exists():
                body, ctype = (srv.root / "public" / path[1:]).read_bytes(), STATIC[path]
            elif path == "/map":
                body, ctype = ENV.get_template("map.html.j2").render(**places.view(srv.root)).encode(), "text/html"
            elif path == "/settings":
                body, ctype = settings_page(srv).encode(), "text/html"
            else:
                body, ctype = None, None
        if body is None:
            return self.send(404, b"Not found", "text/plain")
        if path == "/week.txt" and ctype == "text/plain":
            return self.send(200, body, "text/plain; charset=utf-8",
                             **{"Content-Disposition": 'attachment; filename="ar-brew-week.txt"'})
        self.send(200, body, ctype + "; charset=utf-8")

    def do_POST(self):
        srv = self.server
        port = srv.server_address[1]
        origin = self.headers.get("Origin") or self.headers.get("Referer") or ""
        allowed = (f"http://localhost:{port}", f"http://127.0.0.1:{port}")
        if not self.local_host() or not any(origin == a or origin.startswith(a + "/") for a in allowed):
            return self.send(403, b"Forbidden", "text/plain")
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.send(400, b"Invalid content length", "text/plain")
        if size < 0 or size > MAX_BODY:
            return self.send(413, b"Too large", "text/plain")
        raw_form = self.rfile.read(size).decode(errors="replace")
        form = {k: v[0] for k, v in parse_qs(raw_form).items()}
        if self.path in ("/decision", "/intake", "/identity"):
            try:
                with reader.locked(srv.root):
                    handler = {"/identity": insights, "/intake": research, "/decision": desk}[self.path]
                    destination = handler.act(srv.root, form, srv.clock())
            except (KeyError, ValueError, OverflowError, OSError, sqlite3.Error) as exc:
                message = str(exc) if type(exc) is ValueError else "Check your entry and try again."
                return self.send(400, ENV.get_template("desk.html.j2").render(error=message).encode())
            return self.send(303, Location=destination)
        if self.path == "/research":
            form = {k: v[0] for k, v in parse_qs(raw_form, keep_blank_values=True).items()}
            try:
                with reader.locked(srv.root):
                    destination = history.act(srv.root, form, srv.clock())
                    if form["action"] in ("review", "undo") and (srv.root / "data/frontpage.json").exists():
                        ingest.render_saved(srv.root, archived=True)
            except (KeyError, ValueError, OSError, sqlite3.Error, BuildError) as exc:
                message = str(exc) if type(exc) is ValueError else "Check your entry and run arb doctor if needed."
                page = ENV.get_template("history.html.j2").render(error=message)
                return self.send(400, page.encode())
            return self.send(303, Location=destination)
        back = "/settings" if self.path in ("/source", "/interests", "/rerate") else "/"
        if form.get("back") in ("/", "/settings"):
            back = form["back"]
        actions = {
            "/vote": lambda: vote(srv, form.get("id", ""), form.get("v", "")),
            "/undo": lambda: undo(srv, form.get("key", "")),
            "/source": lambda: toggle_source(srv, form.get("name", ""), form.get("on") == "1"),
            "/interests": lambda: save_interests(srv, form.get("text", "")),
            "/refresh": lambda: srv.say("Refreshing. Check Settings for results" if srv.start_build(False)
                                        else "A build is already running"),
            "/rerate": lambda: rerate(srv),
        }
        if self.path not in actions:
            return self.send(404, b"Not found", "text/plain")
        srv.anchor = None
        try:
            with reader.locked(srv.root):
                actions[self.path]()
        except Exception as exc:
            log.error("%s failed · %s", self.path, type(exc).__name__)
            srv.say("Something went wrong. Run arb doctor")
        self.send(303, Location=back + (f"#s{srv.anchor}" if back == "/" and srv.anchor else ""))


def sample_page(now):
    stories = [ingest.TopLead(id=f"{i:016x}", headline=title, url="https://example.org/",
                              source_name="Example Gazette", published_at=now,
                              column=column, impact=3, status=status)
               for i, (title, column, status) in enumerate([
                   ("Sample brewery announces a second taproom", "board", "reported"),
                   ("Example distributor adds a local brand", "board", "reported"),
                   ("Council considers a Sunday sales resolution", "rules", "proposed"),
                   ("Sample brewery releases its winter ale", "on_tap", "reported")])]
    payload = ingest.assemble(stories[0], ingest.fill_columns(stories, stories[0]), now)
    return ingest.render_page(payload, ["Example Gazette"], sample=True)


def recovery_page(srv):
    return ENV.from_string("""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>The AR Brew · Start</title>
    <main style="font:18px/1.6 system-ui;max-width:42rem;margin:3rem auto;padding:1rem">
    <h1>The AR Brew</h1><p>{{ flash or "No readable edition yet." }}</p><p>{{ summary }}</p>
    <p><a href="/desk">Decision desk</a> · <a href="/history">Research history</a> · <a href="/sample">Read a fictional sample for free</a> · <a href="/settings">Settings and diagnostics</a></p>
    <p>Run <code>arb render</code> for missing HTML or <code>arb restore good</code> to preview recovery.</p>
    <p>Refresh sends feed text and any reader profile to OpenRouter. Configure the key first.</p>
    <form method="post" action="/refresh"><button style="font:inherit;padding:12px">Refresh · may cost money</button></form>
    </main></html>""").render(flash=srv.take_banner()[0],
                             summary=health.summary(health.read(srv.root), None, srv.clock()))


def banner(text: str | None, key: str | None) -> str:
    if not text:
        return ""
    # fixed to the bottom of the window: in view wherever the tap left you
    style = ("position:fixed;left:8px;right:8px;bottom:8px;z-index:1;margin:0 auto;max-width:720px;"
             "padding:8px 12px;background:#FAFAF9;border:2px solid #111827;border-radius:6px;text-align:center")
    out = f'<div role="status" style="{style}">{html.escape(text)}'
    if key:
        out += (f' <form class="fb" method="post" action="/undo"><input type="hidden" name="key" value="{html.escape(key)}">'
                f'<input type="hidden" name="back" value="/"><button>Undo</button></form>')
    return out + "</div>"


def settings_page(srv: Server) -> str:
    root = srv.root
    flash, _ = srv.take_banner()
    try:
        generated = FrontpagePayload.model_validate_json((root / "data/frontpage.json").read_text()).generated_at
        updated = stamp(generated)
    except (OSError, ValueError):
        generated, updated = None, "never"
    report = health.read(root)
    return render_settings(
        interests=reader.load_me(root)["interests"],
        sources=[{"name": s["name"], "on": s.get("enabled", True)} for s in load_config(root)[0]],
        votes=list(reversed(reader.load_feedback(root)))[:40],
        running=srv.running(),
        updated=updated,
        last_result=None,
        summary=health.summary(report, generated, srv.clock()),
        checks=report.get("sources", []),
        limit=health.limit(),
        model=ingest.model(),
        flash=flash,
        profile=reader.reader_profile(root),
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    srv = make_server()
    log.info("serving http://localhost:%d/", PORT)
    srv.serve_forever()


if __name__ == "__main__":
    main()
