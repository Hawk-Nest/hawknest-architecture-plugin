"""The SessionStart notice warns exactly when no corpus root is configured, and never blocks."""
import json
import os
import subprocess
import sys
from pathlib import Path

NOTICE_HOOK = (Path(__file__).resolve().parents[1] / "plugins" / "hawknest-architecture"
               / "hooks" / "corpus_roots_notice.py")
HOOKS_JSON = NOTICE_HOOK.parent / "hooks.json"


def _run(roots):
    env = {k: v for k, v in os.environ.items() if k != "PROVENANCE_CORPUS_ROOTS"}
    if roots is not None:
        env["PROVENANCE_CORPUS_ROOTS"] = roots
    return subprocess.run([sys.executable, str(NOTICE_HOOK)], input="{}",
                          capture_output=True, text=True, env=env, check=False)


def test_unset_roots_emit_a_system_message():
    proc = _run(None)
    assert proc.returncode == 0
    assert "PROVENANCE_CORPUS_ROOTS is not set" in json.loads(proc.stdout)["systemMessage"]


def test_blank_roots_count_as_unset():
    proc = _run("   ")
    assert proc.returncode == 0
    assert "systemMessage" in json.loads(proc.stdout)


def test_configured_roots_stay_silent(tmp_path):
    proc = _run(str(tmp_path))
    assert proc.returncode == 0
    assert proc.stdout == ""


def test_a_nonexistent_root_is_reported(tmp_path):
    """The template ships placeholder roots; copied verbatim they guard nothing."""
    ghost = str(tmp_path / "no-such-corpus")
    proc = _run(os.pathsep.join([str(tmp_path), ghost]))
    assert proc.returncode == 0
    message = json.loads(proc.stdout)["systemMessage"]
    assert "do not exist" in message and ghost in message
    assert str(tmp_path) + "," not in message


def test_the_notice_is_wired_at_session_start():
    wiring = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))["hooks"]
    args = [a for group in wiring["SessionStart"] for h in group["hooks"] for a in h["args"]]
    assert any(a.endswith("/hooks/corpus_roots_notice.py") for a in args)
