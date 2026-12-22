"""Chaque champ de formulaire des gabarits doit avoir un nom accessible (WCAG 4.1.2)."""

from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = sorted([*ROOT.glob("templates/*.html"), ROOT / "public/index.html"])
# Contrôles qui n'ont pas besoin de libellé : invisibles ou porteurs de leur propre texte.
UNLABELLED_TYPES = {"hidden", "submit", "button", "reset", "image"}


class _FormControls(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.label_for: set[str] = set()
        self.label_depth = 0
        self.controls: list[tuple[int, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "label":
            self.label_depth += 1
            if attributes.get("for"):
                self.label_for.add(str(attributes["for"]))
        elif tag in {"input", "textarea", "select"}:
            if tag == "input" and (attributes.get("type") or "text") in UNLABELLED_TYPES:
                return
            if self.label_depth:
                return  # libellé englobant
            self.controls.append((self.getpos()[0], attributes))

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self.label_depth:
            self.label_depth -= 1


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.name)
def test_form_controls_have_an_accessible_name(template: Path) -> None:
    parser = _FormControls()
    parser.feed(template.read_text(encoding="utf-8"))
    unnamed = [
        line for line, attributes in parser.controls if not attributes.get("aria-label") and not attributes.get("aria-labelledby") and attributes.get("id") not in parser.label_for
    ]
    assert unnamed == [], f"{template.name}: champ sans nom accessible aux lignes {unnamed}"


def test_parser_flags_a_placeholder_only_input() -> None:
    parser = _FormControls()
    parser.feed('<form><input type="text" placeholder="Title"><label>Ok <input name="x"></label></form>')
    assert [line for line, _ in parser.controls] == [1]
