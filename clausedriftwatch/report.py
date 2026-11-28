"""Render a comparison result as a standalone HTML report."""
from __future__ import annotations

import html


def render_html(result: dict) -> str:
    e = html.escape
    out = ["<!doctype html><html><head><meta charset='utf-8'><title>Clause Drift Watch report</title>",
           "<style>body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:980px;margin:24px auto;color:#1d2433;padding:0 16px}"
           ".high{background:#fde2e1;border-left:4px solid #c62828}.medium{background:#fff4d6;border-left:4px solid #d48806}"
           ".low{background:#eef3fb;border-left:4px solid #5677a8}.card{padding:10px 14px;margin:10px 0;border-radius:6px}"
           "del{background:#ffd5d5;text-decoration:line-through}ins{background:#d4f5dc;text-decoration:none}"
           ".meta{color:#5a6475;font-size:13px}</style></head><body>",
           "<h1>Clause Drift Watch report</h1>",
           f"<p class='meta'>Versions: {e(' → '.join(result['versions']))}</p>"]
    for step in result["steps"]:
        s = step["summary"]
        out.append(f"<h2>{e(step['from'])} → {e(step['to'])}</h2><p class='meta'>{s['clauses']} clauses. "
                   + ", ".join(f"{v} {k}" for k, v in s["by_status"].items())
                   + f". Flags: {s['by_severity']['high']} high, {s['by_severity']['medium']} medium, {s['by_severity']['low']} low.</p>")
        for c in step["changes"]:
            if c["severity"] == "none":
                continue
            num = c["new_number"] or c["old_number"]
            out.append(f"<div class='card {c['severity']}'><b>§{e(str(num))} {e(c['title'] or '(untitled)')}</b> "
                       f"<span class='meta'>[{e(c['status'])}, similarity {c['similarity']}]</span><ul>")
            for f in c["flags"]:
                out.append(f"<li><b>{e(f['severity'])}</b>: {e(f['reason'])}"
                           + (f"<br><span class='meta'>was: …{e(f['old'])}…</span>" if f["old"] else "")
                           + (f"<br><span class='meta'>now: …{e(f['new'])}…</span>" if f["new"] else "") + "</li>")
            out.append("</ul>")
            if c["diff"]:
                parts = []
                for op, txt in c["diff"]:
                    parts.append(e(txt) if op == "=" else f"<del>{e(txt)}</del>" if op == "-" else f"<ins>{e(txt)}</ins>")
                out.append("<p style='font-size:14px'>" + " ".join(parts) + "</p>")
            out.append("</div>")
    out.append("<p class='meta'>Clause Drift Watch flags likely meaning changes with simple, explainable rules. "
               "It is not legal advice; a lawyer should review any flagged clause.</p></body></html>")
    return "".join(out)
