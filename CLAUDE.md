# hawknest-architecture

Reusable architecture-governance kit: a Claude Code plugin (provenance hook, C4 and synthesis
skills, `doc-validator` agent) plus a starter template. Setup and usage are in `README.md`.

## Conventions

- Language: English for everything in this repo.
- The plugin under `plugins/hawknest-architecture/` is the only copy of the hook, skills and
  agent. A behaviour change bumps `version` in both `plugins/hawknest-architecture/.claude-plugin/plugin.json`
  and `.claude-plugin/marketplace.json`, and adds a `CHANGELOG.md` entry.
- The hook is dependency-free (stdlib only) and **fails open** on internal errors. Keep both.
- No client material: no client names, corpus paths, document codes or wiki content. Tests use
  neutral fixtures (`SRC001`, `demo`, tmp-path corpus roots).
- `template/knowledge/example-solution/` must keep passing the packaged hook;
  `tests/test_template.py` pins it.

## Commands

| Task | Command |
|---|---|
| Tests | `.venv/bin/python -m pytest tests -q` |
| Lint | `.venv/bin/ruff check . --exclude .venv` |

## Review rules

- A change to `CITE_RE`, `GAP_RE`, `SECTION_RE` or `citation_refusal` needs a matching test in
  `tests/test_hook.py` and a template re-check (`tests/test_template.py`).
