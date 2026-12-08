"""Tarife lesen (ohne Home Assistant): welche Tarife ein Vertrag hat, was sie versichern – und der Originalwortlaut.

Beim Lesen eines Dokuments entstehen kurze Fakten je Tarif (``lesen``): Name, Sparte, „Was ist versichert?“ in
wenigen Sätzen, versicherte Gefahren, Bausteine und Merkmale (versichert / nicht versichert), Leistungsgrenzen,
Selbstbeteiligung und Vertragsgrundlagen. Gespeichert werden nur diese Fakten.

Den vollständigen Originalwortlaut liefert ``originaltext`` erst auf Abruf (Karte, Dienst ``tarif_text``): den
Abschnitt aus Police, Nachtrag oder Beitragsanpassung, die beigefügte Leistungsübersicht und – wenn ein Dokument wie
der Antrag sie enthält – das passende Kapitel der Bedingungen (``bedingungen``, z. B. AKB „A.2 Kaskoversicherung“).

Erkannte Aufbauten (alles mit erfundenen Beispielen in ``tests/test_tarife.py``):
- Sachversicherungen (z. B. AXA BOXflex): je Sparte „Wohngebäudeversicherung / Wann beginnt Ihr Vertrag? / Was ist
  versichert? / … / Welchen Versicherungsschutz haben Sie gewählt? / Übersicht / X versichert … / Selbstbeteiligung /
  Ihre Vertragsgrundlagen“, die Leistungsübersicht („Wohngebäude BOXflex / Was ist versichert? / …“) und die
  Beitragsrechnung („Wohngebäudeversicherung / Wohngebäude BOXflex / Baustein … / Versicherte Gefahren: …“).
- Kfz: unter „Welchen Versicherungsschutz haben Sie gewählt?“ je Versicherungsart ein Kopf („Kfz-Haftpflicht-
  versicherung mobil komfort“) mit Leistung und Beitrag.
- Kranken: Tariftabelle („Tarif/ Tagegeld/ …“) und „Kurzerläuterung zu den oben genannten Tarifen“.
- sonst: Zeilen „Tarif: …“.
"""

from __future__ import annotations

import re
from typing import Any

from . import auslesen

# ---------------------------------------------------------------- Zeilen ohne Seitenränder

_MUELL = [re.compile(m, re.IGNORECASE) for m in (
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?:/\d+){0,3}/?$",  # Seitenkennung
    r"^[0-9A-Z]{8,20}(?:/\d+){1,3}/?$",  # Seitenkennung „67469B16128152/3/6/“
    r"^\*[A-Z0-9 ]{5,}\*$",  # Barcode als Text
    r"^vom \d{1,2}\.\d{1,2}\.\d{2,4},? seite \d+$",  # „vom 01.02.2025, Seite 7“
    r"^(?:versicherungs|vertrags)-?\s?(?:nr|nummer)\.?:?\s*[\dA-Z][\dA-Z ./-]{4,}$",  # Kopf jeder Seite
    r"^(?:[äa]nderungs)?nachtrag(?: nr\.?)? ?\d{1,3}$",
    r"^[a-zäöü]{2,6} (?:lebens|kranken)?versicherung (?:ag|aktiengesellschaft)$",  # „AXA Versicherung AG“
    r"^seite \d+(?: von \d+)?$",
)]
# Fußzeilen mit Sitz, Registergericht, Vorstand und Bankverbindung des Versicherers
_FUSS = re.compile(r"colonia-?\s?al{1,2}ee|handelsregister|aufsichtsrat|versicherungsteuer-?\s?nr|ust\.?-?\s?ident|"
                   r"^sitz der ges|^bankverbindung|\biban\b.{0,40}\bbic\b|\bbic:?\s+[A-Z]{6}[A-Z0-9]{2,5}\b|"
                   r"^vorsitzende[rn]? des|postanschrift", re.IGNORECASE)


_SEITENKOPF = re.compile(r"^(?:versicherungs|vertrags)-?\s?(?:nr|nummer)|^vom \d{1,2}\.\d{1,2}\.\d{2,4},? seite",
                         re.IGNORECASE)
_DOKUMENTART = re.compile(r"^(?:versicherungsschein|beitragsrechnung|[äa]nderungsnachtrag|nachtrag(?: nr\.?)?(?: \d+)?)$",
                          re.IGNORECASE)


def zeilen(text: str) -> list[str]:
    """Zeilen des Textes ohne Seitenkopf, Seitenkennung und Fußzeilen des Versicherers."""
    roh = auslesen.normalisieren(text).split("\n")
    aus: list[str] = []
    vorstand = False
    for z in roh:
        s = z.strip()
        if not s:
            continue
        if any(m.match(s) for m in _MUELL):
            # „Versicherungsschein“ bzw. „Beitragsrechnung“ direkt über der Nummer ist Teil des Seitenkopfs
            if _SEITENKOPF.match(s) and aus and _DOKUMENTART.match(aus[-1]):
                aus.pop()
            continue
        if _FUSS.search(s):
            vorstand = bool(re.search(r"aufsichtsrat|vorstand", s, re.IGNORECASE))
            continue
        # Fortsetzung der Vorstandsliste („Dr. A. Muster, B. Beispiel“) – Zeilen mit Ziffern gehören nicht dazu
        if vorstand and len(s) < 120 and not re.search(r"\d", s) and (
                re.search(r"\bDr\.?\s[A-ZÄÖÜ]", s) or len(re.findall(r", [A-ZÄÖÜ]", s)) >= 2):
            continue
        vorstand = False
        aus.append(s)
    return aus


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-zäöüß]", "", str(s or "").lower())


# ---------------------------------------------------------------- Sachversicherungen (Sparten-Abschnitte)

_WANN = re.compile(r"^wann beginnt ihr vertrag\??$", re.IGNORECASE)
_WAS = re.compile(r"^was ist versichert\??$", re.IGNORECASE)
_GEWAEHLT = re.compile(r"^welchen versicherungsschutz haben sie gew[äa]hlt\??$", re.IGNORECASE)
_KOPF_SPARTE = re.compile(r"^[A-ZÄÖÜ][\wäöüß./&+ -]{2,55}(?:versicherung|schutz)$")
_VERSICHERT = re.compile(r"^(.+?)\s+(nicht\s+)?versichert$", re.IGNORECASE)
_BAUSTEIN = re.compile(r"^baustein\s*", re.IGNORECASE)
_GEFAHREN = re.compile(r"versicherungsschutz besteht gegen sch[äa]den durch (.+?)(?:\.|$)", re.IGNORECASE)
_GRUNDLAGEN = re.compile(r"^ihre vertragsgrundlagen$", re.IGNORECASE)
_RISIKO = re.compile(r"^risikoangaben", re.IGNORECASE)
_SB = re.compile(r"selbstbeteiligung(?: je versicherungsfall)?:?\s+(keine|[\d.]+(?:,\d{2})?\s*(?:eur|euro|€))",
                 re.IGNORECASE)
_STEUER = re.compile(r"^die versicherungsteuer|^beitrag\s|^gesamtbeitrag", re.IGNORECASE)


def _sparte(kopf: str) -> str | None:
    sp = auslesen.sparten(kopf)
    return sp[0] if sp else None


def _sach_abschnitte(z: list[str]) -> list[tuple[int, int, str]]:
    """(Anfang, Ende, Kopf) je Sparte: Kopfzeile, dahinter „Wann beginnt Ihr Vertrag?“ – bis zum Ende der
    Vertragsgrundlagen (letzter Spiegelstrich) bzw. zum nächsten Abschnitt."""
    starts = [i for i, s in enumerate(z) if _KOPF_SPARTE.match(s) and len(s) <= 60
              and any(_WANN.match(x) for x in z[i + 1:i + 3])]
    aus = []
    for n, i in enumerate(starts):
        grenze = starts[n + 1] if n + 1 < len(starts) else len(z)
        ende = grenze
        g = next((k for k in range(i, grenze) if _GRUNDLAGEN.match(z[k])), None)
        if g is not None:
            # nach den Vertragsgrundlagen: Einleitung und Spiegelstriche, dann ist der Abschnitt zu Ende
            letzte, liste = g, False
            for k in range(g + 1, min(grenze, g + 40)):
                if z[k].startswith("- "):
                    liste, letzte = True, k
                elif liste:
                    if not z[k][:1].islower():  # umbrochener Spiegelstrich geht klein weiter
                        break
                    letzte = k
                elif k - g <= 4:
                    letzte = k
                else:
                    break
            ende = min(grenze, letzte + 1)
        aus.append((i, ende, z[i]))
    return aus


