"""Abbuchungen aus Kontoauszügen und dem Finanzguru-Export den Verträgen zuordnen (ohne Home Assistant).

Zugeordnet wird über die Vertragsnummer im Verwendungszweck. Nennt eine Buchung zwei Nummern – etwa nach einer
Umstellung „neue Nummer (bisher: alte Nummer)“ –, zählt die als „bisher“ markierte nicht, und bei Vorgänger und
Nachfolger bekommt der neueste die Zahlung. Steht gar keine Nummer im Text, zählt der Versicherer im Empfänger mit dem
Betrag eines Beitrags – aber nur, wenn genau ein Vertrag passt (``wie: "betrag"``).

Bei doppelten Verträgen (gleiches Fahrzeug bzw. gleiche Haushalts-Sparte) zeigt das, ob der ältere noch abgebucht
wird: Wurde er zu einem Termin, an dem er fällig gewesen wäre, nicht mehr abgebucht, der neuere aber schon, gilt er
„laut Kontoauszug“ als beendet. Eigene Angaben gehen vor. Wie lange ein Vertrag schon nicht mehr bezahlt wurde und
was daraus folgt, beurteilt ``zahlungen.py``.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from . import wissen
from .auslesen import nummer_norm

INTERVALL_MONATE = {"monatlich": 1, "vierteljährlich": 3, "halbjährlich": 6, "jährlich": 12}
TOLERANZ_TAGE = 20  # so weit darf eine Abbuchung vor oder nach dem Fälligkeitstermin liegen


def _tag(iso: str) -> datetime.date:
    return datetime.date.fromisoformat(str(iso)[:10])


def _plus_monate(d: datetime.date, monate: int) -> datetime.date:
    m = d.month - 1 + monate
    j = d.year + m // 12
    m = m % 12 + 1
    letzter = (datetime.date(j + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(j, m, min(d.day, letzter))


def _schluessel(v: dict[str, Any]) -> list[str]:
    """Vergleichsformen der Vertragsnummer(n): normalisiert und mit Prüfziffer-Anhang („1234567890-5“)."""
    aus: set[str] = set()
    for roh in [v.get("nummer"), *(v.get("nummern") or [])]:
        if not roh:
            continue
        aus.add(nummer_norm(roh))
        aus.add(re.sub(r"[^0-9A-Z]", "", str(roh).upper()).lstrip("0"))
    return sorted(k for k in aus if len(k) >= 7)


def _muster(k: str) -> re.Pattern[str]:
    # führende Nullen und einzelne Leer-/Punktzeichen dazwischen erlaubt, keine Ziffer davor oder danach
    return re.compile(r"(?<!\d)0*" + r"[ .]?".join(re.escape(c) for c in k) + r"(?!\d)", re.IGNORECASE)


# „(bisher: 0945…)“, „alte Vertragsnummer 0945…“: diese Nummer ist die abgelöste
_ALT_WORT = re.compile(r"(?:^|[^a-zäöüß])(?:bisher|bish\.|alte?|vormals|früher|frueher|ehemals|ehem\.|vorher)"
                       r"[\W_]{0,3}(?:vertrags?(?:nummer|nr\.?)?|nummer|nr\.?)?[\W_]{0,3}$", re.IGNORECASE)
_LANGE_NUMMER = re.compile(r"\d[\d .\-/]{5,}\d")
# Allgemeine Wörter in Versicherernamen – zum Wiedererkennen im Empfänger zählen nur die eigenen
_ALLGEMEIN = {"versicherung", "versicherungen", "lebensversicherung", "krankenversicherung", "sachversicherung",
              "allgemeine", "deutsche", "der", "die", "und", "gmbh", "vvag", "kgaa", "ag", "se", "a.g."}


def _nur_als_alte_nummer(muster: list[re.Pattern[str]], text: str) -> bool:
    """Steht die Nummer nur als abgelöste im Text („… 97300512345 (bisher: 012345678)“)?"""
    funde = [m for p in muster for m in p.finditer(text)]
    return bool(funde) and all(_ALT_WORT.search(text[max(0, m.start() - 24):m.start()]) for m in funde)


def _versicherer_woerter(v: dict[str, Any]) -> list[str]:
    woerter = re.findall(r"[a-zäöüß0-9]+", str(v.get("versicherer") or "").lower())
    return [w for w in woerter if len(w) >= 3 and w not in _ALLGEMEIN]


def _betraege(v: dict[str, Any]) -> list[float]:
    """Beträge je Zahlung, die zum Vertrag passen (aktueller und frühere Beiträge)."""
    aus = [v.get("beitrag")] + [p.get("beitrag") for p in v.get("verlauf") or []]
    return sorted({round(float(b), 2) for b in aus if isinstance(b, (int, float)) and b > 0})


def _ueber_betrag(vertraege: list[dict[str, Any]], ab: dict[str, Any]) -> dict[str, Any] | None:
    """Abbuchung ohne Vertragsnummer im Text: Versicherer im Empfänger und Betrag eines Beitrags – nur bei genau einem
    passenden Vertrag. Steht eine andere lange Nummer im Text, gehört sie vermutlich zu einem anderen Vertrag."""
    text = f"{ab.get('empfaenger') or ''} {ab.get('zweck') or ''}"
    if _LANGE_NUMMER.search(text) or ab.get("betrag") is None:
        return None
    klein = text.lower()
    betrag = abs(float(ab["betrag"]))
    passend = []
    for v in vertraege:
        woerter = _versicherer_woerter(v)
        if not woerter or not any(re.search(rf"(?<![a-zäöüß]){re.escape(w)}(?![a-zäöüß])", klein) for w in woerter):
            continue
        if v.get("beginn") and str(ab.get("datum") or "") < str(v["beginn"])[:10]:
            continue
        if any(abs(betrag - b) <= max(0.02, b * 0.005) for b in _betraege(v)):
            passend.append(v)
    return passend[0] if len(passend) == 1 else None


def konto_aus_titel(titel: str | None) -> str | None:
    """Kontonummer aus dem Dateinamen eines Auszugs („1234567_2026_Nr.001_Kontoauszug_vom_….pdf“)."""
    m = re.match(r"(\d{5,12})_\d{4}_Nr\.\d+_Kontoauszug", str(titel or ""), re.IGNORECASE)
    return m.group(1) if m else None


def zeitraeume_zusammenlegen(zeitraeume: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Abgedeckte Zeiträume der Auszüge (überlappende und lückenlos anschließende zusammengelegt)."""
    liste = sorted((z["von"], z["bis"]) for z in zeitraeume if z.get("von") and z.get("bis") and z["von"] <= z["bis"])
    aus: list[list[str]] = []
    for von, bis in liste:
        if aus and _tag(von) <= _tag(aus[-1][1]) + datetime.timedelta(days=3):
            aus[-1][1] = max(aus[-1][1], bis)
        else:
            aus.append([von, bis])
    return [(a, b) for a, b in aus]


