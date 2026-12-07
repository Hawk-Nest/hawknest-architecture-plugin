#!/usr/bin/env python3
"""
test_template.py — the starter template must work with the gate it ships.

template/ is the corpus-agnostic seed an adopter copies into a new repo, and its worked
example (knowledge/example-solution/, six citation-complete docs) is the first thing they
author against. The hook that judges those docs is the PACKAGED copy in
plugins/hawknest-architecture/hooks/, so a rule tightened in the profile reaches the
template the moment the plugin is installed, with no test in between: nothing else in
tests/ touches template/, which is how the citable-entry rule shipped a template whose own
documented first-source registration was refused.

So this drives the packaged hook over the real template tree, with the template's own
_example_source_entry registered as the adopter's first approved source, exactly as
template/CLAUDE.md §6 tells them to.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "template"
PACKAGED_HOOK = REPO_ROOT / "plugins" / "hawknest-architecture" / "hooks" / "provenance_gap_check.py"


# What step 4 of template/CLAUDE.md §6 tells the adopter to paste in: a real digest.
REAL_BASELINE = "b" * 64


def _adopter_project(tmp_path: Path, *, baseline: str | None = REAL_BASELINE) -> Path:
    """A copy of the template's knowledge/ tree with the shipped example entry promoted into
    approved_sources (step 3 of template/CLAUDE.md §6) and its placeholder baseline replaced
    by a real digest (step 4). `baseline=None` drops the field; passing the entry's shipped
    value leaves the placeholder in place."""
    proj = tmp_path / "adopter"
    shutil.copytree(TEMPLATE / "knowledge", proj / "knowledge")
    mpath = proj / "knowledge" / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    entry = dict(manifest["_example_source_entry"])
    if baseline is None:
        entry.pop("approved_sha256", None)
    else:
        entry["approved_sha256"] = baseline
    manifest["approved_sources"] = [entry]
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return proj


def _run_packaged_hook(proj: Path, doc: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(proj)
    # Point the corpus guard somewhere inert: rule 1 is not what is under test here.
    env["PROVENANCE_CORPUS_ROOTS"] = str(proj / "no-such-corpus")
    payload = {"tool_name": "Write",
               "tool_input": {"file_path": str(doc),
                              "content": doc.read_text(encoding="utf-8")}}
    return subprocess.run([sys.executable, str(PACKAGED_HOOK)],
                          input=json.dumps(payload), capture_output=True, text=True, env=env)


EXAMPLE_DOCS = sorted(p.name for p in (TEMPLATE / "knowledge" / "example-solution").glob("*.md"))


@pytest.mark.parametrize("doc_name", EXAMPLE_DOCS)
def test_shipped_example_solution_passes_the_shipped_hook(tmp_path, doc_name):
    """Every doc of the worked example is writable under the packaged gate once the adopter
    has followed §6 to the end and recorded a real baseline. If this fails, the starter
    contradicts itself."""
    proj = _adopter_project(tmp_path)
    proc = _run_packaged_hook(proj, proj / "knowledge" / "example-solution" / doc_name)
    assert proc.returncode == 0, proc.stderr


def test_the_example_entry_carries_the_baseline_that_makes_it_citable(tmp_path):
    """The control: drop approved_sha256 and the same doc is refused. That is what makes
    the field a requirement rather than decoration, and it is the exact failure an adopter
    hit when the entry shipped without one."""
    proj = _adopter_project(tmp_path, baseline=None)
    proc = _run_packaged_hook(proj, proj / "knowledge" / "example-solution" / "context.md")
    assert proc.returncode == 2
    assert "approved_sha256" in proc.stderr


def test_the_shipped_placeholder_baseline_is_refused_not_accepted(tmp_path):
    """The bypass this closes. The template's own example entry ships placeholder PROSE in
    approved_sha256; a non-empty test accepted it, so an adopter who copied the documented
    shape got a permanently citable entry nobody had ruled on. The gate now requires a real
    sha256 digest, so the straight copy is refused until the adopter records one."""
    shipped = json.loads((TEMPLATE / "knowledge" / "manifest.json").read_text(
        encoding="utf-8"))["_example_source_entry"]["approved_sha256"]
    proj = _adopter_project(tmp_path, baseline=shipped)
    proc = _run_packaged_hook(proj, proj / "knowledge" / "example-solution" / "context.md")
    assert proc.returncode == 2
    assert "approved_sha256" in proc.stderr


def test_template_manifest_example_entry_is_not_citable_as_shipped():
    """The field is present, so the adopter sees it exists and knows to fill it, but its value
    is deliberately not a digest, so copying the example verbatim cannot smuggle a citable
    entry into a fresh repo."""
    entry = json.loads((TEMPLATE / "knowledge" / "manifest.json").read_text(
        encoding="utf-8"))["_example_source_entry"]
    baseline = entry.get("approved_sha256", "")
    assert baseline.strip(), "keep the field visible so an adopter knows to fill it"
    assert not re.match(r"^[0-9a-f]{64}$", baseline), (
        "the shipped example must NOT be citable: a real digest here teaches the bypass")


@pytest.mark.parametrize("doc", ["CLAUDE.md", "README.md"])
def test_template_docs_state_the_baseline_requirement(doc):
    """An adopter who copies the entry without knowing why the field matters will delete it.
    Both entry-point docs have to say what it is for."""
    text = (TEMPLATE / doc).read_text(encoding="utf-8")
    assert "approved_sha256" in text
    # And that it must be a real digest, not the placeholder they just copied.
    assert "64 lowercase hex" in text


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
