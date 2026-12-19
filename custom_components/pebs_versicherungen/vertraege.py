"""Verträge zusammenführen (ohne Home Assistant): aus vielen Belegen je Vertrag ein Bild mit Preisverlauf.

Ein Vertrag taucht in vielen Dokumenten auf – Police, Beitragsrechnungen, Nachträge, Übersichten des Versicherers,
Standmitteilungen. Zusammengehörig ist, was dieselbe Vertragsnummer trägt (in vergleichbarer Form, Lesefehler der
Texterkennung werden zusammengelegt). Daraus entstehen:

- der aktuelle Stand (Beitrag, Zahlweise, Status, Personen, Werte …) – das jüngste Dokument gewinnt,
- die versicherten Personen (Name, Geburtsdatum, Alter, ihre Tarife) und der Versicherungsnehmer laut Dokumenten,
- der Preisverlauf (alle Beiträge mit Datum) und die Änderungen darin,
- Vorgänger/Nachfolger (z. B. ein Paket wird auf ein neues Produkt mit neuer Nummer umgestellt),
- die Tarife mit versicherten Risiken – je Tarif aus dem jüngsten Dokument, der Originaltext aus dem ausführlichsten
  (Police/Nachtrag vor Rechnung), dazu Teile, die nur die Übersicht des Versicherers nennt.

Eigene Angaben (``eingaben``) gehen immer vor: Personen zuordnen, Status setzen, Beitrag korrigieren, Verträge von
Hand anlegen (Tagesgeld, Depot …), Dokumente zuordnen oder ignorieren.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import re
import unicodedata
from collections import Counter
from typing import Any

from . import konto, wissen, zahlungen
from .auslesen import _aehnlich, geschwister, gleiche_person, jahresbeitrag, nummer_norm, nummern_im_titel

# Felder, die eine Eingabe überschreiben darf
EINGABE_FELDER = (
    "name", "versicherer", "produkt", "sparten", "personen", "status", "beitrag", "zahlweise", "beginn", "ablauf",
    "ende", "hauptfaelligkeit", "kuendigung_monate", "objekt", "notiz", "sb", "summe", "wohnflaeche", "werte",
    "ausgeblendet", "bank", "zins", "guthaben", "teile", "ratenzuschlag", "umfang", "verdiener",
)
STATUS = ("aktiv", "beitragsfrei", "gekuendigt", "beendet", "unklar", "unbestaetigt")


def _heute(heute: str | None) -> str:
    return heute or datetime.date.today().isoformat()


def _tage(a: str | None, b: str | None) -> int | None:
    try:
        return (datetime.date.fromisoformat(str(b)[:10]) - datetime.date.fromisoformat(str(a)[:10])).days
    except (TypeError, ValueError):
        return None


def plus_monate(iso: str, monate: int) -> str:
    d = datetime.date.fromisoformat(str(iso)[:10])
    m = d.month - 1 + monate
    j = d.year + m // 12
    m = m % 12 + 1
    tag = min(d.day, [31, 29 if j % 4 == 0 and (j % 100 or j % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31,
                      30, 31][m - 1])
    return datetime.date(j, m, tag).isoformat()


def vertrag_id(schluessel: str) -> str:
    return "v_" + hashlib.sha1(schluessel.encode()).hexdigest()[:10]


def dok_schluessel(beleg: dict[str, Any]) -> str:
    return f"{beleg.get('quelle') or 'dok'}:{beleg.get('id')}"


def datei_id(schluessel: str) -> str:
    """Dokumentschlüssel für einen Link („drive:/Ordner/Datei.pdf“ → base64url ohne Füllzeichen)."""
    return base64.urlsafe_b64encode(schluessel.encode("utf-8")).decode("ascii").rstrip("=")


def schluessel_aus_datei_id(dok_id: str) -> str | None:
    try:
        return base64.urlsafe_b64decode(dok_id + "=" * (-len(dok_id) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


_UMLAUTE = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}


def dateiname_ascii(name: str) -> str:
    """Dateiname nur mit ASCII für „filename=“ im Content-Disposition (ältere Programme lesen „filename*“ nicht)."""
    s = unicodedata.normalize("NFKD", "".join(_UMLAUTE.get(c, c) for c in name))
    s = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", s.encode("ascii", "ignore").decode("ascii")).strip(" ._")
    return s or "datei"


def programm(kennung: str) -> str:
    """Grobe Art des Programms hinter einem Dateiabruf (aus dem User-Agent, ohne Versionen) – für die Diagnose."""
    k = kennung or ""
    system = next((n for m, n in (("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iOS"), ("iOS", "iOS"),
                                  ("Windows", "Windows"), ("Macintosh", "macOS"), ("Linux", "Linux")) if m in k), "")
    if re.search(r"Home ?Assistant/", k):
        art = "Home-Assistant-App"
    elif "DownloadManager" in k or k.startswith("Dalvik"):
        art = "Download-Manager"
    elif "; wv)" in k:
        art = "WebView"
    elif k.startswith("Mozilla/"):
        art = "Browser"
    else:
        return "anderes Programm"
    return f"{art} ({system})" if system else art


def _verwertbar(f: dict[str, Any]) -> bool:
    """Ohne Nummer zählt ein Abschnitt nur mit Beitrag oder Werten (Bedingungswerke nennen viele Sparten)."""
    if f.get("nummer"):
        return True
    return bool(f.get("beitrag") is not None or f.get("werte") or f.get("teile") or f.get("fonds"))


def _sparten(f: dict[str, Any], beleg: dict[str, Any]) -> list[str]:
    sp = list(f.get("sparten") or [])
    if not sp and (f.get("versicherer") or beleg.get("versicherer")) == "Deutsche Rentenversicherung":
        sp = ["drv"]
    return sp


def _gruppen_schluessel(f: dict[str, Any], beleg: dict[str, Any]) -> str:
    if f.get("nummer"):
        return "nr:" + nummer_norm(f["nummer"])
    sp = _sparten(f, beleg)
    haupt = sp[0] if sp else "sonstige"
    vers = re.sub(r"[^a-z0-9]", "", str(f.get("versicherer") or beleg.get("versicherer") or "").lower()) or "unbekannt"
    if f.get("objekt"):
        return f"obj:{vers}:{haupt}:{f['objekt']}"
    person = (f.get("personen") or ["haushalt"])[0]
    return f"ohne:{vers}:{haupt}:{person}"


# ---------------------------------------------------------------- Hauptfunktion

def zusammenfuehren(belege: list[dict[str, Any]], eingaben: dict[str, Any] | None = None,
                    heute: str | None = None, auszuege: list[dict[str, Any]] | None = None,
                    antworten: dict[str, Any] | None = None, zahlungen_pruefen: bool = True) -> dict[str, Any]:
    """Belege → Verträge. ``belege`` = [{quelle, id, titel, datum, art, versicherer, vertraege, url}].

    ``auszuege`` = Kontoauszüge [{zeitraum: {von, bis}, abbuchungen: [...]}] – zeigen, welche Verträge abgebucht werden
    und seit wann einer nicht mehr bezahlt wird. ``antworten`` = Antworten auf Befunde („Läuft noch“ beim Befund
    zur Zahlung hält den Status). ``zahlungen_pruefen=False``: noch nicht beurteilen (direkt nach dem Neustart, bevor
    der Finanzguru-Export gelesen ist – sonst sähen Verträge kurz anders aus).
    """
    heute = _heute(heute)
    eingaben = eingaben or {}
    zuordnung: dict[str, str] = dict(eingaben.get("zuordnung") or {})
    gruppen: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    roh_nummern: dict[str, Counter] = {}
    dokumente: dict[str, dict[str, Any]] = {}

    for beleg in belege:
        dk = dok_schluessel(beleg)
        dokumente[dk] = {"schluessel": dk, "quelle": beleg.get("quelle"), "id": beleg.get("id"),
                         "titel": beleg.get("titel"), "datum": beleg.get("datum"), "art": beleg.get("art"),
                         "versicherer": beleg.get("versicherer"), "url": beleg.get("url"), "vertraege": []}
        if zuordnung.get(dk) == "ignorieren":
            dokumente[dk]["ignoriert"] = True
            continue
        for f in beleg.get("vertraege") or []:
            if not _verwertbar(f):
                continue
            k = _gruppen_schluessel(f, beleg)
            gruppen.setdefault(k, []).append((beleg, f))
            if f.get("nummer"):
                roh_nummern.setdefault(k, Counter())[str(f["nummer"])] += 1

    _ocr_varianten_zusammenlegen(gruppen, roh_nummern)
    _ohne_nummer_anhaengen(gruppen)

    # Dokumente, die der Nutzer einem Vertrag zugeordnet hat: alle Abschnitte dorthin
    ziel_von: dict[str, str] = {}
    for k in gruppen:
        ziel_von[vertrag_id(k)] = k
    for dk, vid in zuordnung.items():
        if vid in ("ignorieren", None) or vid not in ziel_von:
            continue
        ziel = ziel_von[vid]
        for k in list(gruppen):
            if k == ziel:
                continue
            bleiben = [(b, f) for b, f in gruppen[k] if dok_schluessel(b) != dk]
            weg = [(b, f) for b, f in gruppen[k] if dok_schluessel(b) == dk]
            if weg:
                gruppen[ziel].extend(weg)
                if bleiben:
                    gruppen[k] = bleiben
                else:
                    del gruppen[k]

    vertraege = [_vertrag_bauen(k, eintraege, roh_nummern.get(k), heute) for k, eintraege in gruppen.items()]
    for m in eingaben.get("manuell") or []:
        vertraege.append(_manuell(m, heute))
    _uebersicht_abgleichen(vertraege, belege, heute)
    _nachfolger_verknuepfen(vertraege)
    _ohne_daten_verknuepfen(vertraege, belege, dokumente, zuordnung)

    aenderung = eingaben.get("vertraege") or {}
    for v in vertraege:
        if v["id"] in aenderung:
            _eingabe_anwenden(v, aenderung[v["id"]], heute)
    # Abbuchungen laut Kontoauszug – auch, ob von doppelten Verträgen der ältere noch abgebucht wird
    kontostand = konto.zuordnen(vertraege, auszuege or [])
    ohne = kontostand.pop("_ohne", [])
    # seit wann keine Zahlung mehr – vor _abgeleitet, weil der Status Beitragssummen und Fristen bestimmt
    if zahlungen_pruefen:
        zahlungen.beurteilen(vertraege, kontostand, antworten)
        # bezahlt, aber zu keinem Vertrag: fehlt ein Vertrag in der Übersicht?
        kontostand["ohne_vertrag"] = zahlungen.ohne_vertrag(ohne, kontostand.get("zeitraeume") or [])
    for v in vertraege:
        _abgeleitet(v, heute)  # ergänzt auch Tarife, die nur die Übersicht nennt
        for d in v["dokumente"]:
            if d["schluessel"] in dokumente:
                dokumente[d["schluessel"]]["vertraege"].append(v["id"])

    _bedingungen_verknuepfen(vertraege, belege)
    _namen_eindeutig(vertraege)
    konto.hinweise(vertraege)
    zahlungen.texte(vertraege)
    _unbestaetigte_zuordnen(vertraege)
    vertraege.sort(key=_sortierung)
    return {"vertraege": vertraege, "dokumente": sorted(dokumente.values(), key=lambda d: str(d.get("datum") or ""),
                                                          reverse=True), "konto": kontostand}


def _ohne_daten_verknuepfen(vertraege: list[dict[str, Any]], belege: list[dict[str, Any]],
                            dokumente: dict[str, dict[str, Any]], zuordnung: dict[str, str]) -> None:
    """Dokumente, aus denen keine Vertragsdaten lesbar waren (keine Nummer, kein Beitrag, keine Werte), nur verknüpfen.

    Ziel ist der von Hand gewählte Vertrag, sonst der einzige bekannte Vertrag, dessen Nummer im Titel steht
    („Police 4711000 001 - 2026-11-08.pdf“). Das Dokument erscheint beim Vertrag; Daten daraus fließen nicht ein.
    """
    verknuepft = {d["schluessel"] for v in vertraege for d in v["dokumente"]}
    nach_id = {v["id"]: v for v in vertraege}
    nach_nummer: dict[str, dict[str, dict[str, Any]]] = {}
    for v in vertraege:
        for n in {nummer_norm(x) for x in [v.get("nummer"), *(v.get("nummern") or [])] if x}:
            nach_nummer.setdefault(n, {})[v["id"]] = v
    for beleg in belege:
        dk = dok_schluessel(beleg)
        if dk in verknuepft or dokumente.get(dk, {}).get("ignoriert"):
            continue
        ziel, wie = nach_id.get(zuordnung.get(dk) or ""), "hand"
        if ziel is None:
            treffer = {i: v for n in nummern_im_titel(beleg.get("titel")) for i, v in nach_nummer.get(n, {}).items()}
            if len(treffer) != 1:
                continue
            ziel, wie = next(iter(treffer.values())), "titel"
        ziel["dokumente"].append({"schluessel": dk, "titel": beleg.get("titel"), "datum": beleg.get("datum"),
                                  "art": beleg.get("art"), "quelle": beleg.get("quelle"), "url": beleg.get("url"),
                                  "verknuepft": wie})
        ziel["dokumente"].sort(key=lambda d: str(d.get("datum") or ""))
        if dk in dokumente:
            dokumente[dk]["verknuepft"] = wie
        verknuepft.add(dk)


def _namen_eindeutig(vertraege: list[dict[str, Any]]) -> None:
    """Gleiche Namen unterscheidbar machen: Person, sonst Beginn, sonst Ende der Nummer."""
    gruppen: dict[str, list[dict[str, Any]]] = {}
    for v in vertraege:
        if v.get("name_automatisch"):
            gruppen.setdefault(v["name"], []).append(v)
    for liste in gruppen.values():
        if len(liste) < 2:
            continue
        for v in liste:
            personen = [str(p).split(".")[-1].split("_")[0].capitalize() for p in v.get("personen") or []]
            if len(personen) == 1 and len({tuple(x.get("personen") or []) for x in liste}) == len(liste):
                v["name"] += f" · {personen[0]}"
            elif v.get("beginn") and len({x.get("beginn") for x in liste}) == len(liste):
                jahre = {str(x.get("beginn"))[:4] for x in liste}
                b = str(v["beginn"])
                v["name"] += f" · seit {b[:4]}" if len(jahre) == len(liste) else f" · seit {b[5:7]}/{b[:4]}"
            elif v.get("nummer"):
                v["name"] += f" · …{re.sub(r'[^0-9A-Za-z]', '', v['nummer'])[-3:]}"


def _unbestaetigte_zuordnen(vertraege: list[dict[str, Any]]) -> None:
    """Nur aus Angebot/Antrag bekannt: gibt es beim selben Versicherer einen bestätigten Vertrag derselben Art?"""
    def vers(v: dict[str, Any]) -> str:
        return re.sub(r"[^a-z0-9]", "", str(v.get("versicherer") or "").lower())

    for v in vertraege:
        if v.get("status") != "unbestaetigt":
            continue
        passend = [w for w in vertraege if w is not v and w.get("status") not in ("unbestaetigt", "beendet")
                   and vers(w) and vers(w) == vers(v) and set(w.get("sparten") or []) & set(v.get("sparten") or [])]
        text = "Nur aus einem Angebot oder Antrag bekannt – zählt nicht zu Beiträgen und Prüfungen."
        if len(passend) == 1:
            v["vermutlich_zu"] = passend[0]["id"]
            text += f" Vermutlich wurde daraus „{passend[0]['name']}“: dann das Dokument dort zuordnen."
        else:
            text += " Wurde er abgeschlossen, die Police in Paperless ablegen oder den Status setzen."
        v.setdefault("hinweis_status", text)


def _sortierung(v: dict[str, Any]) -> tuple:
    rang = {"aktiv": 0, "beitragsfrei": 1, "gekuendigt": 2, "unklar": 3, "unbestaetigt": 4, "beendet": 5}
    kat = list(wissen.KATEGORIEN).index(v.get("kategorie", "sonstige")) if v.get("kategorie") in wissen.KATEGORIEN \
        else 99
    return (rang.get(v.get("status"), 9), kat, -(v.get("jahresbeitrag") or 0))


# ---------------------------------------------------------------- Gruppen bereinigen

def _ocr_varianten_zusammenlegen(gruppen: dict[str, list], roh: dict[str, Counter]) -> None:
    """56007654321 / 68007654321: gleiche Länge, höchstens zwei Zeichen anders → derselbe Vertrag."""
    nr_keys = sorted((k for k in gruppen if k.startswith("nr:")), key=lambda k: -len(gruppen[k]))
    # In einer Übersicht des Versicherers stehen Nummern sauber (Text, kein Scan) – dort Gelistetes nie zusammenlegen
    in_uebersicht = {k for k in nr_keys if any(f.get("quelle_art") == "uebersicht" for _b, f in gruppen[k])}
    for i, gross in enumerate(nr_keys):
        if gross not in gruppen:
            continue
        for klein in nr_keys[i + 1:]:
            if klein not in gruppen or not _aehnlich(gross[3:], klein[3:]):
                continue
            if gross in in_uebersicht and klein in in_uebersicht:
                continue
            ra = roh.get(gross, Counter()).most_common(1)
            rb = roh.get(klein, Counter()).most_common(1)
            if ra and rb and geschwister(ra[0][0], rb[0][0]):
                continue
            vers_a = {f.get("versicherer") or b.get("versicherer") for b, f in gruppen[gross]}
            vers_b = {f.get("versicherer") or b.get("versicherer") for b, f in gruppen[klein]}
            if vers_a and vers_b and not vers_a & vers_b:
                continue
            gruppen[gross].extend(gruppen.pop(klein))
            roh.setdefault(gross, Counter()).update(roh.pop(klein, Counter()))


def _ohne_nummer_anhaengen(gruppen: dict[str, list]) -> None:
    """Abschnitt ohne Nummer → zum einzigen passenden Vertrag mit Nummer (gleicher Versicherer, Sparte, Objekt/Person)."""
    for k in [k for k in gruppen if not k.startswith("nr:")]:
        art, vers, haupt, rest = (k.split(":", 3) + ["", "", ""])[:4]
        kandidaten = []
        for nk, eintraege in gruppen.items():
            if not nk.startswith("nr:"):
                continue
            versicherer = {re.sub(r"[^a-z0-9]", "", str(f.get("versicherer") or b.get("versicherer") or "").lower())
                           for b, f in eintraege}
            sparten = {s for b, f in eintraege for s in _sparten(f, b)} | {
                {"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(t, t) for b, f in eintraege for t in f.get("teile") or {}}
            if vers not in versicherer or haupt not in sparten:
                continue
            if art == "obj" and rest not in {f.get("objekt") for b, f in eintraege}:
                continue
            personen = {p for _b, f in eintraege for p in f.get("personen") or []}
            if art == "ohne" and rest != "haushalt" and rest not in personen:
                continue
            kandidaten.append(nk)
        if len(kandidaten) == 1:
            gruppen[kandidaten[0]].extend(gruppen.pop(k))


# ---------------------------------------------------------------- Vertrag bauen

def _wirksam(beleg: dict[str, Any], f: dict[str, Any]) -> str:
    return str(f.get("gueltig_ab") or beleg.get("datum") or "")[:10]


def _vertrag_bauen(k: str, eintraege: list[tuple[dict, dict]], roh: Counter | None, heute: str) -> dict[str, Any]:
    alle = sorted(eintraege, key=lambda bf: (str(bf[0].get("datum") or ""), _wirksam(*bf)))
    # Angebote und Anträge hängen am Vertrag, bestimmen ihn aber nur, wenn es nichts anderes gibt
    # (sonst würde ein angebotener Beitrag oder eine nur angebotene Sparte zum Vertrag)
    eintraege = [(b, f) for b, f in alle if b.get("art") != "angebot"] or alle
    fakten = [f for _b, f in eintraege]
    eigene = [(b, f) for b, f in eintraege if f.get("quelle_art") != "uebersicht"]

    def letzter(feld: str, quelle: list | None = None) -> Any:
        for _b, f in reversed(quelle if quelle is not None else eintraege):
            if f.get(feld) not in (None, "", [], {}):
                return f[feld]
        return None

    # Nummer: saubere Form aus der Übersicht, sonst die häufigste
    nummer = ""
    uebersicht_nr = [f.get("nummer") for f in fakten if f.get("quelle_art") == "uebersicht" and f.get("nummer")]
    if uebersicht_nr:
        nummer = uebersicht_nr[-1]
    elif roh:
        nummer = roh.most_common(1)[0][0]
    # Versicherer: aus den eigenen Dokumenten (Roland statt AXA), Übersicht nur als Vermittler
    zaehler = Counter(f.get("versicherer") or b.get("versicherer") for b, f in eigene if
                      (f.get("versicherer") or b.get("versicherer")))
    ueb_vers = Counter(f.get("versicherer") for f in fakten if f.get("quelle_art") == "uebersicht" and f.get("versicherer"))
    versicherer = zaehler.most_common(1)[0][0] if zaehler else (ueb_vers.most_common(1)[0][0] if ueb_vers else None)
    vermittler = None
    if ueb_vers and versicherer and ueb_vers.most_common(1)[0][0] != versicherer:
        vermittler = ueb_vers.most_common(1)[0][0]
    if versicherer == "AXA" and ueb_vers.get("BHW Bausparkasse"):
        versicherer = "BHW Bausparkasse"

    # Sparten: jüngste Teile, sonst häufigste Sparten
    teile = letzter("teile") or {}
    sp_zaehler: Counter = Counter()
    for b, f in eintraege:
        for i, s in enumerate(_sparten(f, b)):
            sp_zaehler[s] += 3 if i == 0 else 1
    ueb_sparten = letzter("sparten", [(b, f) for b, f in eintraege if f.get("quelle_art") == "uebersicht"])
    sparten = list(ueb_sparten or []) or [s for s, _ in sp_zaehler.most_common()]
    if teile:
        sparten = list(dict.fromkeys([{"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(t, t) for t in teile] + sparten))
    if "kfz" in sparten:
        sparten = ["kfz"] + [s for s in sparten if s not in ("kfz", "auslandsreise", "unfall", "haftpflicht")]
    sparten = sparten or ["sonstige"]

    # Produkt: aus eigenen Dokumenten, sonst aus dem Antrag (meist derselbe Name), sonst aus der Übersicht
    produkt = next((f["produkt"] for _b, f in reversed(eintraege)
                    if f.get("produkt") and f.get("quelle_art") != "uebersicht"), None) or \
        next((f["produkt"] for b, f in reversed(alle) if f.get("produkt") and b.get("art") == "angebot"), None)
    if not produkt:
        p = letzter("produkt")
        produkt = str(p).split(" / ")[0].strip() if p else None

    personen: list[str] = []
    for f in fakten:
        # „Versicherte Person“ laut Dokument geht vor – Briefkopf und Anschreiben nennen oft weitere Namen
        versichert = [p["person"] for p in f.get("versicherte") or [] if p.get("person")]
        for p in versichert or f.get("personen") or []:
            if p not in personen:
                personen.append(p)

    v: dict[str, Any] = {
        "id": vertrag_id(k), "schluessel": k, "nummer": nummer, "nummern": sorted(roh) if roh else [],
        "versicherer": versicherer, "vermittler": vermittler, "produkt": produkt, "sparten": sparten,
        "personen": personen, "objekt": letzter("objekt"), "quelle": "dokumente",
        "bausteine": letzter("bausteine") or [], "umfang": letzter("umfang") or [], "sb": letzter("sb"),
        "summe": letzter("summe"),
        "wohnflaeche": letzter("wohnflaeche"), "fonds": letzter("fonds") or [], "arbeitgeber": bool(letzter("arbeitgeber")),
        "versicherte": _versicherte_aus(eintraege),
    }
    vn = _versicherungsnehmer_aus(eintraege)
    if vn:
        v["versicherungsnehmer"] = vn

    # Beitrag: jüngster wirksamer Stand bis heute, dazu ein angekündigter künftiger
    preise = []
    for b, f in eintraege:
        jb = _jahresbeitrag_aus(f)
        if jb is None or (f.get("status") == "beendet" and not jb):
            continue
        preise.append({"datum": _wirksam(b, f), "jahresbeitrag": jb, "beitrag": f.get("beitrag"),
                       "zahlweise": f.get("zahlweise"), "dokument": dok_schluessel(b), "art": b.get("art"),
                       "teile": f.get("teile"), "status": f.get("status")})
    preise.sort(key=lambda p: (p["datum"], 0 if p["art"] == "uebersicht" else 1))
    jetzt = [p for p in preise if p["datum"] <= heute]
    kuenftig = [p for p in preise if p["datum"] > heute]
    aktuell = jetzt[-1] if jetzt else (preise[0] if preise else None)
    if aktuell:
        v["beitrag"] = aktuell["beitrag"]
        v["zahlweise"] = aktuell["zahlweise"]
        v["jahresbeitrag"] = aktuell["jahresbeitrag"]
        v["beitrag_stand"] = aktuell["datum"]
        if aktuell.get("teile"):
            v["teile"] = aktuell["teile"]
    else:
        v["beitrag"] = v["zahlweise"] = v["jahresbeitrag"] = None
    if not v.get("teile") and teile:
        summe_teile = sum((t.get("jahresbeitrag") or 0) for t in teile.values())
        if v.get("jahresbeitrag") and abs(summe_teile - v["jahresbeitrag"]) > max(2.0, 0.02 * v["jahresbeitrag"]):
            # Aufteilung aus einem älteren Dokument passt nicht mehr zum aktuellen Beitrag
            v["teile_alt"] = {"stand": next((_wirksam(b, f) for b, f in reversed(eintraege) if f.get("teile")), None),
                              "teile": teile}
        else:
            v["teile"] = teile
    if kuenftig:
        k1 = kuenftig[-1]
        if aktuell is None or abs(k1["jahresbeitrag"] - (aktuell["jahresbeitrag"] or 0)) > 0.5:
            v["kuenftig"] = {"datum": k1["datum"], "jahresbeitrag": k1["jahresbeitrag"], "beitrag": k1["beitrag"],
                             "zahlweise": k1["zahlweise"], "dokument": k1["dokument"]}
    v["verlauf"] = _verlauf(preise)
    v["aenderungen"] = _aenderungen(v["verlauf"])
    for a in v["aenderungen"]:
        a["kuenftig"] = a["bis"] > heute

    # Laufzeit
    beginne = sorted({f["beginn"] for f in fakten if f.get("beginn")})
    v["beginn"] = beginne[0] if beginne else None
    ablauf_ueb = letzter("ablauf", [(b, f) for b, f in eintraege if f.get("quelle_art") == "uebersicht"])
    ablauf = ablauf_ueb or letzter("ablauf")
    hf = letzter("hauptfaelligkeit")
    if ablauf and not ablauf_ueb:
        bezug = letzter("beginn") or v["beginn"]
        dauer = _tage(bezug, ablauf)
        if dauer is not None and dauer <= 400:  # Versicherungsjahr, kein Vertragsende
            hf = hf or ablauf[5:10]
            ablauf = None
    v["ablauf"] = ablauf
    v["hauptfaelligkeit"] = hf
    v["ende"] = letzter("ende")

    # Werte (Rückkaufswert, Guthaben …) mit Verlauf
    # je Wert der mit dem jüngsten Stand (nicht das Dokumentdatum – das ist in Paperless manchmal falsch)
    werte: dict[str, Any] = {}
    werte_verlauf: dict[str, list] = {}
    staende: dict[str, str] = {}
    for b, f in eintraege:
        w = f.get("werte") or {}
        stand = str(w.get("stand") or b.get("datum") or "")
        for name, wert in w.items():
            if name in ("stand", "ablauf_datum", "rentenbeginn"):
                if name != "stand" and wert:
                    werte[name] = wert
                continue
            if not isinstance(wert, (int, float)):
                continue
            if stand >= staende.get(name, ""):
                werte[name] = wert
                staende[name] = stand
            werte_verlauf.setdefault(name, [])
            if not any(p[0] == stand for p in werte_verlauf[name]):
                werte_verlauf[name].append([stand, wert])
    if staende:
        werte["stand"] = max(staende.values())
    v["werte"] = werte
    v["werte_verlauf"] = {n: sorted(p) for n, p in werte_verlauf.items() if len(p) > 1}

    # Sonderkündigungsrecht (jüngster Hinweis)
    for b, f in reversed(eintraege):
        if f.get("sonderkuendigung"):
            sk = dict(f["sonderkuendigung"])
            zugang = str(b.get("datum") or heute)[:10]
            sk["zugang_ca"] = zugang
            sk["frist_bis"] = plus_monate(zugang, int(sk.get("monate") or 1))
            sk["dokument"] = dok_schluessel(b)
            v["sonderkuendigung"] = sk
            break

    # Status
    status_fakten = [f.get("status") for f in fakten if f.get("status")]
    letzte_ueb = [f for f in fakten if f.get("quelle_art") == "uebersicht"]
    if letzte_ueb and letzte_ueb[-1].get("status") == "beendet":
        status = "beendet"
    elif v["ende"] and v["ende"] < heute:
        status = "beendet"
    elif v["ende"]:
        status = "gekuendigt"
    elif any(b.get("art") == "kuendigung" for b, _f in eintraege) and not [
            1 for b, f in eintraege if b.get("art") != "kuendigung" and str(b.get("datum") or "") >
            max(str(b2.get("datum") or "") for b2, _ in eintraege if b2.get("art") == "kuendigung")]:
        status = "unklar"
    elif status_fakten and status_fakten[-1] == "beitragsfrei" or (aktuell and aktuell["jahresbeitrag"] == 0 and
                                                                  aktuell["status"] == "beitragsfrei"):
        status = "beitragsfrei"
    elif all(b.get("art") == "angebot" and not b.get("bestand") for b, _f in alle):
        # nur aus Angeboten/Anträgen bekannt – ob daraus ein Vertrag wurde, ist offen
        status = "unbestaetigt"
    else:
        status = "aktiv"
    v["status"] = status

    v["tarife"] = _tarife_aus(alle)
    ueb = [b for b, f in eintraege if f.get("quelle_art") == "uebersicht" and f.get("umfang")]
    if ueb:
        v["umfang_stand"] = str(ueb[-1].get("datum") or "")[:10] or None

    v["dokumente"] = []
    gesehen = set()
    for b, _f in alle:
        dk = dok_schluessel(b)
        if dk in gesehen:
            continue
        gesehen.add(dk)
        v["dokumente"].append({"schluessel": dk, "titel": b.get("titel"), "datum": b.get("datum"), "art": b.get("art"),
                               "quelle": b.get("quelle"), "url": b.get("url")})
    v["zuletzt_gesehen"] = max((str(b.get("datum") or "") for b, _f in alle), default=None)
    return v


def _quelle(b: dict[str, Any]) -> dict[str, Any]:
    return {"dokument": dok_schluessel(b), "titel": b.get("titel"), "datum": b.get("datum"), "art": b.get("art")}


def _versicherte_aus(eintraege: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict[str, Any]]:
    """Versicherte Personen aus allen Dokumenten des Vertrags: je Person die Angaben des jüngsten Dokuments, Lücken
    (Geburtsdatum, Tarife) aus älteren. Nachträge der Krankenversicherung nennen nur, wessen Beitrag sich ändert –
    deshalb bleiben auch Personen aus älteren Dokumenten stehen (mit ihrem Stand)."""
    aus: list[dict[str, Any]] = []
    for b, f in sorted(eintraege, key=lambda bf: str(bf[0].get("datum") or "")):
        for p in f.get("versicherte") or []:
            neu = {k: w for k, w in p.items() if w not in (None, "", [])}
            if not neu.get("name"):
                continue
            neu["stand"] = str(b.get("datum") or "")[:10] or None
            neu["quelle"] = _quelle(b)
            alt = next((q for q in aus if gleiche_person(q, neu)), None)
            if alt is None:
                aus.append(neu)
                continue
            if alt.get("person") and not neu.get("person"):
                neu["name"] = alt["name"]  # verlesener Name im jüngeren Dokument
            for k in ("person", "geburt", "tarife"):
                if not neu.get(k) and alt.get(k):
                    neu[k] = alt[k]
            aus[aus.index(alt)] = neu
    return aus


def _versicherungsnehmer_aus(eintraege: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any] | None:
    """Versicherungsnehmer aus dem jüngsten eigenen Dokument, sonst aus der Übersicht des Versicherers."""
    for nur_eigene in (True, False):
        for b, f in sorted(eintraege, key=lambda bf: str(bf[0].get("datum") or ""), reverse=True):
            vn = f.get("versicherungsnehmer")
            if vn and vn.get("name") and (not nur_eigene or f.get("quelle_art") != "uebersicht"):
                return {**vn, "stand": str(b.get("datum") or "")[:10] or None, "quelle": _quelle(b)}
    return None


def alter(geburt: str | None, heute: str) -> int | None:
    """Alter in vollen Jahren am Tag ``heute``."""
    try:
        g = datetime.date.fromisoformat(str(geburt)[:10])
        h = datetime.date.fromisoformat(str(heute)[:10])
    except (TypeError, ValueError):
        return None
    return h.year - g.year - ((h.month, h.day) < (g.month, g.day))


# Woher der Originaltext eines Tarifs kommt: Police und Nachtrag beschreiben den Schutz am vollständigsten
_ART_RANG = {"police": 3, "nachtrag": 3, "anpassung": 2, "angebot": 0}
_TARIF_FELDER = ("name", "sparte", "teil", "versichert", "gefahren", "leistungen", "sb", "grundlagen", "beitrag")


def _tarife_aus(alle: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict[str, Any]]:
    """Tarife aus allen Dokumenten des Vertrags: je Tarif die Angaben des jüngsten Dokuments (Lücken aus älteren),
    „nicht versichert“ aus älteren bleibt stehen, solange es nicht neu versichert ist. Anträge nur ohne anderes."""
    quellen = [(b, f) for b, f in alle if f.get("tarife")]
    quellen = [(b, f) for b, f in quellen if b.get("art") != "angebot"] or quellen

    def rang(q: dict[str, Any]) -> tuple[int, str]:
        return _ART_RANG.get(q.get("art"), 1), str(q.get("datum") or "")

    aus: dict[str, dict[str, Any]] = {}
    for b, f in sorted(quellen, key=lambda bf: str(bf[0].get("datum") or "")):
        for t in f["tarife"]:
            k = str(t.get("schluessel") or t.get("name"))
            alt = aus.get(k) or {}
            neu = {x: y for x, y in t.items() if x not in ("abschnitt", "zeichen", "kopf")}
            for feld in _TARIF_FELDER:
                if neu.get(feld) in (None, "", [], {}) and alt.get(feld) not in (None, "", [], {}):
                    neu[feld] = alt[feld]
            if alt.get("merkmale"):
                namen = {m[0] for m in neu.get("merkmale") or []}
                neu["merkmale"] = list(neu.get("merkmale") or []) + [m for m in alt["merkmale"]
                                                                       if m[0] not in namen and (not m[1] or not namen)]
            q = {"dokument": dok_schluessel(b), "titel": b.get("titel"), "datum": b.get("datum"), "art": b.get("art")} \
                if t.get("abschnitt") else None
            if q and (not alt.get("quelle") or rang(q) >= rang(alt["quelle"])):
                neu["quelle"] = q
            elif alt.get("quelle"):
                neu["quelle"] = alt["quelle"]
            neu["stand"] = str(b.get("datum") or "")[:10] or None
            aus[k] = neu
    return list(aus.values())


_TEIL_NAMEN = (("kfz-haftpflicht", "kfz_haftpflicht"), ("teilkasko", "kfz_kasko"), ("vollkasko", "kfz_kasko"),
               ("kasko", "kfz_kasko"), ("schutzbrief", "kfz_schutzbrief"), ("fahrerschutz", "kfz_fahrerschutz"),
               ("wohngeb", "wohngebaeude"), ("hausrat", "hausrat"), ("glas", "glas"),
               ("privathaftpflicht", "haftpflicht"), ("internetschutz", "internet"), ("rechtsschutz", "rechtsschutz"),
               ("tierhalter", "tierhalter"), ("unfall", "unfall"))


def _teil_von(name: str) -> str | None:
    n = str(name or "").lower()
    return next((t for k, t in _TEIL_NAMEN if k in n), None)


def _tarife_ergaenzen(v: dict[str, Any]) -> None:
    """Teile, die nur die Übersicht des Versicherers bzw. eigene Angaben nennen, als Tarif ohne Originaltext; Beitrag je
    Teil; Hinweis, wenn die jüngere Übersicht etwas anderes nennt als das Dokument mit dem Tarif."""
    tarife = list(v.get("tarife") or [])
    stand = v.get("umfang_stand")
    in_uebersicht: set[str] = set()
    for name in v.get("umfang") or []:
        teil = _teil_von(name)
        if not teil:
            continue
        in_uebersicht.add(teil)
        passend = next((t for t in tarife if teil in (t.get("teil"), t.get("schluessel"))), None)
        if passend is None:
            tarife.append({"schluessel": teil, "name": name, "teil": teil, "nur_uebersicht": True, "stand": stand})
        elif teil == "kfz_kasko" and stand and stand > str(passend.get("stand") or "") and not re.search(
                re.escape(name), " ".join([str(passend.get("name") or "")] + [str(m[0]) for m in
                                                                              passend.get("merkmale") or []]
                                          + list(passend.get("leistungen") or [])), re.IGNORECASE):
            passend["laut_uebersicht"] = {"text": name, "datum": stand}
    if stand and in_uebersicht:
        for t in tarife:
            if not t.get("nur_uebersicht") and _teil_von(t.get("name") or t.get("teil") or "") \
                    and t.get("teil") not in in_uebersicht and stand > str(t.get("stand") or ""):
                t["nicht_in_uebersicht"] = stand
    for k, teil in (v.get("teile") or {}).items():
        passend = next((t for t in tarife if k in (t.get("teil"), t.get("schluessel"))), None)
        if passend is None and teil.get("name"):
            passend = {"schluessel": k, "name": teil["name"], "teil": k, "nur_angabe": True}
            tarife.append(passend)
        if passend is not None and teil.get("beitrag") is not None:
            passend["beitrag_teil"] = {"beitrag": teil["beitrag"], "zahlweise": teil.get("zahlweise")}
    reihe = list(v.get("sparten") or [])
    tarife.sort(key=lambda t: reihe.index(t.get("sparte") or t.get("teil")) if (t.get("sparte") or t.get("teil"))
                in reihe else 50)
    v["tarife"] = tarife


def _bedingungen_verknuepfen(vertraege: list[dict[str, Any]], belege: list[dict[str, Any]]) -> None:
    """Kfz-Tarif → Kapitel der Bedingungen (AKB) aus einem Dokument, das sie enthält (meist der Antrag): zuerst aus
    den eigenen Dokumenten des Vertrags, sonst aus einem anderen mit demselben Produkt im Titel der Bedingungen."""
    quellen = [(dok_schluessel(b), b, b["bedingungen"]) for b in belege if b.get("bedingungen")]
    if not quellen:
        return
    for v in vertraege:
        eigene = {d.get("schluessel") for d in v.get("dokumente") or []}
        for t in v.get("tarife") or []:
            teil = t.get("teil")
            if not teil or t.get("bedingungen"):
                continue
            produkt = re.sub(r"^\S+\s*", "", str(t.get("name") or "")).strip().lower()
            passend = []
            for dk, b, bed in quellen:
                kap = next((k for k in bed.get("kapitel") or [] if k.get("teil") == teil), None)
                eigen = dk in eigene
                if kap and (eigen or (produkt and produkt in str(bed.get("titel") or "").lower())):
                    passend.append((eigen, str(b.get("datum") or ""), dk, b, bed, kap))
            if passend:
                eigen, _d, dk, b, bed, kap = max(passend, key=lambda x: (x[0], x[1]))
                t["bedingungen"] = {"dokument": dk, "titel": b.get("titel"), "datum": b.get("datum"),
                                    "art": b.get("art"), "kapitel": kap["nr"], "kapitel_titel": kap.get("titel"),
                                    "werk": bed.get("titel"), "fremd": not eigen}


def _jahresbeitrag_aus(f: dict[str, Any]) -> float | None:
    teile = f.get("teile") or {}
    if teile and all(t.get("jahresbeitrag") is not None for t in teile.values()):
        summe = round(sum(t["jahresbeitrag"] for t in teile.values()), 2)
        if f.get("jahresbeitrag") is not None and abs(f["jahresbeitrag"] - summe) > 1:
            return f["jahresbeitrag"]
        return summe
    if f.get("jahresbeitrag") is not None:
        return float(f["jahresbeitrag"])
    if f.get("beitrag") is not None:
        return jahresbeitrag(f["beitrag"], f.get("zahlweise"))
    return None


def _verlauf(preise: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Preispunkte ohne Wiederholungen: ein Punkt je Datum, gleiche Folgewerte nur als Bestätigung."""
    aus: list[dict[str, Any]] = []
    for p in preise:
        punkt = {k: p[k] for k in ("datum", "jahresbeitrag", "beitrag", "zahlweise", "dokument", "art")}
        if aus and aus[-1]["datum"] == p["datum"]:
            if p["art"] != "uebersicht":
                aus[-1] = punkt
            continue
        if aus and abs(aus[-1]["jahresbeitrag"] - p["jahresbeitrag"]) < 0.01 and aus[-1]["zahlweise"] == p["zahlweise"]:
            aus[-1]["bestaetigt_bis"] = p["datum"]
            continue
        aus.append(punkt)
    return aus


