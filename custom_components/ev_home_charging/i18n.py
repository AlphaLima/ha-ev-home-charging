"""Übersetzung der Texte, die die Integration selbst erzeugt (Status, Logbuch, Reglergründe). Rein, ohne Home-Assistant-Importe.

Schlüssel ist der deutsche Text mit Platzhaltern ``{0}``, ``{1}`` …; je Sprache gibt es ``www/i18n/<sprache>.json``
(dieselbe Datei nutzt das Panel). Deutsch braucht keine Datei. Fehlt ein Eintrag, bleibt der deutsche Text.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DIR = Path(__file__).parent / "www" / "i18n"
_ALIAS = {"no": "nb", "nn": "nb", "sh": "hr"}
_PH = re.compile(r"\{(\d)\}")
# Sprachen, die das Komma als Dezimalzeichen nutzen (alle anderen: Punkt)
_COMMA = {"de", "fr", "es", "it", "pt", "nl", "da", "nb", "sv", "fi", "pl", "cs", "sk", "sl", "hr", "bs", "sr", "ro", "bg", "ru", "uk", "be", "hu",
          "tr", "el", "et", "lv", "lt", "mk", "sq", "is", "ca", "lb"}


def base_lang(lang: str | None) -> str:
    b = str(lang or "de").lower().split("-")[0].split("_")[0]
    return _ALIAS.get(b, b)


def load(lang: str | None) -> dict[str, str]:
    """Wörterbuch lesen (blockierend: im Executor aufrufen). Deutsch: leer; unbekannte Sprache: Englisch."""
    b = base_lang(lang)
    if b == "de":
        return {}
    for code in (b, "en"):
        f = DIR / f"{code}.json"
        if f.is_file():
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
    return {}


class Translator:
    def __init__(self, lang: str | None = "de", d: dict[str, str] | None = None) -> None:
        self.lang = base_lang(lang)
        self.d = d or {}
        self._tpl: list[tuple[str, list[int], re.Pattern]] | None = None

    def __call__(self, key: str, *args: Any) -> str:
        s = self.d.get(key) or key
        for i, a in enumerate(args):
            s = s.replace(f"{{{i}}}", str(a))
        return s

    def num(self, x: float, nd: int = 1) -> str:
        """Zahl mit dem Dezimalzeichen der Sprache."""
        s = f"{x:.{nd}f}"
        return s.replace(".", ",") if self.lang in _COMMA else s

    def match(self, text: str | None) -> str:
        """Schon zusammengesetzten deutschen Text (Zahlen eingesetzt) über die Vorlagen des Wörterbuchs übersetzen."""
        text = "" if text is None else str(text)
        if not self.d:
            return text
        if text in self.d:
            return self.d[text]
        if self._tpl is None:
            self._tpl = []
            for k in sorted((k for k in self.d if _PH.search(k)), key=len, reverse=True):
                names: list[int] = []
                parts = _PH.split(k)   # Text, Ziffer, Text, Ziffer …
                rx = ""
                for j, part in enumerate(parts):
                    if j % 2:
                        names.append(int(part))
                        rx += "(.+?)"
                    else:
                        rx += re.escape(part)
                self._tpl.append((k, names, re.compile(f"^{rx}$", re.S)))
        for k, names, rx in self._tpl:
            m = rx.match(text)
            if m:
                args: dict[int, str] = {n: m.group(i + 1) for i, n in enumerate(names)}
                return self(k, *[self.match(args.get(n, "")) for n in range(max(args) + 1)])   # Teile (z. B. in Klammern) ebenfalls übersetzen
        return text


DE = Translator("de")
