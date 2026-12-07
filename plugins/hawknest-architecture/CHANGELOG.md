# Changelog — hawknest-architecture

All notable changes to the packaged plugin. Dates are ISO `YYYY-MM-DD`.

## 0.4.0 (2026-12-07)

### Changed
- **Standalone repository.** The plugin moved out of the `claude-architect` profile repo,
  which is archived, into its own repository (public copy: `Hawk-Nest/hawknest-architecture-plugin`). That is now its only
  canonical copy; there is no `.claude/` mirror to keep in step.
- **No built-in corpus roots.** `DEFAULT_CORPUS_ROOTS` is empty. Rule 1 guards exactly the
  roots named in `PROVENANCE_CORPUS_ROOTS`; when the variable is unset it guards nothing,
  and rules 2 and 3 still apply. The previous defaults were one client's paths.

### Added
- **SessionStart notice** (`hooks/corpus_roots_notice.py`). When `PROVENANCE_CORPUS_ROOTS`
  is unset or blank, the session opens with a warning that corpus writes are not blocked.
  It also warns when a configured root does not exist (for example the template's placeholder
  copied verbatim). It never blocks and is silent once every root resolves.
- Block messages and the template manifest no longer point at `pipeline/refresh.py`, which
  this repository does not ship; they say to record the approved content's sha256 by hand.
- Client-specific example paths removed from the `c4-mermaid` and `doc-synthesis` skills.

## 0.3.0 (2026-08-24)

### Changed
- **The gate now checks the RULING, not just membership.** A citation is blocked unless it
  resolves to an entry that is citable: `status` `active` or `pending-review` **and** an
  `approved_sha256` that is a real sha256 digest (64 lowercase hex characters). The baseline
  hash is the recorded human ruling, so an entry whose baseline is missing or is placeholder
  text is refused whatever its status reads, and `orphaned` plus any unknown status are refused
  as well (an explicit allowlist, never "anything that is not `orphaned`"). Previously any
  id/path/basename present in `approved_sources` was citable, which meant a source admitted in
  bulk (a wiki acquisition pass) became citable evidence the moment it was written down.
- Scope note: the missing-baseline refusal is a durable boundary only for a NON-`active` entry,
  which is the bulk-admission shape a drift pass will not rule on. An `active` entry with no
  baseline is a transient pre-refresh state, since the next refresh pass records the observed
  hash as its first baseline. Both are refused at write time; only the first is a gate.
- The starter template's example source entry now ships a baseline placeholder that is
  deliberately **not** a digest, so copying the documented shape no longer yields a citable
  entry nobody ruled on.
- A **baselined** `pending-review` entry stays citable, deliberately: a drift check can flag a
  widely cited source at any time, and blocking there would wedge every document citing it.
- The ruling now travels with every alias of an entry (id, full path, basename), and a lookup
  key claimed by two entries resolves to the stricter ruling, so an ambiguous reference cannot
  inherit a citable neighbour's verdict.
- Rule 2 is unchanged; rule 3 now also inspects citations outside a `## ` section (a preamble,
  or a heading-less `Edit` fragment), which were previously unexamined.
- Fails open exactly as before: an unreadable or malformed manifest skips the rule rather than
  blocking every citation.

## 0.2.0 — 2026-06-22

The plugin grows from an *authoring kit* into a drop-in **governance-as-code kit**: it now
ships the deterministic credibility gate, not just the authoring skills.

### Added
- **`provenance_gap_check` PreToolUse hook** (`hooks/provenance_gap_check.py` +
  `hooks/hooks.json`). Blocks (exit 2) on `Write|Edit|MultiEdit` when an authored
  `knowledge/<solution>/*.md` section lacks a `[source: …]` citation or a `[GAP: …]` flag,
  when a citation points outside `knowledge/manifest.json`, or when a write targets a
  read-only corpus root. Fails open on internal errors so it can never wedge a session.
- **Portable corpus roots.** The read-only corpus roots are now overridable via the
  `PROVENANCE_CORPUS_ROOTS` environment variable (an `os.pathsep`-separated path list).
  Unset → the built-in client defaults apply (fail-safe). Adopters point the gate at their own
  corpus without editing code.

### Notes
- Plugin hooks **stack** with a project's own `.claude/settings.json` hooks. If you install
  this plugin *and* already wire the same hook in your project settings, it runs twice —
  harmless (the check is read-only) but you may remove the project-level duplicate.
- The `mission_sync` SessionStart hook is **not** bundled — it is operational glue tied to
  a client network-share drift-check and is not generally reusable.

## 0.1.0 — initial

- Authoring kit: skills `c4-mermaid` and `doc-synthesis`, agent `doc-validator`.
- Companion read-only `architecture` MCP documented (registered separately per app).
