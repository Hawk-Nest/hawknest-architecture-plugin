---
name: doc-synthesis
description: Synthesize an architecture document from multiple corpus sources while preserving provenance and extracting gaps. Use when drafting a grounded first pass across several corpus sources, reconciling overlapping documents, or extracting the gap list for a solution.
---

# Grounded synthesis with provenance

Turn a pile of corpus sources into a cited architecture doc plus a gap list — the deterministic,
first-pass step before the architect resolves contentious sections in Chat/Cowork.

## Procedure

1. **Scope** — pick the solution and the candidate sources under the read-only corpus roots
   named in the project's CLAUDE.md. If the corpus for the solution is too large to read
   directly, fall back to a vector-search evidence pattern (for example ChromaDB); otherwise
   read sources directly. Start simple.
2. **Approve sources** — add each source you will cite to `knowledge/manifest.json`
   `approved_sources` (id, path, solution). The hook rejects citations to unlisted files.
3. **Extract claims** — for each source, pull only **as-built** facts. Tag each with its
   `[source: file §section]`. Keep a running list of *why* questions the sources don't answer.
4. **Reconcile** — when sources conflict, present both with their citations; do not silently
   pick a winner. If neither is authoritative, that is a gap.
5. **Draft** — assemble into the target doc (use the `c4-mermaid` skill for C4 docs). Every
   section ends with a citation or a `[GAP: ...]` flag.
6. **Extract gaps** — move every unanswered *why*, conflict, and undocumented element into the
   solution's `gaps.md`, one per line, phrased as a question for the architect.

## Output

- The authored doc(s) in `knowledge/<solution>/`, hook-clean.
- An updated `gaps.md`.
- Updated `manifest.json` entries for every newly cited source.

## Hard rules

- Never invent rationale. As-built ≠ why.
- Never write to the corpus. It is read-only evidence.
- A statement with no citation and no gap flag does not ship — the hook will block it.