def _merkmale(z: list[str], von: int, bis: int) -> list[tuple[str, bool]]:
    aus = []
    for s in z[von:bis]:
        m = _VERSICHERT.match(s)
        if not m or len(s) > 90 or re.search(r"[.:;]$|\d,\d{2}", m.group(1)):
            continue
        name = _BAUSTEIN.sub("Baustein ", m.group(1)).strip()
        aus.append((name, not m.group(2)))
    return aus


def _gefahren(satz: str) -> list[str]:
    """„Feuer (Brand, Blitzschlag), Leitungswasser und Sturm/Hagel“ → einzelne Gefahren (Klammern bleiben ganz)."""
    teile, tiefe, aktuell = [], 0, ""
    for ch in satz:
        tiefe += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and tiefe == 0:
            teile.append(aktuell)
            aktuell = ""
        else:
            aktuell += ch
    teile.append(aktuell)
    aus: list[str] = []
    for t in teile:
        # „… und Sturm/Hagel“ außerhalb von Klammern trennen
        stuecke = re.split(r"\s+und\s+(?![^()]*\))", t.strip())
        aus.extend(s.strip(" .") for s in stuecke if s.strip(" ."))
    return aus


def _sach(z: list[str]) -> tuple[list[dict[str, Any]], list[tuple[int, int, str]]]:
    abschnitte = _sach_abschnitte(z)
    tarife: list[dict[str, Any]] = []
    for von, bis, kopf in abschnitte:
        sparte = _sparte(kopf)
        t: dict[str, Any] = {"schluessel": sparte or "name:" + _norm(kopf), "sparte": sparte, "teil": sparte,
                             "kopf": kopf, "abschnitt": True}
        block = z[von:bis]
        was = next((k for k, s in enumerate(block) if _WAS.match(s)), None)
        gew = next((k for k, s in enumerate(block) if _GEWAEHLT.match(s)), len(block))
        if was is not None:
            ende = next((k for k in range(was + 1, len(block)) if _RISIKO.match(block[k]) or _GEWAEHLT.match(block[k])),
                        gew)
            text = fliesstext(block[was + 1:ende])
            g = _GEFAHREN.search(text)
            if g:
                t["gefahren"] = _gefahren(g.group(1))
                text = text.replace(g.group(0), "").strip()
            text = re.sub(r"\s*Die Einzelheiten sind in den Versicherungsbedingungen[^.]*\.", "", text).strip()
            if text:
                t["versichert"] = _kuerzen(text, 600)
        merkmale = _merkmale(block, gew, len(block))
        haupt = [m for m in merkmale if not m[0].startswith("Baustein")]
        if len(haupt) == 1:
            t["name"] = haupt[0][0]
            merkmale = [m for m in merkmale if m is not haupt[0]]
        else:
            t["name"] = kopf
        if merkmale:
            t["merkmale"] = [[n, v] for n, v in merkmale]
        sb = _SB.search(" ".join(block[gew:]))
        if sb:
            t["sb"] = sb.group(1)
        grundlagen = [s[2:].strip() for s in block if s.startswith("- ") and re.search(r"bedingung|klausel", s,
                                                                                      re.IGNORECASE)]
        if grundlagen:
            t["grundlagen"] = grundlagen
        t["zeichen"] = sum(len(s) + 1 for s in block)
        tarife.append(t)
    # Beitragsrechnung: „Wohngebäudeversicherung / Versicherungsort … / Wohngebäude BOXflex / Baustein … /
    # Versicherte Gefahren: …“ bis „Die Versicherungsteuer …“ – Namen und Gefahren, auch ohne Abschnitt im Dokument
    belegt = [(a, b) for a, b, _k in abschnitte]
    verbraucht = -1
    for i, s in enumerate(z):
        if i <= verbraucht or not (_KOPF_SPARTE.match(s) and len(s) <= 60) or any(a <= i < b for a, b in belegt):
            continue
        folge: list[str] = []
        ende = None
        for k in range(i + 1, min(len(z), i + 16)):
            x = z[k]
            if _STEUER.match(x):
                ende = k
                break
            if _WANN.match(x) or (_KOPF_SPARTE.match(x) and len(x) <= 60 and x != s):
                break
            folge.append(x)
        if ende is None:
            continue
        gef = next((k for k, x in enumerate(folge) if re.match(r"versicherte gefahren", x, re.IGNORECASE)), len(folge))
        namen = [x for x in folge[:gef] if not re.match(r"versicherungsort|baustein|\d{5} ", x, re.IGNORECASE)
                 and len(x) <= 60 and not re.search(r"\d,\d{2}|\d{2}\.\d{2}\.\d{4}", x) and not _DOKUMENTART.match(x)]
        bausteine = [x for x in folge[:gef] if _BAUSTEIN.match(x)]
        if not namen and not bausteine:
            continue
        verbraucht = ende
        sparte = _sparte(s)
        t: dict[str, Any] = {"schluessel": sparte or "name:" + _norm(s), "sparte": sparte, "teil": sparte, "kopf": s}
        gefahren_zeilen = []
        for k, x in enumerate(folge[gef:]):
            if k and (":" in x or re.match(r"gleitender|erl[äa]uterung|neuwert|summe|beitrag", x, re.IGNORECASE)):
                break  # nächste Angabe der Rechnung
            gefahren_zeilen.append(x)
        satz = re.sub(r"^versicherte gefahren:?\s*", "", " ".join(gefahren_zeilen), flags=re.IGNORECASE)
        if satz:
            t["gefahren"] = _gefahren(satz)
        t["name"] = namen[0] if len(namen) == 1 else s
        merkmale = [[x, True] for x in namen if len(namen) > 1] + [[_BAUSTEIN.sub("Baustein ", x).strip(), True]
                                                                     for x in bausteine]
        if merkmale:
            t["merkmale"] = merkmale
        t["zeichen"] = sum(len(x) + 1 for x in [s, *folge])
        tarife.append(t)
    return tarife, abschnitte


# ---------------------------------------------------------------- Kfz

_KFZ_KOPF = re.compile(
    r"^(kfz-haftpflichtversicherung|(?:teil|voll)?kaskoversicherung|(?:kfz-)?schutzbrief|fahrerschutz\w*|"
    r"kfz-unfallversicherung|auslandsschadenschutz|rabattschutz)\b[^\d]{0,40}$", re.IGNORECASE)
_KFZ_ENDE = re.compile(r"^(?:sondereinstufung|bemerkungen|ihre vertragsgrundlagen|merkmale zur beitrags|"
                       r"nichtzahlung|fahrzeugverwendung|wie lange l[äa]uft|was hat sich ge[äa]ndert|"
                       r"ihre zahlungsmodalit|gesamtbeitrag|[üu]bersicht kfz|ver[äa]u(?:ss|ß)erung|widerrufsrecht)",
                       re.IGNORECASE)
_KFZ_TEIL = (("haftpflicht", "kfz_haftpflicht"), ("kasko", "kfz_kasko"), ("schutzbrief", "kfz_schutzbrief"),
             ("fahrerschutz", "kfz_fahrerschutz"), ("unfall", "kfz_unfall"), ("auslandsschaden", "kfz_ausland"),
             ("rabattschutz", "kfz_rabattschutz"))
