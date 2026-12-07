# hawknest-architecture

Hawk Nest enterprise-architecture **governance kit** for Claude Code and Cowork. It packages
the credibility gate as code: every authored claim carries a `[source: …]` citation or a
declared `[GAP: …]`, the corpus stays read-only, and as-built is never confused with rationale.

It bundles three things:

- the **`provenance_gap_check` PreToolUse hook** — deterministic enforcement of the gate;
- the **`c4-mermaid`** and **`doc-synthesis`** skills — grounded authoring;
- the **`doc-validator`** agent — advisory credibility review.

Read access to the curated knowledge base (cited C4 docs, source manifest, gaps, drift status)
is provided by a companion **MCP server**, registered separately (see *Companion MCP* below).
The MCP is not bundled in this plugin because Cowork plugin install does not accept local
(stdio) MCP servers.

## Components

| Component | Kind | Purpose |
|---|---|---|
| `provenance_gap_check` | Hook (PreToolUse) | **Blocks** an authored `knowledge/<solution>/*.md` write that has an uncited section, a citation to an unapproved or non-citable source, or a target under a read-only corpus root |
| `c4-mermaid` | Skill | Author C4 docs + Mermaid diagrams, grounded in cited sources |
| `doc-synthesis` | Skill | Grounded multi-source synthesis + gap extraction |
| `doc-validator` | Agent | Advisory review of citation quality, as-built-vs-rationale, freshness |

## The credibility gate (hook)

On every `Write`/`Edit`/`MultiEdit`, the hook reads the tool call and **exits 2 (block)** when:

1. the target resolves under a **read-only corpus root** (the corpus is cited evidence, not a
   drafting surface);
2. a `## ` section in `knowledge/<solution>/*.md` carries **neither** a `[source: <file> §<sec>]`
   citation **nor** a `[GAP: …]` flag (exempt: `gaps.md`, `*.note.md`, `_inbox/`, top-level
   `knowledge/*.md`);
3. a cited `<file>` does not resolve to an entry in `knowledge/manifest.json` →
   `approved_sources`;
4. a cited `<file>` resolves to an entry that is **not citable**. Citable means `status`
   `active` **or** `pending-review`, **and** an `approved_sha256` that is a real sha256 digest
   (64 lowercase hex characters). That hash is the recorded human ruling, so an entry whose
   baseline is missing or is placeholder text is refused whatever its status reads; `orphaned`
   and any unknown status are refused too (an explicit allowlist, never "anything that is not
   `orphaned`"). A **baselined** `pending-review` entry stays citable on purpose: a drift check
   can flip a widely cited source at any moment, and blocking there would wedge every document
   citing it.

Being listed in `approved_sources` is therefore not the same as having been approved. This
matters most where sources are admitted in bulk (a wiki/ticket acquisition pass): such an entry
is a candidate until a human rules on it.

**Read the missing-baseline refusal for what it is.** It is a durable boundary only for an
entry that is NOT `active`: a drift pass will not rule on that shape, so a bulk-admitted
candidate stays uncitable until a human sets it `active`. An entry that already reads `active`
with no baseline is transient, because setting `active` is itself the ruling and the next
refresh pass records the observed hash as the first baseline. Both are refused at write time,
because citing content nobody has approved yet is wrong at that moment; only the first is an
enforcement boundary.

It **fails open** on any internal error, so it can never wedge a session.

### Configuring the corpus roots (portability)

The gate has no built-in corpus roots. Name **your** corpus with the
`PROVENANCE_CORPUS_ROOTS` environment variable, an `os.pathsep`-separated list
(`:` on macOS/Linux, `;` on Windows):

```bash
export PROVENANCE_CORPUS_ROOTS="/mnt/evidence:/Users/me/CorpusReadOnly"
```

When it is unset, Rule 1 guards nothing; the citation rules still apply, and a SessionStart
notice (`hooks/corpus_roots_notice.py`) warns at the start of every session until it is set. Set it in the
project's `.claude/settings.json` (`template/.claude/settings.json` shows the shape). The
knowledge root and manifest resolve relative to `${CLAUDE_PROJECT_DIR}`; they need no
configuration.

## Usage

The skills trigger on the usual phrases (e.g. *"draft the C4 context for …"*, *"synthesize an
architecture doc from these sources"*). Ask for a credibility review to invoke `doc-validator`.
The hook activates automatically once the plugin is enabled.

Install from the marketplace:

```text
/plugin install hawknest-architecture --marketplace Hawk-Nest/hawknest-architecture-plugin
```

## Companion MCP (read access to the knowledge base)

The `architecture` MCP server exposes 6 read-only, provenance-aware tools
(`architecture_list_solutions`, `architecture_get_doc`, `architecture_search`,
`architecture_list_gaps`, `architecture_source_status`, `architecture_resolve_citation`).

It is not part of this repository. It was built in the `claude-architect` profile, which is
archived; the source is kept in that archive (`mcp/architecture/`). The plugin works without
it: the hook, skills and agent need no MCP server.

## Notes

- **Hooks stack.** Plugin hooks run *alongside* a project's own `.claude/settings.json` hooks.
  If you install this plugin **and** already wire the same provenance hook in your project
  settings, it runs twice — harmless (the check is read-only and idempotent), but you may remove
  the project-level duplicate.
- **`mission_sync` is not bundled.** The profile's SessionStart drift-check hook is operational
  glue tied to one client's network share, not generally reusable; only the provenance gate is
  packaged. Comments in the hook that name `pipeline/refresh.py`, `pipeline/audit.py` or
  `knowledge_repo` describe that profile's companion tooling, which is not part of this repo.
- **Read-only knowledge.** Authoring/writes are guarded by the bundled hook; reads go through the
  companion MCP.
- This repository is the canonical home of the hook, skills and agent since 0.4.0. Edit them
  here; there is no second copy.
