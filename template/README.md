# Architecture Governance — Starter Template

A drop-in seed for **governance-as-code** architecture documentation: every authored claim carries
a `[source: …]` citation or a declared `[GAP: …]`, the corpus stays read-only, and as-built is
never confused with rationale. It is the corpus-agnostic distillation of the Hawk Nest
`claude-architect` profile: the credibility gate with no client corpus wiring.

## What's in here

```
template/
├── CLAUDE.md                       # parameterized credibility-gate profile — fill the <PLACEHOLDER>s
├── .env.example                    # PROVENANCE_CORPUS_ROOTS — your read-only corpus paths
├── .claude/
│   └── settings.json               # sets PROVENANCE_CORPUS_ROOTS for the gate
└── knowledge/
    ├── manifest.json               # the approved-source allowlist (starts empty)
    ├── manifest.schema.json        # shape of the manifest, for editors/CI
    ├── _inbox/                      # refresh stubs new corpus files here
    └── example-solution/            # worked, citation-complete six-doc C4 scaffold
        ├── context.md  containers.md  integrations.md
        ├── data-flows.md  decisions.md  gaps.md
```

## Quickstart

1. **Copy this `template/` tree** to a new repo (or `cp -r` it into one) and `git init`.
2. **Install the governance plugin** — it ships the enforcing hook plus the C4/synthesis skills and
   the `doc-validator` agent:
   ```
   /plugin marketplace add <your-marketplace-source>
   /plugin install hawknest-architecture@hawknest
   ```
3. **Point the gate at your corpus** — copy `.env.example`, or edit
   `.claude/settings.json` → `env.PROVENANCE_CORPUS_ROOTS` to your real read-only path(s).
4. **Fill `CLAUDE.md`** — replace every `<PLACEHOLDER>` (project name, the §3 source table).
5. **Register your first source** in `knowledge/manifest.json` → `approved_sources`, including a
   real `approved_sha256` (64 lowercase hex characters, e.g. from `shasum -a 256 <file>`). That
   hash is the recorded human ruling, and an entry whose baseline is missing or still holds the
   shipped placeholder text is **not citable**: listing a source says it exists, not that anyone
   approved it.
6. **Rename `example-solution/`** to your first real solution and replace its placeholder
   citations with real ones.
7. **Author.** The hook blocks any uncited section, any citation to an unapproved or non-citable
   source, and any write into a corpus root, on every save.

## The gate in one line

> A `## ` section in `knowledge/<solution>/*.md` must carry a `[source: <file> §<section>]`
> citation **or** a `[GAP: …]` flag, and every cited file must resolve to a **citable** entry in
> `knowledge/manifest.json`: `status` `active` or `pending-review`, **with** an
> `approved_sha256` that is a real sha256 digest (64 lowercase hex characters). `gaps.md`,
> `*.note.md`, `_inbox/`, and top-level `knowledge/*.md` are exempt.

## Notes

- The hook **fails open** on internal errors — it can never wedge a session.
- `PROVENANCE_CORPUS_ROOTS` unset: no corpus root is guarded (there are no built-in roots), and
  each session opens with a warning until it is set. The citation rules apply either way.
- The companion read-only MCP server (curated knowledge-base access) is not shipped in this
  repository; the gate works without it.