_BETRAG_ENDE = re.compile(r"\s+(-?\d{1,3}(?:\.\d{3})*,\d{2})\s*(?:eur|euro|€)$", re.IGNORECASE)


def _kfz_teil(name: str) -> str:
    n = name.lower()
    return next((t for k, t in _KFZ_TEIL if k in n), "kfz_" + _norm(name)[:20])


def _kfz_bloecke(z: list[str]) -> list[tuple[int, int]]:
    """(Anfang, Ende) je Versicherungsart unter „Welchen Versicherungsschutz haben Sie gewählt?“."""
    aus = []
    for g, s in enumerate(z):
        if not _GEWAEHLT.match(s) or (g + 1 < len(z) and re.match(r"^[üu]bersicht$", z[g + 1], re.IGNORECASE)):
            continue
        ende = next((k for k in range(g + 1, min(len(z), g + 80)) if _KFZ_ENDE.match(z[k])), min(len(z), g + 80))
        koepfe = [k for k in range(g + 1, ende) if _KFZ_KOPF.match(z[k])]
        for n, k in enumerate(koepfe):
            aus.append((k, koepfe[n + 1] if n + 1 < len(koepfe) else ende))
    return aus


def _kfz(z: list[str]) -> list[dict[str, Any]]:
    tarife = []
    grundlagen = [s for s in z if re.match(r"allgemeine bedingungen f[üu]r die kfz-versicherung", s, re.IGNORECASE)]
    for von, bis in _kfz_bloecke(z):
        name = z[von]
        t: dict[str, Any] = {"name": name, "sparte": "kfz", "teil": _kfz_teil(name), "abschnitt": True}
        t["schluessel"] = t["teil"]
        zeilen_ = list(z[von + 1:bis])
        leistung: list[str] = []
        for s in zeilen_:
            b = _BETRAG_ENDE.search(s)
            if b:
                t["beitrag"] = auslesen.zahl(b.group(1))
                s = s[:b.start()].strip()
            if not s:
                continue
            if leistung and leistung[-1].endswith(","):
                leistung[-1] += " " + s
            elif re.match(r"^f[üu]r sch[äa]den", s, re.IGNORECASE) and "versichert" not in t:
                t["versichert"] = s
            else:
                leistung.append(s)
        if leistung:
            t["leistungen"] = leistung
        sb = re.findall(r"(\d[\d.]*)\s*(?:euro|eur|€)\s*selbstbeteiligung", " ".join(leistung), re.IGNORECASE)
        if len(sb) == 1:  # Voll- und Teilkasko mit eigener Selbstbeteiligung: steht so in der Leistung
            t["sb"] = f"{sb[0]} Euro"
        arten = [a for a in ("Vollkasko", "Teilkasko") if re.search(a, " ".join(leistung), re.IGNORECASE)]
        if arten:
            t["merkmale"] = [[a, True] for a in arten]
        if grundlagen:
            t["grundlagen"] = grundlagen[:2]
        t["zeichen"] = sum(len(s) + 1 for s in z[von:bis])
        tarife.append(t)
    return tarife


# ---------------------------------------------------------------- Kranken (Tariftabelle, Kurzerläuterung)

_TABELLE_KOPF = re.compile(r"^tarif\s*/", re.IGNORECASE)
_TABELLE_ZEILE = re.compile(r"^([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9+-]*(?:\s*/\s*\d{1,3}|\s+[A-Za-zÄÖÜäöü][A-Za-zÄÖÜäöü0-9+-]*)"
                            r"{0,3})\s+(\d{1,3}(?:\.\d{3})*,\d{2}(?:\s+.*)?)$")
_ERLAEUTERUNG = re.compile(r"^kurzerl\S{0,3}uterung", re.IGNORECASE)
_ERL_KOPF = re.compile(r"^(.{2,40}?),\s*vertrags\S{0,6}nd\S{0,4}ge\b(.*)$", re.IGNORECASE)
_ERL_ENDE = re.compile(r"^\(.{2,40}\)$|^sondervereinbarungen|^wichtig zu wissen|^[äa]nderungsgr|"
                       r"^informationen zur beitrags", re.IGNORECASE)


def _passt(tarif_name: str, kurz: str, tolerant: bool = False) -> bool:
    """„DENT Premium“ ↔ „DENT Premium“, „GEPV/60“ ↔ „GEPV“, auch angeschnitten („…mium“) – tolerant mit einem
    Lesefehler der Texterkennung im Stück („…hium“)."""
    a, b = _norm(tarif_name), _norm(kurz)
    if len(b) < 3:
        return False
    if a == b or a.startswith(b) or (len(b) >= 4 and a.endswith(b)):
        return True
    if not tolerant or len(b) < 4 or len(b) > len(a):
        return False
    return any(sum(x != y for x, y in zip(stueck, b, strict=True)) <= 1 for stueck in (a[:len(b)], a[-len(b):]))


def _erlaeuterung(name: str, erl: list[tuple[str, str]], vergeben: set[int]) -> int | None:
    for tolerant in (False, True):
        for i, (n, _t) in enumerate(erl):
            if i not in vergeben and _passt(name, n, tolerant):
                return i
    return None


def _tabellen_zeilen(z: list[str]) -> list[dict[str, Any]]:
    """Zeilen der Tariftabellen („Tarif/ Tagegeld/ Monatsbeitrag …“): Name, Zeile, Leistung und Beitrag."""
    zeilen_: list[dict[str, Any]] = []
    for i, s in enumerate(z):
        if not _TABELLE_KOPF.match(s):
            continue
        kopf = " ".join(z[i:i + 3]).lower()
        for x in z[i + 1:i + 25]:
            if re.match(r"^(?:monatsbeitrag|sondervereinbarungen|gesamt)", x, re.IGNORECASE):
                break
            m = _TABELLE_ZEILE.match(x)
            if not m or re.match(r"^(?:stufe|summe|versicherung)\b", m.group(1), re.IGNORECASE):
                continue
            name = re.sub(r"\s*/\s*", "/", m.group(1).strip())
            betraege = [auslesen.zahl(b) for b in re.findall(r"\d{1,3}(?:\.\d{3})*,\d{2}", m.group(2))]
            eintrag: dict[str, Any] = {"name": name, "zeile": x}
            if len(betraege) >= 3 and re.search(r"tagegeld|pflegegeld|summe", kopf):
                eintrag["leistungen"] = [f"Tagegeld/Pflegegeld/Summe: {_eur(betraege[0])} EUR"]
                eintrag["beitrag"] = betraege[2]
            zeilen_.append(eintrag)
    return zeilen_


def tabellen_namen(text: str) -> list[str]:
    """Namen der Tarife in den Tariftabellen eines Textstücks – z. B. im Nachtrag einer versicherten Person."""
    return list(dict.fromkeys(e["name"] for e in _tabellen_zeilen(zeilen(text))))


