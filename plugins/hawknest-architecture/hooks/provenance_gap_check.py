#!/usr/bin/env python3
"""
provenance_gap_check.py — PreToolUse hook (Write|Edit|MultiEdit and every MCP tool).

Deterministic credibility gate. Reads the tool call on stdin (JSON) and blocks
(exit code 2) when an authored architecture doc would violate provenance rules.

Blocking rules:
  1. Read-only corpus: any write whose target resolves under a canonical corpus
     root is blocked. The corpus is evidence, never a drafting surface. The target
     is read from any of PATH_INPUT_KEYS, not only Write's file_path, so an MCP
     tool that names a destination directory is gated on the same terms as an
     Edit. Rules 2 and 3 need the content being written, which only the built-in
     editors report, so they stay scoped to those.
  2. Citation-or-gap: in knowledge/<solution>/*.md (except gaps.md / _inbox / files
     named *.note.md), every '## ' section must contain a citation
     '[source: <file> §<section>]' OR a gap flag '[GAP: ...]'.
  3. Approved-source: every cited <file> must match an entry (path or id) in
     knowledge/manifest.json -> approved_sources, AND that entry must be CITABLE:
     status 'active' or 'pending-review', with an 'approved_sha256' that is a
     real sha256 digest (64 lowercase hex characters). 'orphaned', any unknown
     status, and any missing or malformed baseline are refused.

Exit 0 = allow. Exit 2 = block (stderr shown to Claude). Other nonzero = non-blocking error.
Fail-open on its own internal errors so the hook never wedges the session.
"""
import json
import os
import re
import sys
from pathlib import Path

CITE_RE = re.compile(r"\[source:\s*(?P<file>[^\]§]+?)\s*§\s*[^\]]+\]")
GAP_RE = re.compile(r"\[GAP:[^\]]*\]")
# A "section" is any heading of level >= 2 (## or deeper). Each such section — including
# subsections — must independently carry a citation or a [GAP: ...] flag; that is intended
# provenance discipline, not an oversight.
SECTION_RE = re.compile(r"^##[^\n]*", re.M)


def mask_code_fences(s: str) -> str:
    """Blank the bodies of *properly closed* fenced code blocks so a '## ' line inside real code
    is not mis-detected as a section header. Line lengths and byte offsets are preserved, so spans
    found on the masked copy still index the original.

    FAIL-CLOSED by construction — this is a security gate, so when fence structure is ambiguous we
    leave content VISIBLE (enforced) rather than hide it:
      * a fence opener needs <=3 leading spaces (4+ is a CommonMark indented code block, not a fence);
      * a fence only closes on the SAME marker char it opened with (``` vs ~~~);
      * an UNCLOSED fence at EOF is NOT masked at all — an unterminated/forgotten fence can never
        swallow the rest of the document and exempt later uncited sections from the citation rule.
    """
    lines = s.splitlines(keepends=True)
    out = list(lines)  # default: unchanged (fail-closed)

    def blank(line: str) -> str:
        nl = line.endswith("\n")
        return " " * (len(line) - (1 if nl else 0)) + ("\n" if nl else "")

    open_marker, open_idx = None, -1
    for i, line in enumerate(lines):
        stripped = line.lstrip(" ")
        if len(line) - len(stripped) > 3:
            continue  # indented code block, not a fence marker
        marker = "```" if stripped.startswith("```") else "~~~" if stripped.startswith("~~~") else None
        if marker is None:
            continue
        if open_marker is None:
            open_marker, open_idx = marker, i
        elif marker == open_marker:
            for j in range(open_idx, i + 1):  # mask opener..closer inclusive (only on a real close)
                out[j] = blank(lines[j])
            open_marker, open_idx = None, -1
        # a non-matching marker while a fence is open is just code content — ignore it
    return "".join(out)

# Read-only corpus roots: any write resolving under one of these is blocked (Rule 1).
# They come from the PROVENANCE_CORPUS_ROOTS env var (an os.pathsep-separated list of
# paths), set per project in .claude/settings.json; template/ ships one. There are no
# built-in roots: a generic default would guard the wrong tree. When the variable is unset,
# Rule 1 guards nothing and rules 2 and 3 still apply.
DEFAULT_CORPUS_ROOTS: list = []


