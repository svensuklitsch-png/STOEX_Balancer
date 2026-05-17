"""
One-time migration: replace hardcoded hex colors with CSS custom properties
inside <style> blocks of all .svelte files (except App.svelte).

Run from E:\stoex_balancer:  python theme_migrate.py
"""
import re
from pathlib import Path

# Map each dark-mode hex color → its CSS variable name.
# Only structural / neutral colors are mapped; semantic accent colors
# (blue, red, green, amber …) stay hardcoded.
COLOR_MAP = {
    # --- Backgrounds ---
    "#0d1117": "var(--bg-base)",
    "#0f1115": "var(--bg-pane)",
    "#0f1318": "var(--bg-pane)",
    "#161a21": "var(--bg-card)",
    "#161b21": "var(--bg-card)",
    "#11141a": "var(--bg-input)",
    "#1a1d23": "var(--bg-input)",
    "#1c2129": "var(--bg-hover)",
    # --- Borders ---
    "#2a2e36": "var(--border)",
    "#1e2430": "var(--border)",
    "#2a3040": "var(--border-mid)",
    "#3a3e46": "var(--border-strong)",
    "#1a1d24": "var(--border)",
    # --- Text ---
    "#3a4050": "var(--text-faint)",
    "#4a5060": "var(--text-dim)",
    "#5a6170": "var(--text-muted)",
    "#6a7280": "var(--text-subtle)",
    "#6b7280": "var(--text-subtle)",
    "#7a818a": "var(--text-subtle)",
    "#7a8290": "var(--text-subtle)",
    "#8a9099": "var(--text-sec)",
    "#a8b0bb": "var(--text)",
    "#c8d0db": "var(--text-head)",
    "#e6e6e6": "var(--text-bright)",
    # --- Subtle state backgrounds ---
    "#2d1010": "var(--danger-subtle)",
    "#1f1010": "var(--danger-subtle)",
    "#3a1f23": "var(--danger-subtle)",
    "#0d1a0d": "var(--success-subtle)",
    "#1a1206": "var(--warn-subtle)",
    "#2a1f0a": "var(--warn-subtle)",
    "#0d1f3c": "var(--info-subtle)",
    "#0e1820": "var(--info-subtle)",
    "#23291a": "var(--warn-subtle)",
}

# Sort longest first so partial-overlap cases don't mis-fire
_SORTED = sorted(COLOR_MAP.items(), key=lambda x: len(x[0]), reverse=True)


def _replace_in_block(style_text: str) -> str:
    for hex_color, css_var in _SORTED:
        # Match only when NOT immediately followed by more hex digits
        pattern = re.escape(hex_color) + r"(?![0-9a-fA-F])"
        style_text = re.sub(pattern, css_var, style_text, flags=re.IGNORECASE)
    return style_text


def process_file(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")

    def _sub(m: re.Match) -> str:
        return _replace_in_block(m.group(0))

    new_content = re.sub(
        r"<style[^>]*>.*?</style>",
        _sub,
        content,
        flags=re.DOTALL,
    )
    if new_content != content:
        path.write_text(new_content, encoding="utf-8")
        return True
    return False


if __name__ == "__main__":
    src_dir = Path(__file__).parent / "frontend" / "src"
    skip = {"App.svelte"}  # handled manually

    changed_count = 0
    for f in sorted(src_dir.glob("*.svelte")):
        if f.name in skip:
            print(f"  skip   : {f.name}")
            continue
        changed = process_file(f)
        status = "changed" if changed else "no change"
        if changed:
            changed_count += 1
        print(f"  {status:<10}: {f.name}")

    print(f"\nDone — {changed_count} file(s) updated.")