def _kranken(z: list[str]) -> list[dict[str, Any]]:
    zeilen_ = _tabellen_zeilen(z)
    erl: list[tuple[str, str]] = []
    start = next((i for i, s in enumerate(z) if _ERLAEUTERUNG.match(s)), None)
    if start is not None:
        aktuell: list[Any] | None = None
        for s in z[start + 1:]:
            m = _ERL_KOPF.match(s)
            if m:
                aktuell = [m.group(1).strip(), []]
                erl.append(aktuell)  # type: ignore[arg-type]
                continue
            if _ERL_ENDE.match(s):
                aktuell = None
                continue
            if aktuell is not None and re.search(r"[A-Za-zÄÖÜäöüß]{3,}", s):
                # Bruchstück der Nachbarspalte direkt unter dem Kopf („insbesondere wenn Sie“) gehört nicht dazu
                if not aktuell[1] and s[:1].islower() and len(s) <= 25 and not re.search(r"[.,;:]$", s):
                    continue
                aktuell[1].append(s)
        erl = [(n, fliesstext(t)) for n, t in erl]  # type: ignore[misc]
    tarife = []
    vergeben: set[int] = set()
    zuordnung: dict[int, int] = {}
    for k, e in enumerate(zeilen_):
        i = _erlaeuterung(e["name"], erl, vergeben)
        if i is not None:
            vergeben.add(i)
            zuordnung[k] = i
    # je ein Tarif und eine Erläuterung übrig: gehören zusammen (Name von der Texterkennung zerstört)
    ohne = [k for k in range(len(zeilen_)) if k not in zuordnung]
    frei = [i for i in range(len(erl)) if i not in vergeben]
    if len(ohne) == 1 and len(frei) == 1:
        zuordnung[ohne[0]] = frei[0]
        vergeben.add(frei[0])
    for k, e in enumerate(zeilen_):
        text = erl[zuordnung[k]][1] if k in zuordnung else ""
        sparte = _sparte(e["name"] + " " + text)
        t = {"name": e["name"], "sparte": sparte, "teil": sparte, "abschnitt": True,
             "schluessel": "name:" + _norm(e["name"]), "zeichen": len(e["zeile"]) + len(text)}
        if text:
            t["versichert"] = _kuerzen(text, 600)
        for k in ("leistungen", "beitrag"):
            if e.get(k) is not None:
                t[k] = e[k]
        tarife.append(t)
    # Erläuterung ohne Tabellenzeile (Texterkennung hat die Tabelle verschluckt)
    for i, (n, text) in enumerate(erl):
        if i not in vergeben and len(n) >= 3 and re.search(r"[A-Z]{3}", n):
            sparte = _sparte(n + " " + text)
            tarife.append({"name": n, "sparte": sparte, "teil": sparte, "abschnitt": True,
                           "schluessel": "name:" + _norm(n), "versichert": _kuerzen(text, 600), "zeichen": len(text)})
    # gleiche Sparte nur einmal → Sparte als Schlüssel (passt zu den Beitragsteilen des Vertrags)
    for t in tarife:
        if t["sparte"] and sum(1 for x in tarife if x["sparte"] == t["sparte"]) == 1:
            t["schluessel"] = t["sparte"]
    return tarife


# ---------------------------------------------------------------- allgemein: „Tarif: …“

_TARIF_ZEILE = re.compile(r"^(?:tarif|tarifbezeichnung|tarifname)\s*:\s*(\S.{0,50})$", re.IGNORECASE)


def _allgemein(z: list[str]) -> list[dict[str, Any]]:
    aus = []
    for s in z:
        m = _TARIF_ZEILE.match(s)
        name = re.split(r",\s+|;|\s{2,}", m.group(1).strip())[0].strip() if m else ""
        if m and len(name) >= 2 and not re.fullmatch(r"normal|standard", name, re.IGNORECASE):
            aus.append({"name": name, "schluessel": "name:" + _norm(name), "abschnitt": True, "zeichen": len(s)})
    return aus


# ---------------------------------------------------------------- Hauptfunktion: Fakten

_FELDER = ("name", "sparte", "teil", "versichert", "gefahren", "merkmale", "leistungen", "sb", "grundlagen",
           "beitrag", "abschnitt", "zeichen", "kopf")


def lesen(text: str) -> list[dict[str, Any]]:
    """Tarife eines Vertragsabschnitts als kurze Fakten (ohne Originaltext)."""
    z = zeilen(text)
    sach, _abschnitte = _sach(z)
    tarife = sach + _kfz(z) + _kranken(z)
    if not tarife:
        tarife = _allgemein(z)
    zusammen: dict[str, dict[str, Any]] = {}
    for t in tarife:
        alt = zusammen.get(t["schluessel"])
        if alt is None:
            zusammen[t["schluessel"]] = t
            continue
        # gleicher Tarif zweimal im Dokument (Beitragsrechnung und Abschnitt): der Abschnitt gewinnt, Lücken füllt der
        # andere
        haupt, neben = (t, alt) if t.get("abschnitt") and not alt.get("abschnitt") else (alt, t)
        for k in _FELDER:
            if haupt.get(k) in (None, "", [], {}) and neben.get(k) not in (None, "", [], {}):
                haupt[k] = neben[k]
        haupt["zeichen"] = (alt.get("zeichen") or 0) + (t.get("zeichen") or 0)
        zusammen[t["schluessel"]] = haupt
    aus = []
    for k, t in zusammen.items():
        eintrag = {f: t[f] for f in _FELDER if t.get(f) not in (None, "", [], {})}
        eintrag["schluessel"] = k
        aus.append(eintrag)
    return aus


# ---------------------------------------------------------------- Bedingungen im Dokument (z. B. AKB im Antrag)

_KAPITEL = re.compile(r"^([A-H])\.(\d{1,2})\s+([A-ZÄÖÜ][^\n]{3,110})$")
_HAUPTKAPITEL = re.compile(r"^[B-H](?:\.\d{1,2})?\s+[A-ZÄÖÜ][a-zäöüß]")
_BED_TITEL = re.compile(r"allgemeine (?:versicherungs)?bedingungen f[üu]r die (?:kfz-versicherung|kraftfahrt)"
                        r"[^\n]{0,60}", re.IGNORECASE)


def _prosa(z: list[str], i: int) -> int:
    """Wie viel Fließtext folgt bis zum nächsten Kapitel? (Im Inhaltsverzeichnis folgt gleich das nächste.)"""
    n = 0
    for s in z[i + 1:i + 40]:
        if _KAPITEL.match(s):
            break
        if len(s) >= 60 and not re.match(r"^[A-H](?:\.\d{1,2})+\s", s) and len(re.findall(r"\b[a-zäöüß]{3,}\b", s)) >= 5:
            n += 1
    return n


def _kapitel_stellen(z: list[str]) -> dict[str, tuple[int, int, str]]:
    """Kapitel „A.2 Kaskoversicherung …“ → (Anfang, Ende, Titel) im Fließtext (nicht im Inhaltsverzeichnis)."""
    kandidaten: dict[str, list[int]] = {}
    for i, s in enumerate(z):
        m = _KAPITEL.match(s)
        if m:
            kandidaten.setdefault(f"{m.group(1)}.{m.group(2)}", []).append(i)
    gewaehlt: dict[str, int] = {}
    for nr, stellen in kandidaten.items():
        # erste Stelle mit Fließtext dahinter (vorher: Inhaltsverzeichnis; danach: Kopfzeilen der Seiten)
        beste = next((i for i in stellen if _prosa(z, i) >= 5), None)
        if beste is not None:
            gewaehlt[nr] = beste
    starts = sorted(gewaehlt.values())
    aus = {}
    for nr, i in gewaehlt.items():
        ende = next((k for k in starts if k > i), min(len(z), i + 800))
        # Hauptkapitel „B Beginn des Vertrags …“ bzw. „B.1 …“ beendet das letzte Kapitel davor
        ende = next((k for k in range(i + 1, ende) if len(z[k]) <= 100 and _HAUPTKAPITEL.match(z[k])
                     and not z[k].startswith(nr[0] + ".")), ende)
        block = z[i + 1:ende]
        # zweispaltig durcheinander gelesen: dann stehen Unterpunkte anderer Kapitel mitten drin
        fremd = sum(1 for s in block if re.match(r"^[A-H]\.\d{1,2}\.", s) and not s.startswith(nr + "."))
        if fremd > 3:
            continue
        aus[nr] = (i, ende, _KAPITEL.match(z[i]).group(3))  # type: ignore[union-attr]
    return aus


def bedingungen(text: str) -> dict[str, Any] | None:
    """Bedingungswerk im Dokument (bisher: AKB) mit seinen Kapiteln je Versicherungsart – kurze Fakten."""
    z = zeilen(text)
    kapitel = []
    for nr, (_i, _e, titel) in sorted(_kapitel_stellen(z).items()):
        teil = next((t for k, t in _KFZ_TEIL if k in titel.lower()), None) if nr.startswith("A.") else None
        kapitel.append({"nr": nr, "titel": titel[:90], **({"teil": teil} if teil else {})})
    if sum(1 for k in kapitel if k.get("teil")) < 2:
        return None
    titel = next((m.group(0).strip() for s in z for m in [_BED_TITEL.search(s)] if m), "Bedingungen")
    return {"titel": titel[:120], "kapitel": kapitel}


