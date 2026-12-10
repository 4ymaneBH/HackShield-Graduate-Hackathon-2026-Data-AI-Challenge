"""Run a synthetic dossier or replay an exported, validated evidence snapshot."""

import argparse
import json
from pathlib import Path
import sys

from .pipeline import RejectedResult, replay, run_claim


def main():
    parser = argparse.ArgumentParser(prog="python -m vericlaim")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="process a sample dossier or case pack")
    run.add_argument("path", type=Path)
    run.add_argument("--case", dest="claim_id")
    run.add_argument("--documents-only", action="store_true", help="use the form and estimate baseline")
    again = commands.add_parser("replay", help="arbitrate a saved EvidenceStore")
    again.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "run":
            result = run_claim(args.path, args.claim_id, include_photos=not args.documents_only)
        else:
            result = replay(json.loads(args.path.read_text(encoding="utf-8-sig")))
    except (ValueError, OSError) as error:
        state = error.state if isinstance(error, RejectedResult) else "invalid_input"
        print(json.dumps({"state": state, "reason": str(error), "needs_human_review": True}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