# Tool inputs that can name a filesystem destination. Rule 1 is a property of the
# TARGET, not of which tool is writing: an MCP server that exports a wiki subtree, or
# any future tool taking an output directory, reaches the corpus exactly as an Edit
# does. Checking a superset of plausible key names costs nothing (a tool with none of
# them has nothing to check and is allowed) and is why the matcher can be widened to
# all MCP tools without a per-tool allowlist.
PATH_INPUT_KEYS = (
    "file_path", "path", "notebook_path", "dest_dir", "destination", "dest",
    "output_dir", "out_dir", "output_path", "directory", "dir", "target_dir",
    # Plural forms, whose values are lists: see the list handling in main().
    "file_paths", "paths", "files",
)

# Tools that report the content they are about to write, so rules 2 and 3 can be
# applied. An MCP tool is never one of these: the hook cannot see what it would emit.
CONTENT_TOOLS = ("Write", "Edit", "MultiEdit")


def corpus_roots() -> list:
    env = os.environ.get("PROVENANCE_CORPUS_ROOTS", "").strip()
    if env:
        return [p for p in env.split(os.pathsep) if p.strip()]
    return DEFAULT_CORPUS_ROOTS


def expand(p: str) -> Path:
    return Path(os.path.expanduser(p)).resolve()


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()


def block(msg: str):
    sys.stderr.write("provenance-gap hook BLOCKED:\n" + msg + "\n")
    sys.exit(2)


# Statuses a citation may resolve to. An explicit allowlist, never "anything that is not
# orphaned": a typo'd or future status must fail closed. 'pending-review' is deliberately
# admissible here, but only together with the baseline test below.
CITABLE_STATUSES = ("active", "pending-review")

# The refusal classes are kept APART on purpose. They prescribe different remedies, and
# pipeline/audit.py reports them as different verdicts (NEVER-APPROVED vs STALE). Collapsing
# them told the author of an orphaned citation to record an approved_sha256 the entry already
# carried, which fixes nothing.
REFUSAL_NEVER_APPROVED = (
    "it resolves to a manifest entry no human has ever ruled on (no 'approved_sha256' "
    "baseline), so it is a candidate and not yet evidence. Have it approved (set status "
    "'active' and record the approved content's hash as 'approved_sha256', for example the "
    "output of `shasum -a 256 <file>`) before citing it")

# A recorded baseline that is not a hash is its own class: something IS written down, so the
# remedy is to record the real digest, not to get the source ruled on. The case that made this
# necessary is the starter template's copy-paste example entry, whose approved_sha256 was
# placeholder prose and therefore satisfied a mere non-empty test.
REFUSAL_MALFORMED_BASELINE = (
    "its manifest entry records an 'approved_sha256' that is not a sha256 digest (64 "
    "lowercase hex characters). A placeholder or a truncated paste is not a ruling. Record the "
    "real hash of the approved content, for example the output of `shasum -a 256 <file>`")

