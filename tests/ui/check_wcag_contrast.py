"""W1: Kiểm tra tĩnh độ tương phản WCAG 2.2 AA (>= 4.5:1) trên CSS Client & Admin."""
from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    vals = []
    for c in (r, g, b):
        s = c / 255.0
        vals.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _extract_vars(css: str, block_pattern: str) -> dict[str, str]:
    merged: dict[str, str] = {}
    for m in re.finditer(block_pattern, css, re.S):
        merged.update(dict(re.findall(r"(--[a-zA-Z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", m.group(1))))
    assert merged, f"Không tìm thấy biến cho {block_pattern}"
    return merged


def main() -> int:
    failures: list[str] = []

    def check(label: str, fg: str, bg: str, minimum: float = 4.5) -> None:
        ratio = contrast_ratio(fg, bg)
        status = "PASS" if ratio >= minimum else "FAIL"
        print(f"  [{status}] {label}: {fg} on {bg} = {ratio:.2f}:1 (min {minimum}:1)")
        if ratio < minimum:
            failures.append(f"{label} ({ratio:.2f}:1 < {minimum}:1)")

    for name, rel in (("client.css", "client/css/client.css"), ("admin.css", "admin/css/admin.css")):
        print(f"=== {name} ===")
        css = (ROOT / rel).read_text(encoding="utf-8")
        dark = _extract_vars(css, r":root[^{]*\{(.*?)\}")
        light = _extract_vars(css, r'\[data-bs-theme="light"\]\s*\{(.*?)\}')

        dark_surface = dark.get("--cinema-surface-1", dark.get("--cinema-surface", "#111622"))
        light_surface = light.get("--cinema-surface-1", light.get("--cinema-surface", "#ffffff"))

        check(f"{name} dark text on bg", dark["--cinema-text"], dark["--cinema-bg"])
        check(f"{name} dark text-dim on surface", dark["--cinema-text-dim"], dark_surface)
        check(f"{name} dark gold on surface", dark["--cinema-gold"], dark_surface)
        check(f"{name} light text on bg", light["--cinema-text"], light["--cinema-bg"])
        check(f"{name} light text-dim on bg", light["--cinema-text-dim"], light["--cinema-bg"])
        check(f"{name} light gold on bg", light["--cinema-gold"], light["--cinema-bg"])
        check(f"{name} light gold on surface", light["--cinema-gold"], light_surface)
        check(f"{name} primary CTA gold/dark", "#0b0d12", "#f5b301")

        if name == "client.css":
            for cls in ("age-p", "age-k", "age-t13", "age-t16", "age-t18", "age-c"):
                m = re.search(rf"\.{cls}\s*\{{\s*background:\s*(#[0-9a-fA-F]{{3,6}})\s*;\s*color:\s*(#[0-9a-fA-F]{{3,6}})\s*;", css)
                assert m, f"Thiếu .{cls}"
                check(f"{name} .{cls}", m.group(2), m.group(1))

    if failures:
        print("FAILED:", "; ".join(failures))
        return 1
    print("W1_CONTRAST_ALL_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