# ---------------------------------------------------------------- Originaltext auf Abruf

_UEBERSCHRIFTEN = re.compile(
    r"^(?:[üu]bersicht|selbstbeteiligung|ihre vertragsgrundlagen|risikoangaben zu ihrem versicherungsschutz|"
    r"bemerkungen|sondereinstufung|versicherte gefahren:?|kurzerl\S{0,3}uterung.*|[A-H](?:\.\d{1,2})+\s+\S.*)$",
    re.IGNORECASE)
_LUE_ENDE = re.compile(r"^(?:verletzung von anzeigepflichten|allgemeine hinweise|widerrufsbelehrung|"
                       r"informationen? (?:zum|zur|über) (?:datenschutz|ihre|den versicherer|das)|"
                       r"datenschutz(?:hinweise|information(?:en)?)?$|au(?:ß|ss)ergerichtliche|freundlich gr[üu](?:ß|ss)t|"
                       r"unterschriften|mitteilung nach|wichtige hinweise|anwendbares recht|angabe des rechts|"
                       r"vertragsinformation)", re.IGNORECASE)
# Überschrift einer beigefügten Leistungsübersicht („Leistungsübersicht Hausratversicherung“), nicht der Verweis darauf
_LUE_KOPF = re.compile(r"^leistungs[üu]bersicht\b(?!.*(?:entnehmen|beigef[üu]gt))(.{0,60})$", re.IGNORECASE)
_WERT_ENDE = re.compile(r"(?:eur|euro|€|%|versichert|monate?|tage?|jahre?)\.?$", re.IGNORECASE)
_EINHEIT = r"\d[\d.,]*(?:\s*(?:eur|euro|€|%|monate?n?|tage?n?|jahre?n?|stunden|wochen|qm|m²|kg)|-fach)(?!\w)"
_WERT_ZEILE = re.compile(
    r"^(?:(?:nicht\s+)?versichert|(?:versichert\s+)?(?:bis(?: zu)?|max\.?|maximal|ab dem|mind\.?|mindestens)\s+\S.{0,35}|"
    r"(?:versichert\s+)?" + _EINHEIT + r".{0,25}|versichert innerhalb .{1,30}|inklusive|unbegrenzt|"
    r"unbefristet,?|davon \S.{1,30}|bei sch[äa]den (?:über|ab) .{1,25})$", re.IGNORECASE)
_ZEILE_MIT_WERT = re.compile(
    r"^(.{4,}?)\s+((?:unbefristet,?\s+)?(?:versichert\s+)?(?:(?:bis(?: zu)?|max\.?|maximal|ab dem)\s+(?:" + _EINHEIT
    + r".{0,40}|zur .{1,30}|zum .{1,30})|innerhalb .{1,40})|" + _EINHEIT + r".{0,30})$", re.IGNORECASE)
_BINDEWORT = re.compile(r"(?:\b(?:des|der|dem|den|die|das|von|vom|an|am|auf|für|und|oder|mit|zu|zur|zum|im|in|bei|"
                        r"nach|über|unter|vor|aus|sowie|bzw\.?|inkl\.?|einschließlich|durch|gegen|ohne|als|"
                        r"ein|eine[mnrs]?|ihr|ihre[mnrs]?|sein|seine[mnrs]?|deren|dessen|jede[mnrs]?|alle[nr]?|wie|wenn|"
                        r"sofern|soweit|dass|ob|diese[mnrs]?|welche[mnrs]?|innerhalb|außerhalb|während|wegen|infolge|zwischen)|[/(])$",
                        re.IGNORECASE)
_ZWISCHENKOPF = re.compile(r"^(?:wenn .{3,60}\.\.\..*|.{3,40} \.\.\. .{3,80}|sonstige (?:leistungen|einschl[üu]sse).*|"
                           r"zus[äa]tzliche einschl[üu]sse|h[öo]here entsch[äa]digungsgrenzen|wartezeit|vorsorgeschutz)$",
                           re.IGNORECASE)


_TRENNER = "\x1f"  # trennt in aufbereiteten Tabellenzeilen die Bezeichnung vom Wert
_KOPF_SCHWACH = re.compile(r"^(?:versicherungssumme|geltungsbereich)$", re.IGNORECASE)  # auch Rest einer Zeile möglich
# Anfang einer Zeile, die nur Fortsetzung sein kann („und Chipkarten …“, „in der … entsteht“)
_FORTSETZUNG = re.compile(r"(?:und|oder|sowie|bzw\.?|in|im|an|am|auf|aus|bei|mit|nach|von|vom|zu|zur|zum|der|die|das|"
                          r"des|dem|den|für|gegen|ohne|durch|sofern|soweit|wenn|deren|dessen)\s")
_KLEIN = re.compile(r"\s(?!und\b)[a-zäöüß]")  # kleingeschriebenes Wort (außer „und“) – kommt in Überschriften nicht vor
_OFFEN = re.compile(r"[A-Za-zäöüß]-$")  # Wort geht in der nächsten Zeile weiter („Leitungs-“)
# Bezeichnung mit Trennstrich, danach schon der Wert: „… bei Pflicht- versichert bei Schäden“
_GETRENNT = re.compile(r"^(.+?[A-Za-zäöüß]-)\s+((?:nicht\s+)?versichert\b.*|(?:bis(?: zu)?|max\.?|maximal)\s+\S.*|"
                       r"bei sch[äa]den\b.*|"
                       + _EINHEIT + r".*)$", re.IGNORECASE)


def _ist_kopf(s: str, naechste: str = "") -> bool:
    # kurze Zeile vor einer Frage („Baustein Premium“ / „Was ist versichert?“) – mit kleingeschriebenen Wörtern ist es
    # dagegen der Rest einer Tabellenzeile („Sachen durch Unfall des Fahrzeugs“)
    vor_frage = bool(_WAS.match(naechste) or (naechste.endswith("?") and naechste[:1].isupper())) and len(s) <= 70 \
        and not re.search(r"\d|[.,;:?]$", s) and not _KLEIN.search(s)
    return bool(_UEBERSCHRIFTEN.match(s) or _ZWISCHENKOPF.match(s) or _KOPF_SCHWACH.match(s) or _WAS.match(s)
                or (s.endswith("?") and len(s) <= 90 and s[:1].isupper()) or vor_frage or (_KOPF_SPARTE.match(s) and len(s) <= 60 and not _KLEIN.search(s)) or _KFZ_KOPF.match(s))


def _zeile(s: str) -> tuple[str, str] | None:
    """Bezeichnung und Wert einer Tabellenzeile mit eigenem Wert („Brand versichert“, „Umzugskosten bis 1.000 EUR“)."""
    if _TRENNER in s:
        x, w = s.split(_TRENNER, 1)
        return x, w
    v = _VERSICHERT.match(s)
    if v and len(s) <= 240 and not re.search(r"(?:[:;,]|[a-zäöüß]{4,}\.)$", v.group(1)):
        return v.group(1), ("nicht " if v.group(2) else "") + "versichert"
    w = _ZEILE_MIT_WERT.match(s)
    if w and not re.search(r"[.:;]$", w.group(1)) and not _OFFEN.search(w.group(2)):
        return w.group(1), w.group(2)
    return None


def _hat_wert(s: str) -> bool:
    return _zeile(s) is not None or bool(_WERT_ENDE.search(s))


def _schwach(s: str) -> bool:
    """„… Leitungen innerhalb des Hauses“: „innerhalb …“ kann Wert oder Teil der Bezeichnung sein."""
    zl = None if _TRENNER in s else _zeile(s)
    return bool(zl and (re.match(r"innerhalb\b", zl[1], re.IGNORECASE) or _BINDEWORT.search(zl[1])))


