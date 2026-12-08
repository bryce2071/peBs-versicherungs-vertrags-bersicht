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
_FUSS_NAMEN = re.compile(r"\bDr\.?\s[A-ZÄÖÜ]|^[A-ZÄÖÜ][\w-]+ [A-ZÄÖÜ][\w-]+, [A-ZÄÖÜ]")


def zeilen(text: str) -> list[str]:
    """Zeilen des Textes ohne Seitenkopf, Seitenkennung und Fußzeilen des Versicherers."""
    roh = auslesen.normalisieren(text).split("\n")
    aus: list[str] = []
    fuss = False
    for z in roh:
        s = z.strip()
        if not s or any(m.match(s) for m in _MUELL):
            continue
        if _FUSS.search(s):
            fuss = True
            continue
        if fuss and len(s) < 120 and _FUSS_NAMEN.search(s):  # Fortsetzung der Vorstandsliste
            continue
        fuss = False
        aus.append(s)
    # „Versicherungsschein“ als Seitenkopf (vor der weggefallenen Nummer) – als Überschrift bleibt es stehen
    return [z for i, z in enumerate(aus) if not (z == "Versicherungsschein" and i + 1 < len(aus)
                                                 and aus[i + 1] == "Versicherungsschein")]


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
                 and len(x) <= 60 and not re.search(r"\d,\d{2}|\d{2}\.\d{2}\.\d{4}", x)]
        bausteine = [x for x in folge[:gef] if _BAUSTEIN.match(x)]
        if not namen and not bausteine:
            continue
        verbraucht = ende
        sparte = _sparte(s)
        t: dict[str, Any] = {"schluessel": sparte or "name:" + _norm(s), "sparte": sparte, "teil": sparte, "kopf": s}
        satz = re.sub(r"^versicherte gefahren:?\s*", "", " ".join(folge[gef:]), flags=re.IGNORECASE)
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


def _passt(tarif_name: str, kurz: str) -> bool:
    """„DENT Premium“ ↔ „DENT Premium“, „GEPV/60“ ↔ „GEPV“, auch angeschnitten („…mium“)."""
    a, b = _norm(tarif_name), _norm(kurz)
    return len(b) >= 3 and (a == b or a.startswith(b) or (len(b) >= 4 and a.endswith(b)))


def _kranken(z: list[str]) -> list[dict[str, Any]]:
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
            if aktuell is not None and re.search(r"[a-zäöüß]{4,}", s):
                aktuell[1].append(s)
        erl = [(n, fliesstext(t)) for n, t in erl]  # type: ignore[misc]
    tarife = []
    for e in zeilen_:
        text = next((t for n, t in erl if _passt(e["name"], n)), "")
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
    for n, text in erl:
        if not any(_passt(t["name"], n) for t in tarife) and len(n) >= 3 and re.search(r"[A-Z]{3}", n):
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
        if m and not re.fullmatch(r"normal|standard", m.group(1).strip(), re.IGNORECASE):
            name = m.group(1).strip()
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
                       r"informationen? (?:zum|zur|über)|datenschutz|au(?:ß|ss)ergerichtliche|freundlich gr[üu](?:ß|ss)t|"
                       r"unterschriften|mitteilung nach|wichtige hinweise|anwendbares recht|angabe des rechts|"
                       r"vertragsinformation)", re.IGNORECASE)
_WERT_ENDE = re.compile(r"(?:eur|euro|€|%|versichert|monate?|tage?|jahre?)\.?$", re.IGNORECASE)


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


def bloecke(zeilen_: list[str]) -> list[dict[str, str]]:
    """Zeilen → Blöcke für die Anzeige: Überschrift (h), Absatz (p), Punkt (li), versichert/nicht (ja/nein)."""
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
        fortsetzung = bool(puffer) and bool(re.search(r"[A-Za-zäöüß,-]$", puffer[-1])) and s[:1].islower()
        if not fortsetzung and (_UEBERSCHRIFTEN.match(s) or (s.endswith("?") and len(s) <= 90 and s[:1].isupper())
                                or (_WAS.match(naechste) and len(s) <= 70 and not re.search(r"\d", s))
                                or (_KOPF_SPARTE.match(s) and len(s) <= 60) or _KFZ_KOPF.match(s)):
            fertig()
            aus.append({"t": "h", "x": s})
            continue
        v = _VERSICHERT.match(s)
        if not fortsetzung and v and len(s) <= 90 and not re.search(r"[.:;,]$", v.group(1)):
            fertig()
            aus.append({"t": "nein" if v.group(2) else "ja", "x": v.group(1)})
            continue
        punkt = re.match(r"^[-•·]\s+", s)
        if punkt:
            fertig()
            art = "li"
            s = s[punkt.end():]
        puffer.append(s)
        if not _weiter(s, naechste, breite):
            fertig()
    fertig()
    return aus