def _aenderungen(verlauf: list[dict[str, Any]]) -> list[dict[str, Any]]:
    aus = []
    for a, b in zip(verlauf, verlauf[1:], strict=False):
        if not a["jahresbeitrag"] or b["jahresbeitrag"] is None:
            continue
        diff = round(b["jahresbeitrag"] - a["jahresbeitrag"], 2)
        if abs(diff) < 0.5 and a["zahlweise"] == b["zahlweise"]:
            continue
        jahre = max((_tage(a["datum"], b["datum"]) or 365) / 365.25, 0.25)
        prozent = diff / a["jahresbeitrag"] * 100
        aus.append({"von": a["datum"], "bis": b["datum"], "alt": a["jahresbeitrag"], "neu": b["jahresbeitrag"],
                    "differenz": diff, "prozent": round(prozent, 1),
                    "prozent_pa": round(((b["jahresbeitrag"] / a["jahresbeitrag"]) ** (1 / jahre) - 1) * 100, 1)
                    if b["jahresbeitrag"] > 0 else None,
                    "zahlweise_alt": a["zahlweise"], "zahlweise_neu": b["zahlweise"], "dokument": b["dokument"]})
    return aus


# ---------------------------------------------------------------- Abgleich, Verknüpfung, Eingaben

def _uebersicht_abgleichen(vertraege: list[dict[str, Any]], belege: list[dict[str, Any]], heute: str) -> None:
    """Hat ein Versicherer eine aktuelle Übersicht, fehlt dort aber ein Vertrag mit älteren Dokumenten → „unklar“."""
    juengste: dict[str, tuple[str, set[str]]] = {}
    for b in belege:
        if b.get("art") != "uebersicht":
            continue
        vers = b.get("versicherer") or ""
        nummern = {nummer_norm(f.get("nummer")) for f in b.get("vertraege") or [] if f.get("nummer")}
        if vers not in juengste or str(b.get("datum") or "") > juengste[vers][0]:
            juengste[vers] = (str(b.get("datum") or ""), nummern)
    for v in vertraege:
        if v.get("quelle") != "dokumente" or v["status"] in ("beendet", "gekuendigt"):
            continue
        for vers in {v.get("versicherer"), v.get("vermittler")}:
            if vers not in juengste:
                continue
            datum, nummern = juengste[vers]
            nr = nummer_norm(v.get("nummer"))
            if nr and nr not in nummern and (v.get("zuletzt_gesehen") or "") < datum:
                v["status"] = "unklar"
                v["hinweis_status"] = (f"Nicht in der Übersicht von {vers} vom {konto._de(datum)} – vermutlich "
                                       "beendet oder umgestellt.")
                v["nicht_in_uebersicht"] = {"versicherer": vers, "datum": datum}