def _listenwert(z: list[str]) -> list[str]:
    """Ein einzelner Wert mitten in einer Aufzählung gilt für die ganze Aufzählung („Diebstahl … von / - A / - B /
    bis 800 EUR / - C“ oder „- B bis 800 EUR“) – er gehört zur Einleitung, nicht zum Punkt."""
    i = 1
    while i < len(z):
        davor = z[i - 1]
        if not z[i].startswith("- ") or davor.startswith("- ") or _WERT_ZEILE.match(davor) or _ist_kopf(davor) \
                or re.search(r"[.:;?!]$", davor) or _hat_wert(davor):
            i += 1
            continue
        j, werte, bis, im_punkt = i, [], i, False
        while j < len(z):
            x = z[j]
            if x.startswith("- "):
                bis, im_punkt = j + 1, True
                if _hat_wert(x):
                    werte.append(j)
            elif _WERT_ZEILE.match(x):
                werte.append(j)
                im_punkt = False
            elif im_punkt and (x[:1].islower() or re.search(r"[,(/-]$", z[j - 1])):
                bis = j + 1  # umbrochener Punkt
            else:
                break
            j += 1
        punkte = [k for k in range(i, bis) if z[k].startswith("- ")]
        werte = [k for k in werte if k < bis]
        if len(punkte) >= 2 and len(werte) == 1 and werte[0] < punkte[-1]:  # nicht beim letzten Punkt
            k = werte[0]
            if not z[k].startswith("- "):
                z[i - 1] = f"{davor}{_TRENNER}{z[k]}"
                del z[k]
                bis -= 1
            elif _zeile(z[k]):
                x, w = _zeile(z[k])
                z[i - 1], z[k] = f"{davor}{_TRENNER}{w}", x
        i = max(bis, i + 1)
    return z


def _tabelle(z: list[str], koepfe: frozenset[str] = frozenset()) -> list[str]:
    """Leistungsübersicht: Die Werte der zweiten Spalte („versichert“, „bis 10.000 EUR“) stehen beim Lesen oft vor,
    zwischen oder hinter den umbrochenen Zeilen der ersten. Zeilen wieder zusammensetzen – Ergebnis „Bezeichnung␟Wert“
    für Zeilen mit Wert, sonst die Zeile (Überschrift, Absatz, Punkt)."""
    z = _listenwert(list(z))
    aus: list[str] = []

    def wert(k: int) -> bool:  # reine Wertzeile („versichert“, „bis 500 EUR“, „max. 150 Tage“)
        return k < len(z) and _TRENNER not in z[k] and bool(_WERT_ZEILE.match(z[k]))

    def kopf(k: int) -> bool:
        return k < len(z) and _TRENNER not in z[k] and (
            _norm(z[k]) in koepfe or _ist_kopf(z[k], z[k + 1] if k + 1 < len(z) else ""))

    def frei(k: int) -> bool:  # Zeile ohne eigenen Wert, keine Überschrift, kein Punkt
        return k < len(z) and not wert(k) and not kopf(k) and not z[k].startswith("- ") and not _hat_wert(z[k])

    def neu(k: int) -> bool:  # folgt auf Zeile k ein Wert oder eine Aufzählung (dann ist k eine eigene Zeile)?
        return wert(k + 1) or (k + 1 < len(z) and z[k + 1].startswith("- "))

    def stark(k: int) -> bool:  # sichere Überschrift – gilt auch nach einer offenen Zeile
        x = z[k] if k < len(z) else ""
        return bool(x) and _TRENNER not in x and bool(
            _norm(x) in koepfe or _UEBERSCHRIFTEN.match(x) or _ZWISCHENKOPF.match(x) or _WAS.match(x)
            or (x.endswith("?") and x[:1].isupper()) or _KFZ_KOPF.match(x))

    def rest(k: int) -> bool:  # kann Zeile k der Rest einer offenen Bezeichnung sein?
        return k < len(z) and not wert(k) and not stark(k) and not z[k].startswith("- ") and not _hat_wert(z[k])

    def offen(x: str, weiter_: str) -> bool:  # Bezeichnung x ist sicher noch nicht zu Ende
        return bool((_OFFEN.search(x) and weiter_[:1].islower()) or _BINDEWORT.search(x) or x.count("(") > x.count(")"))

    def fertig_(x: str) -> bool:  # Zeile endet nicht mitten im Satz
        return not offen(x, "a") and not x.endswith(",")

    def mitte(k: int) -> bool:  # Zeile k mit Wert ist die mittlere von drei („… Tätigkeiten / eingetretene … bis 3.000 EUR /
        # und sonstigen Dritten“) – der Wert steht senkrecht in der Mitte der Bezeichnung
        n = z[k + 1] if k + 1 < len(z) else ""
        return bool(k < len(z) and _TRENNER not in z[k] and z[k][:1].islower() and _zeile(z[k]) and n
                    and _FORTSETZUNG.match(n) and fertig_(n) and rest(k + 1))

    i = 0
    while i < len(z):
        s = z[i]
        if kopf(i):
            aus.append(s)
            i += 1
            continue
        n1 = z[i + 1] if i + 1 < len(z) else ""
        # 1. Wort oder Satz geht in der nächsten Zeile weiter („… nach Feuer-, Ein- / bruch- … versichert“)
        if n1 and not wert(i) and not _hat_wert(s) and not wert(i + 1) and not n1.startswith("- ") \
                and not (stark(i + 1) if offen(s, n1) else kopf(i + 1)) \
                and (offen(s, n1) or s.endswith(",") or n1.startswith("(") or re.match(r"(?:und|oder|sowie|bzw\.?)\s", n1)
                     or mitte(i + 1)):
            z[i + 1] = fliesstext([s, n1])
            i += 1
            continue
        # 2. Wert schon in der Zeile, Bezeichnung (und Wert) gehen weiter: „… bei Pflicht- versichert bei Schäden /
        #    verletzung bis 2.000 EUR“
        g = _GETRENNT.match(s) if _TRENNER not in s else None
        if g and n1[:1].islower() and not wert(i + 1) and not kopf(i + 1):
            x2, w2 = _zeile(n1) or (n1, "")
            z[i + 1] = fliesstext([g.group(1), x2]) + _TRENNER + " ".join(t for t in (g.group(2), w2) if t)
            i += 1
            continue
        # 3. Wert vor der Zeile (die zweite Spalte steht höher)
        if wert(i) and i + 2 < len(z):
            if re.search(r"(?:,| -)$", s) and frei(i + 1) and wert(i + 2):  # „bis 150 EUR am Tag, / Hotel… / max. 150 Tage“
                z[i + 2] = f"{n1}{_TRENNER}{s} {z[i + 2]}"
                i += 2
                continue
            if not _WERT_ENDE.search(s) and not s.endswith(",") and frei(i + 1) and frei(i + 2) and len(z[i + 2]) <= 20:
                z[i + 2] = f"{n1}{_TRENNER}{fliesstext([s, z[i + 2]])}"  # „versichert innerhalb von Ge- / … / bäuden“
                i += 2
                continue
            nz = None if kopf(i + 1) else _zeile(n1)  # „ab dem 2. Tag - / Nutzungsausfall 3 EUR … bis max. / 2 Monaten“
            if re.search(r"(?:,| -)$", s) and nz and re.search(r"(?:[,-]|\bmax\.|\bbis)$", nz[1]) and wert(i + 2):
                z[i + 2] = f"{nz[0]}{_TRENNER}{s} {nz[1]} {z[i + 2]}"
                i += 2
                continue
        # 4. Zeile ohne Wert, Wert in der nächsten – die Bezeichnung geht evtl. danach noch weiter
        if not wert(i) and (not _hat_wert(s) or _schwach(s)) and not s.endswith(":") and wert(i + 1) \
                and not _OFFEN.search(n1) and not (n1.endswith(",") and wert(i + 3)):
            k = i + 2
            n2 = z[k] if k < len(z) else ""
            if not re.search(r"[.:]$", s) and not n2.endswith(":") and (
                    ((offen(s, n2) or s.endswith(",")) and rest(k))
                    or (frei(k) and (n2[:1].islower() or (not s.startswith("- ") and not neu(k))))):
                z[k] = f"{fliesstext([s, z[k]])}{_TRENNER}{n1}"
                i = k
                continue
            z[i + 1] = f"{s}{_TRENNER}{n1}"
            i += 1
            continue
        # 5. Zeile mit Wert – die Bezeichnung geht evtl. in der nächsten weiter („… durch versichert / Unfall des …“)
        zl = None if wert(i) else _zeile(s)
        if zl:
            x, w = zl
            if re.fullmatch(r"(?:EUR|Euro|€)", n1) and re.search(r"\d$", x):  # „… bis 12.000 versichert / EUR“
                z[i + 1] = f"{x} {n1}{_TRENNER}{w}"
                i += 1
                continue
            if (offen(x, n1) or x.endswith(",") or (_FORTSETZUNG.match(n1) and fertig_(n1))) and rest(i + 1) \
                    and not neu(i + 1):
                z[i + 1] = f"{fliesstext([x, n1])}{_TRENNER}{w}"
                i += 1
                continue
            nz = _zeile(n1) if n1 and not wert(i + 1) and not stark(i + 1) and not n1.startswith("- ") else None
            if nz and _TRENNER not in n1 and offen(x, n1) and (n1[:1].islower() or re.search(r"(?:,| -)$", w)):
                # „… Unbewohnbarkeit des ab dem 31. Tag - / eigenen Hauses max. 12 Monate“
                z[i + 1] = f"{fliesstext([x, nz[0]])}{_TRENNER}{w} {nz[1]}"
                i += 1
                continue
            aus.append(f"{x}{_TRENNER}{w}")
            i += 1
            continue
        aus.append(s)
        i += 1
    return aus


