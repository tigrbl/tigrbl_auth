from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tba_auth.cli.reports import run_release_gates
from tba_contracts_identity.protocol_configuration import bind_protocol_settings
from tba_runtime_identity.settings import settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Run release gates for the retained certification boundary.")
    parser.add_argument("gate", nargs="?", default=None, help="Optional gate name to run instead of the full gate order.")
    args = parser.parse_args()

    bind_protocol_settings(settings)
    payload = run_release_gates(ROOT, gate_name=args.gate)
    print(json.dumps(payload, indent=2))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
