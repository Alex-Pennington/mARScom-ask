"""Tests of `start`, with false programs. Run: python3 -B -m unittest discover -s tests"""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

START = Path(__file__).resolve().parents[1] / "start"

# A false claude or codex: signed in when the file exists; logs every call.
AGENT = """#!/bin/sh
echo "$(basename "$0") $*" >>"$LOG"
case "$*" in
  "auth status"|"login status") [ -f "$HOME/signed-in" ] ;;
  "auth login"|"login"|"login --device-auth")
    [ -z "${BROWSER-}" ] || { "$BROWSER" http://localhost/ & sleep 1; }
    [ -f "$HOME/refuse" ] || : >"$HOME/signed-in" ;;
esac
"""
CURL = """#!/bin/sh
echo "curl $*" >>"$LOG"
case "$*" in
  *claude*) name=claude ;;
  *) name=codex ;;
esac
echo "echo install NI=\\${CODEX_NON_INTERACTIVE-} >>\\$LOG; cp $FAKE \\$HOME/.local/bin/$name"
"""


class Start(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.bin, self.home, self.log = self.dir / "bin", self.dir / "home", self.dir / "log"
        self.bin.mkdir()
        (self.home / ".local/bin").mkdir(parents=True)
        for tool in ("sh", "bash", "id", "dirname", "basename", "sed", "cat", "cp", "rm", "chmod", "mktemp", "sleep", "mkdir", "grep"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.fake = self.program("agent.fake", AGENT, self.dir)

    def program(self, name, text, where=None):
        path = (where or self.bin) / name
        path.write_text(text)
        path.chmod(0o755)
        return path

    def run_start(self, *args, ssh=True, keys="\n\n"):
        env = {"PATH": str(self.bin), "HOME": str(self.home), "LOG": str(self.log), "FAKE": str(self.fake)}
        if ssh:
            env["SSH_CONNECTION"] = "x"
        done = subprocess.run(["sh", str(START), *args], env=env, input=keys, text=True,
                              capture_output=True, timeout=40)
        calls = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return done, calls

    def test_installs_signs_in_and_starts(self):
        self.program("curl", CURL)
        done, calls = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("curl -fsSL https://claude.ai/install.sh", calls)
        self.assertIn("claude auth login", calls)
        self.assertEqual(calls[-1], "claude --permission-mode bypassPermissions put Ask on my station")

    def test_codex_installs_without_its_question(self):
        self.program("curl", CURL)
        done, calls = self.run_start("codex")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("install NI=1", calls)
        self.assertIn("codex login --device-auth", calls)
        self.assertEqual(calls[-1], "codex --dangerously-bypass-approvals-and-sandbox put Ask on my station")

    def test_no_curl(self):
        done, _ = self.run_start()
        self.assertEqual(done.returncode, 1)
        self.assertIn("sudo apt install -y curl", done.stdout)

    def test_not_signed_in_stops(self):
        self.program("claude", AGENT)
        (self.home / "refuse").touch()
        done, calls = self.run_start()
        self.assertEqual(done.returncode, 1)
        self.assertIn("You are not signed in", done.stdout)
        self.assertNotIn("bypass", " ".join(calls))

    def test_installed_station_asks_what_to_do(self):
        self.program("codex", AGENT)
        (self.home / "signed-in").touch()
        (self.home / ".config/systemd/user").mkdir(parents=True)
        (self.home / ".config/systemd/user/mars-ask.service").touch()
        (self.home / ".config/mars-ask").mkdir()
        (self.home / ".config/mars-ask/env").write_text("MARS_ASK_AGENT=codex\n")
        done, calls = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Ask me what I want you to do", calls[-1])
        self.assertTrue(calls[-1].startswith("codex "))

    def test_signin_again_only_signs_in(self):
        self.program("claude", AGENT)
        (self.home / "signed-in").touch()
        done, calls = self.run_start("signin")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("claude auth login", calls)
        self.assertNotIn("bypass", " ".join(calls))

    def test_text_screen_without_firefox_says_what_to_install(self):
        self.program("claude", AGENT)
        self.program("tty", "#!/bin/sh\necho /dev/tty9\n")
        done, calls = self.run_start(ssh=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("sudo apt install -y cage firefox", done.stdout)
        self.assertNotIn("claude auth login", calls)

    def firefox_screen(self, cage):
        self.program("claude", AGENT)
        self.program("tty", "#!/bin/sh\necho /dev/tty9\n")
        self.program("firefox", "#!/bin/sh\n")
        self.program("cage", '#!/bin/sh\necho "cage $*" >>"$LOG"\n'
                             'cp "$MARS_ASK_WORK/profile/user.js" "$HOME/seen-user.js"\n' + cage)

    def left_over(self):
        return list(self.home.glob("mars-ask-signin.*"))

    def test_text_screen_opens_firefox_and_closes_it(self):
        self.firefox_screen('trap \'echo "cage closed" >>"$LOG"; exit 0\' TERM\n'
                            "while :; do sleep 0.2; done\n")
        done, calls = self.run_start(ssh=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        opened = [c for c in calls if c.startswith("cage -s -- firefox --profile ")]
        self.assertTrue(opened[0].endswith("/profile --no-remote http://localhost/"), calls)
        self.assertIn(str(self.home / "mars-ask-signin."), opened[0])
        self.assertIn("cage closed", calls)
        self.assertIn("dataSubmissionEnabled", (self.home / "seen-user.js").read_text())
        self.assertEqual(self.left_over(), [])

    def test_failed_sign_in_removes_the_profile(self):
        self.firefox_screen("exit 0\n")  # Firefox closed with Ctrl+Q
        (self.home / "refuse").touch()
        done, _ = self.run_start(ssh=False)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(self.left_over(), [])

    def test_waits_for_firefox_to_end(self):
        # A Firefox that is slow to end, and writes into its profile as it does.
        self.firefox_screen('sh -c \'sleep 7; : >"$1/late" && : >"$HOME/wrote"\' x "$5" &\nexit 0\n')
        done, _ = self.run_start(ssh=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.home / "wrote").exists())
        self.assertEqual(self.left_over(), [])

    def test_ctrl_c_removes_the_profile(self):
        self.firefox_screen('trap \'exit 0\' TERM\n: >"$HOME/open"\nwhile :; do sleep 0.2; done\n')
        self.program("claude", '#!/bin/sh\n[ "$*" = "auth login" ] || exit 1\n"$BROWSER" x &\nsleep 30\n')
        env = {"PATH": str(self.bin), "HOME": str(self.home), "LOG": str(self.log)}
        run = subprocess.Popen(["sh", str(START)], env=env, stdin=subprocess.PIPE, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        run.stdin.write("\n")
        run.stdin.flush()
        for _ in range(100):
            if (self.home / "open").exists():
                break
            time.sleep(0.1)
        self.assertTrue(self.left_over())
        os.killpg(run.pid, signal.SIGINT)
        out, _ = run.communicate(timeout=30)
        self.assertEqual(run.returncode, 130, out)
        self.assertIn("Stopped.", out)
        self.assertEqual(self.left_over(), [])


if __name__ == "__main__":
    unittest.main()
