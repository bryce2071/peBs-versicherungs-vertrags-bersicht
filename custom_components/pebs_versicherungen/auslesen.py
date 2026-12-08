"""Belege lesen (ohne Home Assistant): aus dem Text eines Dokuments die Vertragsdaten holen.

Ein Dokument (Paperless, Synology Drive, Mail) kann mehrere Verträge enthalten – eingescannte Briefe liegen oft
zusammen in einer Datei, und Übersichten (z. B. „My AXA Versicherungsübersicht“) listen alle Verträge eines
Versicherers. Der Text wird deshalb an jeder Vertragsnummer in Abschnitte geteilt; was in einem Abschnitt steht,
gehört zu dessen Nummer.

Ergebnis von ``beleg_lesen``: {"art", "datum", "versicherer", "vertraege": [Fakten …], "hinweise": […]}.
Fakten eines Vertrags: nummer, versicherer, produkt, sparten, teile {sparte: {beitrag, zahlweise}}, beitrag,
zahlweise, jahresbeitrag, gueltig_ab, beginn, ablauf, hauptfaelligkeit, ende, status, objekt, personen, versicherte
(Name, Person, Geburtsdatum, Tarife), versicherungsnehmer, werte, fonds, bausteine, sonderkuendigung, wohnflaeche, sb,
summe.

OCR-Fehler sind häufig (Leerzeichen in Zahlen, „l“ statt „1“ …) – die Muster sind deshalb großzügig, und alles,
was nicht eindeutig ist, bleibt leer statt geraten zu werden.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from . import wissen

# ---------------------------------------------------------------- Grundbausteine

_LEER = re.compile(r"[ \t   ]+")


def normalisieren(text: str) -> str:
    """Einheitliche Leerzeichen, OCR-Zahlen zusammenfügen („1.234, 56“ → „1.234,56“), leere Zeilen weg."""
    t = str(text or "").replace("\r", "\n")
    t = _LEER.sub(" ", t)
    t = re.sub(r"(\d) ?([.,]) (\d{2})(?!\d)", r"\1\2\3", t)  # „1.234, 56“ / „2.000 ,00“
    t = re.sub(r"(\d)\.(\d{3}) ,(\d{2})", r"\1.\2,\3", t)
    t = re.sub(r"[ ]*\n[ \n]*", "\n", t)
    return t.strip()


_BETRAG = r"(-?\d{1,3}(?:\.\d{3})+,\d{2}|-?\d{1,7},\d{2})"
BETRAG_RE = re.compile(r"(?<![\d.,])" + _BETRAG + r"(?![\d])")
_DATUM = r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4}|\d{2})"
DATUM_RE = re.compile(r"(?<![\d.])" + _DATUM + r"(?![\d])")


def zahl(text: str | None) -> float | None:
    """„1.234,56“ → 1234.56 (auch „99,90“, „-12,34“, „50.000.000“)."""
    if text is None:
        return None
    s = str(text).strip().replace(" ", "")
    m = re.fullmatch(r"(-?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,3}))?", s)
    if not m:
        return None
    ganz = m.group(2).replace(".", "")
    teil = m.group(3) or "0"
    try:
        wert = float(f"{ganz}.{teil}")
    except ValueError:
        return None
    return -wert if m.group(1) else wert


def datum(text: str | None) -> str | None:
    """„01.08.1998“ / „1.8.98“ → „1998-08-01“ (sonst None)."""
    m = DATUM_RE.search(str(text or ""))
    if not m:
        return None
    tag, monat, jahr = int(m.group(1)), int(m.group(2)), m.group(3)
    j = int(jahr) + ((2000 if int(jahr) < 70 else 1900) if len(jahr) == 2 else 0)
    try:
        return datetime.date(j, monat, tag).isoformat()
    except ValueError:
        return None


def _nach(text: str, muster: str, gruppe: str = _BETRAG, flags: int = re.IGNORECASE | re.DOTALL,
          abstand: int = 80) -> str | None:
    """Erster Treffer von ``gruppe`` höchstens ``abstand`` Zeichen nach ``muster``."""
    m = re.search(muster + r"[^\n]{0,%d}?" % abstand + gruppe, text, flags)
    if m:
        return m.group(m.lastindex or 1) if m.lastindex else m.group(0)
    return None


def _betrag_nach(text: str, muster: str, abstand: int = 80, mehrzeilig: bool = False) -> float | None:
    zwischen = r"[\s\S]{0,%d}?" % abstand if mehrzeilig else r"[^\n]{0,%d}?" % abstand
    m = re.search("(?:" + muster + ")" + zwischen + r"(?<![\d.,])" + _BETRAG + r"(?!\d)", text, re.IGNORECASE)
    return zahl(m.group(m.lastindex)) if m else None


def _datum_nach(text: str, muster: str, abstand: int = 60, mehrzeilig: bool = False) -> str | None:
    zwischen = r"[\s\S]{0,%d}?" % abstand if mehrzeilig else r"[^\n]{0,%d}?" % abstand
    m = re.search("(?:" + muster + ")" + zwischen + r"(?<![\d.])" + _DATUM + r"(?!\d)", text, re.IGNORECASE)
    if not m:
        return None
    n = m.lastindex or 0
    return datum(f"{m.group(n - 2)}.{m.group(n - 1)}.{m.group(n)}")


# ---------------------------------------------------------------- Zahlweise

ZAHLWEISEN = {
    "monatlich": r"monat(?:lich|lichen|lichem)|monthly|mtl\.",
    "vierteljährlich": r"viertelj[äa]hrlich|quartalsweise|quarterly",
    "halbjährlich": r"halbj[äa]hrlich",
    "jährlich": r"(?<!viertel)(?<!halb)j[äa]hrlich|yearly|annual",
    "einmalig": r"einmal(?:ig|beitrag)",
}


def zahlweise(text: str | None) -> str | None:
    t = str(text or "")
    beste = None
    for name, muster in ZAHLWEISEN.items():
        m = re.search(muster, t, re.IGNORECASE)
        if m and (beste is None or m.start() < beste[0]):
            beste = (m.start(), name)
    return beste[1] if beste else None


def jahresbeitrag(beitrag: float | None, zw: str | None) -> float | None:
    if beitrag is None:
        return None
    n = wissen.ZAHLUNGEN_PRO_JAHR.get(zw or "jährlich", 1)
    return round(beitrag * n, 2) if n else 0.0


# ---------------------------------------------------------------- Versicherer

VERSICHERER = [
    ("AXA", r"\baxa\b"),
    ("Roland Rechtsschutz", r"\broland\b"),
    ("SV SparkassenVersicherung", r"sparkassen\s?versicherung|\bsv direktversicherung|\bsv versicherung"),
    ("Generali", r"\bgenerali\b"),
    ("BHW Bausparkasse", r"\bbhw\b"),
    ("Allianz", r"\ballianz\b"),
    ("HUK-Coburg", r"\bhuk\b|huk-coburg|huk24"),
    ("ERGO", r"\bergo\b"),
    ("R+V", r"\br\s?\+\s?v\b"),
    ("Debeka", r"\bdebeka\b"),
    ("DEVK", r"\bdevk\b"),
    ("LVM", r"\blvm\b"),
    ("Signal Iduna", r"signal\s?iduna"),
    ("Gothaer", r"\bgothaer\b"),
    ("Zurich", r"\bzurich\b"),
    ("Württembergische", r"w[üu]rttembergische|\bwgv\b"),
    ("Barmenia", r"\bbarmenia\b"),
    ("HanseMerkur", r"hanse\s?merkur"),
    ("DKV", r"\bdkv\b"),
    ("Provinzial", r"\bprovinzial\b"),
    ("VHV", r"\bvhv\b"),
    ("ADAC", r"\badac\b"),
    ("Arag", r"\barag\b"),
    ("Alte Leipziger", r"alte leipziger"),
    ("Nürnberger", r"n[üu]rnberger"),
    ("Continentale", r"continentale"),
    ("Swiss Life", r"swiss\s?life"),
    ("Canada Life", r"canada\s?life"),
    ("Cosmos Direkt", r"cosmos\s?direkt"),
    ("Hannoversche", r"hannoversche"),
    ("Schwäbisch Hall", r"schw[äa]bisch hall"),
    ("LBS", r"\blbs\b"),
    ("Wüstenrot", r"w[üu]stenrot"),
    ("Deutsche Rentenversicherung", r"deutsche rentenversicherung"),
    ("Coinbase", r"\bcoinbase\b"),
]
_VERS_RE = [(n, re.compile(m, re.IGNORECASE)) for n, m in VERSICHERER]


def versicherer(text: str, korrespondent: str | None = None) -> str | None:
    for quelle in (korrespondent or "", str(text or "")[:4000], str(text or "")):
        if not quelle:
            continue
        treffer = []
        for name, muster in _VERS_RE:
            m = muster.search(quelle)
            if m:
                treffer.append((m.start(), name))
        if treffer:
            return min(treffer)[1]
    return None


# ---------------------------------------------------------------- Vertragsnummern

# „Versicherungs-Nr.: 12345678901“, „Kfz-Versicherung Nr. 98765432109“, „Vertragsnummer 1234567890“,
# „Nr.: 4711000 001“, „bAV Nr. 1.2 345 678.90“, „Versicherungsschein-Nummer: 1.23.4567890“,
# „CLIP (Fondsgebundene Lebensversicherung) : 4711000 001“ (Schreiben der AXA Lebensversicherung)
_NUMMER_ANKER = re.compile(
    r"(?:versicherungs(?:schein)?[- ]?(?:nr|nummer)|vertrags[- ]?(?:nr|nummer)|police[- ]?(?:nr|nummer)|"
    r"\([^()\n]{0,60}?versicherung\s?\)\s*:|"
    r"vnr|ihre nr|(?<![a-zäöü])nr)\.?\s*:?\s*"
    r"(?:[A-Za-zäöüÄÖÜß+/-]{0,40}?\s)?"  # z. B. „Unfallversicherung mit … Beitragsrückzahlung“ vor der Nummer
    r"\[?((?:\d[\d .]{4,18}[\dX]|[\dX]{6,14}))\b",  # auch „49286425 3X“ (Prüfbuchstabe nach Leerzeichen)
    re.IGNORECASE,
)


def nummer_norm(nummer: str | None) -> str:
    """Vergleichbare Form: nur Ziffern/Buchstaben, ohne Prüfziffer-Anhang „-4“ bzw. „/P/7“, ohne führende Nullen."""
    s = str(nummer or "").strip().upper()
    s = re.split(r"/", s)[0]
    s = re.sub(r"-\d{1,2}$", "", s)
    s = re.sub(r"[^0-9A-Z]", "", s)
    return s.lstrip("0") or s


def _plausible_nummer(roh: str) -> bool:
    n = nummer_norm(roh)
    if len(n) < 7 or len(n) > 16:
        return False
    if re.fullmatch(r"(19|20)\d{2}\d{2}\d{2}", n):  # Datum ohne Punkte
        return False
    return sum(ch.isdigit() for ch in n) >= 6


def nummern(text: str) -> list[tuple[int, str]]:
    """(Position, Nummer) aller Vertragsnummern im Text, in Reihenfolge."""
    aus: list[tuple[int, str]] = []
    for m in _NUMMER_ANKER.finditer(text):
        roh = m.group(1).strip()
        # Datumsangaben, Telefonnummern, Bankleitzahlen aussortieren
        vorher = text[max(0, m.start() - 25) : m.start()].lower()
        if re.search(r"telefon|fax|iban|blz|steuer|ust|handelsreg|hr ?b|mandat|gläubiger|kunden|orga|vermittler|"
                     r"agentur|partner|rechnungs|bestell|referenz|kassenzeichen|aktenz|order|schaden|vorgangs", vorher):
            continue
        if not _plausible_nummer(roh):
            continue
        aus.append((m.start(), roh))
    return aus


# Nummer im Titel bzw. Dateinamen auch ohne „Nr.“ davor: „Police 4711000 001 - 2026-11-08 11-44.pdf“
_TITEL_NUMMER = re.compile(r"(?<![\d.,-])(\d[\d .]{4,18}\d)(?![\d,]|\.\d)")
_ZEITSTEMPEL = re.compile(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d*")


def nummern_im_titel(titel: str | None) -> list[str]:
    """Vergleichbare Nummern (``nummer_norm``) aus einem Titel – nur zum Verknüpfen mit schon bekannten Verträgen.

    Datum und Uhrzeit („2026-11-08 11-44“, „08.11.2026“, „20261108114400“) zählen nicht.
    """
    aus: list[str] = []
    for m in _TITEL_NUMMER.finditer(re.sub(r"_+", " ", str(titel or ""))):
        # „1234567890 2026“: die Jahreszahl dahinter gehört nicht zur Nummer – auch Teilstücke prüfen
        teile = m.group(1).split(" ")
        for i in range(len(teile)):
            for j in range(len(teile), i, -1):
                roh = " ".join(teile[i:j]).strip(" .")
                n = nummer_norm(roh)
                if not _plausible_nummer(roh) or DATUM_RE.fullmatch(roh) or _ZEITSTEMPEL.fullmatch(n):
                    continue
                if n not in aus:
                    aus.append(n)
    return aus


# ---------------------------------------------------------------- Sparten

_SPARTE_MUSTER: list[tuple[str, str]] = [
    ("unfall_br", r"beitrags-?\s?r[üu]ckgew[äa]hr|garantierter beitragsr[üu]ckzahlung|pr[äa]mienr[üu]ckgew[äa]hr|\bubr\b"),
    ("bav", r"direktversicherung|betriebliche[nr]? altersversorgung|\bbav\b|pensionskasse|entgeltumwandlung"),
    ("bausparen", r"bauspar"),
    ("kapitalleben", r"einzelkapital|kapitalversicherung|fondsgebundene lebens|kapitalbildende|\bclip\b|"
                     r"lebensversicherung auf den"),
    ("rente_privat", r"private rentenversicherung|aufgeschobene rentenversicherung"),
    ("riester", r"riester"),
    ("ruerup", r"r[üu]rup|basisrente"),
    ("bu", r"berufsunf[äa]higkeit"),
    ("risikoleben", r"risikolebens"),
    ("sterbegeld", r"sterbegeld"),
    ("restschuld", r"restschuld"),
    ("geraete", r"handyversicherung|ger[äa]teversicherung|elektronikversicherung"),
    ("zahnzusatz", r"zahnersatz|zahnzusatz|\bdent ?(?:premium|plus|komfort|start|basis|best)\b"),
    ("pflege", r"pflegetagegeld|pflege-?bahr|\bgepv\b|pflegezusatz|pflegerente"),
    ("auslandsreise", r"reisekranken|auslandsreise|auslandskranken|singletravel|familytravel"),
    ("reise", r"reiser[üu]cktritt|reisegep[äa]ck"),
    ("kfz", r"\bkfz\b|kfz-|kraftfahrt|teilkasko|vollkasko|kaskoversicherung|amtliche[ns]? kennzeichen"),
    ("wohngebaeude", r"wohngeb[äa]ude"),
    ("hausrat", r"hausrat"),
    ("glas", r"glasversicherung|\bglas\b"),
    ("internet", r"internetschutz|cyber"),
    ("haftpflicht", r"privathaftpflicht|privat-haftpflicht|private haftpflicht|\bphv\b"),
    ("tierhalter", r"tierhalter|hundehalter|pferdehalter"),
    ("rechtsschutz", r"rechtsschutz"),
    ("unfall", r"unfall"),
    ("kranken_zusatz", r"krankenversicherung|krankenzusatz|zusatzversicherung"),
]
_SPARTE_RE = [(s, re.compile(m, re.IGNORECASE)) for s, m in _SPARTE_MUSTER]
# Sparten, die andere „schlucken“ (Unfall mit Beitragsrückgewähr ist keine zweite Unfallversicherung …)
_VERDRAENGT = {
    "unfall_br": {"unfall", "kapitalleben"},
    "bav": {"rente_privat", "kapitalleben"},
    "pflege": {"kranken_zusatz"},
    "zahnzusatz": {"kranken_zusatz"},
    "auslandsreise": {"kranken_zusatz"},
    "kfz": {"haftpflicht", "unfall"},
    "bausparen": {"kranken_zusatz"},
}


def sparten(text: str, kopf: str = "") -> list[str]:
    """Sparten im Text – im Kopf (Titel, Überschrift) zählen Treffer doppelt; Reihenfolge nach Häufigkeit."""
    punkte: dict[str, int] = {}
    for s, muster in _SPARTE_RE:
        n = len(muster.findall(text or "")) + 3 * len(muster.findall(kopf or ""))
        if n:
            punkte[s] = n
    for s, weg in _VERDRAENGT.items():
        if s in punkte:
            for w in weg:
                punkte.pop(w, None)
    return [s for s, _ in sorted(punkte.items(), key=lambda kv: -kv[1])]


# ---------------------------------------------------------------- Kennzeichen, Personen

KENNZEICHEN_RE = re.compile(r"\b([A-ZÄÖÜ]{1,3})[- ]([A-Z]{1,2}) ?(\d{1,4})([EH])?\b")


def kennzeichen(text: str) -> list[str]:
    aus = []
    for m in KENNZEICHEN_RE.finditer(text or ""):
        kontext = text[max(0, m.start() - 60) : m.end() + 5].lower()
        if not re.search(r"kennzeichen|fahrzeug\b|f[üu]r das fahrzeug|kfz-versicherung|/\s*$|versicherung\s*/", kontext):
            continue
        kz = f"{m.group(1)}-{m.group(2)} {m.group(3)}{m.group(4) or ''}"
        if kz not in aus:
            aus.append(kz)
    return aus


def personen(text: str, namen: dict[str, str]) -> list[str]:
    """Personen (IDs) nach ihrem Vornamen; ``namen`` = {Vorname: ID}. Bevorzugt Zeilen mit „versicherte Person“."""
    t = str(text or "")
    gefunden: list[str] = []
    bereiche = [m.group(0) for m in re.finditer(r"versicherte[n]? person[^\n]*(?:\n[^\n]*){0,3}", t, re.IGNORECASE)]
    for bereich in bereiche or [t]:
        for vorname, pid in namen.items():
            if pid not in gefunden and re.search(r"\b" + re.escape(vorname) + r"\b", bereich, re.IGNORECASE):
                gefunden.append(pid)
    return gefunden


# ---------------------------------------------------------------- Versicherte Personen, Versicherungsnehmer

# „Versicherte Person:“, „Versicherte Person(en):“ – auch verlesen („Versiherte Persont“, „Personfen]:“)
_VP_LABEL = re.compile(r"(?<![a-zäöüß])versi[a-zäöü]{0,4}rte[nr]? +pers[o0]n[^\s:]{0,4}:?", re.IGNORECASE)
# „Versicherungsnehmer:“, „Versicherungsnehmer:in“, „Versicherungsnehmerin“ – auch verlesen („Versicherungsnehmer!“)
_VN_LABEL = re.compile(r"(?<![a-zäöüß])versicherungsnehmer(?:\s?[:*_/]\s?in|in)?(?![a-zäöüß])", re.IGNORECASE)
# „geb. 01.02.1985“, „geb, 01,02.85“, „geboren am …“, „Geburtsdatum 01.02.1985“
_GEBURT = re.compile(r"(?:(?<![a-zäöüß])geb(?:oren|[.,]|\s)|geburtsdatum)\s*:?\s*(?:am\s+)?"
                     r"(\d{1,2})\s?[.,]\s?(\d{1,2})\s?[.,]\s?(\d{4}|\d{2})(?!\d)", re.IGNORECASE)
_NAME_WORT = re.compile(r"^(?:[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*|von|van|vom|de|der|den|zu|zur|di|da|la|le)$")
_ANREDE = ("herr", "herrn", "frau", "hr", "fr")
# großgeschriebene Wörter, die vor oder statt eines Namens stehen
_KEIN_NAME = frozenset(("Die", "Der", "Das", "Den", "Dem", "Des", "Ein", "Eine", "Ihr", "Ihre", "Ihren", "Sie", "Wir",
                        "Bitte", "Sehr", "Tarif", "Beitrag", "Summe", "Name", "Vorname", "Nachname", "Geburtsdatum",
                        "Versicherung", "Versicherungsnummer", "Nachtrag", "Person", "Personen", "Kind", "Kinder",
                        "Ehepartner", "Lebenspartner", "Beruf", "Geschlecht", "Eintrittsalter", "Anschrift"))


def _geburt(tag: str, monat: str, jahr: str) -> str | None:
    """Geburtsdatum als ISO – zweistellige Jahre: „12“ → 2012, „85“ → 1985 (nie in der Zukunft)."""
    heute = datetime.date.today()
    j = int(jahr)
    if len(jahr) == 2:
        j += 2000 if 2000 + j <= heute.year else 1900
    try:
        d = datetime.date(j, int(monat), int(tag))
    except ValueError:
        return None
    return d.isoformat() if datetime.date(1900, 1, 1) <= d <= heute else None


def _kennung(s: str) -> bool:
    """Zeile nur aus Kennungen und Resten der Texterkennung („0004711“, „xb02931“, „xx731“, „S“)?"""
    return all(re.search(r"\d", w) or len(w) <= 2 for w in s.split())


def _name_norm(name: str | None) -> str:
    return " ".join(re.sub(r"[^a-zäöüß ]", " ", str(name or "").lower()).split())


def _person_lesen(s: str, danach: list[str], namen: dict[str, str]) -> dict[str, Any] | None:
    """Name (und Geburtsdatum) am Anfang einer Zeile: „Lena Muster, geb. 03.04.12“, „Herr Max Muster“.

    Nur mit bekanntem Vornamen (Person in Home Assistant) oder Geburtsdatum – sonst ist es kein sicherer Name. Das
    Geburtsdatum steht in derselben Zeile oder in der nächsten, wenn sie damit beginnt („geb, 01.02.1985, männlich“).
    """
    woerter = s.split()
    i = 0
    while i < len(woerter) and re.search(r"\d", woerter[i]):  # Kennungen der Texterkennung („20417 Lena …“)
        i += 1
    while i < len(woerter) and woerter[i].rstrip(".,").lower() in _ANREDE:
        i += 1
    teile: list[str] = []
    for w in woerter[i:i + 6]:
        if w.endswith(":"):  # Beschriftung danach („Beruf:“) gehört nicht zum Namen
            break
        sauber = w.rstrip(",;")
        if not _NAME_WORT.match(sauber) or sauber in _KEIN_NAME:
            break
        teile.append(sauber)
        if sauber != w:  # Komma beendet den Namen („Lena Muster, geb. …“)
            break
    while teile and teile[-1][0].islower():
        teile.pop()
    gross = [w for w in teile if w[0].isupper()]
    if not 2 <= len(gross) <= 4:
        return None
    vornamen = {w.lower() for w in gross[:-1]}
    pid = next((p for vorname, p in namen.items() if vorname.lower() in vornamen), None)
    g = _GEBURT.search(s)
    if not g and danach:
        g = _GEBURT.match(danach[0].strip())
    geburt = _geburt(*g.groups()) if g else None
    if not pid and not geburt:
        return None
    p: dict[str, Any] = {"name": " ".join(teile)}
    if pid:
        p["person"] = pid
    if geburt:
        p["geburt"] = geburt
    return p


def gleiche_person(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Dieselbe versicherte Person? Gleiche Person in Home Assistant, sonst gleicher Name – oder gleiches Geburtsdatum
    mit gleichem Vor- oder Nachnamen (Lesefehler im anderen). Verschiedene Geburtsdaten trennen immer."""
    if a.get("geburt") and b.get("geburt") and a["geburt"] != b["geburt"]:
        return False
    if a.get("person") and b.get("person"):
        return a["person"] == b["person"]
    na, nb = _name_norm(a.get("name")).split(), _name_norm(b.get("name")).split()
    if not na or not nb:
        return False
    if na == nb:
        return True
    return bool(a.get("geburt") and a.get("geburt") == b.get("geburt") and (na[0] == nb[0] or na[-1] == nb[-1]))


