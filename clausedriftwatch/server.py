"""HTTP API + UI for Clause Drift Watch."""
from __future__ import annotations

import base64
from pathlib import Path

from . import __version__
from .engine import compare_versions, load_text
from .report import render_html
from .webcore import App, Response

STATIC = Path(__file__).parent / "static"
SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _versions_from_body(body: dict) -> list[tuple[str, str]]:
    versions = []
    for i, v in enumerate(body.get("versions") or []):
        label = (v.get("label") or v.get("name") or f"Version {i + 1}").strip()
        if v.get("b64"):
            text = load_text(v.get("name") or "file.txt", base64.b64decode(v["b64"]))
        else:
            text = v.get("text") or ""
        if text.strip():
            versions.append((label, text))
    if len(versions) < 2:
        raise ValueError("Add at least two contract versions (paste text or choose files).")
    return versions


def build_app() -> App:
    app = App(STATIC)

    @app.route("GET", "/api/health")
    def health(query, body):
        return {"ok": True, "app": "Clause Drift Watch", "version": __version__}

    @app.route("GET", "/api/samples")
    def samples(query, body):
        sets = {
            "real-csa": ["real-commonpaper/CSA-v1.0-2022-02.md", "real-commonpaper/CSA-v2-2025-05.md", "real-commonpaper/CSA-v3-2026-09.md"],
            "real-mnda": ["real-commonpaper/MNDA-draft-2021-07-13.md", "real-commonpaper/MNDA-v1.0-2022-06.md"],
            "sample": ["sample-synthetic/services-agreement-v1.txt", "sample-synthetic/services-agreement-v2.txt"],
        }
        name = query.get("set", "sample")
        if name not in sets:
            raise ValueError("unknown sample set")
        return {"versions": [{"label": Path(p).stem, "text": (SAMPLES / p).read_text()} for p in sets[name]]}

    @app.route("POST", "/api/compare")
    def compare(query, body):
        return compare_versions(_versions_from_body(body))

    @app.route("POST", "/api/report")
    def report(query, body):
        return Response(render_html(compare_versions(_versions_from_body(body))), 200, "text/html; charset=utf-8")

    return app
