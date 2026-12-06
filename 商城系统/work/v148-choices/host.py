"""Serve the verified manufacturer choices with deterministic catalogue rules."""
import argparse
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
CHOICE_ROUTE = HERE.parent / "v147-choice-route"


def no_proposal(_turns, _focus, _cards):
    return None


def main():
    args = argparse.ArgumentParser(add_help=False)
    args.add_argument("--choices-receipt", type=Path)
    local, ordinary = args.parse_known_args()
    sys.argv = [sys.argv[0], *ordinary]
    sys.path.insert(0, str(CHOICE_ROUTE))
    entry = runpy.run_path(str(CHOICE_ROUTE / "host.py"))
    entry["run"](no_proposal, "verified", local.choices_receipt)


if __name__ == "__main__":
    main()
