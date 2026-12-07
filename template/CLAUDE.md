# <PROJECT NAME> — Architecture Governance Profile

> Starter profile for **governance-as-code** architecture documentation.
> Launching `claude` in this folder loads this `CLAUDE.md` plus `.claude/`.
> Replace every `<PLACEHOLDER>` below, then delete this banner.
>
> This template is the reusable seed of the Hawk Nest `claude-architect` profile. It ships the
> credibility gate (the `provenance_gap_check` PreToolUse hook, packaged in the
> `hawknest-architecture` plugin) with **no client-specific corpus wiring** — you point it
> at your own evidence and author your own solutions.

---

## 1. The credibility gate (universal — never relax)

**Nothing is asserted without a verifiable source.**

- No statement ships without a citation `[source: <file> §<section>]` **OR** an explicit gap flag
  `[GAP: <what is unknown>]`.
- **As-built ≠ rationale.** Technical/support docs say *what* was built, rarely *why*.
  Never invent intent. Unknowns go to `gaps.md` — declared, never guessed.
- The corpus is **evidence, not a drafting surface**. Never write to it. It is the authority you
  cite against, mounted read-only.

> This gate is **deliberately project-local**. This `CLAUDE.md` together with the
> `provenance_gap_check.py` hook are its canonical definition. Keep citation discipline here, in
> the profile that produces architecture deliverables — not in a global coding profile where
> provenance enforcement would be wrong.

---

## 2. Hooks enforce; subagents advise

- **Hooks** block deterministically (structural checks, exit codes) — cannot be reasoned around.
  - `provenance_gap_check.py` (PreToolUse) blocks any authored `knowledge/<solution>/*.md` section
    that has neither a citation nor a gap flag, blocks citations to files absent from
    `knowledge/manifest.json`, blocks citations to a manifest entry that is **not citable**
    (see §6.4), and blocks any write that targets a read-only corpus root.
- **Subagents** carry judgment (source credibility, freshness) and *flag*; they never block.
  - `doc-validator` reviews drafts for citation quality, as-built-vs-rationale confusion, and
    stale sources, and emits advisory findings.

The hard, blockable rule is **structural**: citation present + source in the approved manifest.
The *quality* of a source is human-approved, assisted by the subagent.

---

## 3. Data sources (read-only authority)

List every corpus root here, then make it real two ways:

1. **Mount it read-only** at launch (e.g. a `--add-dir <path>` in your launcher script).
2. **Tell the gate which roots are read-only** via the `PROVENANCE_CORPUS_ROOTS` env var
   (an `os.pathsep`-separated list — see `.claude/settings.json` and `.env.example`). Any write
   under one of these paths is blocked.

| Source | Host path | Role |
|---|---|---|
| `<PRIMARY CORPUS>` | `<~/path/to/corpus>` | `<canonical source of truth — what it holds>` |
| `<SECONDARY CORPUS>` | `<~/path/to/other>` | `<secondary evidence>` |

Cite a source by the `id` (or `path` basename) you register for it in `knowledge/manifest.json`.
When a corpus is too large to read directly, fall back to a retrieval index (e.g. ChromaDB);
otherwise read sources per solution and cite by file + heading. **Start simple.**

> **Live-wiki / unmountable sources.** A source with no stable file path (a wiki page, a ticket)
> cannot be mounted read-only. Mirror it as a **committed point-in-time snapshot** under
> `sources/<system>/` (one file per page, with provenance frontmatter: source URL, last-modified,
> version, sha256), register that snapshot in the manifest, and cite the snapshot — never write
> back to the live source. **Redact secrets** (credentials, private hosts/IPs, PANs, keys) before
> mirroring.

---

## 4. Authored architecture docs (output, per solution)

Produced in `knowledge/<solution>/` — the fixed C4-aligned six-doc set:

- `context.md` — C4 Level 1 (system context)
- `containers.md` — C4 Level 2
- `integrations.md` — external/internal integration points
- `data-flows.md` — flows + data classification
- `decisions.md` — ADRs **only where a source documents the *why***
- `gaps.md` — declared unknowns (the only file exempt from the citation rule)

Every authored section cites `<file> §section`; the source hash is recorded in `manifest.json`.
See `knowledge/example-solution/` for a worked, citation-complete scaffold to copy.

---

## 5. Workflow

1. **Grounded first pass + gap extraction** — read cited sources, draft per the templates,
   route every unknown to `gaps.md`. Deterministic, cited, committed to git.
2. **Contentious sections + gap answers** — resolved with the architect.
3. **Refresh = drift detection** — a refresh pass compares each source's hash/mtime against
   `manifest.json`: changed → `pending-review`; missing → `orphaned` (never silent-delete);
   new file in a `canonical_root` → stub into `knowledge/_inbox/`.

---

## 6. Setup

1. **Install the governance plugin** — it ships the `provenance_gap_check` hook plus the
   `c4-mermaid` / `doc-synthesis` skills and the `doc-validator` agent:
   ```bash
   /plugin marketplace add <your-marketplace-source>
   /plugin install hawknest-architecture@hawknest
   ```
2. **Point the gate at your corpus** — set `PROVENANCE_CORPUS_ROOTS` (copy `.env.example`, or set
   it in `.claude/settings.json`). Unset: no corpus root is guarded, and each session opens with a warning.
3. **Register your first source** in `knowledge/manifest.json` (`approved_sources`). Copy the
   `_example_source_entry` shape.
4. **Give it a real baseline.** An entry is **citable** only when its `status` is `active` (or
   `pending-review`) **and** its `approved_sha256` is a real sha256 digest: 64 lowercase hex
   characters. That hash is the recorded human ruling: being listed in `approved_sources` says a
   source exists, not that anyone approved it, and the hook refuses a citation to an entry whose
   baseline is missing or is placeholder text. The shipped `_example_source_entry` carries a
   placeholder on purpose, so a straight copy of it is refused until you run
   `shasum -a 256 <file>` and paste the digest, or set `status` to `active` and let a refresh
   pass record the observed hash for you.
5. **Author** into `knowledge/<solution>/`. The hook enforces the gate on every write.

---

## 7. What you fill in

- `<PROJECT NAME>` and the §3 source table (your corpus roots + roles).
- `PROVENANCE_CORPUS_ROOTS` (real read-only paths).
- `knowledge/manifest.json` → `approved_sources` (each with a real 64-hex `approved_sha256`
  baseline, never the shipped placeholder) and `canonical_roots`.
- Rename `knowledge/example-solution/` to your first real solution and replace its placeholder
  citations with real ones.
