#!/usr/bin/env python3
"""
test_hook.py — pytest suite for plugins/hawknest-architecture/hooks/provenance_gap_check.py.

The hook is the deterministic credibility gate: it reads a tool-call JSON on stdin,
consults $CLAUDE_PROJECT_DIR/knowledge/manifest.json, and exits 0 (allow) or 2 (block).
We exercise it the way it actually runs in Claude Code — as a subprocess fed crafted
payloads — mirroring tests/run.sh, because that is the only path that exercises the real
stdin/env/exit-code contract. mask_code_fences and the regexes are also unit-tested in
process (importable) since their correctness is what keeps Rule 2 from mis-firing.

The regex-parity test (#6) guards a real drift risk: the hook and knowledge_repo each carry
their OWN copy of CITE_RE/GAP_RE. If they ever disagree, a citation the repo surfaces could
be one the hook rejects (or vice versa). We assert they match the SAME spans on a battery of
strings — comparing the FILE capture (hook CITE_RE has 1 group, repo CITE_RE has 2).
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# --- locate the real files under test -----------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_PATH = REPO_ROOT / "plugins" / "hawknest-architecture" / "hooks" / "provenance_gap_check.py"
HOOK_DIR = HOOK_PATH.parent

# An approved-source id we plant in every fixture manifest so Rule 3 can pass.
APPROVED_ID = "SRC001"
APPROVED_PATH = "~/corpus/demo/SRC001.docx"
# A human-approved baseline hash. Its PRESENCE is what makes an entry citable at all
# (see the Rule 3b block below): pipeline/confluence_acquire.py admits never-reviewed
# pages with no 'approved_sha256' key precisely so they cannot be cited.
BASELINE_SHA = "a" * 64


# --- import the two modules in-process (for mask_code_fences + regex parity) ----------------
def _load_module(name: str, path: Path):
    """Import a module by file path under a unique name so the hook module and the repo
    module don't collide (both define CITE_RE/GAP_RE at top level)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hookmod = _load_module("prov_hook_under_test", HOOK_PATH)


