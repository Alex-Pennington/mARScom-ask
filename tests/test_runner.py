"""Run: python3 -B -m unittest discover -s tests"""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runner"))
import ask_runner  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_agent.py")


def question(words="Where is the button for a new message?", **more):
    q = {"version": "1", "unit": "alpha-1", "asked_at": "2030-01-01T00:00:00Z", "question": words,
         "screen": {"id": "main", "lines": ["MAIN"],
                    "elements": [{"testid": "main-new", "text": "New message"}]},
         "station": {"build": "b", "version": "v", "profile": "p", "language": "en", "services": [],
                     "emcon": "on", "radios": [], "receivers": [], "errors": []}}
    q.update(more)
    return q


class Base(unittest.TestCase):
    agent = "claude"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("ASK_TEST_TMP"))
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, MARS_ASK_DATA=str(self.tmp / "data"), MARS_ASK_AGENT=self.agent,
                        MARS_ASK_CLAUDE_BIN=FAKE, MARS_ASK_CODEX_BIN=FAKE, MARS_ASK_WAIT="20",
                        FAKE_LOG=str(self.tmp / "runs"))

    def runs(self):
        try:
            return [json.loads(x) for x in (self.tmp / "runs").read_text().splitlines()]
        except OSError:
            return []

    def server(self, **env):
        self.env.update(env)
        self.runner = ask_runner.Runner(self.env)
        srv = ask_runner.serve(self.runner, 0)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.port = srv.server_address[1]

    def post(self, q, headers=None, port=None):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=30)
        c.request("POST", "/ask", json.dumps(q), headers or {"Content-Type": "application/json"})
        r = c.getresponse()
        body = json.loads(r.read())
        c.close()
        return r.status, body

    def ask(self, *a, **k):
        code, body = self.post(question(*a, **k))
        self.assertEqual(code, 200, body)
        return body

    def settle(self):
        """Wait until no job runs."""
        end = time.time() + 10
        while time.time() < end:
            if not any(ask_runner.locked(f) for f in (self.tmp / "data").glob("*/lock")):
                return
            time.sleep(0.1)
        self.fail("a job did not end")


class Claude(Base):
    def test_answer_full_tools_highlights_and_followup(self):
        self.server()
        a = self.ask()
        ask_runner.validate_answer(a)
        self.assertEqual(a["highlights"], [{"testid": "main-new", "step": 1}])
        b = self.ask("and then? choices", thread=a["thread"])
        self.assertEqual(b["thread"], a["thread"])
        self.assertEqual([c["n"] for c in b["choices"]], [1, 2])
        first, second = self.runs()
        self.assertIn("bypassPermissions", first)
        for limit in ("--tools", "--disallowedTools", "--strict-mcp-config"):
            self.assertNotIn(limit, first)
        self.assertNotIn("--resume", first)
        self.assertEqual(second[second.index("--resume") + 1], "claude-session")

    def test_slow_answer_comes_with_the_next_question(self):
        self.server(MARS_ASK_WAIT="0.5")
        a = self.ask("sleep=2 change it")
        self.assertEqual(a["lines"], ask_runner.STILL_WORKING)
        self.assertEqual(self.ask("is it done?", thread=a["thread"])["lines"], ask_runner.STILL_WORKING)
        self.settle()
        b = self.ask("is it done?", thread=a["thread"])
        self.assertIn("earlier question", b["lines"][0])
        self.assertIn("Done: sleep=2 change it", b["lines"])
        self.assertEqual(b["thread"], a["thread"])
        self.assertEqual(len(self.runs()), 1)  # the change was run once
        self.assertEqual(self.ask("next")["lines"], ["Done: next"])

    def test_answer_is_kept_when_the_core_goes_away(self):
        self.server()
        body = json.dumps(question("sleep=1 restart the core")).encode()
        s = socket.create_connection(("127.0.0.1", self.port))
        s.sendall(b"POST /ask HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n"
                  b"Content-Length: %d\r\n\r\n%s" % (self.port, len(body), body))
        time.sleep(0.3)
        s.close()
        time.sleep(1.5)
        self.assertIn("Done: sleep=1 restart the core", self.ask("is it done?")["lines"])

    def test_failure_says_why(self):
        self.server()
        a = self.ask("fail")
        self.assertIn("Not logged in", a["lines"][0])
        self.assertEqual(len(self.runs()), 1)

    def test_a_job_that_died_is_reported(self):
        self.server(MARS_ASK_WAIT="0.5")
        self.ask("sleep=30")
        time.sleep(0.5)
        qid = (self.tmp / "data" / "outstanding").read_text()
        subprocess.run(["pkill", "-9", "-f", f"ask_runner.py --job .*{qid}"], check=True)
        self.settle()
        self.assertIn(ask_runner.STOPPED[0], self.ask("is it done?")["lines"])
        subprocess.run(["pkill", "-9", "-f", f"fake_agent.py .*{qid}"], check=False)

    def test_only_the_core_is_answered(self):
        self.server()
        for headers in ({"Content-Type": "text/plain"},
                        {"Content-Type": "application/json", "Origin": "http://example.org"},
                        {"Content-Type": "application/json", "Host": "example.org"}):
            self.assertEqual(self.post(question(), headers)[0], 403, headers)
        self.assertEqual(self.runs(), [])

    def test_question_shape(self):
        ask_runner.validate_question(question())
        for bad in (question(unit="station"), question(extra=1), question(choice=1), question("")):
            with self.assertRaises(ask_runner.Invalid):
                ask_runner.validate_question(bad)


