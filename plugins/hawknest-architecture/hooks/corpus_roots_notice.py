#!/usr/bin/env python3
"""SessionStart notice: warn once per session when the read-only corpus is not really guarded.

The provenance hook ships no built-in corpus roots, so without PROVENANCE_CORPUS_ROOTS its
Rule 1 (no writes into the evidence corpus) guards nothing. A configured root that does not
exist (the template's placeholder copied verbatim, a typo, an unmounted volume) guards
nothing either. Both cases print a user-visible systemMessage; a fully resolvable setting
stays silent. It never blocks: exit code is always 0.
"""
import json
import os
import sys

NOTICE = (
    "hawknest-architecture: PROVENANCE_CORPUS_ROOTS is not set, so writes into the evidence "
    "corpus are not blocked. Citation checks still apply. Name the read-only corpus roots in "
    "the project's .claude/settings.json under env.PROVENANCE_CORPUS_ROOTS."
)


def missing_roots(value: str) -> list:
    roots = [p.strip() for p in value.split(os.pathsep) if p.strip()]
    return [p for p in roots if not os.path.isdir(os.path.expanduser(p))]


def main() -> int:
    try:
        value = os.environ.get("PROVENANCE_CORPUS_ROOTS", "")
        if not value.strip():
            print(json.dumps({"systemMessage": NOTICE}))
        elif missing := missing_roots(value):
            print(json.dumps({"systemMessage": (
                "hawknest-architecture: PROVENANCE_CORPUS_ROOTS names roots that do not exist, "
                "so nothing under them is guarded: " + ", ".join(missing) + ". "
                "Replace them with the real read-only corpus paths.")}))
    except Exception as exc:  # never wedge a session start
        print(f"corpus_roots_notice: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
