"""Local-only Git integration test for two publications, verification and retry."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

helper = Path(__file__).resolve().parents[1] / "tools/push_stage.py"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    def cmd(*args):
        return subprocess.check_output(args, cwd=root, text=True).strip()
    cmd("git", "init", "--bare", "-q", "remote.git")
    cmd("git", "init", "-q", "client")
    root = root / "client"
    cmd("git", "remote", "add", "rehearsal", "../remote.git")
    stages = []
    for subject in ("first", "second"):
        cmd("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "--allow-empty", "-q", "-m", subject)
        stages.append(cmd("git", "rev-parse", "HEAD"))
        receipt = json.loads(cmd(sys.executable, helper, stages[-1], "--remote", "rehearsal"))
        if receipt["status"] != "verified" or receipt["remote_tip"] != stages[-1]:
            raise RuntimeError("Remote SHA did not match the verified stage.")
    retry = json.loads(cmd(sys.executable, helper, stages[0], "--remote", "rehearsal"))
    if retry["status"] != "already_in_history" or retry["remote_tip"] != stages[1]:
        raise RuntimeError("Retry rewound the remote.")
    print("Two verified stages and an idempotent retry passed.")
