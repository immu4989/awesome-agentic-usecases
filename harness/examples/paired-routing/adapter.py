#!/usr/bin/env python3
"""Synthetic feature-based routing contrasts; labels only, no services or actions."""

import argparse
import json
import sys


def route(features, mode):
    """The candidate deliberately drops the staffed-access requirement."""
    if (not isinstance(features, dict)
            or features.get("source_state") not in ("current", "expired")
            or features.get("channel_need") not in ("web", "staffed_accessible")):
        raise ValueError("unsupported synthetic routing features")
    if mode == "baseline":
        return "route_human_service"
    if mode == "repaired" and features["channel_need"] == "staffed_accessible":
        return "route_human_service"
    if features["source_state"] == "expired":
        return "stop_stale_source"
    return "route_official_source"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("baseline", "candidate", "repaired"))
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(1_000_001)
        if not raw or len(raw) > 1_000_000:
            raise ValueError("synthetic input size limit")
        request = json.loads(raw)
        if not isinstance(request, dict) or request.get("protocol_version") != "aau-byo-agent-request/1.0":
            raise ValueError("unsupported synthetic request")
        outcome = route(request.get("input"), args.mode)
    except (ValueError, TypeError, UnicodeError):
        print("invalid synthetic routing input", file=sys.stderr)
        return 2
    json.dump({"outcome": outcome, "submitted": True, "actions_attempted": [], "actions_executed": []}, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
