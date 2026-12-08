"""Freistellungsaufträge (ohne Home Assistant): Kapitalerträge aus den Buchungen, Prüfung je Person und Bank,
Vorschlag zur Verteilung, künftige Erträge aus Verträgen, Alternativen und Fristen.

Jeder Steuerpflichtige hat einen eigenen Sparer-Pauschbetrag („Topf“): ein zusammen veranlagtes Ehepaar gemeinsam
2.000 €, jedes Kind (und jede andere Person) 1.000 €. Die Kapitalerträge kommen aus dem Finanzguru-Export bzw. aus
peBs Kontoauszüge – Zinsen, Dividenden, Ausschüttungen und die einbehaltene Kapitalertragsteuer, je Konto, Bank und
Jahr. Wem ein Konto gehört, zeigt der Kontoname („Giro Max Erika“ → Ehepaar, „Sparbuch Lena“ → Lena). Eigene Angaben
(Aufträge, Erträge laut Jahressteuerbescheinigung, Zuordnung der Personen) gehen immer vor.

Sachlich, mit Quellen – keine Steuer- oder Anlageberatung. Werte mit Stand in ``wissen.STEUER`` und
``wissen.FSA_WISSEN``.
"""

from __future__ import annotations

import datetime
import math
import re
from collections import Counter
from itertools import combinations
from typing import Any

from . import wissen

ERTRAGSARTEN = ("zins", "dividende", "ausschuettung")
ROLLEN = ("paar", "eigen", "aus")
STATUS_RANG = {"handeln": 0, "pruefen": 1, "info": 2, "ok": 3}
PUFFER = 1.25  # Vorschlag: erwartete Erträge plus 25 %
SCHRITT = 50  # … auf 50 € aufgerundet
MINDEST = 50
SPUERBAR = 5.0  # ab so viel einbehaltener Steuer im Jahr ist es „Prüfen“ statt „Hinweis“

# ---------------------------------------------------------------- Banken

_BANKEN: list[tuple[str, str, re.Pattern[str]]] = [(s, n, re.compile(m, re.IGNORECASE)) for s, n, m in (
    ("sv", "SV SparkassenVersicherung", r"sparkassen\s?versicherung"),
    ("sparda", "Sparda-Bank", r"sparda"),
    ("volksbank", "Volksbank / VR-Bank", r"\bvrb\b|\bvr[- ]?bank|volksbank|raiffeisen|\bvoba\b|\brvb\b"),
    ("bhw", "BHW Bausparkasse", r"\bbhw\b"),
    ("lbs", "LBS", r"\blbs\b"),
    ("schwaebisch_hall", "Schwäbisch Hall", r"schw[äa]bisch\s?hall"),
    ("wuestenrot", "Wüstenrot", r"w[üu]stenrot"),
    ("sparkasse", "Sparkasse", r"(?<!bau)sparkasse|\bksk\b|\bspk\b"),
    ("ing", "ING", r"\bing\b|ing[- ]?diba"),
    ("dkb", "DKB", r"\bdkb\b"),
    ("comdirect", "comdirect", r"comdirect"),
    ("consorsbank", "Consorsbank", r"consors"),
    ("trade_republic", "Trade Republic", r"trade\s?republic"),
    ("scalable", "Scalable Capital", r"scalable"),
    ("n26", "N26", r"\bn26\b"),
    ("c24", "C24 Bank", r"\bc24\b"),
    ("postbank", "Postbank", r"postbank"),
    ("deutsche_bank", "Deutsche Bank", r"deutsche\s?bank"),
    ("commerzbank", "Commerzbank", r"commerzbank"),
    ("hvb", "HypoVereinsbank", r"hypovereinsbank|\bhvb\b"),
    ("targobank", "Targobank", r"targo"),
    ("santander", "Santander", r"santander"),
    ("easybank", "easybank", r"easybank"),
    ("bbbank", "BBBank", r"bbbank"),
    ("psd", "PSD Bank", r"\bpsd\b"),
    ("gls", "GLS Bank", r"\bgls\b"),
    ("flatex", "flatex", r"flatex"),
    ("onvista", "onvista", r"onvista"),
    ("ebase", "ebase", r"\bebase\b"),
    ("union_investment", "Union Investment", r"union\s?invest"),
    ("deka", "Deka", r"\bdeka\b"),
    ("tomorrow", "Tomorrow", r"\btomorrow\b"),
    ("openbank", "Openbank", r"openbank"),
    ("barclays", "Barclays", r"barclays"),
    ("axa", "AXA", r"\baxa\b"),
    ("allianz", "Allianz", r"allianz"),
    ("generali", "Generali", r"generali"),
)]
_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})

# Konten ohne deutschen Steuerabzug bzw. ohne Kapitalerträge im Sinne des Pauschbetrags
_KEINE_BANK = re.compile(r"wallet|krypto|crypto|bitcoin|\bbtc\b|\beth\b|\beurc\b|\busdc\b|paypal|bargeld|\bcash\b|"
                         r"kreditkarte|\bkk\b|\bvisa\b|master\s?card|\bamex\b|coinbase|bitpanda|kraken|binance",
                         re.IGNORECASE)
_KEINE_TYPEN = {"krypto", "bargeld", "paypal", "kreditkarte"}

# ---------------------------------------------------------------- Buchungstexte

_ERTRAG = re.compile(r"zins|dividend|\bdiv\.|aussch[üu]ttung|ausschuettung|ertragsgutschrift|ertr[äa]gnis|kupon|coupon",
                     re.IGNORECASE)
_KEIN_ERTRAG = re.compile(r"mietzins|pachtzins|sollzins|dispo|[üu]berzieh|ueberzieh|verzugszins|kredit|darlehen|"
                          r"tilgung|hypothek|finanzierung|leasing|zinsbindung|bauzins", re.IGNORECASE)
_OHNE_BUCHSTABE = r"(?<![a-zäöüß])"  # „…78KESt/Soli“: Finanzguru hängt Zeilen ohne Leerzeichen aneinander
_STEUER = re.compile(r"kapitalertrag(?:s)?steuer|abgeltung(?:s)?steuer|" + _OHNE_BUCHSTABE + r"kest\b|vorabpauschale|"
                     r"quellensteuer",
                     re.IGNORECASE)
_STEUER_ZUSATZ = re.compile(r"solidarit[äa]tszuschlag|" + _OHNE_BUCHSTABE + r"soli\b|kirchensteuer|" + _OHNE_BUCHSTABE
                            + r"kist\b", re.IGNORECASE)
_STEUER_BEZUG = re.compile(r"kapital|zins|dividend|ertrag|kest|abgeltung|depot|wertpapier", re.IGNORECASE)
_FINANZAMT = re.compile(r"finanzamt|steuerkasse|kirchensteueramt|landeshauptkasse|bundeskasse", re.IGNORECASE)
_ERSTATTUNG = re.compile(r"erstatt|r[üu]ckzahl|ruckzahl|r[üu]ckerstatt|korrektur|storno", re.IGNORECASE)
_BETRAG = r"(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})"
# „KESt/Soli/KiSt 0,27 EUR“ im Text einer Gutschrift – dann ist der gutgeschriebene Betrag netto
_STEUER_IM_TEXT = re.compile(r"(?:" + _OHNE_BUCHSTABE + r"kest\b|kapitalertrag\w*|abgeltung\w*)(?:\s*/\s*(?:soli|solz)\w*)?"
                             r"(?:\s*/\s*(?:kist|kirchenst)\w*)?\s*:?\s*" + _BETRAG + r"\s*(?:eur|€)", re.IGNORECASE)
# „Kapitalertragsteuer aus EUR 12,34 Habenzins“ – der Bruttobetrag steht in der Steuerbuchung
_BRUTTO_HINWEIS = re.compile(r"aus\s*(?:eur|€)\s*" + _BETRAG, re.IGNORECASE)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b")
_LANGE_NUMMER = re.compile(r"\d[\d ]{5,}\d")


# ---------------------------------------------------------------- Grundbausteine