class Restart(Base):
    def start(self, port):
        p = subprocess.Popen([sys.executable, "-B", str(ROOT / "runner" / "ask_runner.py")],
                             env=dict(self.env, MARS_ASK_PORT=str(port)), stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return p
            except OSError:
                time.sleep(0.05)
        self.fail("the runner did not start")

    def test_a_restart_of_the_service_loses_no_answer(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        old = self.start(port)
        result = []

        def first():
            try:
                result.append(self.post(question("sleep=2 update Ask"), port=port))
            except (OSError, http.client.HTTPException) as e:
                result.append(e)

        t = threading.Thread(target=first)
        t.start()
        time.sleep(1)
        old.send_signal(signal.SIGTERM)  # KillMode=process: only the service gets it
        old.wait()
        t.join()
        self.start(port)
        _, a = self.post(question("is it done?"), port=port)
        self.assertIn("Done: sleep=2 update Ask", a["lines"])


class Codex(Base):
    agent = "codex"

    def test_answer_followup_and_failure(self):
        self.server()
        a = self.ask()
        ask_runner.validate_answer(a)
        self.assertEqual(a["highlights"], [{"testid": "main-new"}])
        self.assertNotIn("choices", a)
        self.ask("more", thread=a["thread"])
        lines = self.ask("fail")["lines"]
        self.assertIn("not signed in", lines[0])
        self.assertIn("sh mARScom-ask/start codex signin", lines[1])
        first, second = self.runs()[:2]
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", first)
        self.assertEqual(second[:2], ["exec", "resume"])
        self.assertEqual(second[-2], "codex-session")

    def test_strict_schema(self):
        def walk(node):
            if "object" in str(node.get("type")):
                self.assertEqual(node["required"], list(node["properties"]))
                self.assertFalse(node["additionalProperties"])
                for p in node["properties"].values():
                    walk(p)
            elif "array" in str(node.get("type")):
                walk(node["items"])
            self.assertIn("type", node)

        walk(ask_runner.answer_schema("codex"))


class Files(unittest.TestCase):
    def test_one_text_for_both_agents(self):
        self.assertEqual((ROOT / "AGENTS.md").read_bytes(), (ROOT / "CLAUDE.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