def _nachfolger_verknuepfen(vertraege: list[dict[str, Any]]) -> None:
    """Beendeter Vertrag → aktiver Vertrag desselben Versicherers mit (fast) denselben Sparten bzw. demselben Objekt."""
    def anfang(v: dict[str, Any]) -> str:
        # ohne bekannten Beginn: als ältester Vertrag der Kette (Übersichten nennen den Beginn sonst fast immer)
        return str(v.get("beginn") or ("0000" if v["status"] in ("beendet", "unklar") else
                                      min((d.get("datum") or "9999" for d in v["dokumente"]), default="9999")))

    alte = sorted([v for v in vertraege if v["status"] in ("beendet", "unklar")], key=anfang)
    for alt in alte:
        kandidaten = []
        for neu in vertraege:
            if neu is alt or neu.get("vorgaenger") or neu.get("nachfolger") == alt["id"]:
                continue
            if {alt.get("versicherer"), alt.get("vermittler")} & {neu.get("versicherer"), neu.get("vermittler")} - {None} \
                    == set():
                continue
            gemeinsam = set(alt["sparten"]) & set(neu["sparten"])
            if "kfz" in gemeinsam:
                if not alt.get("objekt") or alt.get("objekt") != neu.get("objekt"):
                    continue
            elif len(gemeinsam) < min(2, len(set(alt["sparten"]))):
                continue
            if anfang(neu) < anfang(alt) or (anfang(neu) == anfang(alt) and neu["status"] in ("beendet", "unklar")):
                continue
            kandidaten.append(neu)
        if kandidaten:
            neu = min(kandidaten, key=anfang)
            # Kette: ein schon verknüpfter älterer Vorgänger wird Vorgänger des Vorgängers
            alt["nachfolger"] = neu["id"]
            neu["vorgaenger"] = alt["id"]