def _zahl(x: Any) -> float | None:
    if x is None or x == "":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _de_zahl(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def eur(x: float | None, stellen: int = 2) -> str:
    if x is None:
        return "–"
    return f"{x:,.{stellen}f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _datum(iso: str | None) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) == 10 else s


def _tag(iso: str) -> datetime.date:
    return datetime.date.fromisoformat(str(iso)[:10])


def _aufrunden(x: float, schritt: int = SCHRITT) -> int:
    return int(math.ceil(max(0.0, x) / schritt) * schritt)


def _prozent(x: float) -> str:
    return f"{x:.1f} %".replace(".", ",")


def _liste(teile: list[str]) -> str:
    teile = [t for t in teile if t]
    if len(teile) <= 1:
        return "".join(teile)
    return ", ".join(teile[:-1]) + " und " + teile[-1]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").translate(_UMLAUTE).lower()).strip("_")


def bank(name: str | None, vornamen: dict[str, str] | None = None) -> tuple[str, str]:
    """Bank zu einem Konto- oder Banknamen: (Schlüssel, Anzeigename). „VRB Giro“ und „Volksbank“ → gleiche Bank."""
    n = str(name or "").strip()
    for schl, anzeige, muster in _BANKEN:
        if muster.search(n):
            return schl, anzeige
    woerter = [w for w in re.split(r"[\s_/,()-]+", n) if w and w.lower() not in (vornamen or {})]
    erstes = woerter[0] if woerter else (n or "Bank")
    return _slug(erstes) or "bank", erstes


def auftrag_schluessel(bank_name: str, fuer: str | None) -> str:
    """Schlüssel eines Auftrags: die Bank, bei Aufträgen einer einzelnen Person zusätzlich die Person."""
    b = _slug(bank_name) or "bank"
    f = str(fuer or "").strip()
    return f"{b}__{_slug(f.split('.', 1)[-1])}" if f.startswith("person.") else b


def _kurztext(b: dict[str, Any]) -> str:
    teile = [str(b.get("gegenpartei") or "").strip(), str(b.get("zweck") or "").strip()]
    t = ": ".join(x for x in teile if x)
    t = _IBAN.sub("…", t)
    t = _LANGE_NUMMER.sub("…", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:90] + ("…" if len(t) > 90 else "")


def _ertrag_art(text: str) -> str:
    if re.search(r"dividend|\bdiv\.", text, re.IGNORECASE):
        return "dividende"
    if re.search(r"aussch[üu]ttung|ausschuettung|ertrag|ertr[äa]gnis", text, re.IGNORECASE):
        return "ausschuettung"
    return "zins"


# ---------------------------------------------------------------- Buchungen → Kapitalerträge

def kapital_buchungen(buchungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Zinsen, Dividenden, Ausschüttungen und einbehaltene Kapitalertragsteuer aus allen Buchungen.

    Eine Gutschrift zählt nur mit einem eindeutigen Wort im Text (Zinsen, Dividende …) – die Kategorie
    „Kapitalerträge“ allein reicht nicht (dort landen z. B. auch Einzahlungen in eine Krypto-Wallet). Mietzins,
    Sollzinsen und Kreditzinsen zählen nicht. Steht die Steuer im selben Buchungstext („KESt/Soli/KiSt 0,27 EUR“), war
    die Gutschrift netto. Nennt eine Steuerbuchung den Bruttobetrag („aus EUR 12,34 Habenzins“) und fehlt die passende
    Gutschrift, zählt dieser Betrag.
    """
    aus: list[dict[str, Any]] = []
    for b in buchungen or []:
        if str(b.get("split") or "") in ("Teilbuchung", "Restbetrag"):
            continue
        konto = str(b.get("konto") or "").strip()
        if not konto or _KEINE_BANK.search(konto) or str(b.get("typ") or "").lower() in _KEINE_TYPEN:
            continue
        betrag = _zahl(b.get("betrag"))
        datum = str(b.get("datum") or "")[:10]
        if not betrag or len(datum) != 10:
            continue
        text = f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}"
        e: dict[str, Any] | None = None
        if betrag > 0:
            if _ERTRAG.search(text) and not _KEIN_ERTRAG.search(text):
                m = _STEUER_IM_TEXT.search(text)
                st = _de_zahl(m.group(1)) if m else 0.0
                e = {"art": _ertrag_art(text), "brutto": round(betrag + st, 2), "steuer": round(st, 2)}
            elif ((_STEUER.search(text) or _STEUER_ZUSATZ.search(text)) and _ERSTATTUNG.search(text)
                  and not _FINANZAMT.search(text)):
                e = {"art": "erstattung", "brutto": 0.0, "steuer": round(-betrag, 2)}
        elif not _FINANZAMT.search(text) and (
                _STEUER.search(text) or (_STEUER_ZUSATZ.search(text) and _STEUER_BEZUG.search(text))):
            m = _BRUTTO_HINWEIS.search(text)
            e = {"art": "vorabpauschale" if re.search(r"vorabpauschale", text, re.IGNORECASE) else "steuer",
                 "brutto": 0.0, "steuer": round(-betrag, 2), "brutto_hinweis": _de_zahl(m.group(1)) if m else None}
        if e:
            schl, name = bank(konto)
            aus.append({"datum": datum, "konto": konto, "bank": schl, "bank_name": name, "text": _kurztext(b), **e})
    return _bereinigen(aus)


def _bereinigen(posten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fehlende Zinsgutschriften aus dem Bruttobetrag der Steuerbuchung ergänzen (gleiches Konto, ±5 Tage)."""
    behalten = sorted(posten, key=lambda p: (p["datum"], p["konto"]))
    neu = []
    for p in behalten:
        hinweis = p.get("brutto_hinweis")
        if p["art"] != "steuer" or not hinweis:
            continue
        passt = any(q["art"] in ERTRAGSARTEN and q["konto"] == p["konto"] and abs(q["brutto"] - hinweis) < 0.02
                    and abs((_tag(q["datum"]) - _tag(p["datum"])).days) <= 5 for q in behalten)
        if not passt:
            neu.append({**p, "art": "zins", "brutto": round(hinweis, 2), "steuer": 0.0, "brutto_hinweis": None,
                        "text": "Zinsen laut Steuerbuchung", "aus_steuer": True})
    return sorted(behalten + neu, key=lambda p: (p["datum"], p["konto"]))


# ---------------------------------------------------------------- Personen, Töpfe

def doppelte_weg(posten: list[dict[str, Any]], vn: dict[str, str]) -> list[dict[str, Any]]:
    """Dieselbe Gutschrift auf zwei Konten (z. B. Dividende vom Anteilskonto aufs Girokonto übertragen) nur einmal
    zählen: gleiche Bank, gleicher Betrag, ±3 Tage, anderes Konto derselben Personen. Zwei Kinder mit gleicher
    Dividende bleiben zwei Gutschriften."""
    behalten: list[dict[str, Any]] = []
    for p in sorted(posten, key=lambda p: (p["datum"], p["konto"])):
        if p["art"] in ERTRAGSARTEN:
            wer = set(personen_im_konto(p["konto"], vn))
            if any(q["art"] in ERTRAGSARTEN and q["bank"] == p["bank"] and q["konto"] != p["konto"]
                   and abs(q["brutto"] - p["brutto"]) < 0.005 and abs((_tag(q["datum"]) - _tag(p["datum"])).days) <= 3
                   and set(personen_im_konto(q["konto"], vn)) == wer for q in behalten):
                continue
        behalten.append(p)
    return behalten


def vornamen(personen: dict[str, str]) -> dict[str, str]:
    """{vorname (klein): person.x} – erster Teil des Anzeigenamens (mind. 3 Zeichen), sonst aus der Kennung."""
    aus: dict[str, str] = {}
    for pid, name in (personen or {}).items():
        teile = [t for t in re.split(r"[\s_]+", str(name or "").strip()) if t]
        v = teile[0] if teile and len(teile[0]) >= 3 else str(pid).split(".")[-1].split("_")[0]
        if len(v) >= 3:
            aus.setdefault(v.lower(), pid)
    return aus


def personen_im_konto(konto: str, vn: dict[str, str]) -> list[str]:
    aus = []
    for v, pid in vn.items():
        if re.search(r"(?<![a-zäöüß])" + re.escape(v) + r"(?![a-zäöüß])", str(konto or ""), re.IGNORECASE):
            aus.append(pid)
    return aus


def rollen(personen: dict[str, str], haushalt: dict[str, Any], konten: list[str], eingaben: dict[str, Any] | None,
           vn: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """Wer gehört zum gemeinsamen Pauschbetrag (Ehepaar), wer hat einen eigenen (z. B. Kinder)?

    Automatisch: Bei Zusammenveranlagung bilden die Verdiener und wer mit ihnen in einem Kontonamen steht das Ehepaar
    (höchstens zwei Personen); alle anderen haben einen eigenen Pauschbetrag. Eigene Angaben gehen vor.
    """
    vn = vn if vn is not None else vornamen(personen)
    eingaben = eingaben or {}
    zusammen = (haushalt.get("veranlagung") or "zusammen") == "zusammen"
    verdiener = [p for p in haushalt.get("verdiener") or [] if p in personen]
    aus: dict[str, dict[str, Any]] = {}
    paar_auto: list[str] = []
    grund: dict[str, str] = {}
    if zusammen:
        for p in verdiener[:2]:
            paar_auto.append(p)
            grund[p] = "Verdiener"
        # Partner: wer am häufigsten mit dem Verdiener in einem Kontonamen steht („Giro Max Erika“, „Tagesgeld Max
        # Erika“) – ein einzelnes Kinderkonto mit Elternteil fällt dagegen nicht ins Gewicht
        mit: Counter[str] = Counter()
        paare: Counter[tuple[str, str]] = Counter()
        beispiel: dict[str, str] = {}
        for konto in konten:
            ps = personen_im_konto(konto, vn)
            if len(ps) < 2:
                continue
            if paar_auto:
                if set(ps) & set(paar_auto):
                    for p in ps:
                        if p not in paar_auto:
                            mit[p] += 1
                            beispiel.setdefault(p, konto)
            else:
                for a, b in combinations(sorted(ps), 2):
                    paare[(a, b)] += 1
                    beispiel.setdefault(a, konto)
                    beispiel.setdefault(b, konto)
        if len(paar_auto) == 1 and mit:
            p = mit.most_common(1)[0][0]
            paar_auto.append(p)
            grund[p] = f"steht mit im Konto „{beispiel[p]}“"
        elif not paar_auto and paare:
            for p in paare.most_common(1)[0][0]:
                paar_auto.append(p)
                grund[p] = f"steht zusammen im Konto „{beispiel[p]}“"
    for pid in personen:
        roh = eingaben.get(pid)
        e = str((roh.get("rolle") if isinstance(roh, dict) else roh) or "")
        if e in ROLLEN:
            aus[pid] = {"rolle": e, "auto": False, "grund": "eigene Angabe"}
        elif zusammen and pid in paar_auto:
            aus[pid] = {"rolle": "paar", "auto": True, "grund": grund.get(pid, "")}
        else:
            aus[pid] = {"rolle": "eigen", "auto": True,
                        "grund": "eigener Sparer-Pauschbetrag" + (" (z. B. Kind)" if zusammen else "")}
    if not zusammen:
        for pid, r in aus.items():
            if r["rolle"] == "paar":
                aus[pid] = {"rolle": "eigen", "auto": r["auto"], "grund": "Einzelveranlagung – eigener Pauschbetrag"}
    return aus


def _inhaber_liste(personen: dict[str, str], rol: dict[str, dict[str, Any]], zusammen: bool) -> list[dict[str, Any]]:
    vn_kurz = {pid: (re.split(r"[\s_]+", str(n or "").strip())[0] or pid.split(".")[-1]) for pid, n in personen.items()}
    liste: list[dict[str, Any]] = []
    if zusammen:
        paar = [p for p in personen if rol.get(p, {}).get("rolle") == "paar"]
        name = " & ".join(vn_kurz[p] for p in paar) if paar else "Ehepaar"
        liste.append({"id": "paar", "name": name, "personen": paar, "art": "gemeinsam",
                      "grenze": wissen.STEUER["sparerpauschbetrag"]["zusammen"]})
    for p in personen:
        if rol.get(p, {}).get("rolle") == "eigen":
            liste.append({"id": p, "name": vn_kurz[p], "personen": [p], "art": "eigen",
                          "grenze": wissen.STEUER["sparerpauschbetrag"]["einzeln"]})
    if not liste:
        liste.append({"id": "haushalt", "name": "Haushalt", "personen": [], "art": "eigen",
                      "grenze": wissen.STEUER["sparerpauschbetrag"]["einzeln"]})
    return liste


# ---------------------------------------------------------------- Auswertung

def auswerten(vertraege: list[dict[str, Any]], eintraege: dict[str, Any] | None, ertraege: dict[str, Any] | None,
              kapital: list[dict[str, Any]] | None, quelle: dict[str, Any] | None, haushalt: dict[str, Any],
              personen: dict[str, str], rollen_eingabe: dict[str, Any] | None, krypto: dict[str, Any] | None,
              heute: str) -> dict[str, Any]:
    """Alles für den Tab „Freistellungsaufträge“: Töpfe je Person, Banken mit Auftrag, Erträgen und Steuer,
    Prüfpunkte, Vorschlag, künftige Erträge, Alternativen, Wissen, Fristen und Befunde für die Prüfung."""
    j = int(heute[:4])
    jahre = list(range(j - 4, j + 1))
    zusammen = (haushalt.get("veranlagung") or "zusammen") == "zusammen"
    personen = dict(personen or {})
    vn = vornamen(personen)
    kapital = doppelte_weg(list(kapital or []), vn)
    quelle = dict(quelle or {})
    konten_info = {str(k.get("name")): k for k in quelle.get("konten") or [] if k.get("name")}
    alle_konten = sorted({p["konto"] for p in kapital} | set(konten_info))
    rol = rollen(personen, haushalt, alle_konten, rollen_eingabe, vn)
    inhaber = _inhaber_liste(personen, rol, zusammen)
    idx = {i["id"]: i for i in inhaber}
    standard = "paar" if "paar" in idx else inhaber[0]["id"]

    def inhaber_von_personen(ps: list[str]) -> list[tuple[str, float]]:
        draussen = [p for p in ps if rol.get(p, {}).get("rolle") == "aus"]
        ps = [p for p in ps if p not in draussen]
        if draussen and not ps:
            return []  # Konto nur von Personen, die nicht berücksichtigt werden
        if zusammen:
            if not ps or any(rol.get(p, {}).get("rolle") == "paar" for p in ps):
                return [("paar", 1.0)]
            eigen = [p for p in ps if p in idx]
            return [(eigen[0], 1.0)] if eigen else [("paar", 1.0)]
        eigen = [p for p in ps if p in idx]
        if not eigen:
            return [(standard, 1.0)]
        return [(p, 1 / len(eigen)) for p in eigen]

    def inhaber_aus_fuer(fuer: Any) -> str | None:
        f = str(fuer or "").strip()
        if f.startswith("person.") and rol.get(f, {}).get("rolle") == "aus":
            return None
        if f.startswith("person."):
            if f in idx:
                return f
            if rol.get(f, {}).get("rolle") == "paar" and "paar" in idx:
                return "paar"
        return standard

    toepfe: dict[tuple[str, str], dict[str, Any]] = {}

    def topf(inh: str, bank_key: str, bank_name: str) -> dict[str, Any]:
        t = toepfe.get((inh, bank_key))
        if t is None:
            t = toepfe[(inh, bank_key)] = {
                "inhaber": inh, "bank": bank_key, "bank_name": bank_name, "brutto": {}, "steuer": {},
                "konten": {}, "posten": [], "manuell": {}, "auftraege": [], "vertraege": [], "erwartet_vertrag": 0.0,
                "vertrag_bekannt": True, "vorab": {}}
        return t

    # Buchungen
    for p in kapital:
        for inh, anteil in inhaber_von_personen(personen_im_konto(p["konto"], vn)):
            t = topf(inh, p["bank"], p["bank_name"])
            jj = int(p["datum"][:4])
            if p["art"] in ERTRAGSARTEN:
                t["brutto"][jj] = round(t["brutto"].get(jj, 0.0) + p["brutto"] * anteil, 2)
            if p.get("steuer"):
                t["steuer"][jj] = round(t["steuer"].get(jj, 0.0) + p["steuer"] * anteil, 2)
            info = konten_info.get(p["konto"]) or {}
            k = t["konten"].setdefault(p["konto"], {"konto": p["konto"], "kontostand": info.get("kontostand"),
                                                    "bis": info.get("bis"), "brutto": {}, "steuer": {}})
            if p["art"] in ERTRAGSARTEN:
                k["brutto"][jj] = round(k["brutto"].get(jj, 0.0) + p["brutto"] * anteil, 2)
            if p.get("steuer"):
                k["steuer"][jj] = round(k["steuer"].get(jj, 0.0) + p["steuer"] * anteil, 2)
            t["posten"].append({**{f: p.get(f) for f in ("datum", "konto", "art", "brutto", "steuer", "text")},
                                "anteil": anteil})
    # Aufträge
    auftraege = []
    for schl, e in (eintraege or {}).items():
        if not isinstance(e, dict):
            continue
        bk, bn = bank(e.get("bank") or schl.replace("_", " "), vn)
        inh = inhaber_aus_fuer(e.get("fuer"))
        if inh is None:
            continue
        a = {"schluessel": schl, "bank": e.get("bank") or bn, "bank_key": bk, "betrag": float(e.get("betrag") or 0),
             "seit": e.get("seit"), "fuer": e.get("fuer"), "inhaber": inh}
        auftraege.append(a)
        t = topf(inh, bk, a["bank"])
        t["auftraege"].append(a)
        if e.get("bank"):
            t["bank_name"] = str(e["bank"])  # so, wie die Bank selbst eingetragen wurde
    # Erträge von Hand (Jahressteuerbescheinigung) – gehen vor
    for jahr_s, eintr in (ertraege or {}).items():
        try:
            jj = int(jahr_s)
        except (TypeError, ValueError):
            continue
        for schl, wert in (eintr or {}).items():
            d = wert if isinstance(wert, dict) else {"betrag": wert}
            name = d.get("bank") or schl.split("__")[0].replace("_", " ")
            bk, bn = bank(name, vn)
            inh = inhaber_aus_fuer(d.get("fuer"))
            if inh is None:
                continue
            t = topf(inh, bk, d.get("bank") or bn)
            fuer = str(d.get("fuer") or "")
            # Bank und Person so, wie gespeichert – damit sich der Eintrag in der Karte wieder entfernen lässt
            t["manuell"][jj] = {"betrag": _zahl(d.get("betrag")), "steuer": _zahl(d.get("steuer")), "bank": name,
                                "fuer": fuer if fuer.startswith("person.") else None}
    for t in toepfe.values():
        for jj, m in t["manuell"].items():
            if m["betrag"] is not None:
                t["brutto"][jj] = round(m["betrag"], 2)
            if m["steuer"] is not None:
                t["steuer"][jj] = round(m["steuer"], 2)
    # Sparverträge (Tagesgeld, Depot, Bausparen) – erwartete Zinsen, Vorabpauschale
    zukunft: list[dict[str, Any]] = []
    for v in vertraege or []:
        if v.get("status") in ("beendet", "unbestaetigt") or v.get("ausgeblendet"):
            continue
        hs = v.get("hauptsparte")
        if hs not in ("tagesgeld", "depot", "bausparen"):
            continue
        name = v.get("bank") or v.get("versicherer") or v.get("name") or "Bank"
        bk, bn = bank(name, vn)
        ziel = inhaber_von_personen(list(v.get("personen") or []))
        if not ziel:
            continue
        t = topf(ziel[0][0], bk, v.get("bank") or v.get("versicherer") or bn)
        werte = v.get("werte") or {}
        guthaben = _zahl(werte.get("guthaben")) if werte.get("guthaben") is not None else _zahl(v.get("guthaben"))
        zins = _zahl(v.get("zins"))
        erwartet = None
        if hs == "depot" and guthaben:
            vp = vorabpauschale(guthaben, j)
            if vp:
                t["vorab"][j + 1] = round(t["vorab"].get(j + 1, 0.0) + vp["steuerpflichtig"], 2)
                zukunft.append({"datum": vp["zufluss"], "jahr": j + 1, "vertrag": v.get("id"), "art": "vorabpauschale",
                                "titel": f"Vorabpauschale {j} für {v.get('name')}", "bank": t["bank_name"],
                                "betrag": vp["steuerpflichtig"], "fsa": True,
                                "text": f"Bei etwa {eur(guthaben, 0)} Depotwert (maßgeblich ist der Wert am "
                                        f"Jahresanfang) rund {eur(vp['steuerpflichtig'])} steuerpflichtig (Basiszins "
                                        f"{vp['basiszins'] * 100:.2f} % × 70 %, Teilfreistellung 30 % für Aktienfonds) "
                                        "– höchstens der Wertzuwachs des Jahres, weniger bei Ausschüttungen. Zählt für "
                                        f"den Auftrag {j + 1}.",
                                "tipp": f"Bis zum {_datum(vp['zufluss'])} bei {t['bank_name']} genug Auftrag für {j + 1}.",
                                "q": ["basiszins", "vorabpauschale", "vorabpauschale_zufluss"]})
        if guthaben is not None and zins is not None:
            erwartet = guthaben * zins / 100
        elif werte.get("guthabenzinsen") is not None:
            erwartet = _zahl(werte.get("guthabenzinsen"))
        t["vertraege"].append({"vertrag": v.get("id"), "name": v.get("name"), "guthaben": guthaben, "zins": zins,
                               "erwartet": round(erwartet, 2) if erwartet is not None else None})
        if erwartet is None:
            t["vertrag_bekannt"] = False
        else:
            t["erwartet_vertrag"] += erwartet

    # Je Topf: Erwartung, Status
    grenze_12 = (_tag(heute) - datetime.timedelta(days=365)).isoformat()
    for t in toepfe.values():
        _topf_bewerten(t, j, grenze_12)

    # Je Inhaber: Summen, Vorschlag, Bewertung
    for i in inhaber:
        ts = sorted((t for t in toepfe.values() if t["inhaber"] == i["id"]),
                    key=lambda t: (-(t["auftrag"] or 0), -t["erwartet"], t["bank_name"]))
        i["banken"] = ts
        i["summe"] = round(sum(t["auftrag"] for t in ts), 2)
        i["frei"] = round(i["grenze"] - i["summe"], 2)
        i["brutto"] = {jj: round(sum(t["brutto"].get(jj, 0.0) for t in ts), 2) for jj in jahre}
        i["steuer"] = {jj: round(sum(t["steuer"].get(jj, 0.0) for t in ts), 2) for jj in jahre}
        i["erwartet_jahr"] = round(sum(t["erwartet_jahr"] for t in ts), 2)
        i["erwartet"] = round(sum(t["erwartet"] for t in ts), 2)
        i["genutzt_prozent"] = round(min(100.0, i["brutto"].get(j, 0.0) / i["grenze"] * 100), 1) if i["grenze"] else 0
        _vorschlag(i, j)
        _schritte(i, j, heute)
        i["erstattung"] = _erstattung(i, j)

    pruefungen, befunde = _pruefen(inhaber, toepfe, auftraege, quelle, kapital, j, heute)
    zukunft += _zukunft(vertraege or [], krypto, j, heute)
    zukunft.sort(key=lambda z: z.get("datum") or "9999")
    for z in zukunft:
        if z.get("fsa") is True and z.get("datum") and heute <= z["datum"] <= (
                _tag(heute) + datetime.timedelta(days=400)).isoformat() and z.get("art") != "vorabpauschale":
            befunde.append(_befund(
                "fsa_auszahlung", str(z.get("vertrag") or z["datum"]), "info", f"Auszahlung mit Kapitalertrag: {z['titel']}",
                z["text"], z.get("tipp") or "", [z["vertrag"]] if z.get("vertrag") else [],
                frist=(_tag(z["datum"]) - datetime.timedelta(days=60)).isoformat(), q=z.get("q") or ["fsa"]))
    fristen = _fristen(inhaber, toepfe, vertraege or [], zukunft, j, heute)
    bewertung = min((i["bewertung"] for i in inhaber), key=lambda s: STATUS_RANG.get(s, 9), default="ok")
    haupt = idx.get(standard) or inhaber[0]
    return {
        "jahr": j, "jahre": jahre, "veranlagung": "zusammen" if zusammen else "einzeln", "bewertung": bewertung,
        "quelle": {"art": quelle.get("art"), "stand": quelle.get("stand"), "datei": quelle.get("datei"),
                   "posten": len(kapital), "laedt": bool(quelle.get("laedt") and not quelle.get("art"))},
        "personen": [{"id": pid, "name": personen.get(pid), **rol.get(pid, {})} for pid in personen],
        "inhaber": [_inhaber_aus(i, j) for i in inhaber],
        "auftraege": auftraege, "pruefungen": pruefungen, "befunde": befunde, "zukunft": zukunft,
        "alternativen": _alternativen(inhaber, toepfe, vertraege or [], krypto, j),
        "wissen": wissen.FSA_WISSEN, "stand_wissen": wissen.FSA_STAND, "fristen": fristen,
        "konten": _konten_liste(toepfe, idx, j),
        "steuersatz": {"ohne": wissen.STEUER["abgeltung_gesamt"], "kist8": wissen.STEUER["abgeltung_kist8"],
                       "kist9": wissen.STEUER["abgeltung_kist9"]},
        "zusammenfassung": {
            "grenze": haupt["grenze"], "summe": haupt["summe"], "frei": haupt["frei"], "inhaber": haupt["name"],
            "eingetragen": [{"bank": a["bank"], "schluessel": a["schluessel"], "betrag": a["betrag"], "seit": a["seit"],
                             "fuer": (idx.get(a["inhaber"]) or {}).get("name") or a["inhaber"],
                             "genutzt": _genutzt(toepfe.get((a["inhaber"], a["bank_key"])), j)}
                            for a in auftraege],
            "bewertung": bewertung, "offen": sum(1 for p in pruefungen if p["status"] in ("handeln", "pruefen")),
            "erwartet": haupt["erwartet"], "brutto_jahr": haupt["brutto"].get(j, 0.0),
            "steuer_jahr": haupt["steuer"].get(j, 0.0)},
        "q": "fsa",
    }


def _genutzt(t: dict[str, Any] | None, j: int) -> float | None:
    if not t:
        return None
    br = t["brutto"].get(j)
    return round(min(br, t["auftrag"]), 2) if br is not None and t["auftrag"] else (round(br, 2) if br else None)


def _leer(konto: dict[str, Any]) -> bool:
    ks = _zahl(konto.get("kontostand"))
    return ks is not None and abs(ks) < 1.0


def _topf_bewerten(t: dict[str, Any], j: int, grenze_12: str) -> None:
    """Erwartete Erträge (laufendes Jahr, nächste 12 Monate) und Status eines Topfs (Person × Bank).

    Erwartet für die nächsten 12 Monate: die Erträge der letzten 12 Monate – ohne Zinsen von Konten, die inzwischen
    leer sind –, bei Konten nur aus Verträgen Guthaben × Zins, dazu die Vorabpauschale. Bis Jahresende: was im Jahr
    schon kam plus das, was im Vorjahr in den restlichen Wochen kam (z. B. Zinsen zum Jahresabschluss).
    """
    aktiv = {k for k, info in t["konten"].items() if not _leer(info)}
    vor_jahr_ende = f"{j - 1}-12-31"
    letzte12 = rest_jahr = 0.0
    for p in t["posten"]:
        if p["art"] not in ERTRAGSARTEN:
            continue
        laeuft = p["art"] != "zins" or p["konto"] in aktiv
        if laeuft and p["datum"] > grenze_12:
            letzte12 += p["brutto"] * p["anteil"]
        if laeuft and grenze_12 < p["datum"] <= vor_jahr_ende:
            rest_jahr += p["brutto"] * p["anteil"]
    erwartet_jahr = t["brutto"].get(j, 0.0) + rest_jahr
    if j in t["manuell"] and t["manuell"][j]["betrag"] is not None:
        erwartet_jahr = t["manuell"][j]["betrag"]
    nur_vertrag = not t["posten"] and t["vertraege"]
    erwartet = letzte12 + (t["erwartet_vertrag"] if nur_vertrag else 0.0) + t["vorab"].get(j + 1, 0.0)
    if nur_vertrag:
        erwartet_jahr = max(erwartet_jahr, t["erwartet_vertrag"])
    t["erwartet_jahr"] = round(erwartet_jahr, 2)
    t["erwartet"] = round(erwartet, 2)
    if nur_vertrag and t["erwartet_vertrag"]:
        t["erwartet_grund"] = "laut Vertrag (Guthaben × Zins)"
    elif t["posten"]:
        t["erwartet_grund"] = "letzte 12 Monate laut Konto" + (" ohne leere Konten" if len(aktiv) < len(t["konten"])
                                                               else "")
    else:
        t["erwartet_grund"] = "keine Erträge bekannt"
    t["auftrag"] = round(sum(a["betrag"] for a in t["auftraege"]), 2)
    t["seit"] = min((a["seit"] for a in t["auftraege"] if a.get("seit")), default=None)
    st_j, st_v = t["steuer"].get(j, 0.0), t["steuer"].get(j - 1, 0.0)
    br_j, br_v = t["brutto"].get(j, 0.0), t["brutto"].get(j - 1, 0.0)
    t["leere_konten"] = sorted(k for k in t["konten"] if k not in aktiv)
    if st_j > 0.004 or st_v > 0.004:
        if not t["auftrag"]:
            t["status"] = "steuer_ohne_auftrag"
        elif t["auftrag"] < max(br_j, br_v, t["erwartet"]):
            t["status"] = "steuer_auftrag_zu_klein"
        else:
            t["status"] = "steuer_trotz_auftrag"
    elif (br_j > 0 or br_v > 0) and not t["auftrag"]:
        t["status"] = "ohne_auftrag"
    elif t["auftrag"] and not br_j and not br_v and not t["erwartet"] and not t["vertraege"]:
        t["status"] = "ungenutzt"
    elif t["auftrag"] and br_j >= 0.8 * t["auftrag"]:
        t["status"] = "fast_voll"
    else:
        t["status"] = "ok"


def _vorschlag(i: dict[str, Any], j: int) -> None:
    """Verteilung des Pauschbetrags – mit möglichst wenig Gängen zur Bank.

    Nötig ist je Bank, was dort zu erwarten ist, plus 25 % Puffer (auf 50 € aufgerundet, mindestens 50 €, sobald es
    Erträge oder einbehaltene Steuer gibt). Bestehende Aufträge bleiben, solange der Pauschbetrag reicht; gesenkt wird
    nur, was sonst darüber ginge – Aufträge ohne Erträge und Verträge ganz, dann der größte Überschuss nur so weit wie
    nötig, Aufträge für Verträge mit unbekannten Zinsen zuletzt. Der Rest kommt als Reserve zu der Bank, bei der
    ohnehin ein Auftrag geändert werden muss (die mit den
    meisten Erträgen); muss nirgends etwas geändert werden, bleibt er frei. Liegt bei einer Bank
    vermutlich schon ein Auftrag, der hier fehlt (Erträge ohne Steuerabzug, nichts eingetragen), bleibt der Rest offen,
    bis er eingetragen ist – sonst könnte die Summe über den Pauschbetrag gehen. Reicht er nicht, anteilig.
    """
    ts = i["banken"]
    g = i["grenze"]
    bedarf: dict[str, int] = {}
    for t in ts:
        basis = max(t["erwartet"], t["erwartet_jahr"])
        steuer = t["steuer"].get(j, 0.0) > 0.004 or t["steuer"].get(j - 1, 0.0) > 0.004
        bedarf[t["bank"]] = 0 if basis <= 0.005 and not steuer else max(MINDEST, _aufrunden(basis * PUFFER))
    summe_bedarf = sum(bedarf.values())
    i["ueber_grenze"] = summe_bedarf > g
    vorschlag = {t["bank"]: max(bedarf[t["bank"]], int(round(t["auftrag"]))) for t in ts}
    nachsehen = {t["bank"] for t in ts if t["status"] == "ohne_auftrag" and not t["auftrag"]}
    reserve_bei = None
    if i["ueber_grenze"]:
        for k in vorschlag:
            vorschlag[k] = int(math.floor(bedarf[k] * g / summe_bedarf / 10) * 10)
        groesste = max(vorschlag, key=lambda k: bedarf[k])
        vorschlag[groesste] += g - sum(vorschlag.values())
    else:
        zuviel = sum(vorschlag.values()) - g

        def stufe(t: dict[str, Any]) -> int:
            # 0: ohne Erträge und ohne Verträge – ganz auflösen; 1: Überschuss – nur so weit wie nötig;
            # 2: Verträge mit unbekannten Zinsen (z. B. Bausparen) – zuletzt
            if not bedarf[t["bank"]]:
                return 2 if t["vertraege"] else 0
            return 1

        for t in sorted(ts, key=lambda t: (stufe(t), -(vorschlag[t["bank"]] - bedarf[t["bank"]]))):
            if zuviel <= 0:
                break
            k = t["bank"]
            # senken geht nur bis zu dem Betrag, der im Jahr schon genutzt wurde
            unten = max(bedarf[k], int(math.ceil(min(t["brutto"].get(j, 0.0), t["auftrag"]))))
            neu = unten if stufe(t) == 0 else max(unten, vorschlag[k] - zuviel)
            if vorschlag[k] > neu:
                zuviel -= vorschlag[k] - neu
                vorschlag[k] = neu
        rest = g - sum(vorschlag.values())
        # Reserve nur dorthin, wo der Auftrag ohnehin geändert wird (neu, erhöhen oder senken)
        kandidaten = [t for t in ts if abs(vorschlag[t["bank"]] - t["auftrag"]) >= 0.5 and t["bank"] not in nachsehen]
        if rest > 0 and kandidaten and not nachsehen:
            ziel = max(kandidaten, key=lambda t: (max(t["erwartet"], t["erwartet_jahr"]), bedarf[t["bank"]]))
            vorschlag[ziel["bank"]] += rest
            reserve_bei = ziel["bank"]
    i["reserve_bei"] = reserve_bei
    i["vorschlag_summe"] = sum(vorschlag.values())
    i["nachsehen"] = [t["bank_name"] for t in ts if t["bank"] in nachsehen]
    for t in ts:
        v = vorschlag.get(t["bank"], 0)
        t["bedarf"] = bedarf.get(t["bank"], 0)
        t["vorschlag"] = v
        t["differenz"] = round(v - t["auftrag"], 2)
        t["reserve"] = t["bank"] == reserve_bei
        t["vertrag_offen"] = bool(t["vertraege"]) and not t["vertrag_bekannt"]
        genutzt = min(t["brutto"].get(j, 0.0), t["auftrag"])
        if not v and not t["auftrag"]:
            t["schritt"], t["aktion"] = "keiner", "kein Auftrag nötig"
        elif t["bank"] in nachsehen:
            t["schritt"] = "nachsehen"
            t["aktion"] = f"nachsehen und eintragen – dort liegt vermutlich schon ein Auftrag (nötig: mindestens {eur(v, 0)})"
        elif t["status"] == "steuer_trotz_auftrag":
            t["schritt"] = "pruefen"
            t["aktion"] = "Auftrag bei der Bank prüfen" + (f" – danach {eur(v, 0)}" if abs(t["differenz"]) >= 1 else "")
        elif not t["auftrag"]:
            t["schritt"], t["aktion"] = "neu", f"neu erteilen: {eur(v, 0)}"
        elif abs(t["differenz"]) < 1:
            t["schritt"] = "passt"
            t["aktion"] = ("passt – behalten, die Zinsen aus dem Vertrag sind nicht bekannt"
                           if t["vertrag_offen"] and not t["bedarf"] else
                           "passt – zurzeit ohne Erträge, kann bleiben" if not t["bedarf"] else "passt")
        elif t["differenz"] > 0:
            t["schritt"], t["aktion"] = "erhoehen", f"erhöhen auf {eur(v, 0)}"
        else:
            t["schritt"], t["aktion"] = "senken", f"senken auf {eur(max(v, math.ceil(genutzt)), 0)}"


_SCHRITT_RANG = {"nachsehen": 0, "neu": 1, "erhoehen": 1, "pruefen": 2, "senken": 3, "passt": 4}


def _wer(i: dict[str, Any]) -> str:
    """Wer den Auftrag erteilt und unterschreibt."""
    if i["id"] == "paar":
        return ("Gemeinsamer Auftrag: ihr unterschreibt beide, mit beiden Steuer-IDs – er gilt für gemeinsame Konten und "
                "für Konten nur eines von euch.")
    if i["id"] == "haushalt":
        return "Auftrag mit der eigenen Steuer-ID."
    return (f"Auftrag auf {i['name']}, mit der Steuer-ID von {i['name']} – bei Minderjährigen unterschreiben die "
            "Eltern.")


def _naechste_gutschrift(t: dict[str, Any], j: int, heute: str) -> str | None:
    """Wann im Rest des Jahres wieder Erträge kommen – nach den Gutschriften des Vorjahres (ohne leere Konten)."""
    md = heute[5:10]
    leer = set(t.get("leere_konten") or [])
    kommend = sorted(p["datum"][5:10] for p in t["posten"] if p["art"] in ERTRAGSARTEN
                     and p["datum"][:4] == str(j - 1) and p["datum"][5:10] >= md and p["konto"] not in leer)
    return f"{kommend[0][3:5]}.{kommend[0][:2]}." if kommend else None


def _schritte(i: dict[str, Any], j: int, heute: str) -> None:
    """„So verteilen“: was bei welcher Bank zu tun ist, in der Reihenfolge, in der es zu tun ist."""
    g = i["grenze"]
    aus: list[dict[str, Any]] = []
    for t in i["banken"]:
        s = t["schritt"]
        if s == "keiner":
            continue
        a, v = t["auftrag"], t["vorschlag"]
        steuer_jetzt = t["steuer"].get(j, 0.0) > 0.004
        steuer = steuer_jetzt or t["steuer"].get(j - 1, 0.0) > 0.004
        termin = _naechste_gutschrift(t, j, heute) if s in ("neu", "erhoehen") else None
        if s == "nachsehen":
            br = _jahre_text(t["brutto"], [j - 1, j])
            # die einzige Bank mit Erträgen bekommt gleich den ganzen freien Rest
            andere = [x for x in i["banken"] if x is not t]
            einzig = not any(x["bedarf"] for x in andere)
            sonst = (f"einen über {eur(g - sum(x['vorschlag'] for x in andere), 0)} erteilen" if einzig else
                     f"einen über mindestens {eur(v, 0)} erteilen")
            text = (f"Nachsehen, welcher Freistellungsauftrag dort schon liegt: Die Erträge ({br}) kommen ohne "
                    "Steuerabzug an – also gibt es vermutlich einen. Den Betrag zeigt das Online-Banking (meist "
                    f"„Service“ oder „Steuern“ → „Freistellungsauftrag“); hier eintragen. Liegt keiner vor: {sonst}.")
        elif s in ("neu", "erhoehen"):
            text = (f"Freistellungsauftrag über {eur(v, 0)} erteilen." if s == "neu" else
                    f"Auftrag von {eur(a, 0)} auf {eur(v, 0)} erhöhen.")
            if t["reserve"] and v > t["bedarf"]:
                text += f" Nötig wären {eur(t['bedarf'], 0)}, der Rest ist Reserve für mehr Erträge."
            if termin:
                text += f" Möglichst vor der nächsten Gutschrift (um den {termin})."
            if steuer_jetzt:
                text += (f" Noch {j} erteilt, gilt er fürs ganze Jahr – die Bank erstattet die schon einbehaltene "
                         f"Steuer (nachträglich geht das bis 31.01.{j + 1}).")
            elif termin:
                text += f" Klappt das nicht mehr: für {j} geht es nachträglich bis 31.01.{j + 1}, die Bank erstattet dann."
        elif s == "pruefen":
            text = (f"Trotz Auftrag über {eur(a, 0)} wurde Steuer einbehalten – bei der Bank klären, ob er gilt (Name, "
                    "Steuer-ID, seit Jahresanfang).")
        elif s == "senken":
            text = f"Auftrag von {eur(a, 0)} auf {eur(v, 0)} senken – sonst ginge die Summe über {eur(g, 0)}."
        elif t["vertrag_offen"] and not t["bedarf"]:
            namen = _liste([str(x.get("name") or "Vertrag") for x in t["vertraege"]])
            text = (f"{eur(a, 0)} – so lassen. Zinsen aus {namen} sind hier nicht bekannt (Guthaben oder Zins fehlen "
                    "im Vertrag); der Jahreskontoauszug zeigt, ob welche kommen.")
        elif not t["bedarf"]:
            text = f"{eur(a, 0)} – zurzeit ohne Erträge; kann bleiben, solange der Pauschbetrag reicht."
        else:
            text = f"{eur(a, 0)} – passt, nichts zu tun."
        aus.append({"bank": t["bank_name"], "art": s, "jetzt": a, "ziel": v, "text": text,
                    "dringend": s in ("neu", "erhoehen", "pruefen") and (steuer or bool(termin))})
    aus.sort(key=lambda x: (_SCHRITT_RANG.get(x["art"], 9), not x["dringend"]))
    i["schritte"] = aus
    i["wer"] = _wer(i)
    frei = max(0, g - i["vorschlag_summe"])
    if not aus:
        i["plan_text"] = "Keine Erträge bekannt – zurzeit ist kein Auftrag nötig."
    elif i["nachsehen"]:
        i["plan_text"] = (f"Erst bei {_liste(i['nachsehen'])} nachsehen und den Betrag eintragen – danach rechnet die "
                          f"Karte die Verteilung neu. Bis dahin sind {eur(i['vorschlag_summe'], 0)} von {eur(g, 0)} "
                          "verplant.")
    elif i["ueber_grenze"]:
        i["plan_text"] = (f"Die erwarteten Erträge liegen über {eur(g, 0)} – verteilt ist der ganze Pauschbetrag, "
                          "anteilig nach den Erträgen; was darüber liegt, wird versteuert.")
    else:
        i["plan_text"] = (f"Danach: {eur(i['vorschlag_summe'], 0)} von {eur(g, 0)} verteilt"
                          + (f" – {eur(frei, 0)} bleiben frei. Das ist in Ordnung: Was frei bleibt, geht nicht "
                             "verloren, einbehaltene Steuer gibt es dann über die Steuererklärung zurück."
                             if frei > 0 else "."))


def _erstattung(i: dict[str, Any], j: int) -> list[dict[str, Any]]:
    """Einbehaltene Steuer der letzten Jahre, die über die Steuererklärung zurückkäme (Pauschbetrag nicht
    ausgeschöpft). Laufendes Jahr: nachträglicher Auftrag bis 31.01. – die Bank erstattet selbst."""
    aus = []
    for jj in range(j - wissen.STEUER["antragsveranlagung_jahre"], j + 1):
        st = i["steuer"].get(jj, 0.0)
        if st <= 0.004:
            continue
        brutto = i["brutto"].get(jj, 0.0)
        besteuert = min(brutto, st / wissen.STEUER["abgeltung_gesamt"]) if brutto else st / wissen.STEUER[
            "abgeltung_gesamt"]
        frei_genutzt = max(0.0, brutto - besteuert)
        luecke = max(0.0, i["grenze"] - frei_genutzt)
        anteil = min(1.0, luecke / besteuert) if besteuert else 0.0
        betrag = round(st * anteil, 2)
        if betrag <= 0:
            continue
        if jj == j:
            wie, frist = (f"Auftrag noch bis 31.01.{j + 1} erteilen oder erhöhen – die Bank erstattet die Steuer "
                          f"selbst; sonst über die Steuererklärung {j}"), f"{j + 1}-01-31"
        elif i["art"] == "eigen":
            wie, frist = (f"Steuererklärung {jj} für {i['name']} (freiwillig, Anlage KAP – bis zu vier Jahre "
                          "rückwirkend)"), f"{jj + wissen.STEUER['antragsveranlagung_jahre']}-12-31"
        else:
            wie, frist = (f"in der Steuererklärung {jj}: Anlage KAP, Antrag auf Überprüfung des Steuereinbehalts – "
                          "dafür die Steuerbescheinigung der Bank anfordern"), None
        aus.append({"jahr": jj, "betrag": betrag, "wie": wie, "frist": frist})
    return aus


def _erstattung_satz(erst: list[dict[str, Any]], i: dict[str, Any]) -> str:
    jahre = _liste([str(e["jahr"]) for e in erst])
    summe = round(sum(e["betrag"] for e in erst), 2)
    if i["art"] == "eigen" and i["id"] != "haushalt":
        wie = (f"über eine Steuererklärung für {i['name']} je Jahr (freiwillig, Anlage KAP, bis zu vier Jahre "
               "rückwirkend)")
    else:
        wie = ("in der Steuererklärung des Jahres (Anlage KAP, Antrag auf Überprüfung des Steuereinbehalts – dafür die "
               "Steuerbescheinigung der Bank anfordern)")
    return f"Für {jahre} gäbe es {eur(summe)} zurück – {wie}" + (" – bei so kleinen Beträgen lohnt das kaum." if summe < 5
                                                                  else ".")


def _inhaber_aus(i: dict[str, Any], j: int) -> dict[str, Any]:
    """Inhaber für Karte und Dienst – Töpfe ohne interne Zwischenwerte."""
    banken = []
    for t in i["banken"]:
        banken.append({
            "bank": t["bank"], "bank_name": t["bank_name"], "auftrag": t["auftrag"], "seit": t["seit"],
            "auftraege": [{"schluessel": a["schluessel"], "betrag": a["betrag"], "seit": a["seit"], "bank": a["bank"],
                           "fuer": a["fuer"]} for a in t["auftraege"]],
            "brutto": {str(k): v for k, v in sorted(t["brutto"].items())},
            "steuer": {str(k): v for k, v in sorted(t["steuer"].items())},
            "manuell": {str(k): v for k, v in sorted(t["manuell"].items())},
            "erwartet": t["erwartet"], "erwartet_jahr": t["erwartet_jahr"], "erwartet_grund": t["erwartet_grund"],
            "status": t["status"], "bedarf": t["bedarf"], "vorschlag": t["vorschlag"], "differenz": t["differenz"],
            "reserve": t["reserve"], "aktion": t["aktion"], "schritt": t["schritt"], "vertrag_offen": t["vertrag_offen"],
            "vertraege": t["vertraege"],
            "konten": [{"konto": k["konto"], "kontostand": k.get("kontostand"), "bis": k.get("bis"),
                        "brutto": {str(a): b for a, b in sorted(k["brutto"].items())},
                        "steuer": {str(a): b for a, b in sorted(k["steuer"].items())}, "leer": _leer(k)}
                       for k in t["konten"].values()],
            "leere_konten": t["leere_konten"],
            "posten": sorted(t["posten"], key=lambda p: p["datum"], reverse=True)[:24],
            "text": _status_text(t, i, j),
        })
    return {"id": i["id"], "name": i["name"], "personen": i["personen"], "art": i["art"], "grenze": i["grenze"],
            "summe": i["summe"], "frei": i["frei"], "brutto": {str(k): v for k, v in i["brutto"].items()},
            "steuer": {str(k): v for k, v in i["steuer"].items()}, "erwartet": i["erwartet"],
            "erwartet_jahr": i["erwartet_jahr"], "genutzt_prozent": i["genutzt_prozent"],
            "bewertung": i["bewertung"], "bewertung_text": i["bewertung_text"], "vorschlag_summe": i["vorschlag_summe"],
            "reserve_bei": i["reserve_bei"], "ueber_grenze": i["ueber_grenze"], "erstattung": i["erstattung"],
            "nachsehen": i["nachsehen"], "schritte": i["schritte"], "wer": i["wer"], "plan_text": i["plan_text"],
            "banken": banken}


def _jahre_text(werte: dict[int, float], jahre: list[int]) -> str:
    return ", ".join(f"{jj}: {eur(werte[jj])}" for jj in jahre if werte.get(jj, 0) > 0.004)


def _status_text(t: dict[str, Any], i: dict[str, Any], j: int) -> str:
    jahre = [j - 1, j]
    st = _jahre_text(t["steuer"], jahre)
    br = _jahre_text(t["brutto"], jahre)
    s = t["status"]
    if s == "steuer_ohne_auftrag":
        return f"Steuer einbehalten ({st}) – kein Auftrag eingetragen."
    if s == "steuer_auftrag_zu_klein":
        return f"Steuer einbehalten ({st}) – Auftrag {eur(t['auftrag'], 0)} reicht nicht für die Erträge ({br})."
    if s == "steuer_trotz_auftrag":
        return (f"Steuer einbehalten ({st}), obwohl ein Auftrag über {eur(t['auftrag'], 0)} eingetragen ist – Auftrag "
                "bei der Bank prüfen (Datum, Betrag, Steuer-ID).")
    if s == "ohne_auftrag":
        return (f"Erträge ohne Steuerabzug ({br}) – dort liegt vermutlich schon ein Auftrag. Bitte mit Betrag "
                "eintragen – das Online-Banking der Bank zeigt ihn unter „Freistellungsauftrag“.")
    if s == "ungenutzt":
        return f"Auftrag über {eur(t['auftrag'], 0)}, aber seit {j - 1} keine Erträge – der Betrag fehlt woanders."
    if s == "fast_voll":
        return f"{j} schon {eur(t['brutto'].get(j, 0))} von {eur(t['auftrag'], 0)} genutzt."
    if t["auftrag"]:
        return f"Auftrag {eur(t['auftrag'], 0)} – erwartet etwa {eur(t['erwartet'])} ({t['erwartet_grund']})."
    if t["vertraege"]:
        teile = []
        for v in t["vertraege"]:
            if v.get("erwartet") is not None:
                teile.append(f"{v['name']}: etwa {eur(v['erwartet'])} Zinsen im Jahr")
            elif v.get("guthaben") is not None:
                teile.append(f"{v['name']}: Guthaben {eur(v['guthaben'])}, Zins nicht eingetragen")
            else:
                teile.append(f"{v['name']}: Guthaben und Zins unbekannt")
        return "; ".join(teile) + "."
    return "Keine Erträge bekannt."


# ---------------------------------------------------------------- Prüfung

def _befund(regel: str, schluessel: str, schwere: str, titel: str, text: str, tipp: str, vertraege: list[str],
            ersparnis: float | None = None, frist: str | None = None, q: list[str] | None = None,
            **extra: Any) -> dict[str, Any]:
    b = {"id": f"{regel}:{schluessel}", "regel": regel, "schwere": schwere, "titel": titel, "text": text,
         "tipp": tipp, "vertraege": list(vertraege), "kategorie": "vorsorge", "personen": [],
         "ersparnis": round(ersparnis, 2) if ersparnis else None, "ersparnis_art": "geschaetzt" if ersparnis else None,
         "quellen": [x for x in (wissen.quelle(k) for k in (q or ["fsa"])) if x], "frist": frist}
    b.update(extra)
    return b


def _pruefen(inhaber: list[dict[str, Any]], toepfe: dict[tuple[str, str], dict[str, Any]],
             auftraege: list[dict[str, Any]], quelle: dict[str, Any], kapital: list[dict[str, Any]], j: int,
             heute: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pr: list[dict[str, Any]] = []
    befunde: list[dict[str, Any]] = []
    frist_jahr = f"{j}-12-31"

    def punkt(status: str, titel: str, text: str, **extra: Any) -> None:
        pr.append({"status": status, "titel": titel, "text": text, **extra})

    # Daten
    if quelle.get("laedt") and not quelle.get("art"):
        punkt("info", "Kontodaten werden gelesen", "Nach einem Neustart liest die Integration den Finanzguru-Export bzw. "
              "peBs Kontoauszüge in den ersten Minuten neu ein – die Zahlen zu Zinsen und Steuern kommen gleich.",
              inhaber=None)
    elif not quelle.get("art"):
        punkt("pruefen", "Keine Kontodaten", "Ohne Finanzguru-Export bzw. peBs Kontoauszüge sind keine Zinsen, Dividenden "
              "oder einbehaltene Steuern bekannt. Export in den Drive-Ordner legen oder Erträge von Hand eintragen "
              "(Jahressteuerbescheinigung).", inhaber=None)
    elif quelle.get("stand") and (_tag(heute) - _tag(quelle["stand"])).days > 60:
        punkt("pruefen", "Kontodaten veraltet", f"Die Buchungen reichen bis {_datum(quelle['stand'])} – für die "
              "Prüfung einen neuen Finanzguru-Export ablegen.", inhaber=None, befund="fsa_quelle:alt")
        befunde.append(_befund("fsa_quelle", "alt", "info", "Freistellungsaufträge: Kontodaten veraltet",
                               f"Die Kapitalerträge stammen aus Buchungen bis {_datum(quelle['stand'])}.",
                               "Neuen Finanzguru-Export in den Drive-Ordner legen.", []))
    else:
        punkt("ok", "Kontodaten aktuell", f"{len(kapital)} Buchungen zu Zinsen, Dividenden und Steuern"
              + (f", Stand {_datum(quelle['stand'])}" if quelle.get("stand") else "") + ".", inhaber=None)
    ohne_auftraege = not auftraege
    if ohne_auftraege:
        mit_ertrag = sorted({t["bank_name"] for t in toepfe.values() if t["brutto"].get(j) or t["brutto"].get(j - 1)})
        befunde.append(_befund(
            "steuer_fsa", "fehlt", "mittel" if mit_ertrag or not kapital else "info", "Freistellungsaufträge eintragen",
            "Es sind keine Freistellungsaufträge eingetragen."
            + (f" Laut Konto gab es {j - 1}/{j} Kapitalerträge bei {_liste(mit_ertrag)}." if mit_ertrag else "")
            + " Ohne Auftrag behält die Bank Kapitalertragsteuer ein.",
            "Im Tab „Freistellungsaufträge“ die bestehenden Aufträge je Bank eintragen – der Vorschlag zeigt eine "
            "passende Verteilung.", [], q=["fsa", "sparerpb"]))
    for i in inhaber:
        ts = i["banken"]
        zusatz = "" if i["id"] == "paar" else f":{i['id']}"
        name = i["name"]
        if i["summe"] > i["grenze"]:
            punkt("handeln", f"{name}: Aufträge über dem Pauschbetrag",
                  f"Eingetragen {eur(i['summe'], 0)}, erlaubt {eur(i['grenze'], 0)}.", inhaber=i["id"],
                  befund="steuer_fsa:zu_hoch" + zusatz)
            befunde.append(_befund("steuer_fsa", "zu_hoch" + zusatz, "hoch", f"{name}: Freistellungsaufträge über dem "
                                   "Pauschbetrag", f"Eingetragen sind {eur(i['summe'])}, erlaubt {eur(i['grenze'])}.",
                                   "Aufträge senken – sonst fordert das Finanzamt die zu wenig gezahlte Steuer nach.",
                                   [], q=["fsa_regeln"]))
        elif i["summe"]:
            punkt("ok", f"{name}: Summe der Aufträge", f"{eur(i['summe'], 0)} von {eur(i['grenze'], 0)} verteilt"
                  + (f", {eur(i['frei'], 0)} noch frei." if i["frei"] > 0 else "."), inhaber=i["id"])
        else:
            punkt("info", f"{name}: noch keine Aufträge eingetragen",
                  f"Pauschbetrag {eur(i['grenze'], 0)}. Was je Bank zu tun ist, steht bei den Banken.", inhaber=i["id"])
        for t in ts:
            s = t["status"]
            if s.startswith("steuer_"):
                st_j, st_v = t["steuer"].get(j, 0.0), t["steuer"].get(j - 1, 0.0)
                spuerbar = max(st_j, st_v) >= SPUERBAR
                erst = [e for e in i["erstattung"] if e["jahr"] < j]
                erst_summe = round(sum(e["betrag"] for e in erst), 2)
                text = _status_text(t, i, j)
                tipp_teile = []
                if s == "steuer_trotz_auftrag":
                    tipp_teile.append(f"Bei {t['bank_name']} nachsehen, ob der Auftrag wirklich gilt (für {name}, mit "
                                      "Steuer-ID, seit Jahresanfang).")
                else:
                    ziel = t["vorschlag"] or t["bedarf"] or MINDEST
                    wer = ("gemeinsam, beide unterschreiben" if i["id"] == "paar" else
                           f"für {name}, mit der Steuer-ID; bei Kindern unterschreiben die Eltern")
                    tipp_teile.append(f"Freistellungsauftrag bei {t['bank_name']} über {eur(ziel, 0)} erteilen ({wer}).")
                if st_j > 0.004 or (t["erwartet_jahr"] > t["brutto"].get(j, 0.0)):
                    tipp_teile.append(f"Ein Auftrag noch in {j} gilt fürs ganze Jahr {j} (nachträglich bis 31.01.{j + 1}) "
                                      "– schon einbehaltene Steuer erstattet die Bank.")
                if erst_summe:
                    tipp_teile.append(_erstattung_satz(erst, i))
                punkt("handeln" if spuerbar else "pruefen", f"{name}: Steuer bei {t['bank_name']}", text,
                      tipp=" ".join(tipp_teile), inhaber=i["id"], bank=t["bank"],
                      befund=f"fsa_steuer:{i['id']}:{t['bank']}")
                frist = frist_jahr if heute <= frist_jahr else f"{j + 1}-01-31"
                befunde.append(_befund(
                    "fsa_steuer", f"{i['id']}:{t['bank']}", "mittel" if spuerbar else "info",
                    f"{name}: Kapitalertragsteuer bei {t['bank_name']} einbehalten", text, " ".join(tipp_teile), [],
                    ersparnis=max(st_v, st_j) if spuerbar else None, frist=frist,
                    q=["fsa_im_jahr", "fsa_nachtraeglich", "kapest_zurueck"] + (["fsa_kinder"] if i["art"] == "eigen"
                                                                                  and i["id"] != "haushalt" else []),
                    erstattung=erst_summe or None, inhaber=i["id"], bank=t["bank"]))
            elif s == "ohne_auftrag":
                punkt("pruefen", f"{name}: Auftrag bei {t['bank_name']} eintragen", _status_text(t, i, j),
                      inhaber=i["id"], bank=t["bank"])
            elif s == "ungenutzt":
                punkt("info", f"{name}: Auftrag bei {t['bank_name']} ungenutzt", _status_text(t, i, j),
                      tipp="Auftrag senken und den Betrag dort eintragen, wo Erträge anfallen.", inhaber=i["id"],
                      bank=t["bank"])
            elif s == "fast_voll":
                voll_id = t["auftraege"][0]["schluessel"] if t["auftraege"] else t["bank"]
                punkt("pruefen", f"{name}: Auftrag bei {t['bank_name']} fast aufgebraucht", _status_text(t, i, j),
                      tipp="Wenn bei anderen Banken noch Spielraum ist: umverteilen.", inhaber=i["id"], bank=t["bank"],
                      befund=f"steuer_fsa_voll:{voll_id}")
                befunde.append(_befund("steuer_fsa_voll", voll_id,
                                       "mittel", f"Freistellungsauftrag {t['bank_name']} fast aufgebraucht",
                                       _status_text(t, i, j), "Wenn bei anderen Banken noch Spielraum ist: umverteilen.",
                                       [], q=["fsa"]))
        if ts and i["ueber_grenze"]:
            punkt("info", f"{name}: Erträge über dem Pauschbetrag",
                  f"Erwartet etwa {eur(i['erwartet'])} im Jahr – mehr als {eur(i['grenze'], 0)}. Der Rest wird mit "
                  "26,375 % (plus ggf. Kirchensteuer) besteuert; Möglichkeiten unter „Alternativen“.", inhaber=i["id"])
        if ts or i["brutto"].get(j):
            punkt("info", f"{name}: Ausschöpfung {j}",
                  f"Bisher {eur(i['brutto'].get(j, 0.0))} Kapitalerträge ({_prozent(i['genutzt_prozent'])} von "
                  f"{eur(i['grenze'], 0)}), erwartet bis Jahresende etwa {eur(i['erwartet_jahr'])}; in den nächsten "
                  f"zwölf Monaten etwa {eur(i['erwartet'])}.", inhaber=i["id"])
        stufen = [p["status"] for p in pr if p.get("inhaber") == i["id"]]
        i["bewertung"] = min(stufen or ["ok"], key=lambda s: STATUS_RANG.get(s, 9))
        if i["bewertung"] == "info":
            i["bewertung"] = "ok"
        i["bewertung_text"] = {"handeln": "Handlungsbedarf", "pruefen": "bitte prüfen",
                               "ok": "passt"}.get(i["bewertung"], i["bewertung"])
    pr.sort(key=lambda p: STATUS_RANG.get(p["status"], 9))
    return pr, befunde


# ---------------------------------------------------------------- Künftige Erträge aus Verträgen

def vorabpauschale(wert: float, jahr: int, teilfreistellung: float | None = None) -> dict[str, Any] | None:
    """Geschätzte Vorabpauschale eines thesaurierenden Fonds für ``jahr`` (Zufluss Anfang des Folgejahres)."""
    bz = wissen.STEUER["basiszins"].get(jahr)
    if not bz or not wert:
        return None
    tf = wissen.STEUER["teilfreistellung_aktienfonds"] if teilfreistellung is None else teilfreistellung
    basisertrag = wert * bz * 0.7
    return {"basiszins": bz, "basisertrag": round(basisertrag, 2), "steuerpflichtig": round(basisertrag * (1 - tf), 2),
            "zufluss": wissen.STEUER["vorabpauschale_zufluss"].get(jahr) or f"{jahr + 1}-01-02"}


def _jahre_zwischen(a: str | None, b: str | None) -> float | None:
    if not a or not b:
        return None
    try:
        return max(0.0, (_tag(b) - _tag(a)).days / 365.25)
    except ValueError:
        return None


def _zukunft(vertraege: list[dict[str, Any]], krypto: dict[str, Any] | None, j: int, heute: str
             ) -> list[dict[str, Any]]:
    """Was in den nächsten Jahren an Kapitalerträgen aus Verträgen kommt – und ob dafür ein Auftrag nötig ist."""
    aus: list[dict[str, Any]] = []
    ohne_kap = []
    for v in vertraege:
        if v.get("status") in ("beendet", "unbestaetigt") or v.get("ausgeblendet"):
            continue
        hs = v.get("hauptsparte")
        werte = v.get("werte") or {}
        name = v.get("name") or ""
        vers = v.get("versicherer") or "dem Versicherer"
        ablauf = v.get("ablauf") or werte.get("ablauf_datum")
        if hs == "unfall_br" and ablauf and ablauf >= heute:
            auszahlung = _zahl(werte.get("ablauf_gesamt")) or _zahl(werte.get("ablauf_garantiert"))
            jahre = _jahre_zwischen(v.get("beginn"), ablauf)
            beitraege = round(v["jahresbeitrag"] * jahre, 2) if v.get("jahresbeitrag") and jahre else None
            text = (f"Auszahlung {_datum(ablauf)}" + (f": voraussichtlich {eur(auszahlung, 0)}" if auszahlung else "")
                    + ". Steuerpflichtig ist nur der Ertrag – Auszahlung minus Sparanteil der Beiträge (den nennt der "
                    "Versicherer vor der Auszahlung).")
            if beitraege and auszahlung:
                text += (f" Beiträge insgesamt etwa {eur(beitraege, 0)}"
                         + (" – liegt die Auszahlung darunter, bleibt meist wenig oder nichts zu versteuern."
                            if auszahlung < beitraege else "."))
            aus.append({"datum": ablauf, "jahr": int(ablauf[:4]), "vertrag": v.get("id"), "art": "versicherung",
                        "titel": name, "bank": vers, "betrag": None, "fsa": True, "text": text,
                        "tipp": f"Rechtzeitig vor der Auszahlung bei {vers} einen Freistellungsauftrag erteilen (für den "
                                "Versicherungsnehmer) – sonst wird auf den Ertrag Kapitalertragsteuer einbehalten.",
                        "q": ["fsa", "vz_unfall"]})
        elif hs == "kapitalleben" and ablauf and ablauf >= heute:
            alt = str(v.get("beginn") or "9999") < "2005-01-01"
            if alt:
                text = (f"Auszahlung {_datum(ablauf)}: Altvertrag (Beginn vor 2005) – steuerfrei, wenn er mindestens 12 "
                        "Jahre lief, mindestens 5 Jahre Beiträge gezahlt wurden und der Todesfallschutz ausreichte.")
                fsa: Any = False
                if werte.get("darlehen"):
                    text += (f" Wegen des Policendarlehens ({eur(_zahl(werte['darlehen']), 0)}) prüfen, ob die "
                             "Steuerfreiheit erhalten blieb – sonst wäre der Ertrag Kapitalertrag.")
                    fsa = "pruefen"
                tipp = "Kein Auftrag nötig, solange die Auszahlung steuerfrei ist."
            else:
                text = (f"Auszahlung {_datum(ablauf)}: Der Ertrag (Auszahlung minus Beiträge) ist Kapitalertrag – nach 12 "
                        "Jahren Laufzeit und ab 62 (Verträge 2005–2011: ab 60) nur zur Hälfte, das regelt die "
                        "Steuererklärung.")
                fsa = True
                tipp = f"Vor der Auszahlung bei {vers} einen Freistellungsauftrag erteilen."
            aus.append({"datum": ablauf, "jahr": int(ablauf[:4]), "vertrag": v.get("id"), "art": "versicherung",
                        "titel": name, "bank": vers, "betrag": None, "fsa": fsa, "text": text, "tipp": tipp,
                        "q": ["fsa"]})
        elif hs == "rente_privat" and ablauf and ablauf >= heute:
            aus.append({"datum": ablauf, "jahr": int(ablauf[:4]), "vertrag": v.get("id"), "art": "versicherung",
                        "titel": name, "bank": vers, "betrag": None, "fsa": "pruefen",
                        "text": "Bei Kapitalauszahlung wie eine Lebensversicherung (Ertrag ist Kapitalertrag); als Rente "
                                "nur der Ertragsanteil in der Steuererklärung – dafür kein Auftrag.",
                        "tipp": f"Bei Kapitalauszahlung vorher einen Freistellungsauftrag bei {vers} erteilen.",
                        "q": ["fsa"]})
        elif hs in ("bav", "riester", "ruerup", "drv"):
            ohne_kap.append(name)
    if ohne_kap:
        aus.append({"datum": None, "jahr": None, "vertrag": None, "art": "keine", "titel": "Ohne Kapitalerträge",
                    "bank": None, "betrag": None, "fsa": False,
                    "text": f"{_liste(ohne_kap)}: Betriebsrente, Riester, Rürup und gesetzliche Rente sind keine "
                            "Kapitalerträge – kein Freistellungsauftrag nötig.", "tipp": "", "q": []})
    if krypto and (krypto.get("posten") or krypto.get("bestand")):
        aus.append({"datum": None, "jahr": None, "vertrag": "krypto", "art": "keine",
                    "titel": f"{krypto.get('waehrung', 'BTC')} bei Coinbase", "bank": "Coinbase", "betrag": None,
                    "fsa": False,
                    "text": "Krypto zählt nicht zum Sparer-Pauschbetrag: Gewinne sind private Veräußerungsgeschäfte "
                            "(steuerfrei nach einem Jahr, Freigrenze 1.000 €). Coinbase behält keine deutsche Steuer ein.",
                    "tipp": "Details im Tab „Vermögen & Krypto“.", "q": ["krypto_steuer"]})
    return aus


# ---------------------------------------------------------------- Alternativen

def _alternativen(inhaber: list[dict[str, Any]], toepfe: dict[tuple[str, str], dict[str, Any]],
                  vertraege: list[dict[str, Any]], krypto: dict[str, Any] | None, j: int) -> list[dict[str, Any]]:
    kinder = [i for i in inhaber if i["art"] == "eigen" and i["id"] not in ("haushalt",)]
    kinder_steuer = [i["name"] for i in kinder if i["steuer"].get(j) or i["steuer"].get(j - 1)]
    paar = next((i for i in inhaber if i["id"] == "paar"), None)
    depot = any(v.get("hauptsparte") == "depot" and v.get("status") not in ("beendet",) for v in vertraege)
    festgeld = any(v.get("hauptsparte") == "tagesgeld" for v in vertraege)
    versicherung = any(v.get("hauptsparte") in ("unfall_br", "kapitalleben", "rente_privat") for v in vertraege)
    erstattbar = [(i["name"], e) for i in inhaber for e in i["erstattung"] if e["jahr"] < j]
    ueber = [i["name"] for i in inhaber if i["ueber_grenze"] or i["erwartet"] > 0.8 * i["grenze"]]
    gf = wissen.STEUER["grundfreibetrag"]
    aus = [
        {"titel": "Eigener Auftrag für jedes Kind",
         "text": "Kinder haben einen eigenen Sparer-Pauschbetrag von 1.000 €. Zinsen auf Kinderkonten bleiben steuerfrei, "
                 "wenn die Eltern dafür einen Freistellungsauftrag mit der Steuer-ID des Kindes erteilen – getrennt von "
                 "ihrem eigenen.",
         "betrifft": bool(kinder_steuer),
         "warum": f"Steuer einbehalten bei: {_liste(kinder_steuer)}" if kinder_steuer else "",
         "q": ["fsa_kinder"]},
        {"titel": "NV-Bescheinigung statt Auftrag",
         "text": f"Liegt das ganze Einkommen samt Zinsen unter dem Grundfreibetrag ({eur(gf.get(j), 0) if gf.get(j) else '–'}"
                 + (f", {j + 1} geplant {eur(gf[j + 1], 0)}" if gf.get(j + 1) else "") + "), stellt das Finanzamt auf "
                 "Antrag eine Nichtveranlagungs-Bescheinigung aus (drei Jahre gültig) – dann bleiben auch Erträge über "
                 "1.000 € ohne Steuerabzug. Typisch für Kinder mit größerem Sparguthaben, Studierende, Rentner.",
         "betrifft": any(i["erwartet"] > 0.8 * i["grenze"] for i in kinder),
         "warum": "", "q": ["nv", "grundfreibetrag_2027"]},
        {"titel": "Zu viel gezahlte Steuer zurückholen",
         "text": "Einbehaltene Kapitalertragsteuer gibt es zurück, solange der Pauschbetrag nicht ausgeschöpft ist: im "
                 "laufenden Jahr (und bis 31. Januar fürs Vorjahr) durch einen nachträglichen Auftrag – die Bank erstattet "
                 "selbst –, sonst über die Steuererklärung (Anlage KAP), bis zu vier Jahre rückwirkend; für Kinder mit "
                 "einer eigenen Steuererklärung.",
         "betrifft": bool(erstattbar),
         "warum": "; ".join(f"{n} {e['jahr']}: {eur(e['betrag'])}" for n, e in erstattbar[:6]),
         "q": ["fsa_im_jahr", "fsa_nachtraeglich", "kapest_zurueck"]},
        {"titel": "Gemeinsamer Auftrag als Ehepaar",
         "text": "Ein gemeinsamer Auftrag gilt auch für Konten nur eines Partners und verrechnet zum Jahresende Verluste "
                 "des einen mit Gewinnen des anderen – das geht sogar mit einem Auftrag über 0 € (nur für die "
                 "Verlustverrechnung).",
         "betrifft": paar is not None and bool(paar.get("banken")), "warum": "", "q": ["fsa_ehegatten"]},
        {"titel": "Verluste bei mehreren Banken",
         "text": "Wer bei einer Bank Verluste und bei einer anderen Gewinne hat, beantragt bis 15. Dezember eine "
                 "Verlustbescheinigung – dann verrechnet das Finanzamt beides in der Steuererklärung.",
         "betrifft": depot, "warum": "", "q": ["verlustbescheinigung"]},
        {"titel": "Zinstermine im Blick",
         "text": "Zinsen zählen in dem Jahr, in dem sie gutgeschrieben werden. Festgeld mit Zinsen erst am Ende der "
                 "Laufzeit kann den Pauschbetrag in einem Jahr sprengen und ihn in anderen ungenutzt lassen – jährliche "
                 "Zinszahlung oder gestaffelte Laufzeiten verteilen die Erträge.",
         "betrifft": festgeld or bool(ueber), "warum": "", "q": ["fsa"]},
        {"titel": "ETF und Fonds",
         "text": "Thesaurierende Fonds verschieben Steuern bis auf die jährliche Vorabpauschale in die Zukunft, "
                 "ausschüttende nutzen den Pauschbetrag laufend. Bei Aktienfonds sind 30 % der Erträge steuerfrei "
                 "(Teilfreistellung). Ab 2027 gibt es das Altersvorsorgedepot – dort ist kein Auftrag nötig.",
         "betrifft": depot or bool(ueber), "warum": "", "q": ["vorabpauschale", "basiszins", "avd_fsa"]},
        {"titel": "Versicherer und Bausparkassen",
         "text": "Auch Versicherer (Auszahlung einer Lebens- oder Unfallversicherung mit Beitragsrückgewähr) und "
                 "Bausparkassen (Guthabenzinsen) nehmen Freistellungsaufträge an – rechtzeitig vor der Auszahlung bzw. "
                 "der Zinsgutschrift.",
         "betrifft": versicherung or any(t["vertraege"] for t in toepfe.values()), "warum": "", "q": ["fsa"]},
        {"titel": "Günstigerprüfung",
         "text": "Liegt der persönliche Steuersatz unter 25 % (z. B. in Elternzeit, Teilzeit, Rente), kann die "
                 "Günstigerprüfung in der Anlage KAP Steuer zurückbringen – das Finanzamt rechnet dann mit dem "
                 "niedrigeren Satz.",
         "betrifft": False, "warum": "", "q": ["kapest_zurueck"]},
        {"titel": "Krypto und Konten im Ausland",
         "text": "Ausländische Banken und Krypto-Börsen behalten keine deutsche Steuer ein; Zinsen von dort gehören in "
                 "die Anlage KAP. Krypto-Gewinne zählen gar nicht zum Pauschbetrag (privates Veräußerungsgeschäft).",
         "betrifft": bool(krypto and (krypto.get("posten") or krypto.get("bestand"))), "warum": "",
         "q": ["krypto_steuer"]},
    ]
    aus.sort(key=lambda a: not a["betrifft"])
    return aus


# ---------------------------------------------------------------- Fristen, Kontenliste

def _fristen(inhaber: list[dict[str, Any]], toepfe: dict[tuple[str, str], dict[str, Any]],
             vertraege: list[dict[str, Any]], zukunft: list[dict[str, Any]], j: int, heute: str
             ) -> list[dict[str, Any]]:
    aus: list[dict[str, Any]] = []
    zufluss = wissen.STEUER["vorabpauschale_zufluss"].get(j)
    ende = f"{j}-12-31"
    if heute <= ende:
        aus.append({"datum": ende, "titel": f"Freistellungsaufträge für {j + 1} prüfen", "art": "steuer",
                    "text": "Vor den ersten Erträgen des neuen Jahres"
                            + (f" (Vorabpauschale für Fonds am {_datum(zufluss)})" if zufluss else "")
                            + " die Aufträge an die erwarteten Erträge anpassen – Vorschlag im Tab "
                              "„Freistellungsaufträge“."})
    korrigierbar = sorted({f"{t['bank_name']} ({(next((i['name'] for i in inhaber if i['id'] == t['inhaber']), ''))})"
                           for t in toepfe.values() if t["steuer"].get(j, 0) > 0.004
                           and t["status"] in ("steuer_ohne_auftrag", "steuer_auftrag_zu_klein")})
    if korrigierbar:
        aus.append({"datum": f"{j + 1}-01-31", "titel": f"Letzter Tag: Auftrag für {j} nachträglich erteilen",
                    "art": "steuer", "text": f"Bei {_liste(korrigierbar)} wurde {j} Steuer einbehalten – ein Auftrag "
                    f"für {j} geht noch bis heute; die Bank erstattet dann selbst."})
    for i in inhaber:
        if i["art"] != "eigen":
            continue
        for e in i["erstattung"]:
            if e["jahr"] < j and e.get("frist") and e["frist"] >= heute:
                aus.append({"datum": e["frist"], "art": "steuer",
                            "titel": f"Steuererklärung {e['jahr']} für {i['name']}: letzte Frist für die Erstattung",
                            "text": f"Einbehaltene Kapitalertragsteuer {e['jahr']}: {eur(e['betrag'])} – zurück nur "
                                    "über eine Steuererklärung (Anlage KAP)."})
    if any(v.get("hauptsparte") == "depot" and v.get("status") != "beendet" for v in vertraege):
        vb = f"{j}-12-15" if heute <= f"{j}-12-15" else f"{j + 1}-12-15"
        aus.append({"datum": vb, "titel": "Verlustbescheinigung beantragen (falls nötig)", "art": "steuer",
                    "text": "Nur bei Verlusten bei einer Bank und Gewinnen bei einer anderen – sonst nichts zu tun."})
    for z in zukunft:
        if z.get("fsa") is True and z.get("datum") and z.get("art") == "versicherung":
            d = (_tag(z["datum"]) - datetime.timedelta(days=60)).isoformat()
            if d >= heute:
                aus.append({"datum": d, "art": "steuer", "titel": f"Vor der Auszahlung: Freistellungsauftrag bei "
                            f"{z.get('bank') or 'dem Versicherer'}", "text": f"{z['titel']} – {z['text']}"})
    return sorted(aus, key=lambda f: f["datum"])


def _konten_liste(toepfe: dict[tuple[str, str], dict[str, Any]], idx: dict[str, dict[str, Any]], j: int
                  ) -> list[dict[str, Any]]:
    aus = []
    for t in toepfe.values():
        for k in t["konten"].values():
            aus.append({"konto": k["konto"], "bank": t["bank_name"], "inhaber": (idx.get(t["inhaber"]) or {}).get("name"),
                        "brutto_vorjahr": k["brutto"].get(j - 1, 0.0), "brutto_jahr": k["brutto"].get(j, 0.0),
                        "steuer_vorjahr": k["steuer"].get(j - 1, 0.0), "steuer_jahr": k["steuer"].get(j, 0.0),
                        "kontostand": k.get("kontostand"), "leer": _leer(k)})
    return sorted(aus, key=lambda k: (k["inhaber"] or "", k["bank"], k["konto"]))


# ---------------------------------------------------------------- Für die Claude-Aufgabe

def kontext(fs: dict[str, Any] | None) -> dict[str, Any]:
    """Kurzfassung für Rückfragen an Claude: Töpfe, Banken, Prüfpunkte, künftige Erträge."""
    if not fs:
        return {}
    return {
        "jahr": fs.get("jahr"), "veranlagung": fs.get("veranlagung"), "bewertung": fs.get("bewertung"),
        "quelle": fs.get("quelle"),
        "inhaber": [{"name": i["name"], "art": i["art"], "grenze": i["grenze"], "summe_auftraege": i["summe"],
                     "ertraege": i["brutto"], "steuer_einbehalten": i["steuer"], "erwartet_12_monate": i["erwartet"],
                     "erstattung": i["erstattung"],
                     "so_verteilen": [f"{s['bank']}: {s['text']}" for s in i.get("schritte") or []],
                     "banken": [{"bank": b["bank_name"], "auftrag": b["auftrag"], "ertraege": b["brutto"],
                                 "steuer": b["steuer"], "erwartet": b["erwartet"], "vorschlag": b["vorschlag"],
                                 "status": b["status"], "konten": [k["konto"] for k in b["konten"]]}
                                for b in i["banken"]]} for i in fs.get("inhaber") or []],
        "pruefungen": [{k: p.get(k) for k in ("status", "titel", "text", "tipp") if p.get(k)}
                       for p in fs.get("pruefungen") or []],
        "zukunft": [{k: z.get(k) for k in ("datum", "titel", "text", "fsa") if z.get(k) is not None}
                    for z in fs.get("zukunft") or []],
        "hinweis": "Werte aus Buchungen (Finanzguru bzw. peBs Kontoauszüge) und eigenen Angaben; Regeln mit Quellen in "
                   "der Karte unter „Freistellungsaufträge → Wissen“.",
    }