def versicherte(text: str, namen: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Versicherte Personen laut Dokument: [{"name", "person" (person.x, wenn bekannt), "geburt", "tarife"}].

    Erkannt werden „Versicherte Person: Max Muster“ mit „geb. …“ in derselben oder der nächsten Zeile und Listen unter
    „Versicherte Person(en):“ – Kennungen der Texterkennung dazwischen werden übersprungen, Namen in den Zeilen danach
    zählen nur mit Geburtsdatum (verschobene Spalten im PDF). Folgt einer Person eine Tariftabelle (Krankenversicherung:
    je versicherte Person ein Nachtrag), gehören deren Tarife zu ihr. Erwähnungen in Sätzen („… für jede versicherte
    Person …“) zählen nicht.
    """
    namen = namen or {}
    zeilen = str(text or "").split("\n")
    gruppen: list[tuple[int, list[dict[str, Any]]]] = []
    for i, z in enumerate(zeilen):
        m = _VP_LABEL.search(z)
        if not m:
            continue
        rest = z[m.end():].strip(" :;!.|-–")
        p = _person_lesen(rest, zeilen[i + 1:i + 2], namen) if rest else None
        if p:
            gruppen.append((i, [p]))
            continue
        # Namen in den folgenden Zeilen (Liste unter der Überschrift, Tabelle mit Beschriftung links) – nur mit
        # Geburtsdatum: Bei verschobenen Spalten im PDF steht dort sonst leicht der Name des Versicherungsnehmers.
        liste: list[dict[str, Any]] = []
        for k in range(i + 1, min(i + 8, len(zeilen))):
            s = zeilen[k].strip()
            if not s or _kennung(s) or _GEBURT.match(s):
                continue
            p = _person_lesen(s, zeilen[k + 1:k + 2], namen)
            if not p or not p.get("geburt"):
                break
            liste.append(p)
        if liste:
            gruppen.append((i, liste))
    from . import tarife as _tarife  # noqa: PLC0415 – tarife nutzt dieses Modul

    aus: list[dict[str, Any]] = []
    for n, (i, liste) in enumerate(gruppen):
        if len(liste) == 1:
            bis = gruppen[n + 1][0] if n + 1 < len(gruppen) else len(zeilen)
            tf = _tarife.tabellen_namen("\n".join(zeilen[i:bis]))
            if tf:
                liste[0]["tarife"] = tf
        for p in liste:
            gleich = next((q for q in aus if gleiche_person(q, p)), None)
            if gleich is None:
                aus.append(p)
                continue
            for k, w in p.items():
                if k == "tarife":
                    gleich["tarife"] = list(dict.fromkeys(list(gleich.get("tarife") or []) + list(w)))
                else:
                    gleich.setdefault(k, w)
    return aus


def versicherungsnehmer(text: str, namen: dict[str, str] | None = None) -> dict[str, Any] | None:
    """Versicherungsnehmer laut Dokument („Versicherungsnehmer: Max Muster“, „Versicherungsnehmer:in …“) – nur eine
    Person mit bekanntem Vornamen oder Geburtsdatum, in der Zeile darunter nur mit Geburtsdatum (keine Firma bei der
    Direktversicherung, keine Satzteile)."""
    namen = namen or {}
    zeilen = str(text or "").split("\n")
    for i, z in enumerate(zeilen):
        m = _VN_LABEL.search(z)
        if not m:
            continue
        rest = z[m.end():].strip(" :;!.|-–")
        if rest:
            p = _person_lesen(rest, zeilen[i + 1:i + 2], namen)
        else:
            # Name in der nächsten Zeile – nur mit Geburtsdatum (bei verschobenen Spalten im PDF steht dort sonst
            # leicht die versicherte Person, z. B. bei einer Direktversicherung mit der Firma als Versicherungsnehmer)
            k = next((j for j in range(i + 1, min(i + 4, len(zeilen)))
                      if zeilen[j].strip() and not _kennung(zeilen[j].strip())), -1)
            p = _person_lesen(zeilen[k].strip(), zeilen[k + 1:k + 2], namen) if k >= 0 else None
            if p and not p.get("geburt"):
                p = None
        if p:
            return p
    return None


# ---------------------------------------------------------------- Dokumentart

_BANK_KOPF = re.compile(r"kontoauszug|umsatz[üu]bersicht|ums[äa]tze|finanzstatus", re.IGNORECASE)
_BANK_SALDO = re.compile(r"(?:alter|neuer) (?:konto)?stand|kontostand (?:am|vom|per)|saldo (?:alt|neu|vom|per)|"
                         r"buchungstag|buchungsdatum|wertstellung|\bvaluta\b", re.IGNORECASE)
_BANK_VORGANG = re.compile(r"lastschrift|gutschrift|[üu]berweisung|dauerauftrag|kartenzahlung", re.IGNORECASE)
_KEIN_BANKAUSZUG = re.compile(r"bauspar|versicherungsschein|depotauszug|wertpapier", re.IGNORECASE)

# „Angebot“, „Antrag“, „Antragsunterlagen“, „Änderungsantrag“ – aber nicht „beantragt“
_ANGEBOT = re.compile(r"(?<![a-zäöüß])(?:angebot|antrag)|(?:[äa]nderungs|versicherungs|vertrags|erh[öo]hungs|wechsel)"
                      r"(?:angebot|antrag)|(?<![a-zäöüß])vorschlag|beratungsprotokoll|beratungsdokumentation",
                      re.IGNORECASE)
# Angebot/Antrag zu einem schon bestehenden Vertrag (Erhöhung, Änderung)
_ANGEBOT_BESTAND = re.compile(r"[äa]nderungsantrag|[äa]nderungsangebot|erh[öo]hungsangebot|"
                              r"zu(?:r| ihrer) versicherung (?:nr|nummer)", re.IGNORECASE)


def bankauszug(titel: str, text: str) -> bool:
    """Auszug eines Giro- oder Tagesgeldkontos: nennt Abbuchungen vieler Verträge, ist selbst aber keiner."""
    if _KEIN_BANKAUSZUG.search((titel or "") + "\n" + str(text or "")[:800]):
        return False
    t = (titel or "") + "\n" + str(text or "")[:5000]
    return bool(_BANK_KOPF.search(t) and _BANK_SALDO.search(t) and _BANK_VORGANG.search(t))


_ART_REGELN = [(art, re.compile(muster, re.IGNORECASE)) for art, muster in (
    ("uebersicht", r"versicherungs[üu]bersicht|meine versicherungen"),
    ("kuendigung", r"k[üu]ndigungsbest[äa]tigung|vertragsaufhebung|storniert|best[äa]tigen (?:wir )?die k[üu]ndigung"),
    ("anpassung", r"beitragsanpassung|beitragserh[öo]hung|neuer (?:jahres)?beitrag|ihr neuer"),
    ("beitragsrechnung", r"beitragsrechnung|beitragsrechung|rechnung zum versicherungsschein"),
    ("nachtrag", r"nachtrag|fahrzeugwechsel|[äa]nderungsnachtrag"),
    ("police", r"versicherungsschein|police"),
    ("renteninfo", r"renteninformation|standmitteilung|leistungs[üu]bersicht|vertragswerte"),
    ("kontoauszug", r"kontoauszug|jahreskontoauszug|kontostand"),
    ("steuer", r"jahressteuerbescheinigung|steuerbescheinigung|ertr[äa]gnisaufstellung"),
)]


def dokument_art(titel: str, text: str) -> str:
    """Art des Dokuments: erst nach dem Titel, dann nach dem Anfang des Textes. Angebot/Antrag zuletzt."""
    if bankauszug(titel, text):
        return "bankauszug"
    for art, muster in _ART_REGELN:
        if muster.search(titel or ""):
            return art
    if _ANGEBOT.search(titel or ""):
        return "angebot"
    t = (titel or "") + "\n" + str(text or "")[:3000]
    for art, muster in _ART_REGELN:
        if muster.search(t):
            return art
    if _ANGEBOT.search(t):
        return "angebot"
    return "sonstiges"


# ---------------------------------------------------------------- Kontoauszug: Abbuchungen zu Verträgen

# „02.01. 31.12. Basislastschrift 851,40 S“ (Buchungstag, Wert, Vorgang, Betrag, Soll/Haben)
_BUCHUNG = re.compile(r"^(\d{2})\.(\d{2})\.\s*(?:\d{2}\.\d{2}\.\s*)?(\D.{1,60}?)\s+(\d{1,3}(?:\.\d{3})*,\d{2})\s+([SH])$")
_BUCHUNG_ENDE = re.compile(r"^(?:[üu]bertrag (?:auf|von) blatt|erstellt am|neuer kontostand|alter kontostand|"
                           r"wert vorgang|bu-tag|kontonummer|bitte beachten)", re.IGNORECASE)
# Nur Abbuchungen, die zu Versicherungen, Vorsorge oder Sparen gehören, werden behalten
_ZU_VERTRAG = re.compile(r"versicher|vers\.|bauspar|pensionskasse|sterbekasse|police", re.IGNORECASE)


def ist_vertragszahlung(empfaenger: str | None, zweck: str | None) -> bool:
    """Gehört eine Abbuchung zu Versicherungen, Vorsorge oder Sparen? (wie beim PDF-Kontoauszug)"""
    e = str(empfaenger or "")
    return bool(_ZU_VERTRAG.search(f"{e} {zweck or ''}") or versicherer(e))


def kontoauszug_lesen(text: str, titel: str = "") -> dict[str, Any]:
    """Zeitraum und Abbuchungen zu Verträgen aus einem Girokonto-Auszug.

    Der Verwendungszweck ist im Auszug auf feste Breite umbrochen – die Zeilen werden ohne Leerzeichen
    zusammengesetzt, damit Nummern wie „1234567890 / 5“ wieder zusammenhängen.
    """
    t = _LEER.sub(" ", str(text or "").replace("\r", "\n"))  # Auszüge sind digital – keine OCR-Reparatur nötig
    von = _datum_nach(t, r"alter kontostand vom", 5)
    bis = _datum_nach(t, r"neuer kontostand vom", 5)
    if not bis:
        m = re.search(r"vom[_ ](\d{4})\.(\d{2})\.(\d{2})", titel or "")
        bis = datum(f"{m.group(3)}.{m.group(2)}.{m.group(1)}") if m else None
    roh: list[dict[str, Any]] = []
    aktuell: dict[str, Any] | None = None
    for zeile in t.split("\n"):
        z = zeile.strip()
        m = _BUCHUNG.match(z)
        if m:
            aktuell = {"tag": int(m.group(1)), "monat": int(m.group(2)), "vorgang": m.group(3).strip(),
                       "betrag": zahl(m.group(4)), "soll": m.group(5) == "S", "zeilen": []}
            roh.append(aktuell)
        elif _BUCHUNG_ENDE.match(z):
            aktuell = None
        elif aktuell is not None and z:
            aktuell["zeilen"].append(z)
    bezug = bis or von
    aus = []
    for b in roh:
        if not b["soll"] or b["betrag"] is None or not b["zeilen"] or not bezug:
            continue
        empfaenger = b["zeilen"][0]
        zweck = re.split(r"EREF:|MREF:|CRED:", "".join(b["zeilen"][1:]))[0].strip()  # Referenzen weglassen
        if not (_ZU_VERTRAG.search(empfaenger + " " + zweck) or versicherer(empfaenger)):
            continue
        jahr = int(bezug[:4]) - (1 if b["monat"] > int(bezug[5:7]) else 0)
        try:
            tag = datetime.date(jahr, b["monat"], b["tag"]).isoformat()
        except ValueError:
            continue
        aus.append({"datum": tag, "betrag": b["betrag"], "empfaenger": empfaenger[:80], "zweck": zweck[:200]})
    if not von and aus:
        von = min(a["datum"] for a in aus)
    if not bis and aus:
        bis = max(a["datum"] for a in aus)
    return {"zeitraum": {"von": von, "bis": bis}, "abbuchungen": aus}


# ---------------------------------------------------------------- Fakten eines Abschnitts

_TEIL_MAP = {
    "wohngeb": "wohngebaeude", "hausrat": "hausrat", "glas": "glas", "privathaftpflicht": "haftpflicht",
    "internetschutz": "internet", "haftpflicht": "haftpflicht", "unfall": "unfall", "rechtsschutz": "rechtsschutz",
}


def _teile(text: str) -> dict[str, dict[str, Any]]:
    """„Beitrag Wohngebäudeversicherung monatlich 80,00 EUR“ → {"wohngebaeude": {"beitrag": 80.0, …}}."""
    aus: dict[str, dict[str, Any]] = {}
    for m in re.finditer(
        r"beitrag\s+([a-zäöüß]+?)(?:versicherung)?\s+(monatlich|viertelj[äa]hrlich|halbj[äa]hrlich|j[äa]hrlich)\s+"
        + _BETRAG, text, re.IGNORECASE):
        name = m.group(1).lower()
        sparte = next((v for k, v in _TEIL_MAP.items() if name.startswith(k)), None)
        if not sparte:
            continue
        zw = zahlweise(m.group(2))
        b = zahl(m.group(3))
        aus[sparte] = {"beitrag": b, "zahlweise": zw, "jahresbeitrag": jahresbeitrag(b, zw)}
    # Kfz: „Folgebeitrag … Kfz-Haftpflichtversicherung 150,00 / Kaskoversicherung 200,00“
    fb = re.search(r"folgebeitrag[\s\S]{0,40}?kfz-haftpflichtversicherung\s+" + _BETRAG
                   + r"(?:[\s\S]{0,40}?kaskoversicherung\s+" + _BETRAG + r")?", text, re.IGNORECASE)
    if fb:
        aus["kfz_haftpflicht"] = {"beitrag": zahl(fb.group(1)), "zahlweise": "jährlich",
                                  "jahresbeitrag": zahl(fb.group(1))}
        if fb.group(2):
            aus["kfz_kasko"] = {"beitrag": zahl(fb.group(2)), "zahlweise": "jährlich", "jahresbeitrag": zahl(fb.group(2))}
    return aus


def _beitrag(text: str) -> tuple[float | None, str | None, str | None]:
    """(Beitrag je Zahlung, Zahlweise, gültig ab) – nach Verlässlichkeit der Muster."""
    t = text
    # 1. „Ihr neuer Jahresbeitrag (Gesamtbeitrag inkl. 19% …) 456,78“
    b = _betrag_nach(t, r"(?:ihr )?neuer jahresbeitrag", 90)
    if b is not None:
        ab = _datum_nach(t, r"gilt ab(?: dem)?", 20, True) or _datum_nach(t, r"beitragsrechnung zum", 5)
        return b, "jährlich", ab
    # 2. „Folgebeitrag jährlich in Euro 345,67“ / „Gesamtbeitrag in Euro jährlich 345,67 EUR“
    m = re.search(r"(?:folgebeitrag|gesamtbeitrag)(?: in euro)?\s+(monatlich|viertelj[äa]hrlich|halbj[äa]hrlich|j[äa]hrlich)"
                  r"(?: in euro)?\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        return zahl(m.group(2)), zahlweise(m.group(1)), None
    m = re.search(r"gesamtbeitrag in euro (j[äa]hrlich|monatlich|viertelj[äa]hrlich|halbj[äa]hrlich)\s+" + _BETRAG, t,
                  re.IGNORECASE)
    if m:
        return zahl(m.group(2)), zahlweise(m.group(1)), None
    # 3. „Monatlicher Gesamtbeitrag ab 01.01.2026 150,00 EUR“
    m = re.search(r"(monatlich|viertelj[äa]hrlich|halbj[äa]hrlich|j[äa]hrlich)er gesamtbeitrag ab\s+" + _DATUM
                  + r"\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        return zahl(m.group(5)), zahlweise(m.group(1)), datum(f"{m.group(2)}.{m.group(3)}.{m.group(4)}")
    # 4. „Tariflicher Monatsbeitrag 25,00 €“, „Derzeitiger monatlicher Beitrag 20,00“
    b = _betrag_nach(t, r"(?:tariflicher monatsbeitrag|derzeitiger monatl\s?icher beitrag|monatlicher beitrag)", 30)
    if b is not None:
        return b, "monatlich", None
    m = re.search(r"beitrag\s*\n\s*" + _BETRAG + r"\s*\n\s*derzeitiger monatl\s?icher beitrag", t, re.IGNORECASE)
    if m:
        return zahl(m.group(1)), "monatlich", None
    # 5. „Zu zahlender Gesamtbetrag“ + „Zum Vertrag wurde eine jährliche Zahlweise vereinbart“
    zw_m = re.search(r"(monatliche|viertelj[äa]hrliche|halbj[äa]hrliche|j[äa]hrliche) zahlweise vereinbart", t,
                     re.IGNORECASE)
    if zw_m:
        b = _betrag_nach(t, r"(?:gesamtbetrag (?:über|von)|zu zahlender gesamtbetrag)", 40, True)
        if b is None:
            b = _betrag_nach(t, r"betrag in eur", 120, True)
        if b is not None:
            ab = _datum_nach(t, r"f[äa]lligkeitsdatum", 5)
            return b, zahlweise(zw_m.group(1)), ab
    # 6. „Gesamtbeitrag monatlich 100,00 EUR“
    m = re.search(r"gesamtbeitrag\s+(monatlich|viertelj[äa]hrlich|halbj[äa]hrlich|j[äa]hrlich)\s+" + _BETRAG, t,
                  re.IGNORECASE)
    if m:
        ab = (_datum_nach(t, r"f[üu]r den zeitraum", 5) or _datum_nach(t, r"[äa]nderungsbeginn", 5))
        return zahl(m.group(2)), zahlweise(m.group(1)), ab
    # 7. Web-Text „Beitrag: 50,00 Euro / Monatlich“
    m = re.search(r"beitrag:?\s*" + _BETRAG + r"\s*(?:euro|eur|€)\s*/?\s*(monatlich|viertelj[äa]hrlich|halbj[äa]hrlich|"
                  r"j[äa]hrlich)", t, re.IGNORECASE)
    if m:
        return zahl(m.group(1)), zahlweise(m.group(2)), None
    # 8. allgemein: „Jahresbeitrag 123,45“
    b = _betrag_nach(t, r"jahresbeitrag", 40)
    if b is not None:
        return b, "jährlich", None
    return None, None, None


# Auskunft der AXA Lebensversicherung (Scan, zweispaltig): die Beschriftungen („Leistung bei Rückkauf“,
# „Zwischensumme“, „abzüglich Darlehen“, „Rückvergütung insgesamt“) stehen im Text getrennt von den Beträgen, die
# untereinander folgen – in dieser Reihenfolge.
_AUSKUNFT_WERT = re.compile(r"zum\s+" + _DATUM + r"\s+folgender\s+wert", re.IGNORECASE)
_AUSKUNFT_RUECKKAUF = re.compile(r"r[üu]ckverg[üu]tung insgesamt|leistung bei r[üu]ckkauf", re.IGNORECASE)
_AUSKUNFT_PROGNOSE = re.compile(r"wertentwicklung von\s+(\d{1,2})(?:,\d+)?\s*%[\s\S]{0,200}?zum\s+" + _DATUM
                                + r"\s+folgende\s+m[öo]gliche\s+leistung", re.IGNORECASE)
_BETRAG_ZEILE = re.compile(r"^" + _BETRAG + r"\s*(?:eur|€)$", re.IGNORECASE)
# Darlehensvertrag zum Unterschreiben: angebotenes, kein bestehendes Policendarlehen
_DARLEHEN_ANGEBOT = re.compile(r"vereinbaren\s+ein\s+policendarlehen|\(darlehenssumme\)", re.IGNORECASE)


def _betraege_danach(text: str, pos: int, vorlauf: int = 40) -> list[float]:
    """Beträge in eigenen Zeilen („12.345,67 EUR“) nach ``pos`` – bis zur ersten anderen Zeile danach."""
    aus: list[float] = []
    for i, zeile in enumerate(text[pos:].split("\n")[1:]):
        m = _BETRAG_ZEILE.match(zeile.strip())
        if m and zahl(m.group(1)) is not None:
            aus.append(zahl(m.group(1)))  # type: ignore[arg-type]
        elif aus or i >= vorlauf:
            break
    return aus


def _axa_auskunft(t: str) -> dict[str, Any]:
    """Rückkaufswert, Policendarlehen, Auszahlung und Prognose aus einer Auskunft der AXA Lebensversicherung."""
    w: dict[str, Any] = {}
    m = _AUSKUNFT_WERT.search(t)
    if m and _AUSKUNFT_RUECKKAUF.search(t):
        b = _betraege_danach(t, m.end())
        if b:
            w["rueckkaufswert"] = b[0]
            w["stand"] = datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}")
            # Rückkauf [Zwischensumme] − Darlehen = Rückvergütung: nur übernehmen, wenn die Rechnung aufgeht
            if len(b) >= 3 and abs(b[-3] - b[-2] - b[-1]) <= 1.0:
                w["darlehen"] = b[-2]
                w["auszahlung"] = b[-1]
            elif len(b) == 2 and abs(b[0] - b[1]) <= 1.0:
                w["auszahlung"] = b[1]
    m = _AUSKUNFT_PROGNOSE.search(t)
    if m and m.group(1) in ("4", "6"):
        b = _betraege_danach(t, m.end())
        if b:
            w[f"ablauf_prognose_{m.group(1)}"] = b[0]
            w["ablauf_datum"] = datum(f"{m.group(2)}.{m.group(3)}.{m.group(4)}")
    return w


def _werte(text: str) -> dict[str, Any]:
    t = text
    w: dict[str, Any] = _axa_auskunft(t)

    def setzen(name: str, wert: float | None) -> None:
        if wert is not None and name not in w:
            w[name] = wert

    # Rückkaufswert: „Leistung bei Rückkauf zum … 10.000,00 EUR“ / „Wert des Vertrags zum 01.08.2026 2.000,00 2.050,00“
    m = re.search(r"leistung bei r[üu]ckkauf zum[^\n]{0,30}?" + _DATUM + r"\)?\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        setzen("rueckkaufswert", zahl(m.group(4)))
        w["stand"] = datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}")
    m = re.search(r"wert des vertrags zum\s+" + _DATUM + r"\s+" + _BETRAG + r"(?:\s+" + _BETRAG + r")?", t, re.IGNORECASE)
    if m:
        setzen("rueckkaufswert", zahl(m.group(5) or m.group(4)))
        setzen("rueckkaufswert_garantiert", zahl(m.group(4)))
        w.setdefault("stand", datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}"))
    # Leistung zum Ablauf: „Leistungen im Erlebensfall zum 01.08.2040 … 5.000,00 5.200,00“
    m = re.search(r"leistungen im erlebensfall zum\s+" + _DATUM + r"[\s\S]{0,160}?" + _BETRAG + r"\s+" + _BETRAG, t,
                  re.IGNORECASE)
    if m:
        setzen("ablauf_garantiert", zahl(m.group(4)))
        setzen("ablauf_gesamt", zahl(m.group(5)))
        w["ablauf_datum"] = datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}")
    m = re.search(r"m[öo]gliche gesamtleistung bei einer fondsentwicklung von 4 ?%\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        setzen("ablauf_prognose_4", zahl(m.group(1)))
    m = re.search(r"m[öo]gliche gesamtleistung bei einer fondsentwicklung von 6 ?%\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        setzen("ablauf_prognose_6", zahl(m.group(1)))
    setzen("todesfall", _betrag_nach(t, r"todesfal+(?:l)?eistung", 20))
    # Policendarlehen: „Beliehene Anteile (Sachdarlehen) … 40,000 Anteile / 8.000,00 EUR“
    if not _DARLEHEN_ANGEBOT.search(t):
        setzen("darlehen", _betrag_nach(t, r"beliehene anteile|policendarlehen|vorauszahlung auf die "
                                           r"versicherungsleistung", 120, True))
    setzen("beitragssumme", _betrag_nach(t, r"summe der bisher gezahlten beitr[äa]ge", 40))
    m = re.search(r"monatliche mindestrente ab\s+" + _DATUM + r"\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        setzen("rente_garantiert", zahl(m.group(4)))
        w["rentenbeginn"] = datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}")
    m = re.search(r"mindest-?kapitalabfindung zum\s+" + _DATUM + r"\s+" + _BETRAG, t, re.IGNORECASE)
    if m:
        setzen("kapital_garantiert", zahl(m.group(4)))
    setzen("rente_garantiert", _betrag_nach(t, r"garantierte (?:beitragsfreie )?monatliche rente", 30))
    rb = _datum_nach(t, r"(?:vereinbarter )?renten(?:zahlungs)?beginn", 20)
    if rb:
        w.setdefault("rentenbeginn", rb)
    # Bausparen
    setzen("bausparsumme", _betrag_nach(t, r"bausparsumme", 30))
    m = re.search(r"kontostand per\s+" + _DATUM + r"\s*:?\s*(-?\d{1,3}(?:\.\d{3})*[.,]\d{2})", t, re.IGNORECASE)
    if m:
        setzen("guthaben", zahl(m.group(4).replace(".", ",") if re.search(r"\.\d{2}$", m.group(4)) and
                                 m.group(4).count(".") == 1 else m.group(4)))
        w.setdefault("stand", datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}"))
    setzen("guthabenzinsen", _betrag_nach(t, r"guthabenzinsen", 20))
    # Renteninformation der Deutschen Rentenversicherung
    setzen("drv_anwartschaft", _betrag_nach(t, r"bislang erreichte rentenanwartschaft[\s\S]{0,80}?monatlichen "
                                               r"rente von:?", 5, True))
    setzen("drv_hochrechnung", _betrag_nach(t, r"durchschnitt der letzten f[üu]nf[\s\S]{0,200}?rente von:?", 5, True))
    setzen("drv_erwerbsminderung", _betrag_nach(t, r"voll\s*erwerbsgemindert[\s\S]{0,80}?rente von:?", 5, True))
    # OCR verschiebt Tabellenspalten: eine „Todesfallleistung“ weit unter der Beitragssumme ist eine Nachbarzeile
    if w.get("todesfall") is not None and w.get("beitragssumme") and w["todesfall"] < 0.2 * w["beitragssumme"]:
        w.pop("todesfall")
    return w


_FONDS_RE = re.compile(r"\n([A-Za-zÄÖÜäöü][^\n]{1,50}?)\s+(\d{1,6},\d{1,4})\s+anteile zum kurs\s+" + _BETRAG
                       + r"\s*(?:eur|€)?\s+" + _BETRAG, re.IGNORECASE)


def _fonds(text: str) -> list[dict[str, Any]]:
    aus = []
    for m in _FONDS_RE.finditer("\n" + text):
        aus.append({"name": m.group(1).strip(), "anteile": zahl(m.group(2)), "kurs": zahl(m.group(3)),
                    "wert": zahl(m.group(4))})
    return aus


def _bausteine(text: str) -> list[str]:
    aus = []
    for m in re.finditer(r"baustein\s+([A-ZÄÖÜa-zäöü][A-Za-zÄÖÜäöüß/ -]{1,50}?)\s+(nicht\s+)?versichert\b", text,
                         re.IGNORECASE):
        name = m.group(1).strip()
        if m.group(2) or re.search(r"\bnicht$|[?0-9]", name, re.IGNORECASE):
            continue
        if name not in aus:
            aus.append(name)
    return aus


_TEIL_SPARTE = {"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}


def _kopfbereich(text: str) -> str:
    """Anfang des Abschnitts und Zeilen mit Beiträgen – ohne Bedingungswerk (AVB), das alle Sparten erwähnt."""
    ende = text.find("\n", 1800)
    ende = len(text) if ende < 0 else ende
    t = text[:ende]
    zeilen = [z for z in text[ende:].split("\n") if re.search(r"beitrag|versicherungs-?nr|nr\.|tarif", z, re.IGNORECASE)]
    return t + "\n" + "\n".join(zeilen[:40])


# „Für Verträge mit Vertragsbeginn bis 31.12.2008 …“ ist eine Regel aus dem Kleingedruckten, kein Datum des Vertrags
_KEIN_BEREICH = r"(?!\s*(?:bis|ab|vor|nach|seit)\b)"


def abschnitt_lesen(text: str, kopf: str = "", namen: dict[str, str] | None = None) -> dict[str, Any]:
    """Fakten eines Abschnitts (ohne Nummer)."""
    f: dict[str, Any] = {}
    teile = _teile(text)
    if teile:
        f["teile"] = teile
    kopfbereich = _kopfbereich(text)
    sp = [_TEIL_SPARTE.get(k, k) for k in teile] if teile else sparten(kopfbereich, kopf)
    sp = list(dict.fromkeys(sp))
    if sp:
        f["sparten"] = sp
    b, zw, ab = _beitrag(text)
    if b is not None:
        f["beitrag"] = b
        f["zahlweise"] = zw or zahlweise(text)
        f["jahresbeitrag"] = jahresbeitrag(b, f["zahlweise"])
    if ab:
        f["gueltig_ab"] = ab
    beginn = (_datum_nach(text, r"versicherungsbeginn:?" + _KEIN_BEREICH, 30)
              or _datum_nach(text, r"\bbeginn:", 10)
              or _datum_nach(text, r"vertragsbeginn:?" + _KEIN_BEREICH, 30))
    if beginn:
        f["beginn"] = beginn
    ablauf = (_datum_nach(text, r"versicherungsablauf:?", 20) or _datum_nach(text, r"vertragsablauf:?", 20)
              or _datum_nach(text, r"ablauftermins? zum", 10) or _datum_nach(text, r"ablauf der beitragszahlungsdauer", 10))
    if ablauf:
        f["ablauf"] = ablauf
    # „Hauptfälligkeit: 01.01.“, „Hauptfälligkeit: jeweils zum 01.01.“, „Hauptfälligkeit ist der 1.1.“
    hf = re.search(r"hauptf[äa]lligkeit:?\s*(?:ist\s+)?(?:jeweils\s+)?(?:(?:der|zum|am)\s+)?(\d{1,2})\.\s?(\d{1,2})\.?",
                   text, re.IGNORECASE)
    if hf and 1 <= int(hf.group(1)) <= 31 and 1 <= int(hf.group(2)) <= 12:
        f["hauptfaelligkeit"] = f"{int(hf.group(2)):02d}-{int(hf.group(1)):02d}"
    ende = (_datum_nach(text, r"storniert zum", 5) or _datum_nach(text, r"(?:vertrag|versicherung) endet (?:am|zum)", 5)
            or _datum_nach(text, r"gek[üu]ndigt zum", 5) or _datum_nach(text, r"aufgehoben zum", 5))
    if ende:
        f["ende"] = ende
    if re.search(r"(?:versicherung|vertrag) ist (?:seit [^\n]{0,25})?beitragsfrei|wurde (?:zum [\d.]{8,10} )?"
                 r"beitragsfrei gestellt", text, re.IGNORECASE):
        f["status"] = "beitragsfrei"
    kz = kennzeichen(kopf + "\n" + text[:3000])
    if kz:
        f["objekt"] = kz[0]
    if namen:
        p = personen(text, namen)
        if p:
            f["personen"] = p
    vp = versicherte(text, namen)
    if vp:
        f["versicherte"] = vp
    vn = versicherungsnehmer(text, namen)
    if vn:
        f["versicherungsnehmer"] = vn
    werte = _werte(text)
    if werte:
        f["werte"] = werte
    fonds = _fonds(text)
    if fonds:
        f["fonds"] = fonds
    bs = _bausteine(text)
    if bs:
        f["bausteine"] = bs
    vergleich = _betrag_nach(text, r"vergleichsbeitrag von", 10)
    if vergleich is not None and f.get("jahresbeitrag") and f["jahresbeitrag"] > vergleich + 0.5:
        f["sonderkuendigung"] = {"grund": f"Beitrag {f['jahresbeitrag']:.2f} € liegt über dem Vergleichsbeitrag "
                                          f"{vergleich:.2f} € (Beitragserhöhung)", "monate": 1,
                                 "vergleichsbeitrag": vergleich}
    elif re.search(r"au(?:ß|ss)erordentliche[sn]? k[üu]ndigungsrecht|sonderk[üu]ndigungsrecht", text, re.IGNORECASE) and \
            re.search(r"erh[öo]h", text, re.IGNORECASE):
        f["sonderkuendigung"] = {"grund": "Der Versicherer nennt ein Sonderkündigungsrecht wegen Beitragserhöhung.",
                                 "monate": 2 if "kranken" in " ".join(sp) else 1}
    wf = re.search(r"wohnfl[äa]che:?\s*(\d{2,4})\s*(?:qm|m²|m2)", text, re.IGNORECASE)
    if wf:
        f["wohnflaeche"] = int(wf.group(1))
    sb = re.search(r"(?:mit|selbstbeteiligung(?: je versicherungsfall)?:?)\s*(\d{2,5})\s*(?:euro|eur|€)\s*"
                   r"(?:selbstbeteiligung)?", text, re.IGNORECASE)
    if sb:
        f["sb"] = int(sb.group(1))
    elif re.search(r"selbstbeteiligung je ?versicherungsfall\s+keine", text, re.IGNORECASE):
        f["sb"] = 0
    vs = _betrag_nach(text, r"(?:pauschale )?versicherungssumme(?: von)?", 60) or _betrag_nach(text, r"deckungssumme:?", 10)
    if vs is None:
        m = re.search(r"versicherungssumme[^\n]{0,80}?(\d{1,3}(?:\.\d{3})+)\s*(?:eur|euro|€)", text, re.IGNORECASE)
        vs = zahl(m.group(1)) if m else None
    if vs:
        f["summe"] = vs
    if re.search(r"versicherungsnehmer:?\s*[^\n]{0,60}(gmbh|\bag\b|kg\b|e\.v\.)", text, re.IGNORECASE) and \
            re.search(r"direktversicherung|altersversorgung|\bbav\b", text, re.IGNORECASE):
        f["arbeitgeber"] = True
    from . import tarife as _tarife  # noqa: PLC0415 – tarife nutzt dieses Modul

    tf = _tarife.lesen(text)
    if tf:
        f["tarife"] = tf
    return f


# ---------------------------------------------------------------- Übersichten (mehrere Verträge, z. B. My AXA)

_AXA_KOPF = re.compile(
    r"^(krankenversicherung|kfz-versicherung[^\n]*|rechtsschutz-versicherung|boxflex|rund ums haus|"
    r"unfall-versicherung(?: mit beitrags-r[üu]ckgew[äa]hr)?|einzelkapital-versicherung|bausparen|"
    r"[a-zäöü -]*versicherung)\s*$", re.IGNORECASE)


_JUNK = re.compile(r"^(axa konzern|axa\.de|.*\baxa\.de\b|\d+\s*/\s*\d*\s*(axa\.de)?$|\d+$|einzug|f[äa]lligkeit|beitrag|"
                   r"zahlungsweise|aktive versicherungen|archivierte|meine versicherungen|versicherungs[üu]bersicht)",
                   re.IGNORECASE)
_WERT = re.compile(r"\d,\d{2} euro|^[\dX]{6,}|versicherungsbeginn|vertragsablauf|^[\d.]+$|^(monatlich|j[äa]hrlich|"
                   r"halbj[äa]hrlich|viertelj[äa]hrlich)$", re.IGNORECASE)


def _axa_uebersicht(text: str, namen: dict[str, str] | None) -> list[dict[str, Any]]:
    """„My AXA Versicherungsübersicht“ (PDF aus der App bzw. dem Kundenportal) – beide Layouts."""
    zeilen = [z.strip() for z in text.split("\n")]
    starts = [i for i, z in enumerate(zeilen) if re.match(r"versicherungsnummer", z, re.IGNORECASE)]
    archiv_ab = next((i for i, z in enumerate(zeilen) if re.match(r"archivierte versicherungen", z, re.IGNORECASE)),
                     len(zeilen))
    # „Versicherungsnehmer:in Max Muster / Geburtsdatum …“ im Kopf gilt für alle Verträge der Übersicht
    vn = versicherungsnehmer(text, namen)
    koepfe: list[tuple[int, list[str]]] = []
    for i in starts:
        kopf_zeilen: list[str] = []
        k = i - 1
        anfang = i
        while k >= 0 and len(kopf_zeilen) < 3:
            v = zeilen[k]
            if not v or _JUNK.match(v):
                if kopf_zeilen:
                    break
                k -= 1
                continue
            if _WERT.search(v):
                break
            kopf_zeilen.insert(0, v)
            anfang = k
            k -= 1
        koepfe.append((anfang, kopf_zeilen))
    aus: list[dict[str, Any]] = []
    for n, i in enumerate(starts):
        ende = koepfe[n + 1][0] if n + 1 < len(starts) else len(zeilen)
        block = "\n".join(zeilen[i:ende])
        kopf_zeilen = koepfe[n][1]
        nr = re.search(r"versicherungsnummer[\s\S]{0,80}?\b([\dX]{7,14})\b", block, re.IGNORECASE)
        if not nr:
            continue
        kopf = " ".join(kopf_zeilen)
        f: dict[str, Any] = {"nummer": nr.group(1), "produkt": kopf_zeilen[0] if kopf_zeilen else "", "kopf": kopf}
        # „Kfz-Haftpflichtversicherung | Schutzbrief | Vollkasko“ – was der Vertrag umfasst
        umfang = [u.strip() for z in kopf_zeilen[1:] for u in z.split("|") if u.strip()]
        if umfang:
            f["umfang"] = umfang
        sp = _sparten_axa(kopf)
        if sp:
            f["sparten"] = sp
        rest = block[nr.end():]
        daten = [d for d in (datum(f"{m.group(1)}.{m.group(2)}.{m.group(3)}") for m in DATUM_RE.finditer(rest)) if d]
        if daten:
            f["beginn"] = daten[0]
        if len(daten) >= 2:
            f["ablauf"] = daten[1]
        b = re.search(_BETRAG + r"\s*euro", block, re.IGNORECASE)
        if b:
            f["beitrag"] = zahl(b.group(1))
            zw = zahlweise(block[b.end():])
            if f["beitrag"] == 0:
                f["status"] = "beitragsfrei"
                f["zahlweise"] = None
                f["jahresbeitrag"] = 0.0
            else:
                f["zahlweise"] = zw
                f["jahresbeitrag"] = jahresbeitrag(f["beitrag"], zw) if zw else None
        kz = kennzeichen(kopf.replace("/", " / ") + " ")
        if not kz:
            m = re.search(r"/\s*([A-ZÄÖÜ]{1,3})[- ]([A-Z]{1,2}) ?(\d{1,4})([EH])?", kopf)
            if m:
                kz = [f"{m.group(1)}-{m.group(2)} {m.group(3)}{m.group(4) or ''}"]
        if kz:
            f["objekt"] = kz[0]
        if "bhw" in kopf.lower() or re.search(r"\bbhw\b", block[:200], re.IGNORECASE):
            f["versicherer"] = "BHW Bausparkasse"
        if i > archiv_ab:
            f["status"] = "beendet"
        if vn:
            f["versicherungsnehmer"] = dict(vn)
        aus.append(f)
    return aus


def _sparten_axa(kopf: str) -> list[str]:
    k = kopf.lower()
    if "beitrags-r" in k or "beitragsr" in k:
        return ["unfall_br"]
    if k.startswith("kfz"):
        return ["kfz"]
    if "einzelkapital" in k or "lebensversicherung" in k:
        return ["kapitalleben"]
    if "bausparen" in k:
        return ["bausparen"]
    if "krankenversicherung" in k and "|" not in k:
        return ["kranken_zusatz"]
    sp = sparten(kopf)
    return sp


# ---------------------------------------------------------------- Hauptfunktion

def beleg_lesen(dok: dict[str, Any], namen: dict[str, str] | None = None) -> dict[str, Any]:
    """Ein Dokument lesen. ``dok`` = {id, titel, datum, text, korrespondent, typ}."""
    roh = str(dok.get("text") or "")
    text = normalisieren(roh)
    titel = str(dok.get("titel") or "")
    art = dokument_art(titel, text)
    vers = versicherer(text, dok.get("korrespondent"))
    beleg: dict[str, Any] = {"art": art, "datum": dok.get("datum"), "versicherer": vers, "vertraege": [],
                             "hinweise": []}
    if art == "bankauszug":
        # Abbuchungen nennen Versicherer und Nummern, sind aber kein Vertragsdokument – sie zeigen, was abgebucht wird
        beleg.update(kontoauszug_lesen(roh, titel))
        return beleg
    if art == "angebot":
        beleg["bestand"] = bool(_ANGEBOT_BESTAND.search(text))
    if art == "uebersicht" and re.search(r"axa", text[:400] + titel, re.IGNORECASE):
        for f in _axa_uebersicht(text, namen):
            f.setdefault("versicherer", "AXA")
            f["quelle_art"] = "uebersicht"
            beleg["vertraege"].append(f)
        return beleg

    anker = nummern(text)
    if not anker:
        f = abschnitt_lesen(text, titel, namen)
        if f.get("sparten") or f.get("werte") or f.get("beitrag") is not None:
            aus_titel = nummern(titel)
            f["nummer"] = aus_titel[0][1] if aus_titel else ""
            f["versicherer"] = vers
            beleg["vertraege"].append(f)
        _bedingungen(beleg, text)
        return beleg

    abschnitte_ = abschnitte(text, anker)
    reihenfolge = list(abschnitte_)
    for key in reihenfolge:
        a = abschnitte_[key]
        f = abschnitt_lesen(a["text"], titel if len(reihenfolge) == 1 else "", namen)
        f["nummer"] = a["nummer"]
        f["versicherer"] = versicherer(a["text"], None) or vers
        produkt = _produkt(a["text"], f.get("sparten"))
        if produkt:
            f["produkt"] = produkt
        beleg["vertraege"].append(f)
    # Verträge ohne verwertbare Angaben weglassen (z. B. nur in einer Fußzeile erwähnt)
    beleg["vertraege"] = [f for f in beleg["vertraege"] if _verwertbar(f)] or beleg["vertraege"][:1]
    _bedingungen(beleg, text)
    return beleg


def _bedingungen(beleg: dict[str, Any], text: str) -> None:
    """Enthält das Dokument ein Bedingungswerk (z. B. die AKB im Antrag)? Dann dessen Kapitel merken."""
    from . import tarife as _tarife  # noqa: PLC0415

    bed = _tarife.bedingungen(text)
    if bed:
        beleg["bedingungen"] = bed


def abschnitte(text: str, anker: list[tuple[int, str]] | None = None) -> dict[str, dict[str, Any]]:
    """Text (normalisiert) je Vertragsnummer: {Nummer vergleichbar: {"nummer", "text"}} in Reihenfolge.

    Gleiche Nummer = gleicher Vertrag (Text wird zusammengelegt), Lesefehler der Texterkennung werden zur häufigsten
    Form gelegt, der Text vor der ersten Nummer (Briefkopf, Anschreiben) gehört zur ersten.
    """
    anker = nummern(text) if anker is None else anker
    if not anker:
        return {}
    teile: dict[str, dict[str, Any]] = {}
    reihenfolge: list[str] = []

    def zeilenanfang(pos: int) -> int:
        return text.rfind("\n", 0, pos) + 1

    for idx, (pos, nr) in enumerate(anker):
        # Abschnitte beginnen am Anfang der Zeile mit der Nummer („Leistungsübersicht der CLIP … Nr.: …“)
        bis = zeilenanfang(anker[idx + 1][0]) if idx + 1 < len(anker) else len(text)
        # etwas Text vor der Nummer gehört dazu (Überschrift, „Kfz-Versicherung Nr. …“)
        von = max(0, zeilenanfang(pos) - 120) if idx == 0 else zeilenanfang(pos)
        bis = max(bis, von)
        key = nummer_norm(nr)
        if key not in teile:
            teile[key] = {"nummer": nr, "text": ""}
            reihenfolge.append(key)
        teile[key]["text"] += "\n" + text[von:bis]
    # OCR-Varianten derselben Nummer (z. B. 56007654321 / 68007654321) zur häufigsten legen
    haeufig: dict[str, int] = {}
    for _pos, nr in anker:
        haeufig[nummer_norm(nr)] = haeufig.get(nummer_norm(nr), 0) + 1
    for key in sorted(reihenfolge, key=lambda k: haeufig.get(k, 0)):
        ziel = next((k for k in sorted(reihenfolge, key=lambda k: -haeufig.get(k, 0))
                     if k != key and haeufig.get(k, 0) >= haeufig.get(key, 0) and _aehnlich(k, key)
                     and not geschwister(teile[k]["nummer"], teile[key]["nummer"])), None)
        if ziel and key in teile and ziel in teile:
            teile[ziel]["text"] += "\n" + teile.pop(key)["text"]
            reihenfolge.remove(key)
    # Text vor der ersten Nummer (Briefkopf, Anschreiben) → zur ersten Nummer
    if anker[0][0] > 0 and reihenfolge:
        teile[reihenfolge[0]]["text"] = text[: anker[0][0]] + teile[reihenfolge[0]]["text"]
    return {k: teile[k] for k in reihenfolge}


# Ziffern, die die Texterkennung typischerweise verwechselt (5↔6, 6↔8, 3↔8, 0↔8, 1↔7 …)
_OCR_PAARE = {frozenset(p) for p in ("08", "06", "09", "38", "39", "56", "58", "68", "69", "89", "17", "14", "27", "35")}


def _aehnlich(a: str, b: str) -> bool:
    """Gleich lang, höchstens zwei abweichende Ziffern – und nur typische Verwechslungen der Texterkennung."""
    if len(a) != len(b) or len(a) < 8:
        return False
    diff = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    return 0 < len(diff) <= 2 and all(frozenset((x, y)) in _OCR_PAARE for x, y in diff)


def geschwister(a: str, b: str) -> bool:
    """„4711000 001“ und „4711000 003“: gleicher Stamm, eigene Endung – zwei Verträge, kein Lesefehler."""
    ta = re.split(r"[ ./-]", str(a or "").strip())
    tb = re.split(r"[ ./-]", str(b or "").strip())
    return len(ta) > 1 and len(tb) > 1 and ta[:-1] == tb[:-1] and ta[-1] != tb[-1]


def _verwertbar(f: dict[str, Any]) -> bool:
    return bool(f.get("beitrag") is not None or f.get("werte") or f.get("teile") or f.get("fonds")
                or f.get("ende") or f.get("beginn") or f.get("objekt"))


_SACH_UND_PERSON = {"haftpflicht", "tierhalter", "hausrat", "wohngebaeude", "glas", "internet", "unfall",
                    "rechtsschutz", "kranken_zusatz", "zahnzusatz", "pflege", "auslandsreise", "reise"}
_PRODUKTE = (
    (re.compile(r"\bboxflex\b", re.IGNORECASE), "BOXflex", _SACH_UND_PERSON),
    (re.compile(r"indexgarant", re.IGNORECASE), "SV Direktversicherung IndexGarant", {"bav", "rente_privat"}),
    (re.compile(r"bav strategie plus", re.IGNORECASE), "bAV Strategie plus", {"bav"}),
    (re.compile(r"\bclip\b", re.IGNORECASE), "CLIP (fondsgebundene Lebensversicherung)", {"kapitalleben"}),
    (re.compile(r"mobil komfort", re.IGNORECASE), "mobil komfort", {"kfz"}),
)


def _produkt(text: str, sparten: list[str] | None = None) -> str | None:
    """Produktname im Abschnitt – nur, wenn er zur Sparte passt (BOXflex ist keine Kfz-Versicherung)."""
    for muster, name, passend in _PRODUKTE:
        if muster.search(str(text or "")) and (not sparten or set(sparten) & passend):
            return name
    return None


_NICHT_RELEVANT = re.compile(
    r"lohnabrechnung|lohnsteuerbescheinigung|meldebescheinigung|arbeitsunf[äa]hig|\brezept\b|bedienungsanleitung|"
    r"glasfaser|stromversorger|gasversorger|mobilfunk|kreditkarte|bestellbest[äa]tigung|lieferschein|carwow|"
    r"einspeisung|zahnarzt|arztbrief|befund|insolvenz|streitverk[üu]ndung|aeoi|facta|fatca|selbstauskunft",
    re.IGNORECASE)
_ARTEN_RELEVANT = {"uebersicht", "beitragsrechnung", "nachtrag", "police", "renteninfo", "anpassung", "kuendigung",
                   "kontoauszug", "steuer"}


def relevant(beleg: dict[str, Any], titel: str = "", text: str = "") -> bool:
    """Gehört das Dokument zu Versicherungen/Vorsorge/Sparen? Lohnzettel, Rechnungen u. Ä. nicht."""
    if not beleg.get("vertraege"):
        return False
    if beleg.get("art") == "uebersicht":
        return True
    kopf = (titel or "") + "\n" + str(text or "")[:600]
    if _NICHT_RELEVANT.search(kopf):
        return False
    punkte = 0
    if beleg.get("versicherer"):
        punkte += 3
    if beleg.get("art") in _ARTEN_RELEVANT or (beleg.get("art") == "angebot" and beleg.get("versicherer")):
        punkte += 2
    for f in beleg["vertraege"]:
        if f.get("nummer"):
            punkte += 1
        if f.get("beitrag") is not None or f.get("werte") or f.get("teile") or f.get("fonds"):
            punkte += 2
            break
    return punkte >= 5