def _eingabe_anwenden(v: dict[str, Any], e: dict[str, Any], heute: str) -> None:
    v["eingabe"] = {k: e[k] for k in EINGABE_FELDER if k in e}
    for k in EINGABE_FELDER:
        if k not in e or e[k] in (None, ""):
            continue
        if k == "werte":
            v["werte"] = {**(v.get("werte") or {}), **e["werte"]}
        else:
            v[k] = e[k]
    if "beitrag" in e or "zahlweise" in e:
        v["jahresbeitrag"] = jahresbeitrag(v.get("beitrag"), v.get("zahlweise")) if v.get("beitrag") is not None else None
        v["beitrag_stand"] = e.get("stand") or heute
        if "teile" not in e:
            v.pop("teile", None)
    if e.get("teile"):
        teile = {}
        for name, t in e["teile"].items():
            b, zw = t.get("beitrag"), t.get("zahlweise") or v.get("zahlweise")
            teile[name] = {"beitrag": b, "zahlweise": zw, "jahresbeitrag": jahresbeitrag(b, zw) if b is not None else None,
                           "name": t.get("name")}
        v["teile"] = teile
        v["sparten"] = list(dict.fromkeys(list(teile) + [s for s in v.get("sparten") or [] if s not in
                                                         ("kranken_zusatz",) or not teile]))