# --- subprocess harness (mirrors tests/run.sh) ---------------------------------------------
@pytest.fixture
def project(tmp_path):
    """Build a throwaway project dir with a minimal knowledge/manifest.json holding one
    approved source, and return a runner that feeds a payload to the hook as a subprocess
    with CLAUDE_PROJECT_DIR pointed at this tmp dir."""
    (tmp_path / "knowledge").mkdir()
    manifest = {
        "approved_sources": [
            {"id": APPROVED_ID, "path": APPROVED_PATH, "status": "active",
             "approved_sha256": BASELINE_SHA, "solution": "demo"},
        ]
    }
    (tmp_path / "knowledge" / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8")

    def run(payload: dict) -> int:
        env = dict(os.environ)
        env["CLAUDE_PROJECT_DIR"] = str(tmp_path)
        # The hook ships no built-in corpus roots, so the Rule 1 cases name two fixture
        # roots explicitly. Setting the variable also overrides any ambient value, which
        # keeps the suite independent of the developer's own settings.
        env["PROVENANCE_CORPUS_ROOTS"] = os.pathsep.join(
            [str(tmp_path / "corpus-a"), str(tmp_path / "corpus-b")])
        proc = subprocess.run(
            [sys.executable, str(HOOK_PATH)],
            input=json.dumps(payload),
            capture_output=True, text=True, env=env,
        )
        run.last = proc  # expose stderr so tests can assert the blocked message is actionable
        return proc.returncode

    run.tmp = tmp_path  # expose for path construction in tests
    return run


def _write(file_path: str, content: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": file_path, "content": content}}


def _kpath(project, *parts) -> str:
    """Absolute path under <tmp>/knowledge/... as a string for a payload file_path."""
    return str(project.tmp.joinpath("knowledge", *parts))


# ===========================================================================================
# Rule 1 — read-only corpus write is blocked
# ===========================================================================================
@pytest.mark.parametrize("corpus_rel", [
    "corpus-a/notes.md",
    "corpus-b/Service Portfolio/x.md",
    "corpus-b/deep/nested/anywhere.md",
])
def test_rule1_corpus_write_blocked(project, corpus_rel):
    """Any write whose target resolves under a configured corpus root => exit 2.
    The corpus is cited evidence, never a drafting surface."""
    corpus_path = str(project.tmp / corpus_rel)
    assert project(_write(corpus_path, "# anything\n\n## s\nbody\n")) == 2


@pytest.mark.parametrize("key", ["dest_dir", "output_dir", "path", "destination"])
def test_rule1_applies_to_a_non_editor_tool_naming_a_destination(project, key):
    """Rule 1 is a property of the TARGET, not of the tool. An MCP tool that names an
    output directory reaches the corpus exactly as a Write does, and the matcher is
    widened to '^mcp__' so the hook actually sees the call. Registered as a test because
    the bypass it closes was found in review, not by the gate: an MCP wiki exporter with
    a free-form dest_dir was reachable from this profile while the hook only matched
    Write|Edit|MultiEdit."""
    payload = {
        "tool_name": "mcp__wiki__some_exporter",
        "tool_input": {"id": "10", key: str(project.tmp / "corpus-b" / "out")},
    }
    assert project(payload) == 2


def test_rule1_reads_a_list_of_paths_not_only_a_single_one(project):
    """A tool taking paths=[...] reaches the corpus exactly as one taking a single
    dest_dir does. Accepting only str would leave the hole this rule closes, and the
    corpus path is not necessarily the first entry."""
    payload = {
        "tool_name": "mcp__whatever__bulk_writer",
        "tool_input": {"paths": ["/tmp/fine.md",
                                 str(project.tmp / "corpus-b" / "out.md")]},
    }
    assert project(payload) == 2


def test_rule1_a_non_editor_tool_outside_the_corpus_is_allowed(project):
    """The widened matcher must not turn the gate into a general write-blocker: an MCP
    call whose destination is anywhere else passes, as does one naming no path at all."""
    assert project({"tool_name": "mcp__wiki__some_exporter",
                    "tool_input": {"id": "10", "dest_dir": str(project.tmp / "out")}}) == 0
    assert project({"tool_name": "mcp__wiki__confluence_get_page",
                    "tool_input": {"id": "20"}}) == 0


def test_rules_2_and_3_stay_scoped_to_the_content_tools(project):
    """A non-editor tool never reports the content it would write, so the citation rules
    cannot be evaluated for it. Writing an uncited knowledge/<solution> doc through such a
    tool is out of the gate's reach by construction: Rule 1 runs, rules 2 and 3 do not.
    Documented here so the exit 0 is read as a known limit, not as the gate passing it."""
    uncited = _kpath(project, "demo", "context.md")
    assert project(_write(uncited, "# Demo\n\n## Scope\nno citation here\n")) == 2
    assert project({"tool_name": "mcp__whatever__writer",
                    "tool_input": {"file_path": uncited, "content": "## Scope\nuncited\n"}}) == 0


def test_rule1_env_override_replaces_defaults(tmp_path):
    """PROVENANCE_CORPUS_ROOTS is the only source of corpus roots: an adopter guards their
    own corpus without editing the hook, a root it names is guarded, and a root it does not
    name is not. Unset, Rule 1 guards nothing (there are no built-in roots), while the
    citation rules keep working."""
    adopter_root = tmp_path / "adopter-corpus"
    adopter_root.mkdir()

    def run(path: str, roots: str) -> int:
        env = dict(os.environ)
        env["CLAUDE_PROJECT_DIR"] = str(tmp_path)
        env["PROVENANCE_CORPUS_ROOTS"] = roots
        proc = subprocess.run(
            [sys.executable, str(HOOK_PATH)],
            input=json.dumps(_write(path, "# a\n\n## s\nbody\n")),
            capture_output=True, text=True, env=env,
        )
        return proc.returncode

    # The overridden root IS guarded.
    assert run(str(adopter_root / "doc.md"), str(adopter_root)) == 2
    # A root NOT named in the override is NOT guarded.
    assert run(str(tmp_path / "elsewhere" / "x.md"), str(adopter_root)) == 0
    # Unset: no built-in roots, so nothing is guarded.
    assert run(str(adopter_root / "doc.md"), "") == 0
    assert hookmod.DEFAULT_CORPUS_ROOTS == []


# ===========================================================================================
# Rule 2 — citation-or-gap in knowledge/<solution>/*.md
# ===========================================================================================
def test_rule2_section_without_citation_or_gap_blocked(project):
    """A '## ' section carrying neither [source:] nor [GAP:] => exit 2."""
    content = "# Demo\n\n## Overview\nDemo is the payment spine.\n"
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


def test_rule2_valid_citation_to_approved_id_allowed(project):
    """A section citing an approved id => exit 0."""
    content = "# Demo\n\n## Overview\nDemo is the spine [source: SRC001 §2].\n"
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 0


def test_rule2_gap_flag_allowed(project):
    """A section whose only provenance is a [GAP: ...] flag => exit 0 (declared unknown)."""
    content = "# Demo\n\n## Scope\n[GAP: rationale for topology is not in the corpus]\n"
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 0


# ===========================================================================================
# Rule 3 — cited file must be in the manifest allowlist
# ===========================================================================================
def test_rule3_unapproved_citation_blocked(project):
    """A citation to a file absent from manifest.approved_sources => exit 2."""
    content = "# Demo\n\n## Overview\nClaim [source: NOPE999 §1].\n"
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


# ===========================================================================================
# Exemptions — all exit 0
# ===========================================================================================
def test_exempt_gaps_md(project):
    """gaps.md is the one file exempt from the citation rule."""
    content = "# Gaps\n\n## Unknown\nWhy was X chosen? Not documented.\n"
    assert project(_write(_kpath(project, "demo", "gaps.md"), content)) == 0


def test_exempt_note_md(project):
    """*.note.md scratch files are exempt."""
    content = "# Scratch\n\n## thoughts\nuncited musings\n"
    assert project(_write(_kpath(project, "demo", "draft.note.md"), content)) == 0


def test_exempt_inbox(project):
    """knowledge/_inbox/* stubs are exempt (refresh drops new-file stubs there)."""
    content = "# Inbox stub\n\n## raw\nuncited stub\n"
    assert project(_write(_kpath(project, "_inbox", "x.md"), content)) == 0


def test_exempt_toplevel_readme(project):
    """Top-level knowledge/README.md (no solution subfolder) is exempt."""
    content = "# Knowledge base\n\n## About\nuncited overview\n"
    assert project(_write(_kpath(project, "README.md"), content)) == 0


def test_exempt_non_md_target(project):
    """Non-.md targets inside a solution folder are not authored docs => exempt."""
    content = "## not markdown\nuncited\n"
    assert project(_write(_kpath(project, "demo", "data.txt"), content)) == 0


# ===========================================================================================
# Code-fence behavior — proves mask_code_fences is applied (Rule 2 must not mis-fire)
# ===========================================================================================
def test_code_fence_hash_inside_fence_not_a_section(project):
    """The doc's real heading carries a citation; the only OTHER '## ' line lives inside a
    ``` fence (e.g. a shell comment / sample). It must NOT be treated as an uncited section
    => exit 0. This is the regression guard for mask_code_fences."""
    content = (
        "# Demo\n\n"
        "## Overview\n"
        "Demo is the spine [source: SRC001 §2].\n\n"
        "```bash\n"
        "## this is a comment, not a heading, and has no citation\n"
        "echo hi\n"
        "```\n"
    )
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 0


def test_real_heading_outside_fence_without_citation_blocked(project):
    """A genuine '## ' heading OUTSIDE any fence with no citation/gap still blocks => exit 2,
    even when an earlier fenced block exists. (Confirms masking blanks fences, not headings.)"""
    content = (
        "# Demo\n\n"
        "## Overview\n"
        "Demo is the spine [source: SRC001 §2].\n\n"
        "```bash\necho hi\n```\n\n"
        "## Scope\n"
        "Uncited prose with no source and no gap.\n"
    )
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


# ===========================================================================================
# Adversarial fence cases — masking must FAIL-CLOSED (never hide an uncited section).
# These are the inputs that a naive in_fence toggle would let slip past Rule 2.
# ===========================================================================================
def test_unclosed_fence_does_not_hide_later_uncited_section(project):
    """An UNCLOSED fence must NOT mask the rest of the doc. A real, uncited '## ' heading after a
    lone ``` still blocks => exit 2. (A toggle that stays open to EOF would wrongly allow this.)"""
    content = (
        "# Demo\n\n"
        "## Intro\nCited. [source: SRC001 §1].\n\n"
        "```\n"
        "unclosed fence — no closing marker\n\n"
        "## Hidden Section\n"
        "No citation and no gap. Must still be caught.\n"
    )
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


def test_indented_fence_marker_is_not_a_fence(project):
    """A 4-space-indented ``` is a CommonMark indented code block, NOT a fence opener, so it must
    not swallow the following uncited heading => exit 2."""
    content = (
        "# Demo\n\n"
        "## Intro\nCited. [source: SRC001 §1].\n\n"
        "    ```\n"
        "## Hidden Section\nUncited prose, no gap.\n"
    )
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


def test_mismatched_fence_markers_do_not_close(project):
    """A ~~~ opener is not closed by a ``` line (CommonMark requires the same marker). The ~~~
    therefore stays unclosed and must not hide the later uncited heading => exit 2."""
    content = (
        "# Demo\n\n"
        "## Intro\nCited. [source: SRC001 §1].\n\n"
        "~~~\ncode\n```\n\n"
        "## Hidden Section\nUncited, no gap.\n"
    )
    assert project(_write(_kpath(project, "demo", "context.md"), content)) == 2


def test_unclosed_fence_unit_leaves_content_visible():
    """mask_code_fences must leave an unclosed fence's body UNMASKED so SECTION_RE still sees a
    heading beneath it (fail-closed)."""
    s = "## real\nbody [source: X §1]\n```\n## under unclosed fence\nuncited\n"
    masked = hookmod.mask_code_fences(s)
    assert len(masked) == len(s)
    assert hookmod.SECTION_RE.findall(masked) == ["## real", "## under unclosed fence"]


# ===========================================================================================
# Unit test — mask_code_fences directly
# ===========================================================================================
def test_mask_code_fences_preserves_length():
    """Masking must preserve total string length (and per-line offsets) so spans found on
    the masked copy still index the original content."""
    s = (
        "## real heading\n"
        "body\n"
        "```bash\n"
        "## fake heading inside fence\n"
        "```\n"
        "## another real heading\n"
    )
    masked = hookmod.mask_code_fences(s)
    assert len(masked) == len(s)
    # line-by-line length parity (keepends) — offsets must line up exactly
    for a, b in zip(s.splitlines(keepends=True), masked.splitlines(keepends=True)):
        assert len(a) == len(b)


def test_mask_code_fences_blanks_inside_keeps_outside():
    """'## ' lines inside a fence are blanked; headings outside any fence are untouched."""
    s = (
        "## outside heading one\n"
        "```\n"
        "## inside heading\n"
        "```\n"
        "## outside heading two\n"
    )
    masked = hookmod.mask_code_fences(s)
    lines = masked.splitlines()
    assert lines[0] == "## outside heading one"          # untouched
    assert lines[1].strip() == ""                         # fence marker blanked
    assert lines[2].strip() == ""                         # inside heading blanked
    assert lines[3].strip() == ""                         # closing fence blanked
    assert lines[4] == "## outside heading two"          # untouched
    # The masked copy must expose NO section header inside the fence...
    assert hookmod.SECTION_RE.findall(masked) == [
        "## outside heading one", "## outside heading two"]
    # ...whereas the raw string naively shows three.
    assert len(hookmod.SECTION_RE.findall(s)) == 3


# ===========================================================================================
# Rule 3b, the human-approval gate: being IN the manifest is not being APPROVED
# ===========================================================================================
# pipeline/confluence_acquire.py admits pages discovered on the live wiki as manifest entries
# that land status='pending-review' and DELIBERATELY carry no 'approved_sha256' key at all.
# That absence IS the human-approval gate (CLAUDE.md §5): refresh.py reads a missing baseline
# on a non-active entry as "only a human can rule". Rule 3 as originally written consulted a
# flat allowlist of every id/path/basename with no status and no baseline check, so a page
# nobody had ever ruled on was citable the moment the acquisition channel wrote it down.
#
# CITABLE == the ref resolves to an entry that is
#   (a) status 'active', or (b) status 'pending-review',
# AND that entry carries an 'approved_sha256' that is a real sha256 digest (64 lowercase hex
# characters). Everything else blocks: an unresolvable ref, 'orphaned', any unknown status, and
# any entry whose baseline is missing, empty or malformed, whatever its status.
#
# A BASELINED pending-review entry stays citable ON PURPOSE. refresh.py can flip a widely
# cited source to pending-review at any moment; blocking there would wedge every unrelated
# edit to every document that cites it. That drift is pipeline/audit.py's job, by design.
#
# SCOPE OF THE GUARANTEE, because the rows below are not equally strong. Only the
# 'pending-review' + no-baseline pairing is a DURABLE gate: refresh.py refuses to rule on it, so
# an acquired page stays uncitable until a human sets it active. An 'active' entry with no
# baseline is a TRANSIENT pre-refresh state (setting 'active' by hand IS the ruling, and
# refresh.py's approval sync then mints the first baseline from the observed hash, which is how
# every hand-added source has always become citable). .claude/hooks/mission_sync.sh runs
# refresh.py WITH writes at every SessionStart, so that row does not survive a session start.
# Both are still refused at write time, because citing bytes nobody has approved yet is wrong
# then and there, and the rows below pin exactly that: the refusal, not a durable boundary.

def _set_manifest(project, entries: list) -> None:
    """Replace the fixture manifest's approved_sources with `entries`."""
    (project.tmp / "knowledge" / "manifest.json").write_text(
        json.dumps({"approved_sources": entries}), encoding="utf-8")


def _entry(source_id: str, status: str, **extra) -> dict:
    """A manifest entry with a DISTINCT basename per id, so a lookup can never resolve one
    entry's ruling onto another through the shared-basename key."""
    e = {"id": source_id, "path": f"~/fake/{source_id}.pdf",
         "status": status, "solution": "demo"}
    e.update(extra)
    return e


def _cites(source_id: str) -> str:
    return f"# Demo\n\n## Overview\nClaim [source: {source_id} §2].\n"


# The gate's truth table: (source_id, manifest entry, citable?). Declared here rather than
# inline in each test because tests/test_gate_parity.py drives the SAME rows through
# pipeline/audit.py to assert the write-time and post-hoc gates block the same set.
GATE_TABLE = [
    ("gate-active-baselined", _entry("gate-active-baselined", "active",
                                     approved_sha256=BASELINE_SHA), True),
    ("gate-pending-baselined", _entry("gate-pending-baselined", "pending-review",
                                      approved_sha256=BASELINE_SHA), True),
    # No 'approved_sha256' KEY at all, exactly what confluence_acquire.py writes. THE durable
    # gate: refresh.py will not rule on this shape, so it stays uncitable until a human acts.
    ("gate-pending-never-approved", _entry("gate-pending-never-approved",
                                           "pending-review"), False),
    ("gate-pending-empty-baseline", _entry("gate-pending-empty-baseline", "pending-review",
                                           approved_sha256=""), False),
    # TRANSIENT, not a gate: refresh.py mints this entry's first baseline on its next pass, and
    # mission_sync.sh runs refresh with writes at SessionStart. Refused at write time all the
    # same, because nothing has been approved to cite yet.
    ("gate-active-baseline-pending-refresh",
     _entry("gate-active-baseline-pending-refresh", "active"), False),
    # A recorded value that is not a digest. The starter template shipped exactly this shape
    # (placeholder prose), and a non-empty test accepted it.
    ("gate-active-placeholder-baseline",
     _entry("gate-active-placeholder-baseline", "active",
            approved_sha256="<sha256 of the content you approved>"), False),
    # Right alphabet, wrong length and wrong case: both must fail closed too.
    ("gate-active-truncated-baseline",
     _entry("gate-active-truncated-baseline", "active", approved_sha256="abc123"), False),
    ("gate-active-uppercase-baseline",
     _entry("gate-active-uppercase-baseline", "active",
            approved_sha256=BASELINE_SHA.upper()), False),
    ("gate-orphaned", _entry("gate-orphaned", "orphaned",
                             approved_sha256=BASELINE_SHA), False),
    ("gate-unknown-status", _entry("gate-unknown-status", "quarantined",
                                   approved_sha256=BASELINE_SHA), False),
]
GATE_ENTRIES = [entry for _sid, entry, _citable in GATE_TABLE]


def test_rule3b_never_approved_pending_source_is_blocked(project):
    """The defect being closed. An acquisition-channel entry (pending-review, no baseline)
    is in the manifest but has never been ruled on by a human => exit 2."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-pending-never-approved"))) == 2


def test_rule3b_baselined_pending_review_source_stays_citable(project):
    """Deliberately NOT blocked: refresh.py can flip any widely cited source to
    pending-review, and blocking there would wedge every unrelated edit to every doc that
    cites it. A human approved this entry once (it has a baseline); the later drift is
    audit.py's warning to raise, not the hook's write to block."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-pending-baselined"))) == 0


