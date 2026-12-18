"""Render the browser-only half of the standalone HTML + helper release."""

from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app import __version__
from app.paths import app_dir


def build_standalone_html(output: Path, *, render_only: bool = False) -> Path:
    app_path = app_dir()
    env = Environment(
        loader=FileSystemLoader(app_path / "templates"),
        autoescape=select_autoescape(["html"]),
    )
    html = env.get_template("index.html").render(
        nutadoc_version=__version__, mount_prefix="", server_mode=False, app_mode="standalone"
    )
    html = re.sub(r"\s*<base href=\"[^\"]*\" />", "", html, count=1)
    css = (app_path / "static" / "style.css").read_text(encoding="utf-8")
    app_js = (app_path / "static" / "app.js").read_text(encoding="utf-8")
    alpine = (app_path / "static/vendor/alpine.min.js").read_text(encoding="utf-8")
    switch_js = (app_path / "static" / "nutastack-switch.js").read_text(encoding="utf-8")
    i18n_scripts = {
        name: (app_path / "static" / name).read_text(encoding="utf-8")
        for name in ("nutastack-i18n.js", "i18n-nutadoc.js", "report-labels.js", "i18n-nutadoc-init.js")
    }
    html = html.replace(
        '<link rel="stylesheet" href="static/style.css" />', f"<style>{css}</style>"
    )
    render_only_flag = "window.NUTADOC_RENDER_ONLY=true;" if render_only else ""
    config = (
        f"<script>window.NUTADOC_STANDALONE_HTML=true;{render_only_flag}"
        'window.NUTADOC_HELPER_BASE="http://127.0.0.1:18766";</script>'
    )
    html = html.replace(
        '<script defer src="static/app.js"></script>', f"{config}<script>{app_js}</script>"
    )
    html = html.replace(
        '<script defer src="static/vendor/alpine.min.js"></script>', f"<script>{alpine}</script>"
    )
    html = re.sub(
        r'<script src="static/nutastack-switch\.js(?:\?[^\"]*)?"></script>',
        lambda _match: f"<script>{switch_js}</script>",
        html,
        count=1,
    )
    for name, source in i18n_scripts.items():
        tag = f'<script defer src="static/{name}"></script>'
        html = html.replace(tag, f"<script>{source}</script>")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