def _abgedeckt(von: datetime.date, bis: datetime.date, zeitraeume: list[tuple[str, str]]) -> bool:
    return any(_tag(a) <= von and bis <= _tag(b) for a, b in zeitraeume)


def zuordnen(vertraege: list[dict[str, Any]], auszuege: list[dict[str, Any]]) -> dict[str, Any]:
    """Abbuchungen an die Verträge hängen (``v["abbuchungen"]``) und doppelte Verträge damit prüfen."""
    # Nur Auszüge der Konten, von denen Verträge abgebucht werden – ein Jahresauszug des Tagesgeldkontos sagt
    # nichts darüber, was vom Girokonto abgebucht wurde
    konten = {a.get("konto") for a in auszuege if a.get("abbuchungen") and a.get("konto")}
    zeitraeume = zeitraeume_zusammenlegen([a.get("zeitraum") or {} for a in auszuege
                                           if a.get("abbuchungen") or (a.get("konto") and a.get("konto") in konten)])
    gesehen: set[tuple] = set()
    abbuchungen = []
    for a in auszuege:
        for ab in a.get("abbuchungen") or []:
            # derselbe Auszug kann in Paperless und in Synology Drive liegen
            k = (ab.get("datum"), ab.get("betrag"), str(ab.get("zweck") or "")[:40])
            if k not in gesehen:
                gesehen.add(k)
                abbuchungen.append(ab)
    muster = {v["id"]: [_muster(k) for k in _schluessel(v)] for v in vertraege}
    zugeordnet = 0
    ueber_betrag = 0
    ohne: list[dict[str, Any]] = []  # zu keinem Vertrag (für „Zahlungen ohne Vertrag“ in zahlungen.py)
    for ab in abbuchungen:
        text = f"{ab.get('empfaenger') or ''} {ab.get('zweck') or ''}"
        treffer = [v for v in vertraege if any(m.search(text) for m in muster[v["id"]])]
        if len(treffer) > 1:
            # Umstellung auf eine neue Nummer: „97300512345 (bisher: 012345678)“ – die abgelöste zählt nicht
            neu = [v for v in treffer if not _nur_als_alte_nummer(muster[v["id"]], text)]
            if len(neu) == 1:
                treffer = neu
        if len(treffer) > 1:
            # Vorgänger und Nachfolger im selben Text: der neueste der Kette bekommt die Zahlung
            ids = {v["id"] for v in treffer}
            juengste = [v for v in treffer if v.get("nachfolger") not in ids]
            if len(juengste) == 1:
                treffer = juengste
        wie = None
        if not treffer:
            ziel = _ueber_betrag(vertraege, ab)
            if ziel is not None:
                treffer, wie = [ziel], "betrag"
            else:
                ohne.append(ab)
        if len(treffer) == 1:
            liste = treffer[0].setdefault("abbuchungen", [])
            # dieselbe Abbuchung aus PDF-Auszug und Finanzguru-Export nur einmal (Buchungstage können abweichen)
            if any(a.get("betrag") == ab.get("betrag") and abs((_tag(a["datum"]) - _tag(ab["datum"])).days) <= 4
                   for a in liste):
                continue
            eintrag = {"datum": ab["datum"], "betrag": ab.get("betrag")}
            if wie:
                eintrag["wie"] = wie
                ueber_betrag += 1
            liste.append(eintrag)
            zugeordnet += 1
    for v in vertraege:
        if v.get("abbuchungen"):
            v["abbuchungen"].sort(key=lambda a: a["datum"])
    if zeitraeume:
        _doppelte_pruefen(vertraege, zeitraeume)
    return {"auszuege": len(auszuege), "von": zeitraeume[0][0] if zeitraeume else None,
            "bis": zeitraeume[-1][1] if zeitraeume else None, "zeitraeume": zeitraeume,
            "abbuchungen": len(abbuchungen), "zugeordnet": zugeordnet, "ueber_betrag": ueber_betrag,
            "_ohne": ohne}


