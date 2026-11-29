"""WCAG AA contrast check on the colour tokens in styles.css, for both themes."""

import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "public" / "styles.css").read_text("utf-8")
ACCENTS = ("pink", "hot", "sun", "mint", "sky", "lilac", "peach", "lime", "aqua")


def tokens(selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\s*\{(.*?)\}", CSS, re.S)
    assert block, selector
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})", block.group(1)))


def luminance(hex_color: str) -> float:
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def media_dark_tokens() -> dict[str, str]:
    """The dark tokens real users get from their system setting."""
    return tokens(':root:not([data-theme="light"])')


class ContrastTests(unittest.TestCase):
    def themes(self):
        light = tokens(":root")
        return {
            "light": light,
            "dark (data-theme)": {**light, **tokens(':root[data-theme="dark"]')},
            "dark (system preference)": {**light, **media_dark_tokens()},
        }

    def test_text_pairs_meet_aa(self):
        for name, t in self.themes().items():
            pairs = [("ink", "paper"), ("ink", "paper-2"), ("ink-2", "paper"), ("ink-2", "paper-2"),
                     ("ph", "paper"), ("err", "paper"), ("err", "paper-2"), ("paper", "ink")]
            pairs += [("on-fill", accent) for accent in ACCENTS]
            for fg, bg in pairs:
                self.assertGreaterEqual(ratio(t[fg], t[bg]), 4.5, f"{name}: {fg} on {bg}")

    def test_both_themes_define_every_token_used(self):
        light, dark = tokens(":root"), tokens(':root[data-theme="dark"]')
        self.assertTrue(set(dark) <= set(light))
        used = set(re.findall(r"var\(--([\w-]+)\)", CSS))
        self.assertTrue(used <= set(light) | {"display", "body"}, used - set(light))


if __name__ == "__main__":
    unittest.main()