def fliesstext(zeilen_: list[str]) -> str:
    """Zeilen eines Absatzes zusammenfügen; Trennstriche am Zeilenende wieder schließen."""
    aus = ""
    for s in zeilen_:
        s = s.strip()
        if not s:
            continue
        if not aus:
            aus = s
        elif re.search(r"[A-Za-zäöüß]-$", aus) and not re.match(r"(?:und|oder|bzw\.?|sowie)\b", s):
            aus = aus[:-1] + s if s[:1].islower() else aus + s
        else:
            aus += " " + s
    return aus


def bloecke(zeilen_: list[str], tabelle: bool = False, koepfe: frozenset[str] = frozenset()) -> list[dict[str, str]]:
    """Zeilen → Blöcke für die Anzeige: Überschrift (h), Absatz (p), Punkt (li), versichert/nicht (ja/nein) und – in
    Tabellen – Leistung mit Grenze (wert). „koepfe“: bekannte Überschriften (Tarif- und Bausteinnamen, normalisiert)."""
    if tabelle:
        zeilen_ = _tabelle(zeilen_, koepfe)
    laengen = sorted(len(s) for s in zeilen_ if s)
    breite = max(50, laengen[int(len(laengen) * 0.95)] if laengen else 80)
    aus: list[dict[str, str]] = []
    puffer: list[str] = []
    art = "p"

    def fertig() -> None:
        nonlocal art
        if puffer:
            aus.append({"t": art, "x": fliesstext(puffer)})
            puffer.clear()
        art = "p"

    for i, s in enumerate(zeilen_):
        naechste = zeilen_[i + 1] if i + 1 < len(zeilen_) else ""
        if _TRENNER in s:  # aufbereitete Tabellenzeile
            fertig()
            x, w = (t.strip() for t in s.split(_TRENNER, 1))
            x = re.sub(r"^[-•·]\s+", "– ", x)
            if re.fullmatch(r"(?:nicht\s+)?versichert", w, re.IGNORECASE):
                aus.append({"t": "nein" if w.lower().startswith("nicht") else "ja", "x": x})
            else:
                aus.append({"t": "wert", "x": x, "w": re.sub(r"(^|, )versichert\s+", r"\1", w)})
            continue
        if tabelle and not puffer and len(s) <= 60 and s[:1].isupper() and not re.search(r"\d|[.,;:!?]$", s) \
                and not _BINDEWORT.search(s) and not naechste.startswith("- ") and (
                    _TRENNER in naechste or (i + 2 < len(zeilen_) and _TRENNER in zeilen_[i + 2])):
            aus.append({"t": "h", "x": s})  # Gruppe innerhalb der Tabelle („Freizeit, Sport und Hobby“)
            continue
        fortsetzung = bool(puffer) and bool(re.search(r"[A-Za-zäöüß,-]$", puffer[-1])) and s[:1].islower()
        if not fortsetzung and (_norm(s) in koepfe or _ist_kopf(s, naechste)):
            fertig()
            aus.append({"t": "h", "x": s})
            continue
        v = _VERSICHERT.match(s)
        if not fortsetzung and v and len(s) <= 140 and not re.search(r"(?:[:;,]|[a-zäöüß]{4,}\.)$", v.group(1)):
            fertig()
            aus.append({"t": "nein" if v.group(2) else "ja", "x": v.group(1)})
            continue
        w = _ZEILE_MIT_WERT.match(s) if tabelle and not fortsetzung and not puffer else None
        if w and not re.search(r"[.:;]$", w.group(1)):
            wert = re.sub(r"(^|, )versichert\s+", r"\1", w.group(2))
            aus.append({"t": "wert", "x": re.sub(r"^[-•·]\s+", "– ", w.group(1)), "w": wert})
            continue
        punkt = re.match(r"^[-•·]\s+", s)
        if punkt:
            fertig()
            art = "li"
            s = s[punkt.end():]
        puffer.append(s)
        if not _weiter(s, naechste, breite, tabelle):
            fertig()
    fertig()
    return aus


def _weiter(s: str, naechste: str, breite: int, tabelle: bool = False) -> bool:
    """Geht der Absatz in der nächsten Zeile weiter?"""
    if not naechste or _TRENNER in naechste or re.match(r"^[-•·]\s+", naechste) or _ist_kopf(naechste) or (
            _VERSICHERT.match(naechste) and len(naechste) <= 140):
        return False
    if re.search(r"[A-Za-zäöüß]-$", s):
        return True
    if re.search(r"[.:;?!]$", s):
        return False
    if tabelle:  # in Tabellen nur echte Fortsetzungen: Bindewort am Ende oder klein weiter ohne eigenen Wert
        return not _WERT_ENDE.search(s) and (bool(_BINDEWORT.search(s)) or (
            naechste[:1].islower() and not _hat_wert(naechste)))
    if s.endswith(",") or _BINDEWORT.search(s):
        return True
    if _WERT_ENDE.search(s) or _BED_TITEL.search(s):
        return bool(naechste[:1].islower())
    return bool(naechste[:1].islower()) or len(s) >= 0.82 * breite


def _abschnitt_fuer(text: str, nummer: str | None) -> str:
    """Bei Dokumenten mit mehreren Verträgen nur den Teil zur Vertragsnummer (wie beim Lesen)."""
    if not nummer:
        return text
    t = auslesen.normalisieren(text)
    teile = auslesen.abschnitte(t)
    if len(teile) <= 1:
        return text
    ziel = auslesen.nummer_norm(nummer)
    return next((a["text"] for k, a in teile.items() if k == ziel), text)


