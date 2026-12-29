#!/usr/bin/env python3
"""The program behind the Ask window of a mARScom station. Standard library only.

POST /ask  question JSON -> answer JSON   (the message core sends it)
GET  /health -> ok

It listens on 127.0.0.1 only. For each question it starts your own Claude Code or
Codex, headless, with full tools and no permission prompts. That program runs in a
process of its own, so a restart of this service or of the core loses no answer.

    ask_runner.py           serve
    ask_runner.py --check   ask one test question through the message core

Settings (environment, or ~/.config/mars-ask/env for the service):
MARS_ASK_AGENT claude|codex, MARS_ASK_CLAUDE_BIN, MARS_ASK_CODEX_BIN,
MARS_ASK_PORT (7381), MARS_ASK_WAIT (seconds an answer may take before "still
working", 300), MARS_ASK_JOB_TIMEOUT (seconds before a stuck AI program is
stopped, 3600), MARS_ASK_DATA (where questions are saved, ./questions).
"""
import fcntl
import json
import logging
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 1 << 20
log = logging.getLogger("mars_ask")

ALPHA = re.compile(r"^alpha-[0-9]+$")
DATETIME = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?([Zz]|[+-][0-9]{2}:[0-9]{2})$")
STATION_STR = ("build", "version", "profile", "language", "emcon")
STATION_LISTS = ("services", "radios", "receivers", "errors")
THREAD_ID = re.compile(r"^[0-9a-f]{32}$")
THREAD_IDLE = 30 * 60
LABEL_MAX = 120

STILL_WORKING = ["Still working on your earlier question.",
                 'Ask "is it done?" in a few minutes. Do not ask for the same change twice.']
STOPPED = ["The earlier task stopped before it finished, for example at a restart or a power cut.",
           "Ask for it again."]


class Invalid(ValueError):
    pass


def _obj(value, keys, where, optional=()):
    if not isinstance(value, dict):
        raise Invalid(f"{where}: object expected")
    if set(value) - set(keys) - set(optional):
        raise Invalid(f"{where}: unexpected key")
    missing = set(keys) - set(value)
    if missing:
        raise Invalid(f"{where}: missing {sorted(missing)[0]}")
    return value


def _str(value, where, nonempty=False):
    if not isinstance(value, str) or (nonempty and not value):
        raise Invalid(f"{where}: string expected")
    return value


def _strs(value, where):
    if not isinstance(value, list):
        raise Invalid(f"{where}: array expected")
    for i, item in enumerate(value):
        _str(item, f"{where}[{i}]")
    return value


def _int(value, low, high, where):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Invalid(f"{where}: integer {low}-{high} expected")


def validate_question(q):
    """Shape check against schema/question.schema.json. Raises Invalid."""
    _obj(q, ("version", "unit", "asked_at", "question", "screen", "station"), "question",
         optional=("thread", "choice"))
    if q["version"] != "1":
        raise Invalid("version must be 1")
    if not ALPHA.match(_str(q["unit"], "unit")):
        raise Invalid("unit: set help-unit in appliance.conf to alpha-1")
    if not DATETIME.match(_str(q["asked_at"], "asked_at")):
        raise Invalid("asked_at must be an RFC 3339 date-time")
    _str(q["question"], "question", nonempty=True)
    if "thread" in q:
        _str(q["thread"], "thread", nonempty=True)
    if "choice" in q:
        _int(q["choice"], 1, 9, "choice")
        if "thread" not in q:
            raise Invalid("choice requires thread")
    screen = _obj(q["screen"], ("id", "lines", "elements"), "screen")
    _str(screen["id"], "screen.id", nonempty=True)
    _strs(screen["lines"], "screen.lines")
    if not isinstance(screen["elements"], list):
        raise Invalid("screen.elements: array expected")
    for i, el in enumerate(screen["elements"]):
        _obj(el, ("testid", "text"), f"screen.elements[{i}]")
        _str(el["testid"], f"screen.elements[{i}].testid", nonempty=True)
        _str(el["text"], f"screen.elements[{i}].text")
    st = _obj(q["station"], STATION_STR + STATION_LISTS, "station")
    for k in STATION_STR:
        _str(st[k], f"station.{k}")
    for k in STATION_LISTS:
        _strs(st[k], f"station.{k}")
    return q


