"""Command line: `python -m clausedriftwatch serve` or `python -m clausedriftwatch compare v1.docx v2.docx`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import compare_versions, load_file
from .report import render_html


def main(argv=None):
    ap = argparse.ArgumentParser(prog="clausedriftwatch", description="Flag contract clauses whose meaning changed.")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="start the local web app")
    s.add_argument("--port", type=int, default=None)
    s.add_argument("--no-browser", action="store_true")
    c = sub.add_parser("compare", help="compare two or more versions, oldest first")
    c.add_argument("files", nargs="+")
    c.add_argument("--json", help="write the full result as JSON")
    c.add_argument("--html", help="write an HTML report")
    c.add_argument("--min", default="low", choices=["low", "medium", "high"], help="lowest severity to print")
    args = ap.parse_args(argv)
    if args.cmd in (None, "serve"):
        from .server import build_app
        from .webcore import serve
        serve(build_app(), "Clause Drift Watch", 8731, open_browser=not getattr(args, "no_browser", False),
              port=getattr(args, "port", None))
        return 0
    if len(args.files) < 2:
        ap.error("give at least two files")
    result = compare_versions([(Path(f).name, load_file(f)) for f in args.files])
    rank = {"low": 1, "medium": 2, "high": 3, "none": 0}
    for step in result["steps"]:
        s = step["summary"]
        print(f"\n== {step['from']} -> {step['to']}: {s['clauses']} clauses, flags {s['by_severity']}")
        for ch in step["changes"]:
            if rank[ch["severity"]] >= rank[args.min]:
                print(f"  [{ch['severity'].upper():6}] §{ch['new_number'] or ch['old_number']} {ch['title']} ({ch['status']})")
                for f in ch["flags"]:
                    if rank[f["severity"]] >= rank[args.min]:
                        print(f"      - {f['reason']}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1))
    if args.html:
        Path(args.html).write_text(render_html(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
