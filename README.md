# hawknest-architecture

Governance-as-code for architecture documentation. Every authored claim carries a
`[source: <file> §<section>]` citation or a declared `[GAP: …]`, every cited source must be a
human-approved entry in `knowledge/manifest.json`, and the evidence corpus stays read-only.

The repository holds two things:

| Path | What it is |
|---|---|
| `plugins/hawknest-architecture/` | Claude Code plugin: the `provenance_gap_check` PreToolUse hook, the `c4-mermaid` and `doc-synthesis` skills, and the advisory `doc-validator` agent. See its `README.md` and `CHANGELOG.md`. |
| `template/` | Corpus-agnostic starter: a parameterised `CLAUDE.md`, a manifest and schema, and a six-document worked example that passes the gate. See `template/README.md`. |

## Install the plugin

```bash
claude plugin marketplace add Hawk-Nest/hawknest-architecture-plugin
claude plugin install hawknest-architecture@hawknest
```

From a local clone, `claude plugin marketplace add <path-to-clone>` works the same way.

Then name the read-only corpus in the project's `.claude/settings.json`:

```json
{ "env": { "PROVENANCE_CORPUS_ROOTS": "/path/to/corpus:/another/root" } }
```

The hook has no built-in corpus roots. Without the variable, the corpus write-block is off,
the citation rules still apply, and each session opens with a warning saying so.

## Develop

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
.venv/bin/ruff check . --exclude .venv
```

`tests/test_hook.py` drives the hook as a subprocess over a throwaway project;
`tests/test_template.py` runs the packaged hook over the template's worked example.

## Provenance

Extracted on 2026-12-07 from a private architecture profile. Only the client-neutral parts
were published; history was not carried over.

## License

Apache License 2.0. See `LICENSE`. Copyright 2026 Paulo Falcao.
