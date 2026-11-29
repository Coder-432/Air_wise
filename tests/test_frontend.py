"""Static checks that keep the page compatible with its strict Content-Security-Policy,
accessible, and in sync with the server's rules."""

import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from airwise.validate import (
    CATEGORIES, CHOICES, EXTRA_MAX, FLAGS, LOCATION_ERROR, LOCATION_MAX, MAX_KG_PER_YEAR, normalize_plan, parse_profile,
)

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
TEXT_SUFFIXES = {".py", ".js", ".cjs", ".md", ".json", ".yml", ".html", ".css", ""}
JS_FILES = sorted((PUBLIC / "js").glob("*.js"))


class PageParser(HTMLParser):
    """Collects the select options, checkbox values, ids and labels from index.html."""

    def __init__(self):
        super().__init__()
        self.options: dict[str, list[str]] = {}
        self.flags: list[str] = []
        self.ids: list[str] = []
        self.label_for: set[str] = set()
        self.scripts: list[dict[str, str | None]] = []
        self._select = ""
        self._option = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "select":
            self._select = a["id"]
            self.options[self._select] = []
        elif tag == "option":
            self._option = True
        elif tag == "label" and a.get("for"):
            self.label_for.add(a["for"])
        elif tag == "input" and a.get("type") == "checkbox":
            self.flags.append(a["value"])
        elif tag == "script":
            self.scripts.append(a)

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = ""
        elif tag == "option":
            self._option = False

    def handle_data(self, data):
        if self._option and self._select:
            self.options[self._select].append(data)


class PageTests(unittest.TestCase):
    def setUp(self):
        self.html = (PUBLIC / "index.html").read_text("utf-8")
        self.page = PageParser()
        self.page.feed(self.html)

    def test_dropdown_options_match_the_server_rules(self):
        for key, allowed in CHOICES.items():
            self.assertEqual(self.page.options[key], list(allowed), key)

    def test_the_pages_default_budget_matches_the_server_default(self):
        selected = re.search(r'<select id="budget">.*?<option selected>([^<]+)</option>', self.html, re.S)
        self.assertEqual(selected.group(1), parse_profile({"loc": "Oslo"})["budget"])

    def test_flags_match_the_server_rules(self):
        self.assertEqual(self.page.flags, list(FLAGS))

    def test_only_one_module_script_and_no_inline_code(self):
        self.assertEqual(len(self.page.scripts), 1)
        script = self.page.scripts[0]
        self.assertEqual((script.get("type"), script.get("src")), ("module", "/js/main.js"))
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", self.html), "inline event handler")
        self.assertNotIn("javascript:", self.html)
        self.assertIsNone(re.search(r"<style", self.html), "inline style block")
        self.assertIsNone(re.search(r"\sstyle\s*=", self.html), "inline style attribute is blocked by the CSP")

    def test_every_module_is_preloaded(self):
        for path in JS_FILES:
            self.assertIn(f'<link rel="modulepreload" href="/js/{path.name}">', self.html, path.name)

    def test_only_expected_external_hosts(self):
        hosts = set(re.findall(r"https?://([^/\"' ]+)", self.html))
        self.assertLessEqual(hosts, {"fonts.googleapis.com", "fonts.gstatic.com"})

    def test_accessibility_basics(self):
        self.assertIn('<html lang="en">', self.html)
        self.assertIn('name="viewport"', self.html)
        self.assertIn('class="skip"', self.html)
        self.assertEqual(self.html.count("<h1"), 1)
        self.assertEqual(self.html.count("<main"), 1)
        self.assertIn('role="status"', self.html)
        self.assertEqual(len(self.page.ids), len(set(self.page.ids)), "duplicate ids")
        fields = re.findall(r'<(?:input|select|textarea)\b[^>]*\bid="(\w[\w-]*)"', self.html)
        for field in fields:
            self.assertIn(field, self.page.label_for, f"no label for #{field}")

    def test_every_id_the_script_looks_up_exists(self):
        wanted = set()
        for path in JS_FILES:
            wanted |= set(re.findall(r'qs\("#([\w-]+)"\)', path.read_text("utf-8")))
            wanted |= set(re.findall(r'getElementById\("([\w-]+)"\)', path.read_text("utf-8")))
        field_ids = re.search(r"FIELD_IDS = Object.freeze\(\[(.*?)\]\)", (PUBLIC / "js" / "form.js").read_text("utf-8"), re.S)
        wanted |= set(re.findall(r'"(\w+)"', field_ids.group(1)))
        self.assertLessEqual(wanted, set(self.page.ids), wanted - set(self.page.ids))

    def test_files_referenced_by_the_page_exist(self):
        for ref in re.findall(r'(?:href|src)="/([\w./\-]+)"', self.html):
            self.assertTrue((PUBLIC / ref).is_file(), ref)


