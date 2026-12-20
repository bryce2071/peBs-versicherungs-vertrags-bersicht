"""Paket: Versionsnummern gleich, Dienste übersetzt, Übersetzungen gleich aufgebaut."""

import json
import re

import yaml
from conftest import PAKET


def test_versionen_gleich():
    manifest = json.loads((PAKET / "manifest.json").read_text())["version"]
    const = re.search(r'^VERSION = "([^"]+)"', (PAKET / "const.py").read_text(), re.M).group(1)
    js = re.search(r'const VERSION = "([^"]+)"', (PAKET / "frontend" / "pebs-versicherungen-karte.js").read_text()).group(1)
    assert manifest == const == js


def test_dienste_uebersetzt():
    dienste = yaml.safe_load((PAKET / "services.yaml").read_text())
    for sprache in ("de", "en"):
        t = json.loads((PAKET / "translations" / f"{sprache}.json").read_text())
        for name, inhalt in dienste.items():
            assert name in t["services"], (sprache, name)
            for feld in ((inhalt or {}).get("fields") or {}):
                assert feld in t["services"][name]["fields"], (sprache, name, feld)


def test_uebersetzungen_gleiche_schluessel():
    def schluessel(d, p=""):
        aus = set()
        for k, v in d.items():
            aus.add(p + k)
            if isinstance(v, dict):
                aus |= schluessel(v, p + k + ".")
        return aus

    de = json.loads((PAKET / "translations" / "de.json").read_text())
    en = json.loads((PAKET / "translations" / "en.json").read_text())
    assert schluessel(de) == schluessel(en)


def test_keine_platzhalter_in_uebersetzungen():
    """hassfest liest {…} als Platzhalter – in Beschreibungen keine geschweiften Klammern."""

    def texte(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from texte(v)
        elif isinstance(x, str):
            yield x

    for sprache in ("de", "en"):
        t = json.loads((PAKET / "translations" / f"{sprache}.json").read_text())
        assert not [s for s in texte(t) if "{" in s or "}" in s], sprache


def test_zahlen_schritte_gueltig():
    dienste = yaml.safe_load((PAKET / "services.yaml").read_text())
    for name, inhalt in dienste.items():
        for feld, f in ((inhalt or {}).get("fields") or {}).items():
            zahl = (f.get("selector") or {}).get("number")
            if zahl and "step" in zahl:
                assert zahl["step"] == "any" or float(zahl["step"]) >= 0.001, (name, feld)


def test_karte_ohne_doppelte_methoden():
    """Zwei Methoden gleichen Namens in einer Klasse: die zweite ersetzt still die erste (so zeigten 1.23 und 1.24 unter
    jeder Antwort von Claude „Antwort zurücksetzen“ statt Kopieren, Teilen, Als Aufgabe)."""
    zeilen = (PAKET / "frontend" / "pebs-versicherungen-karte.js").read_text().splitlines()
    klasse, namen, doppelt = None, {}, []
    for nr, z in enumerate(zeilen, 1):
        if m := re.match(r"^\s*class (\w+)", z):
            klasse, namen = m.group(1), {}
            continue
        if z.startswith("}"):  # Ende der Klasse
            klasse = None
            continue
        m = re.match(r"^  ((?:static |async |get |set )*)([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{", z)
        if klasse and m and m.group(2) not in ("if", "for", "while", "switch", "catch", "function"):
            art = "".join(w for w in m.group(1).split() if w in ("static", "get", "set"))
            schluessel = (art, m.group(2))
            if schluessel in namen:
                doppelt.append(f"{klasse}.{m.group(2)} (Zeilen {namen[schluessel]} und {nr})")
            namen[schluessel] = nr
    assert not doppelt, doppelt
