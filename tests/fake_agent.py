#!/usr/bin/env python3
"""A false claude and codex. The question's words say what it does: "sleep=SECONDS", "fail",
"choices". It writes its arguments to $FAKE_LOG, one JSON line for each run."""
import json
import os
import re
import sys
import time
from pathlib import Path

args = sys.argv[1:]
prompt = args[args.index("-p") + 1] if "-p" in args else args[-1]
qdir = Path(re.search(r"Read (.+)/question\.json", prompt).group(1))
question = json.loads((qdir / "question.json").read_text("utf-8"))
words = question["question"]
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
m = re.search(r"sleep=([0-9.]+)", words)
if m:
    time.sleep(float(m.group(1)))
answer = {"version": "1", "question_id": "x", "status": "answered", "lines": [f"Done: {words}"],
          "highlights": [{"testid": "main-new", "step": 1}, {"testid": "not-on-screen", "step": 2}]}
if "choices" in words:
    answer["choices"] = [{"n": 5, "label": "One"}, {"n": 9, "label": "Two"}]
if args[0] == "exec":
    print(json.dumps({"type": "thread.started", "thread_id": "codex-session"}))
    if "fail" in words:
        print(json.dumps({"type": "turn.failed", "error": {"message": "not signed in"}}))
        sys.exit(1)
    answer.setdefault("choices", None)
    answer["highlights"][0]["step"] = None
    Path(args[args.index("-o") + 1]).write_text(json.dumps(answer), "utf-8")
elif "fail" in words:
    print(json.dumps({"is_error": True, "result": "Not logged in"}))
    sys.exit(1)
else:
    print(json.dumps({"is_error": False, "session_id": "claude-session", "structured_output": answer}))
