"""Kiểm tra tĩnh toàn bộ frontend Client & Admin (Definition of Done)."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def _check_inline_html_scripts() -> None:
    htmls = list((ROOT / "client").glob("*.html")) + list((ROOT / "admin").rglob("*.html"))
    for p in htmls:
        if "vendor" in p.parts:
            continue
        txt = p.read_text(encoding="utf-8")
        scripts = [m for m in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", txt, re.S) if m.strip()]
        for idx, code in enumerate(scripts, 1):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
                f.write(code)
                fn = f.name
            r = subprocess.run(["node", "--check", fn], capture_output=True, text=True)
            Path(fn).unlink(missing_ok=True)
            if r.returncode != 0:
                raise AssertionError(f"{p} inline script #{idx}: {r.stderr}")


def _check_css_vars() -> None:
    tokens = (ROOT / "client/css/tokens.css").read_text(encoding="utf-8")
    defined_tokens = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", tokens))
    for rel in ("client/css/client.css", "admin/css/admin.css"):
        css = (ROOT / rel).read_text(encoding="utf-8")
        defs = defined_tokens | set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", css))
        uses = set(re.findall(r"var\((--[a-zA-Z0-9-]+)", css))
        # Allow Bootstrap --bs-* and dynamic --soa-nav-h
        unknown = sorted(u for u in uses if u not in defs and not u.startswith("--bs-"))
        assert not unknown, f"{rel} sử dụng biến CSS chưa định nghĩa: {unknown}"


def _check_static_rules() -> None:
    client_css = (ROOT / "client/css/client.css").read_text(encoding="utf-8")
    for cls in (".skel", ".state", ".panel", ".btn-ghost", ".hold-countdown-card"):
        assert cls in client_css, f"Thiếu {cls} trong client.css"

    bad_ui = re.compile(r"CGV|MoMo|72 byte|Paid:|Pending:|ngrok-free\.dev|ngrok\.io")
    for base in ("client", "admin"):
        for p in (ROOT / base).rglob("*"):
            if p.suffix not in (".html", ".js") or "vendor" in p.parts:
                continue
            txt = p.read_text(encoding="utf-8")
            m = bad_ui.search(txt)
            assert not m, f"{p} chứa chuỗi cấm '{m.group(0)}'"

    # All 7 admin HTML pages must have anti-FOUC inline script in <head> & Be Vietnam Pro font
    admin_htmls = [ROOT / "admin/index.html", *sorted((ROOT / "admin/pages").glob("*.html"))]
    assert len(admin_htmls) == 7
    for p in admin_htmls:
        head = p.read_text(encoding="utf-8").split("</head>")[0]
        assert "soa.theme" in head, f"{p} thiếu anti-FOUC script trong <head>"
        assert "Be+Vietnam+Pro" in head, f"{p} thiếu font Be Vietnam Pro"


def main() -> int:
    _check_inline_html_scripts()
    _check_css_vars()
    _check_static_rules()
    print("UI_STATIC_DOD_ALL_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