def _weiter(s: str, naechste: str, breite: int) -> bool:
    """Geht der Absatz in der nächsten Zeile weiter?"""
    if not naechste or re.match(r"^[-•·]\s+", naechste) or _UEBERSCHRIFTEN.match(naechste) or _VERSICHERT.match(
            naechste) and len(naechste) <= 90:
        return False
    if re.search(r"[A-Za-zäöüß]-$", s) or s.endswith(",") or (naechste[:1].islower() and not re.search(r"[.:;?!]$", s)):
        return True
    if re.search(r"[.:;?!]$", s) or _WERT_ENDE.search(s) or _BED_TITEL.search(s):
        return False
    return len(s) >= 0.82 * breite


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
    """Beigefügte Leistungsübersicht je Tarif: Blöcke „Name / Was ist versichert?“ nach den Sparten-Abschnitten,
    Bausteine gehören zum Tarif davor."""
    eigene: dict[str, str] = {}
    for t in tarife:
        for n in [t.get("name"), t.get("kopf")] + [m[0] for m in t.get("merkmale") or []
                                                    if not str(m[0]).startswith("Baustein")]:
            if n:
                eigene.setdefault(_norm(n), t["schluessel"])
    ende_gesamt = next((k for k in range(ab, len(z)) if _LUE_ENDE.match(z[k]) and len(z[k]) <= 70), len(z))
    koepfe = [(i, eigene.get(_norm(z[i]))) for i in range(ab, min(ende_gesamt, len(z) - 1)) if _WAS.match(z[i + 1])
              and not _BAUSTEIN.match(z[i])]
    gruppen: dict[str, tuple[int, int]] = {}
    vorher: tuple[str | None, int, int] | None = None  # (Tarif, Anfang, Kopfzeile)
    for i, besitzer in koepfe:
        # Einleitung davor („Leistungsübersicht …“, „… folgende Leistungen mitversichert …“) gehört dazu – aber nur,
        # wenn sie sich als solche zu erkennen gibt (sonst wären es die letzten Zeilen des Tarifs davor)
        grenze = vorher[2] + 1 if vorher else ab
        k = i - 1
        while k >= grenze and i - k <= 6 and not _WERT_ENDE.search(z[k]) and not _WAS.match(z[k]) \
                and not re.search(r"entnehmen sie|beigef[üu]gten", z[k], re.IGNORECASE):
            k -= 1
        einleitung = z[k + 1:i]
        anfang = k + 1 if any(re.search(r"leistungs[üu]bersicht|mitversichert", x, re.IGNORECASE)
                              for x in einleitung) else i
        if vorher and vorher[0] and vorher[0] not in gruppen:
            gruppen[vorher[0]] = (vorher[1], anfang)
        vorher = (besitzer, anfang, i)
    if vorher and vorher[0] and vorher[0] not in gruppen:
        gruppen[vorher[0]] = (vorher[1], ende_gesamt)
    return gruppen


def originaltext(text: str, tarif: dict[str, Any], nummer: str | None = None) -> list[dict[str, Any]]:
    """Originalwortlaut zu einem Tarif aus dem Dokumenttext: [{titel, bloecke, zeichen}] (leer, wenn nichts passt)."""
    z = zeilen(_abschnitt_fuer(text, nummer))
    schluessel = tarif.get("schluessel")
    teile: list[dict[str, Any]] = []

    def teil(titel: str, zeilen_: list[str]) -> None:
        zeilen_ = [s for s in zeilen_ if s]
        if zeilen_:
            teile.append({"titel": titel, "bloecke": bloecke(zeilen_), "zeichen": sum(len(s) + 1 for s in zeilen_)})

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
            for i in range(start + 1, len(z)):
                m = _ERL_KOPF.match(z[i])
                if m and _passt(name, m.group(1)):
                    ende = next((k for k in range(i + 1, len(z)) if _ERL_KOPF.match(z[k]) or _ERL_ENDE.match(z[k])),
                                len(z))
                    teil("Kurzerläuterung", [z[i]] + [s for s in z[i + 1:ende] if re.search(r"[a-zäöüß]{4,}", s)])
                    break
    if not teile and str(schluessel or "").startswith("name:"):
        for i, s in enumerate(z):
            m = _TARIF_ZEILE.match(s)
            if m and _norm(m.group(1)) == _norm(tarif.get("name") or ""):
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
