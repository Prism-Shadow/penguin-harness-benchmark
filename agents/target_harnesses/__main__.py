"""Run one native target inside a clean trial container."""

import argparse
import json
import os
from pathlib import Path

from . import run_target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with args.request.open(encoding="utf-8") as handle:
        request = json.load(handle)
    request.pop("output_dir", None)
    result = run_target(**request, output_dir=args.output,
                        api_key=os.environ.get("HLE_TARGET_API_KEY", ""))
    print(json.dumps({"harness": result["harness"], "status": result["status"]}))
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