def test_rule3b_orphaned_source_is_blocked(project):
    """refresh.py could not find the upstream document at all. Nothing citable remains."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-orphaned"))) == 2


def test_rule3b_unknown_status_is_blocked(project):
    """An explicit allowlist of statuses, never "anything that is not orphaned": a typo'd or
    future status must fail closed, the same way audit.classify() already treats it."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-unknown-status"))) == 2


def test_rule3b_active_source_without_a_baseline_is_blocked(project):
    """A TRANSIENT state, still refused at write time. Setting 'active' by hand IS the human
    ruling, and refresh.py's approval sync mints the first baseline from the observed hash on
    its next pass (which mission_sync.sh triggers at every SessionStart), so this row clears
    itself. It blocks anyway because at this instant there are no approved bytes to have ruled
    ON. Do not read it as a durable gate: that one is the pending-review row above."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-active-baseline-pending-refresh"))) == 2


@pytest.mark.parametrize("source_id", ["gate-active-placeholder-baseline",
                                       "gate-active-truncated-baseline",
                                       "gate-active-uppercase-baseline"])
def test_rule3b_a_malformed_baseline_is_not_a_ruling(project, source_id):
    """A value IS recorded and it is not a sha256. A mere non-empty test accepted the starter
    template's placeholder prose, so every adopter who copied the documented example entry got
    a permanently citable source nobody had ruled on."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"), _cites(source_id))) == 2
    assert "approved_sha256" in (project.last.stderr or "")