def validate_answer(a):
    """Shape check against schema/answer.schema.json. Raises Invalid."""
    _obj(a, ("version", "question_id", "status", "lines"), "answer",
         optional=("highlights", "thread", "choices"))
    if a["version"] != "1":
        raise Invalid("version must be 1")
    _str(a["question_id"], "question_id", nonempty=True)
    if a["status"] not in ("answered", "not-reachable", "refused"):
        raise Invalid("status not allowed")
    if not _strs(a["lines"], "lines"):
        raise Invalid("lines: nonempty array expected")
    if "highlights" in a:
        if not isinstance(a["highlights"], list):
            raise Invalid("highlights: array expected")
        for i, h in enumerate(a["highlights"]):
            _obj(h, ("testid",), f"highlights[{i}]", optional=("step",))
            _str(h["testid"], f"highlights[{i}].testid", nonempty=True)
            if "step" in h:
                _int(h["step"], 1, 10 ** 6, f"highlights[{i}].step")
    if "thread" in a:
        _str(a["thread"], "thread", nonempty=True)
    if "choices" in a:
        ch = a["choices"]
        if not isinstance(ch, list) or not 1 <= len(ch) <= 9:
            raise Invalid("choices: 1-9 items expected")
        for i, c in enumerate(ch):
            _obj(c, ("n", "label"), f"choices[{i}]")
            _int(c["n"], i + 1, i + 1, f"choices[{i}].n")
            if len(_str(c["label"], f"choices[{i}].label", nonempty=True)) > LABEL_MAX:
                raise Invalid(f"choices[{i}].label: too long")
    return a


def clean_choices(choices):
    """Keep the valid choices, renumbered 1..k. None if none are left."""
    kept = []
    for c in choices if isinstance(choices, list) else []:
        label = c.get("label") if isinstance(c, dict) else None
        if isinstance(label, str) and label.strip() and len(label) <= LABEL_MAX and len(kept) < 9:
            kept.append(label)
    return [{"n": i + 1, "label": lab} for i, lab in enumerate(kept)] or None


def visible_highlights(highlights, question):
    """Only the parts that are on the screen the question came from."""
    seen = {e["testid"] for e in question["screen"]["elements"]}
    return [h for h in highlights if isinstance(h, dict) and h.get("testid") in seen]


def reply(question_id, lines, thread=None):
    a = {"version": "1", "question_id": question_id, "status": "answered", "lines": lines}
    if thread:
        a["thread"] = thread
    return a


def read_json(path):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path, value):
    tmp = Path(f"{path}.tmp")
    tmp.write_text(json.dumps(value, indent=2), "utf-8")
    os.replace(tmp, path)


def data_dir(env):
    return Path(env.get("MARS_ASK_DATA") or ROOT / "questions")