# ---------------------------------------------------------------- doppelte Verträge

def _deckung(v: dict[str, Any]) -> set[str]:
    teile = {{"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(t, t) for t in (v.get("teile") or {})}
    return (set(v.get("sparten") or []) | teile) & wissen.HAUSHALT_SPARTEN


def _gleiche_art(a: dict[str, Any], b: dict[str, Any]) -> bool:
    sa, sb = a.get("sparten") or [], b.get("sparten") or []
    if sa[:1] == ["kfz"] or sb[:1] == ["kfz"]:
        oa = re.sub(r"\s+", " ", str(a.get("objekt") or "")).upper()
        return sa[:1] == sb[:1] == ["kfz"] and bool(oa) and oa == re.sub(r"\s+", " ", str(b.get("objekt") or "")).upper()
    return bool(_deckung(a) & _deckung(b))


def _anfang(v: dict[str, Any]) -> str:
    return str(v.get("beginn") or min((d.get("datum") or "9999" for d in v.get("dokumente") or []), default="9999"))


def _termine(v: dict[str, Any], von: datetime.date, bis: datetime.date) -> list[datetime.date] | None:
    """Fälligkeitstermine zwischen ``von`` und ``bis`` (Hauptfälligkeit bzw. Beginn + Zahlweise); None = unbekannt."""
    monate = INTERVALL_MONATE.get(v.get("zahlweise") or "")
    hf = v.get("hauptfaelligkeit") or (str(v.get("beginn"))[5:10] if v.get("beginn") else None)
    if not monate or not hf or not re.fullmatch(r"\d{2}-\d{2}", hf):
        return None
    try:
        d = datetime.date(von.year - 1, int(hf[:2]), int(hf[3:5]))
    except ValueError:
        return None
    beginn = _tag(v["beginn"]) if v.get("beginn") else None
    aus = []
    while d <= bis:
        if d >= von and (beginn is None or d >= beginn):
            aus.append(d)
        d = _plus_monate(d, monate)
    return aus


def _faelliger_termin(alt: dict[str, Any], ab: datetime.date, zeitraeume: list[tuple[str, str]]) -> str | None:
    """Erster Termin ab ``ab``, an dem ``alt`` fällig gewesen wäre und dessen Umfeld die Auszüge ganz abdecken."""
    tol = datetime.timedelta(days=TOLERANZ_TAGE)
    ende = max(_tag(b) for _a, b in zeitraeume)
    termine = _termine(alt, ab - tol, ende)
    if termine is not None:
        return next((d.isoformat() for d in termine if _abgedeckt(d - tol, d + tol, zeitraeume)), None)
    # ohne Termin: ein ganzer Zahlungsabstand (unbekannt: ein Jahr) nach dem Start des neuen Vertrags
    d = _plus_monate(ab, INTERVALL_MONATE.get(alt.get("zahlweise") or "") or 12)
    return d.isoformat() if _abgedeckt(ab, d + tol, zeitraeume) else None


def _vergleichen(alt: dict[str, Any], neu: dict[str, Any], zeitraeume: list[tuple[str, str]]) -> dict[str, Any] | None:
    """Was sagen die Auszüge zu ``alt`` (älter) und ``neu``? None, wenn sie nichts dazu sagen."""
    tol = datetime.timedelta(days=TOLERANZ_TAGE)
    von, bis = _tag(zeitraeume[0][0]), _tag(zeitraeume[-1][1])
    alt_ab, neu_ab = alt.get("abbuchungen") or [], neu.get("abbuchungen") or []
    v: dict[str, Any] = {"neu": neu["id"], "von": zeitraeume[0][0], "bis": zeitraeume[-1][1],
                         "letzte": alt_ab[-1]["datum"] if alt_ab else None}
    if neu_ab:
        erst = _tag(neu_ab[0]["datum"])
        # anderer Versicherer: nur mit früherer Abbuchung des alten im selben Konto vergleichbar
        if alt.get("versicherer") != neu.get("versicherer") and not alt_ab:
            return None
        danach = [a for a in alt_ab if _tag(a["datum"]) >= erst - tol]
        v["erst_neu"] = erst.isoformat()
        if danach:
            v.update(ergebnis="beide", letzte=danach[-1]["datum"])
        else:
            termin = _faelliger_termin(alt, erst, zeitraeume)
            v.update(ergebnis="beendet" if termin else "offen", termin=termin)
        return v
    # nur der ältere wird abgebucht – nach dem Beginn des neuen
    seit = _tag(neu["beginn"]) - tol if neu.get("beginn") else von
    if not [a for a in alt_ab if _tag(a["datum"]) >= seit]:
        return None
    termine = _termine(neu, von, bis + datetime.timedelta(days=400)) or []
    abgedeckt = [d for d in termine if _abgedeckt(d - tol, d + tol, zeitraeume)]
    spaeter = [d for d in termine if d > bis]
    termin = (abgedeckt or spaeter or [None])[0]
    v.update(ergebnis="nur_alt", termin=termin.isoformat() if termin else None, faellig_abgedeckt=bool(abgedeckt))
    return v


def _doppelte_pruefen(vertraege: list[dict[str, Any]], zeitraeume: list[tuple[str, str]]) -> None:
    """Älteren von zwei doppelten Verträgen: läuft er laut Kontoauszug noch? Ergebnis in ``v["konto_vergleich"]``."""
    laufend = sorted((v for v in vertraege if v.get("status") == "aktiv" and v.get("quelle") == "dokumente"
                      and not v.get("ausgeblendet")), key=_anfang)
    for i, alt in enumerate(laufend):
        for neu in laufend[i + 1:]:
            if not _gleiche_art(alt, neu) or _anfang(neu) <= _anfang(alt):
                continue
            vergleich = _vergleichen(alt, neu, zeitraeume)
            if not vergleich:
                continue
            alt["konto_vergleich"] = vergleich
            # eine eigene Angabe zum Status geht vor
            if vergleich["ergebnis"] == "beendet" and "status" not in (alt.get("eingabe") or {}):
                alt["status"] = "beendet"
                if not alt.get("nachfolger") and not neu.get("vorgaenger"):
                    alt["nachfolger"], neu["vorgaenger"] = neu["id"], alt["id"]
            break


def _de(iso: str | None) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) == 10 else "–"


def hinweise(vertraege: list[dict[str, Any]]) -> None:
    """Texte zum Vergleich (erst nach dem Benennen der Verträge, damit die Namen stimmen)."""
    namen = {v["id"]: v.get("name") or "" for v in vertraege}
    for v in vertraege:
        k = v.get("konto_vergleich")
        if not k:
            continue
        neu = namen.get(k["neu"], "")
        alt = v.get("name") or "der ältere Vertrag"
        if k["ergebnis"] == "beendet" and v.get("status") == "beendet":
            v["hinweis_status"] = (f"Laut Kontoauszügen nicht mehr abgebucht: fällig gewesen um den {_de(k['termin'])}"
                                   + (f", zuletzt abgebucht am {_de(k['letzte'])}" if k.get("letzte") else "")
                                   + f". Abgebucht wird nur noch „{neu}“.")
        elif k["ergebnis"] == "beide":
            v["abbuchung_hinweis"] = (f"Laut Kontoauszug werden beide abgebucht – „{alt}“ zuletzt am "
                                      f"{_de(k['letzte'])}, „{neu}“ seit {_de(k['erst_neu'])}.")
        elif k["ergebnis"] == "nur_alt":
            text = (f"Laut Kontoauszug wird „{alt}“ noch abgebucht (zuletzt am {_de(k['letzte'])}). „{neu}“ "
                    f"erscheint in den Auszügen ({_de(k['von'])} bis {_de(k['bis'])}) nicht")
            if k.get("faellig_abgedeckt"):
                text += (f", obwohl er um den {_de(k['termin'])} fällig gewesen wäre – läuft er wirklich, oder wird er "
                         "von einem anderen Konto bezahlt?")
            elif k.get("termin"):
                text += f" – sein Termin ({_de(k['termin'])[:6]}) liegt außerhalb der Auszüge."
            else:
                text += "."
            v["abbuchung_hinweis"] = text
        elif k["ergebnis"] == "offen":
            v["abbuchung_hinweis"] = (f"In den Kontoauszügen bis {_de(k['bis'])} wird nur „{neu}“ abgebucht "
                                      f"(seit {_de(k['erst_neu'])}). Ob „{alt}“ noch läuft, zeigt sich erst mit "
                                      "Auszügen über seinen nächsten Fälligkeitstermin.")