def _leistungsuebersicht(z: list[str], tarife: list[dict[str, Any]], ab: int) -> dict[str, tuple[int, int]]:
    """Beigefügte Leistungsübersicht je Tarif: beginnt mit der Überschrift „Leistungsübersicht Hausratversicherung“
    bzw. mit dem Kopf „Hausrat BOXflex / Was ist versichert?“; Bausteine und Zwischenköpfe gehören dazu, bis die
    Übersicht des nächsten Tarifs beginnt."""
    eigene: dict[str, str] = {}
    for t in tarife:
        for n in [t.get("name"), t.get("kopf")] + [m[0] for m in t.get("merkmale") or []
                                                    if not str(m[0]).startswith("Baustein")]:
            if n:
                eigene.setdefault(_norm(n), t["schluessel"])
    je_sparte = {t["sparte"]: t["schluessel"] for t in tarife if t.get("sparte")}
    ende_gesamt = next((k for k in range(ab, len(z)) if _LUE_ENDE.match(z[k]) and len(z[k]) <= 70), len(z))
    grenzen: list[tuple[int, str | None]] = []
    for i in range(ab, min(ende_gesamt, len(z))):
        m = _LUE_KOPF.match(z[i])
        if m:
            sp = _sparte(m.group(1)) if m.group(1).strip() else None
            grenzen.append((i, je_sparte.get(sp) if sp else None))
        elif i + 1 < len(z) and _WAS.match(z[i + 1]) and not _BAUSTEIN.match(z[i]) and _norm(z[i]) in eigene:
            grenzen.append((i, eigene[_norm(z[i])]))
    gruppen: dict[str, tuple[int, int]] = {}
    vorher: tuple[int, str | None] | None = None
    for i, besitzer in grenzen:
        if vorher and vorher[1] == besitzer:
            continue  # Überschrift und Kopf desselben Tarifs
        if vorher and vorher[1] is None and besitzer and i - vorher[0] <= 8:
            vorher = (vorher[0], besitzer)  # Überschrift ohne Sparte gehört zum Kopf direkt danach
            continue
        if vorher and vorher[1] and vorher[1] not in gruppen:
            gruppen[vorher[1]] = (vorher[0], i)
        vorher = (i, besitzer)
    if vorher and vorher[1] and vorher[1] not in gruppen:
        gruppen[vorher[1]] = (vorher[0], ende_gesamt)
    return gruppen


def originaltext(text: str, tarif: dict[str, Any], nummer: str | None = None) -> list[dict[str, Any]]:
    """Originalwortlaut zu einem Tarif aus dem Dokumenttext: [{titel, bloecke, zeichen}] (leer, wenn nichts passt)."""
    z = zeilen(_abschnitt_fuer(text, nummer))
    schluessel = tarif.get("schluessel")
    teile: list[dict[str, Any]] = []

    koepfe = frozenset(_norm(x) for x in [tarif.get("name") or ""] + [m[0] for m in tarif.get("merkmale") or []] if x)

    def teil(titel: str, zeilen_: list[str]) -> None:
        zeilen_ = [s for s in zeilen_ if s]
        if zeilen_:
            teile.append({"titel": titel, "bloecke": bloecke(zeilen_, tabelle=titel == "Leistungsübersicht",
                                                             koepfe=koepfe),
                          "zeichen": sum(len(s) + 1 for s in zeilen_)})

    sach, abschnitte = _sach(z)
    for von, bis, kopf in abschnitte:
        if (_sparte(kopf) or "name:" + _norm(kopf)) == schluessel:
            teil("Abschnitt im Dokument", z[von:bis])
    if sach:
        ab = max((b for _a, b, _k in abschnitte), default=0)
        gruppen = _leistungsuebersicht(z, sach, ab)
        if schluessel in gruppen:
            a, b = gruppen[schluessel]
            teil("Leistungsübersicht", z[a:b])
        if not teile:  # nur Beitragsrechnung: deren Block zum Tarif
            for i, s in enumerate(z):
                if _KOPF_SPARTE.match(s) and (_sparte(s) or "name:" + _norm(s)) == schluessel:
                    ende = next((k for k in range(i + 1, min(len(z), i + 20)) if _STEUER.match(z[k])), min(len(z), i + 12))
                    teil("Beitragsrechnung", z[i:ende])
                    break
    if not teile:
        for von, bis in _kfz_bloecke(z):
            if _kfz_teil(z[von]) == schluessel or _norm(z[von]) == _norm(tarif.get("name") or ""):
                teil("Gewählter Versicherungsschutz", z[von:bis])
        if teile:
            g = next((i for i, s in enumerate(z) if _GRUNDLAGEN.match(s)), None)
            if g is not None:
                ende = next((k for k in range(g + 2, min(len(z), g + 15)) if _KFZ_ENDE.match(z[k])
                             or (len(z[k]) <= 40 and not re.search(r"[.,;:]$", z[k]) and not z[k][:1].islower())),
                            min(len(z), g + 8))
                teil("Vertragsgrundlagen", z[g + 1:ende])
    if not teile:
        name = tarif.get("name") or ""
        for i, s in enumerate(z):
            if _TABELLE_KOPF.match(s):
                kopf = z[i:i + 3]
                treffer = [x for x in z[i + 1:i + 25] if _TABELLE_ZEILE.match(x)
                           and _passt(re.sub(r"\s*/\s*", "/", _TABELLE_ZEILE.match(x).group(1)), name)]  # type: ignore
                if treffer:
                    teile.append({"titel": "Tarifübersicht", "bloecke": [{"t": "p", "x": " ".join(kopf)}]
                                  + [{"t": "li", "x": x} for x in treffer], "zeichen": sum(len(x) for x in treffer)})
                break
        start = next((i for i, s in enumerate(z) if _ERLAEUTERUNG.match(s)), None)
        if start is not None:
            koepfe = [i for i in range(start + 1, len(z)) if _ERL_KOPF.match(z[i])]
            namen = [t["name"] for t in _kranken(z)]
            treffer = None
            for tolerant in (False, True):
                treffer = next((i for i in koepfe if _passt(name, _ERL_KOPF.match(z[i]).group(1), tolerant)), None)  # type: ignore[union-attr]
                if treffer is not None:
                    break
            if treffer is None and len(koepfe) == len(namen) and name in namen:
                treffer = koepfe[namen.index(name)] if len(koepfe) == 1 else None
            if treffer is not None:
                ende = next((k for k in range(treffer + 1, len(z)) if _ERL_KOPF.match(z[k]) or _ERL_ENDE.match(z[k])),
                            len(z))
                teil("Kurzerläuterung", [z[treffer]] + [s for s in z[treffer + 1:ende]
                                                        if re.search(r"[A-Za-zÄÖÜäöüß]{3,}", s)])
    if not teile and str(schluessel or "").startswith("name:"):
        for i, s in enumerate(z):
            m = _TARIF_ZEILE.match(s)
            if m and _norm(re.split(r",\s+|;|\s{2,}", m.group(1).strip())[0]) == _norm(tarif.get("name") or ""):
                von = next((k for k in range(i, max(-1, i - 12), -1) if re.search(r"leistungs[üu]bersicht|"
                                                                                     r"versicherungsschein|nachtrag",
                                                                                     z[k], re.IGNORECASE)), i)
                teil("Abschnitt im Dokument", z[von:min(len(z), i + 40)])
                break
    return teile


def bedingungen_text(text: str, teil_: str) -> list[dict[str, Any]]:
    """Kapitel der Bedingungen zur Versicherungsart (z. B. „kfz_kasko“ → „A.2 Kaskoversicherung …“)."""
    z = zeilen(text)
    for nr, (i, ende, titel) in sorted(_kapitel_stellen(z).items()):
        if nr.startswith("A.") and next((t for k, t in _KFZ_TEIL if k in titel.lower()), None) == teil_:
            block = z[i:ende]
            return [{"titel": f"Bedingungen, Kapitel {nr}", "bloecke": bloecke(block),
                     "zeichen": sum(len(s) + 1 for s in block)}]
    return []


def _eur(x: float | None) -> str:
    return f"{x or 0:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _kuerzen(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    schnitt = text.rfind(". ", 0, n)
    return text[:schnitt + 1] if schnitt > n // 2 else text[:n].rsplit(" ", 1)[0] + " …"