def locked(path):
    """True while the job that holds this lock file is alive."""
    try:
        fd = os.open(path, os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(fd)
    return False


# ---- One job: one run of the AI program, in a process of its own ----

def answer_schema(agent):
    schema = read_json(ROOT / "schema" / "answer.schema.json")
    schema.pop("$schema", None)
    schema["properties"].pop("thread", None)  # the runner gives the thread
    if agent == "codex":  # its strict mode wants every key required; "may be left out" is "may be null"
        _strict(schema)
    return schema


def _strict(node):
    if node.get("type") == "object":
        required = node.get("required", [])
        for name, prop in node["properties"].items():
            _strict(prop)
            if name not in required:
                prop["type"] = [prop["type"], "null"]
        node["required"] = list(node["properties"])
    elif node.get("type") == "array":
        _strict(node["items"])
    if "const" in node:
        node.update(type="string", enum=[node.pop("const")])
    elif "enum" in node:
        node.setdefault("type", "string")


def drop_nulls(value):
    if isinstance(value, dict):
        return {k: drop_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [drop_nulls(v) for v in value]
    return value


def find_agent(env):
    """(name, program). The one named in MARS_ASK_AGENT, else the first that is there."""
    want = env.get("MARS_ASK_AGENT", "").strip()
    for name in ([want] if want else ["claude", "codex"]):
        local = Path.home() / ".local/bin" / name
        path = (env.get(f"MARS_ASK_{name.upper()}_BIN") or shutil.which(name)
                or (str(local) if local.exists() else None))
        if path:
            return name, path
    return want or "claude", want or "claude"


def agent_command(agent, program, qdir, qid, session):
    prompt = (f"Question ID: {qid}. An operator typed a question in the Ask window of this station. "
              f"Read {qdir / 'question.json'} and do what it asks, under 'Answering in the Ask window' "
              "in CLAUDE.md (AGENTS.md). Copy the question ID into question_id. "
              "Return only the JSON object.")
    if agent == "codex":
        flags = ["--dangerously-bypass-approvals-and-sandbox", "--skip-git-repo-check", "--json",
                 "--output-schema", str(qdir / "schema.json"), "-o", str(qdir / "last.json")]
        if session:
            return [program, "exec", "resume"] + flags + [session, prompt]
        return [program, "exec"] + flags + [prompt]
    cmd = [program, "-p", prompt, "--output-format", "json",
           "--json-schema", json.dumps(answer_schema(agent)),
           "--permission-mode", "bypassPermissions"]
    if session:
        cmd += ["--resume", session]
    return cmd


def run_agent(cmd, timeout):
    proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise
    return proc.returncode, out, err


def last_line(text):
    """The end of a program's complaint; what comes before it is noise."""
    return (text.strip().splitlines() or [""])[-1]


def read_output(agent, qdir, code, out, err):
    """(answer dict or None, session id or None, why it failed)."""
    if agent == "codex":
        session, why = None, ""
        for line in out.splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "thread.started":
                session = ev.get("thread_id")
            elif ev.get("type") in ("error", "turn.failed"):
                why = str(ev.get("message") or (ev.get("error") or {}).get("message") or "")
        answer = read_json(qdir / "last.json")
        if code != 0 or not isinstance(answer, dict):
            return None, session, why or last_line(err)
        return drop_nulls(answer), session, ""
    try:
        res = json.loads(out)
    except ValueError:
        return None, None, last_line(err) or last_line(out)
    if not isinstance(res, dict):
        return None, None, "unexpected output"
    answer = res.get("structured_output")
    if res.get("is_error") or not isinstance(answer, dict):
        return None, res.get("session_id"), str(res.get("result") or res.get("subtype") or err.strip())
    return answer, res.get("session_id"), ""


# What claude and codex say when the sign-in is missing or has ended.
SIGNED_OUT = re.compile(r"not (logged|signed) in|/login|\b401\b|unauthorized|authentication_error|"
                        r"token (has )?(expired|been revoked)|(log|sign) ?in again", re.I)


def failed(qid, why, agent):
    why = " ".join(why.split())[:300] or "no reason given"
    if SIGNED_OUT.search(why):
        word = "codex " if agent == "codex" else ""
        advice = ("The AI program is signed out. On the station, press Ctrl+Alt+F2, log in, type "
                  f"sh mARScom-ask/start {word}signin and press Enter. Then ask again.")
    else:
        advice = ("Ask again. If it fails again, press Ctrl+Alt+F2 on the station, log in, type "
                  "sh mARScom-ask/start and say that Ask does not work.")
    return reply(qid, [f"The AI program did not answer: {why}", advice])


def run_job(qdir, env):
    qid = qdir.name
    question, job = read_json(qdir / "question.json"), read_json(qdir / "job.json")
    agent, program = find_agent(env)
    threads = data_dir(env) / "threads"
    thread_file = threads / f"{job['thread']}.json"
    rec = read_json(thread_file) or {}
    session = rec.get("session_id") if rec.get("agent") == agent else None
    if agent == "codex":
        write_json(qdir / "schema.json", answer_schema(agent))
    timeout = float(env.get("MARS_ASK_JOB_TIMEOUT", "3600"))
    try:
        for resume in ([session, None] if session else [None]):
            code, out, err = run_agent(agent_command(agent, program, qdir, qid, resume), timeout)
            answer, sid, why = read_output(agent, qdir, code, out, err)
            if answer is not None or "conversation" not in why.lower() + err.lower():
                break  # only a lost session is worth a second run: a run can change the station
        sid = sid or resume
    except subprocess.TimeoutExpired:
        answer, sid, why = None, session, "it did not finish and was stopped"
    except OSError as e:
        answer, sid, why = None, None, f"cannot start {agent}: {e.strerror}"
    if answer is not None:
        answer = dict(answer, question_id=qid, thread=job["thread"])
        choices = clean_choices(answer.pop("choices", None))
        if choices:
            answer["choices"] = choices
        if isinstance(answer.get("highlights"), list):
            answer["highlights"] = visible_highlights(answer["highlights"], question)
        try:
            validate_answer(answer)
        except Invalid as e:
            answer, why = None, f"its answer had the wrong shape ({e})"
    if answer is None:
        log.error("%s: %s", qid, why)
        answer = dict(failed(qid, why, agent), thread=job["thread"])
    if sid:
        threads.mkdir(parents=True, exist_ok=True)
        write_json(thread_file, {"session_id": sid, "agent": agent, "last_used": time.time()})
    write_json(qdir / "answer.json", answer)


# ---- The service ----

class Runner:
    def __init__(self, env=None):
        self.env = dict(os.environ if env is None else env)
        self.data = data_dir(self.env)
        self.data.mkdir(parents=True, exist_ok=True)
        self.env["MARS_ASK_DATA"] = str(self.data)
        self.wait = float(self.env.get("MARS_ASK_WAIT", "300"))  # the core gives up at 330 s
        self.outstanding = self.data / "outstanding"  # the one job whose answer no screen has had
        self.lock = threading.Lock()
        self.waiting = set()

    def _new_thread(self, wanted):
        """The question's thread if it is still live, else a new one. Old threads are removed."""
        threads = self.data / "threads"
        live = None
        for f in threads.glob("*.json"):
            rec = read_json(f) or {}
            if time.time() - float(rec.get("last_used", 0)) > THREAD_IDLE:
                f.unlink(missing_ok=True)
            elif f.stem == wanted:
                live = wanted
        return live if live and THREAD_ID.match(live) else uuid.uuid4().hex

    def _start(self, question):
        qid = uuid.uuid4().hex
        qdir = self.data / qid
        qdir.mkdir()
        write_json(qdir / "question.json", question)
        write_json(qdir / "job.json", {"thread": self._new_thread(question.get("thread"))})
        fd = os.open(qdir / "lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)  # the job inherits the lock and holds it while it lives
            job = subprocess.Popen([sys.executable, "-IB", str(Path(__file__).resolve()), "--job", str(qdir)],
                                   env=self.env, pass_fds=(fd,), start_new_session=True,
                                   stdin=subprocess.DEVNULL)
            threading.Thread(target=job.wait, daemon=True).start()  # no zombie when it ends
        finally:
            os.close(fd)
        self.outstanding.write_text(qid, "utf-8")
        return qid

    def _delivered(self, qid):
        with self.lock:
            if self.outstanding.exists() and self.outstanding.read_text("utf-8") == qid:
                self.outstanding.unlink()

    def ask(self, question):
        """Returns (http_status, answer, call to make when the screen's side has the answer)."""
        try:
            validate_question(question)
        except Invalid as e:
            log.warning("refused question: %s", e)
            return 400, {"error": f"invalid question: {e}"}, None
        deadline = time.monotonic() + self.wait
        with self.lock:
            try:
                qid = self.outstanding.read_text("utf-8").strip()
            except OSError:
                qid = ""
            earlier = bool(qid) and (self.data / qid / "job.json").exists()
            if earlier and qid in self.waiting:
                return 200, reply(uuid.uuid4().hex, STILL_WORKING, question.get("thread")), None
            if not earlier:
                qid = self._start(question)
            self.waiting.add(qid)
        try:
            qdir = self.data / qid
            while locked(qdir / "lock") and time.monotonic() < deadline:
                time.sleep(0.2)
            thread = read_json(qdir / "job.json")["thread"]
            if locked(qdir / "lock"):
                return 200, reply(qid, STILL_WORKING, thread), None
            answer = read_json(qdir / "answer.json") or reply(qid, STOPPED, thread)
            if earlier:
                asked = (read_json(qdir / "question.json") or {}).get("question", "")
                asked = asked if len(asked) <= 80 else asked[:77] + "..."
                answer = dict(answer, lines=[f"Answer to your earlier question, \"{asked}\":"] + answer["lines"]
                              + ["If you asked something else now, ask it again."])
                if "highlights" in answer:
                    answer["highlights"] = visible_highlights(answer["highlights"], question)
            return 200, answer, lambda: self._delivered(qid)
        finally:
            with self.lock:
                self.waiting.discard(qid)


def peer_gone(sock):
    """The core closed the connection, for example because it was restarted."""
    try:
        return bool(select.select([sock], [], [], 0)[0]) and sock.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


def make_handler(runner, port):
    # Only this computer's own programs may ask. A web page open in a browser here must not:
    # it always sends Origin, or a Host or Content-Type that the core does not send.
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/ask":
                return self._send(404, {"error": "not found"})
            if (self.headers.get("Origin") is not None or self.headers.get("Host") not in hosts
                    or self.headers.get_content_type() != "application/json"):
                return self._send(403, {"error": "not from the station's message core"})
            try:
                n = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self._send(400, {"error": "Content-Length required"})
            if n < 0 or n > MAX_BODY:
                return self._send(400, {"error": "body size not allowed"})
            try:
                question = json.loads(self.rfile.read(n))
            except ValueError:
                return self._send(400, {"error": "body is not JSON"})
            code, obj, done = runner.ask(question)
            if peer_gone(self.connection):
                log.info("the core is gone; the answer is kept for the next question")
                return
            self._send(code, obj)
            if done:
                done()

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def serve(runner, port):
    srv = ThreadingHTTPServer(("127.0.0.1", port), None)
    srv.RequestHandlerClass = make_handler(runner, srv.server_address[1])
    srv.daemon_threads = True
    return srv


def check():
    """Ask one question the way the screen does, through the core's own API."""
    screen = {"id": "check", "lines": ["CHECK"], "elements": [{"testid": "check-line", "text": "CHECK"}]}
    req = {"cmd": "help_ask", "question": "This is a test of Ask. Answer with the one line: Ask works.",
           "screen": json.dumps(screen)}
    try:
        with socket.create_connection(("127.0.0.1", 4100), timeout=340) as s:
            s.sendall((json.dumps(req) + "\n").encode())
            res = json.loads(s.makefile().readline())
    except (OSError, ValueError) as e:
        print(f"The message core does not answer on port 4100: {e}")
        return 1
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") and res.get("status") == "answered" else 1


def main(argv):
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")
    if argv[:1] == ["--check"]:
        return check()
    if argv[:1] == ["--job"]:
        return run_job(Path(argv[1]), os.environ)
    port = int(os.environ.get("MARS_ASK_PORT", "7381"))
    srv = serve(Runner(), port)
    log.info("listening on 127.0.0.1:%s", port)
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