# A baseline must LOOK like what refresh.py writes: hashlib's lowercase hex digest.
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def citation_refusal(entry):
    """Why this manifest entry may not be cited, or None when it is citable.

    CITABLE == status in CITABLE_STATUSES AND a well-formed 'approved_sha256' (64 lowercase
    hex characters, which is what refresh.py records). Every baseline in the reference
    deployment was already well-formed, so the shape test refused nothing that was working.

    A BASELINED 'pending-review' entry stays citable ON PURPOSE. refresh.py can flip a widely
    cited source to 'pending-review' at any moment, and blocking there would wedge every
    unrelated edit to every document that cites it. That drift is pipeline/audit.py's warning
    to raise, by design, not this hook's write to block.

    What the baseline actually gates. The DURABLE gate is the acquisition path:
    pipeline/confluence_acquire.py admits pages discovered on the live wiki as entries that
    land 'pending-review' and deliberately carry no 'approved_sha256' key at all, refresh.py
    refuses to rule on a non-active entry with no baseline, and the page therefore stays
    uncitable until a human sets it 'active' (CLAUDE.md §5). Before this check the allowlist
    was a flat set of every id/path/basename with no status and no baseline test, so such a
    page became citable the instant the acquisition channel wrote it down.

    An entry that already reads 'active' with no baseline is a weaker, TRANSIENT case, not a
    durable gate. Setting 'active' by hand IS the human ruling, and the next refresh.py pass
    adopts the observed hash as the baseline; that is how every hand-added source has always
    become citable. It does not even survive a session start, because .claude/hooks/
    mission_sync.sh runs refresh.py WITH writes at every SessionStart. It is still refused
    here, because citing bytes nobody has approved yet is wrong at the moment of writing, but
    do not read it as an enforcement boundary against un-ruled material.

    The baseline is tested FIRST, in the same order as pipeline/audit.py's classify(), so a
    baseline-less orphan is reported as never-approved on both sides rather than as two
    different classes. The predicate is mirrored by knowledge_repo.citation_refusal, which
    audit.py imports; tests/test_hook.py pins the two implementations in parity, and
    tests/test_gate_parity.py pins the resulting verdicts.
    """
    if not isinstance(entry, dict):
        return "its manifest entry is malformed (not a JSON object)"
    baseline = entry.get("approved_sha256")
    if not (isinstance(baseline, str) and baseline.strip()):
        # Truthiness, not key presence: an empty string is not a hash.
        return REFUSAL_NEVER_APPROVED
    if not SHA256_RE.match(baseline.strip()):
        return REFUSAL_MALFORMED_BASELINE
    status = entry.get("status")
    if status not in CITABLE_STATUSES:
        return (f"it resolves to a manifest entry whose status is {status!r}, which is not "
                f"citable. A human did rule on this source and the ruling no longer holds: "
                f"re-establish or replace it, or have the architect "
                f"rule again, before citing it")
    return None


def load_manifest_index(proj: Path):
    """Map every lookup key (id, full path, basename) -> refusal reason, None when citable.

    The ruling travels with EVERY alias of an entry, or citing a never-approved page by its
    filename instead of its id would walk straight past the gate.

    A key claimed by MORE THAN ONE entry (two corpus copies of one document share a basename;
    six such pairs exist in the live manifest) resolves to the strictest ruling: an ambiguous
    reference is admissible only when every entry that could answer it is citable. Last-write
    -wins would have let a non-citable entry inherit a citable neighbour's verdict, or the
    reverse. knowledge_repo._source_index folds a collision the same way, which is what keeps
    this hook and pipeline/audit.py resolving an ambiguous ref identically.

    FAIL-OPEN: any parse failure returns an empty mapping, and main() then skips Rule 3
    entirely. A manifest that cannot be read must never start blocking every citation in the
    profile. Malformed individual entries are skipped rather than aborting the whole load.
    """
    mf = proj / "knowledge" / "manifest.json"
    index = {}
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
        for s in data.get("approved_sources", []):
            if not isinstance(s, dict):
                continue  # a hand-edit accident must not hide the legitimate neighbours
            refusal = citation_refusal(s)
            keys = []
            ident = s.get("id")
            if isinstance(ident, str) and ident.strip():
                keys.append(ident.strip())
            path = s.get("path")
            if isinstance(path, str) and path.strip():
                keys.append(path.strip())
                keys.append(os.path.basename(os.path.expanduser(path)).strip())
            for key in keys:
                if key not in index:
                    index[key] = refusal
                elif refusal is not None and index[key] is None:
                    index[key] = refusal  # strictest ruling wins an ambiguous key
    except Exception:
        return {}
    return index