def _manuell(m: dict[str, Any], heute: str) -> dict[str, Any]:
    """Von Hand angelegter Vertrag bzw. Konto (Tagesgeld, Depot, Vertrag ohne Dokument)."""
    k = "manuell:" + str(m.get("id") or m.get("name") or m.get("produkt"))
    sp = list(m.get("sparten") or ["sonstige"])
    beitrag = m.get("beitrag")
    v = {"id": m.get("id") or vertrag_id(k), "schluessel": k, "nummer": m.get("nummer") or "", "nummern": [],
         "versicherer": m.get("versicherer") or m.get("bank"), "vermittler": None,
         "produkt": m.get("produkt") or m.get("name"), "sparten": sp, "personen": list(m.get("personen") or []),
         "versicherte": [], "objekt": m.get("objekt"), "quelle": "manuell", "bausteine": [],
         "umfang": list(m.get("umfang") or []), "sb": m.get("sb"), "summe": m.get("summe"),
         "wohnflaeche": m.get("wohnflaeche"), "fonds": [], "arbeitgeber": bool(m.get("arbeitgeber")),
         "beitrag": beitrag, "zahlweise": m.get("zahlweise"),
         "jahresbeitrag": jahresbeitrag(beitrag, m.get("zahlweise")) if beitrag is not None else None,
         "beitrag_stand": m.get("stand") or heute, "verlauf": [], "aenderungen": [], "beginn": m.get("beginn"),
         "ablauf": m.get("ablauf"), "hauptfaelligkeit": m.get("hauptfaelligkeit"), "ende": m.get("ende"),
         "werte": dict(m.get("werte") or {}), "werte_verlauf": {}, "status": m.get("status") or "aktiv",
         "dokumente": [], "zuletzt_gesehen": m.get("stand"), "notiz": m.get("notiz"), "bank": m.get("bank"),
         "zins": m.get("zins"), "guthaben": m.get("guthaben")}
    if v["jahresbeitrag"] is not None:
        v["verlauf"] = [{"datum": v["beitrag_stand"], "jahresbeitrag": v["jahresbeitrag"], "beitrag": beitrag,
                         "zahlweise": v["zahlweise"], "dokument": None, "art": "manuell"}]
    if m.get("guthaben") is not None:
        v["werte"].setdefault("guthaben", m["guthaben"])
    return v