def test_rule3b_empty_baseline_is_treated_as_no_baseline(project):
    """An empty string is not a hash. Truthiness, not key presence, is the test."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-pending-empty-baseline"))) == 2


def test_rule3b_active_baselined_source_is_still_allowed(project):
    """Regression: the 1102 active, baselined entries in the real manifest are the normal
    case and must keep working. A gate that blocks them is a wedged profile, not a fix."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-active-baselined"))) == 0


def test_rule3b_resolution_by_path_and_basename_is_gated_too(project):
    """The allowlist keys an entry under its id, its full path AND its basename. All three
    must carry the same ruling, or citing the same never-approved page by filename would
    walk straight past the gate."""
    _set_manifest(project, GATE_ENTRIES)
    for ref in ("~/fake/gate-pending-never-approved.pdf",
                "gate-pending-never-approved.pdf"):
        assert project(_write(_kpath(project, "demo", "context.md"), _cites(ref))) == 2


def test_rule3b_block_message_names_the_offending_id_and_the_remedy(project):
    """Blocked output must be actionable: the author has to know WHICH source and that the
    remedy is a human ruling (status active with an approved_sha256), not a re-word."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-pending-never-approved"))) == 2
    err = project.last.stderr or ""
    assert "gate-pending-never-approved" in err, err
    # The remedy is a human ruling on the source, not a re-word of the sentence.
    assert "approved_sha256" in err, err


# --- fail-open: a broken manifest must never wedge the session -----------------------------
# The hook is a gate, not a lock. Its own internal errors exit 0 by construction
# (see the __main__ guard). A manifest that cannot be read must not start blocking every
# citation in the profile.

def test_rule3b_unparseable_manifest_fails_open(project):
    """Malformed JSON => the allowlist is unknown, so Rule 3 cannot be evaluated. Allow."""
    (project.tmp / "knowledge" / "manifest.json").write_text("{ this is not json",
                                                             encoding="utf-8")
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("anything-at-all"))) == 0


def test_rule3b_non_dict_entry_fails_open(project):
    """An approved_sources list holding a bare string (hand-edit accident) must not block a
    citation to the legitimate neighbouring entry, and must not crash the hook."""
    _set_manifest(project, ["a-bare-string-entry",
                            _entry("gate-active-baselined", "active",
                                   approved_sha256=BASELINE_SHA)])
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-active-baselined"))) in (0,)


def test_rule3b_entry_missing_keys_never_wedges_the_session(project):
    """Entries with no id/path/status at all: nothing resolvable, nothing to rule on, and
    crucially no traceback. The exit code is never 2 for the legitimate neighbour."""
    _set_manifest(project, [{}, {"note": "half-written entry"},
                            _entry("gate-active-baselined", "active",
                                   approved_sha256=BASELINE_SHA)])
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-active-baselined"))) == 0
    assert "Traceback" not in (project.last.stderr or "")


def test_rule3b_block_message_distinguishes_the_two_refusal_classes(project):
    """The two classes prescribe DIFFERENT remedies, so one message for both is wrong. An
    orphaned entry already HAS an approved_sha256: telling its author to record one fixes
    nothing. pipeline/audit.py reports them as different verdicts (NEVER-APPROVED vs STALE)
    and the hook must not collapse what the audit keeps apart."""
    _set_manifest(project, GATE_ENTRIES)
    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-pending-never-approved"))) == 2
    never = project.last.stderr or ""
    assert "never" in never.lower() and "approved_sha256" in never

    assert project(_write(_kpath(project, "demo", "context.md"),
                          _cites("gate-orphaned"))) == 2
    orphaned = project.last.stderr or ""
    assert "'orphaned'" in orphaned, orphaned
    # The remedy for an orphan is to re-establish the source, NOT to add a baseline it has.
    assert "never" not in orphaned.lower(), orphaned


def test_rule3b_ambiguous_key_resolves_to_the_stricter_ruling(project):
    """Two entries share a basename (six such pairs are live in the real manifest). The
    shared key is genuinely ambiguous, so it is citable only if EVERY entry that could
    answer it is citable. Last-write-wins would have made the verdict depend on manifest
    ordering. knowledge_repo._source_index folds a collision the same way, which is what
    keeps this hook and pipeline/audit.py agreeing on an ambiguous ref."""
    citable = {"id": "coll-ok", "path": "~/x/Shared.docx", "status": "active",
               "approved_sha256": BASELINE_SHA, "solution": "demo"}
    not_citable = {"id": "coll-bad", "path": "~/y/Shared.docx", "status": "pending-review",
                   "solution": "demo"}
    for order in ([citable, not_citable], [not_citable, citable]):
        _set_manifest(project, order)
        assert project(_write(_kpath(project, "demo", "context.md"),
                              _cites("Shared.docx"))) == 2
        # The unambiguous id keys keep their own entry's ruling.
        assert project(_write(_kpath(project, "demo", "context.md"),
                              _cites("coll-ok"))) == 0
        assert project(_write(_kpath(project, "demo", "context.md"),
                              _cites("coll-bad"))) == 2


def test_rule3b_covers_citations_outside_any_section(project):
    """Rule 3 reads EVERY citation in the payload, not only those inside a '## ' section.
    A preamble citation is a citation, and pipeline/audit.py scans the whole committed file:
    leaving the preamble unchecked would let a PR carry what an Edit could not."""
    _set_manifest(project, GATE_ENTRIES)
    doc = ("# Demo\n\nPreamble [source: gate-pending-never-approved §1].\n\n"
           "## Overview\nClaim [source: gate-active-baselined §2].\n")
    assert project(_write(_kpath(project, "demo", "context.md"), doc)) == 2
    assert "gate-pending-never-approved" in (project.last.stderr or "")


def test_rule3b_covers_a_heading_less_edit_fragment(project):
    """The same hole seen from the Edit side: an Edit payload is only the new_string, which
    routinely carries no '## ' header at all. The citation in it is still gated."""
    _set_manifest(project, GATE_ENTRIES)
    edit = {"tool_name": "Edit",
            "tool_input": {"file_path": _kpath(project, "demo", "context.md"),
                           "old_string": "x",
                           "new_string": "One more claim [source: gate-orphaned §4].\n"}}
    assert project(edit) == 2
    # And the citable case in the same shape stays writable.
    edit["tool_input"]["new_string"] = "Claim [source: gate-active-baselined §4].\n"
    assert project(edit) == 0


# --- the citability predicate, as a verdict table ------------------------------------------
# Only an active or pending-review entry with a real sha256 baseline is citable. The two
# refusal classes that matter to an author are pinned by their exported constants.
@pytest.mark.parametrize("entry,verdict", [
    ({"status": "active", "approved_sha256": BASELINE_SHA}, None),
    ({"status": "pending-review", "approved_sha256": BASELINE_SHA}, None),
    ({"status": "pending-review"}, "never"),
    ({"status": "pending-review", "approved_sha256": ""}, "never"),
    ({"status": "pending-review", "approved_sha256": "   "}, "never"),
    ({"status": "active"}, "never"),
    ({"status": "active", "approved_sha256": "<sha256 of the content you approved>"}, "malformed"),
    ({"status": "active", "approved_sha256": "abc123"}, "malformed"),
    ({"status": "active", "approved_sha256": BASELINE_SHA.upper()}, "malformed"),
    ({"status": "active", "approved_sha256": BASELINE_SHA + "0"}, "malformed"),
    ({"status": "pending-review", "approved_sha256": "z" * 64}, "malformed"),
    ({"status": "orphaned", "approved_sha256": BASELINE_SHA}, "other"),
    ({"status": "quarantined", "approved_sha256": BASELINE_SHA}, "other"),
    ({"approved_sha256": BASELINE_SHA}, "other"),
])
def test_citability_predicate_verdicts(entry, verdict):
    refusal = hookmod.citation_refusal(entry)
    if verdict is None:
        assert refusal is None, entry
        return
    assert refusal is not None, entry
    got = {hookmod.REFUSAL_NEVER_APPROVED: "never",
           hookmod.REFUSAL_MALFORMED_BASELINE: "malformed"}.get(refusal, "other")
    assert got == verdict, entry


if __name__ == "__main__":  # allow `python tests/test_hook.py` as a fallback runner
    sys.exit(pytest.main([__file__, "-v"]))