class SharedFactsTests(unittest.TestCase):
    """Facts that exist in both Python and JavaScript must not drift apart."""

    def js(self, name):
        return (PUBLIC / "js" / name).read_text("utf-8")

    def test_categories_match(self):
        listed = re.search(r"CATEGORIES = Object.freeze\(\{(.*?)\}\)", self.js("plan.js"), re.S).group(1)
        self.assertEqual(tuple(re.findall(r"(\w+):", listed)), CATEGORIES)

    def test_location_message_and_ceilings_match(self):
        self.assertIn(f'"{LOCATION_ERROR}"', self.js("form.js"))
        self.assertIn(f"MAX_KG_PER_YEAR = {MAX_KG_PER_YEAR};", self.js("plan.js"))
        self.assertIn(f'maxlength="{EXTRA_MAX}"', (PUBLIC / "index.html").read_text("utf-8"))
        self.assertIn(f'maxlength="{LOCATION_MAX}"', (PUBLIC / "index.html").read_text("utf-8"))

    def test_every_form_field_the_script_reads_is_sent_to_the_server(self):
        ids = re.search(r"FIELD_IDS = Object.freeze\(\[(.*?)\]\)", self.js("form.js"), re.S).group(1)
        self.assertEqual(set(re.findall(r'"(\w+)"', ids)), set(CHOICES) | {"loc", "dist", "days", "people", "extra"})


class ScriptTests(unittest.TestCase):
    def test_modules_exist(self):
        expected = {"api.js", "dom.js", "form.js", "main.js", "plan.js", "render.js", "storage.js"}
        self.assertEqual({p.name for p in JS_FILES}, expected)

    def test_no_dangerous_dom_sinks_or_sloppy_javascript(self):
        for path in JS_FILES:
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text("utf-8"), flags=re.S)
            sinks = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function")
            for sink in sinks:
                self.assertNotIn(sink, code, f"{path.name}: {sink}")
            self.assertIsNone(re.search(r"\bvar\s", code), f"{path.name}: var")
            self.assertIsNone(re.search(r"[^=!]==[^=]|!=[^=]", code), f"{path.name}: loose equality")

    def test_every_module_starts_with_a_description(self):
        for path in JS_FILES:
            self.assertTrue(path.read_text("utf-8").lstrip().startswith("/**"), path.name)


class ContractTests(unittest.TestCase):
    def test_example_items_have_exactly_the_fields_the_server_produces(self):
        data = json.loads((PUBLIC / "example.json").read_text("utf-8"))
        produced = set(normalize_plan(data["plan"])["items"][0])
        for item in data["plan"]["items"]:
            self.assertEqual(set(item), produced)

    def test_example_profile_uses_valid_choices(self):
        profile = json.loads((PUBLIC / "example.json").read_text("utf-8"))["profile"]
        for key, allowed in CHOICES.items():
            self.assertIn(profile[key], allowed, key)
        self.assertLessEqual(set(profile["flags"]), set(FLAGS))


class RepoTests(unittest.TestCase):
    def test_every_env_variable_is_documented(self):
        readme = (ROOT / "README.md").read_text("utf-8")
        env = (ROOT / ".env.example").read_text("utf-8")
        for name in re.findall(r"^#?\s*([A-Z][A-Z_]+)=", env, flags=re.M):
            self.assertIn(f"`{name}`", readme, name)

    def test_required_project_files_exist(self):
        for name in ("README.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md", "Dockerfile",
                     ".gitignore", ".env.example", "Makefile", "package.json", "pyproject.toml", ".github/workflows/ci.yml"):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_no_secrets_are_committed(self):
        skipped = {".git", "node_modules", "__pycache__"}
        for path in ROOT.rglob("*"):
            if path.is_file() and not skipped & set(path.parts) and path.suffix in TEXT_SUFFIXES:
                text = path.read_text("utf-8", errors="ignore")
                self.assertIsNone(re.search(r"sk-ant-[A-Za-z0-9_-]{10,}", text), path)


if __name__ == "__main__":
    unittest.main()