def _abgeleitet(v: dict[str, Any], heute: str) -> None:
    """Tarife ergänzen, Kategorie, Art, Name, Kündigungsfrist, nächste Hauptfälligkeit."""
    _tarife_ergaenzen(v)
    haupt = v["sparten"][0] if v.get("sparten") else "sonstige"
    v["hauptsparte"] = haupt
    v["kategorie"] = wissen.kategorie(haupt)
    v["art"] = wissen.art_von(haupt)
    v["personenbezogen"] = haupt in wissen.PERSONEN_SPARTEN
    for p in [*(v.get("versicherte") or []), v.get("versicherungsnehmer") or {}]:
        a = alter(p.get("geburt"), heute)
        if a is not None:
            p["alter"] = a
    if v.get("ende") and v["ende"] < heute and v.get("status") not in ("beendet",):
        v["status"] = "beendet"
    namen = [wissen.sparte_name(s) for s in v["sparten"][:3]]
    v.setdefault("name", None)
    if not v.get("name"):
        teil = " + ".join(namen) if len(v["sparten"]) <= 3 else f"{namen[0]} + {len(v['sparten']) - 1} weitere"
        produkt = str(v.get("produkt") or "")
        allgemein = produkt.lower().startswith(("kfz-versicherung", "krankenversicherung", "unfall-versicherung",
                                                "rechtsschutz-versicherung", "bausparen", "einzelkapital"))
        if not produkt or produkt in namen or allgemein:
            v["name"] = teil
        elif "(" in produkt or "(" in teil or len(produkt) > 22:
            v["name"] = produkt  # spricht für sich („SV Direktversicherung IndexGarant“, „CLIP (fondsgebundene …)“)
        else:
            v["name"] = f"{produkt} ({teil})"
        if v.get("objekt"):
            v["name"] += f" · {v['objekt']}"
        v["name_automatisch"] = True
    v["kuendigung_monate"] = v.get("kuendigung_monate") or wissen.SPARTEN.get(haupt, {}).get("kuendigung_monate") or 3
    v["naechste_faelligkeit"] = naechste_faelligkeit(v, heute)
    # Feste Laufzeit (z. B. drei Jahre): ordentlich kündbar erst zum Ablauf
    if v.get("ablauf") and v.get("art") == "versicherung" and v["ablauf"] > heute and \
            (not v["naechste_faelligkeit"] or v["ablauf"] > v["naechste_faelligkeit"]):
        v["naechste_faelligkeit"] = v["ablauf"]
        v["mindestlaufzeit"] = True
    if v["naechste_faelligkeit"] and v.get("art") == "versicherung" and v.get("status") in ("aktiv",):
        v["kuendigen_bis"] = plus_monate(v["naechste_faelligkeit"], -int(v["kuendigung_monate"]))
        # Datum liegt schon hinter uns → nächstes Versicherungsjahr
        if v["kuendigen_bis"] < heute:
            nf = plus_monate(v["naechste_faelligkeit"], 12)
            v["naechste_faelligkeit"] = nf
            v["kuendigen_bis"] = plus_monate(nf, -int(v["kuendigung_monate"]))
    else:
        v["kuendigen_bis"] = None
    # Jahresbeitrag der laufenden Verträge (beitragsfrei/beendet zählt nicht)
    if v.get("status") in ("beendet", "beitragsfrei", "unbestaetigt"):
        v["jahresbeitrag_laufend"] = 0.0
    else:
        v["jahresbeitrag_laufend"] = v.get("jahresbeitrag") or 0.0


def naechste_faelligkeit(v: dict[str, Any], heute: str) -> str | None:
    """Nächste Hauptfälligkeit (Ende des Versicherungsjahres) – aus Angabe, sonst aus dem Vertragsbeginn."""
    hf = v.get("hauptfaelligkeit")
    abgeleitet = False
    if not hf and v.get("beginn"):
        hf = str(v["beginn"])[5:10]
        abgeleitet = True
    if not hf or not re.fullmatch(r"\d{2}-\d{2}", str(hf)):
        return None
    v["hauptfaelligkeit_abgeleitet"] = abgeleitet
    jahr = int(heute[:4])
    for j in (jahr, jahr + 1):
        try:
            d = datetime.date(j, int(hf[:2]), int(hf[3:5])).isoformat()
        except ValueError:
            continue
        if d > heute:
            return d
    return None