def content_from_input(tool, ti):
    if tool == "Write":
        return ti.get("content", "")
    if tool == "Edit":
        return ti.get("new_string", "")
    if tool == "MultiEdit":
        return "\n".join(e.get("new_string", "") for e in ti.get("edits", []))
    return ""


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)  # can't parse -> don't block

    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input", {}) or {}

    # Rule 1: corpus is read-only. Applies to every destination the call names,
    # whichever tool named it.
    targets = []
    for key in PATH_INPUT_KEYS:
        # A list of paths counts too: a tool taking paths=[...] reaches the corpus just
        # as one taking a single dest_dir does, and silently skipping the list form would
        # leave exactly the hole this change closes.
        value = ti.get(key)
        for item in value if isinstance(value, (list, tuple)) else [value]:
            if isinstance(item, str) and item.strip():
                targets.append((key, expand(item)))
    for key, target in targets:
        for root in corpus_roots():
            r = expand(root)
            try:
                target.relative_to(r)
            except ValueError:
                continue
            block(f"Target {target} ({tool} {key}) is under the read-only corpus root {r}.\n"
                  f"The corpus is cited evidence, not a drafting surface. Author into knowledge/<solution>/ instead.")

    # Rules 2 and 3 read the content being written, which only the built-in editors
    # report. Anything else is done after rule 1.
    fp = ti.get("file_path", "")
    if tool not in CONTENT_TOOLS or not fp:
        sys.exit(0)
    target = expand(fp)

    proj = project_dir()
    # Only enforce citation rules inside knowledge/<solution>/*.md
    try:
        rel = target.relative_to(proj / "knowledge")
    except ValueError:
        sys.exit(0)

    name = target.name
    if (name == "gaps.md" or name.endswith(".note.md")
            or rel.parts[:1] == ("_inbox",) or target.suffix != ".md"):
        sys.exit(0)
    # top-level knowledge/*.md (e.g. README) — skip; only solution subfolders enforced
    if len(rel.parts) < 2:
        sys.exit(0)

    content = content_from_input(tool, ti)
    if not content.strip():
        sys.exit(0)

    approved = load_manifest_index(proj)

    # Rule 2: each section must have a citation or gap flag. Detect headers on a copy with
    # code fences masked out (offsets preserved), then slice section bodies from the original.
    masked = mask_code_fences(content)
    sections = list(SECTION_RE.finditer(masked))
    spans = []
    for i, m in enumerate(sections):
        start = m.start()
        end = sections[i + 1].start() if i + 1 < len(sections) else len(content)
        spans.append((m.group().strip(), content[start:end]))

    problems = []
    for header, body in spans:
        cites = CITE_RE.findall(body)
        has_gap = bool(GAP_RE.search(body))
        if not cites and not has_gap:
            problems.append(f"  - section '{header}' has no [source: ...] citation and no [GAP: ...] flag")

    # Rule 3 inspects EVERY citation in the payload, not only those inside a '## ' section: a
    # citation in a preamble, or in a heading-less Edit fragment, is still a citation, and
    # pipeline/audit.py scans the whole committed file. Collecting from the whole content is
    # what makes the two gates' citation SETS the same, not just their verdicts.
    cited_files = {c.strip() for c in CITE_RE.findall(content)}

    # Rule 3: a cited file must RESOLVE to a manifest entry, and that entry must be CITABLE
    # (see citation_refusal). Skipped entirely when the allowlist is unknown (fail-open).
    if approved:
        for c in sorted(cited_files):
            base = os.path.basename(c)
            if c in approved:
                refusal = approved[c]
            elif base in approved:
                refusal = approved[base]
            else:
                problems.append(
                    f"  - citation to '{c}' is not in knowledge/manifest.json approved_sources")
                continue
            if refusal:
                problems.append(f"  - citation to '{c}' is not citable: {refusal}")

    if problems:
        block(f"{target} ({tool}):\n" + "\n".join(problems) +
              "\n\nAdd a [source: file §section] citation, declare the unknown with [GAP: ...] "
              "(or move it to gaps.md), and ensure every cited file resolves to a manifest entry "
              "that is citable: status 'active' (or 'pending-review') WITH a well-formed "
              "approved_sha256 recorded. Being listed in approved_sources is not the same as "
              "having been approved: a source admitted by the acquisition channel is a candidate "
              "until a human rules on it.")

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        sys.stderr.write(f"provenance-gap hook internal error (allowing): {e}\n")
        sys.exit(0)
