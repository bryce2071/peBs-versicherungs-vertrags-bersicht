"""Daten für den Diagrammbereich und die Summen (ohne Home Assistant).

Die Karte zeichnet nur – gerechnet wird hier, damit Sensoren, Karte und Tests dieselben Zahlen sehen.
"""

from __future__ import annotations

import datetime
import hashlib
from typing import Any

from . import wissen
from .vertraege import plus_monate

ZAHLMONATE = {"monatlich": 1, "vierteljährlich": 3, "halbjährlich": 6, "jährlich": 12}


def _laufend(v: dict[str, Any]) -> bool:
    return v.get("status") in ("aktiv", "gekuendigt") and not v.get("ausgeblendet")


def summen(vertraege: list[dict[str, Any]], personen: list[str]) -> dict[str, Any]:
    """Jahresbeiträge gesamt, je Kategorie, je Person; Sparraten; Anzahl."""
    je_kat = {k: 0.0 for k in wissen.KATEGORIEN}
    je_person: dict[str, float] = {p: 0.0 for p in personen}
    je_person["haushalt"] = 0.0
    versicherung = 0.0
    sparen = 0.0
    for v in vertraege:
        if not _laufend(v) or not v.get("jahresbeitrag_laufend"):
            continue
        jb = float(v["jahresbeitrag_laufend"])
        teile = v.get("teile") or {}
        if teile and all(t.get("jahresbeitrag") is not None for t in teile.values()):
            for t, w in teile.items():
                sp = {"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(t, t)
                je_kat[wissen.kategorie(sp)] = je_kat.get(wissen.kategorie(sp), 0) + float(w["jahresbeitrag"])
        else:
            je_kat[v.get("kategorie") or "sonstige"] = je_kat.get(v.get("kategorie") or "sonstige", 0) + jb
        ps = [p for p in v.get("personen") or [] if p in je_person]
        if ps and v.get("hauptsparte") in wissen.PERSONEN_SPARTEN:
            for p in ps:
                je_person[p] += jb / len(ps)
        else:
            je_person["haushalt"] += jb
        if v.get("art") in ("vorsorge", "sparen"):
            sparen += jb
        else:
            versicherung += jb
    gesamt = round(versicherung + sparen, 2)
    return {
        "jahresbeitraege": gesamt, "monatlich": round(gesamt / 12, 2),
        "versicherungen": round(versicherung, 2), "vorsorge_sparen": round(sparen, 2),
        "je_kategorie": {k: round(x, 2) for k, x in je_kat.items() if x},
        "je_person": {k: round(x, 2) for k, x in je_person.items() if x},
        "anzahl_aktiv": sum(1 for v in vertraege if _laufend(v)),
        "anzahl_beitragsfrei": sum(1 for v in vertraege if v.get("status") == "beitragsfrei"),
        "anzahl_beendet": sum(1 for v in vertraege if v.get("status") == "beendet"),
    }


def _preis_am(v: dict[str, Any], tag: str) -> float | None:
    wert = None
    for p in v.get("verlauf") or []:
        if p["datum"] <= tag:
            wert = p["jahresbeitrag"]
    return wert


def _ende(v: dict[str, Any], alle: dict[str, dict[str, Any]]) -> str | None:
    if v.get("ende"):
        return v["ende"]
    if v.get("status") == "beendet":
        nf = alle.get(v.get("nachfolger") or "")
        if nf and nf.get("verlauf"):
            return nf["verlauf"][0]["datum"]
        return (v.get("verlauf") or [{}])[-1].get("bestaetigt_bis") or (v.get("verlauf") or [{}])[-1].get("datum")
    return None


def jahreskosten(vertraege: list[dict[str, Any]], heute: str) -> dict[str, Any]:
    """Beiträge je Jahr und Kategorie (Stichtag 1. Juli) – soweit Preise aus Dokumenten bekannt sind."""
    alle = {v["id"]: v for v in vertraege}
    jahre: set[int] = set()
    for v in vertraege:
        for p in v.get("verlauf") or []:
            jahre.add(int(p["datum"][:4]))
    if not jahre:
        return {"jahre": [], "reihen": {}}
    jetzt = int(heute[:4])
    von = max(min(jahre), jetzt - 9)
    bis = jetzt + (1 if any(v.get("kuenftig") for v in vertraege) else 0)
    liste = list(range(von, bis + 1))
    reihen = {k: [0.0] * len(liste) for k in wissen.KATEGORIEN}
    geschaetzt = [0.0] * len(liste)
    bekannt = [0] * len(liste)
    for v in vertraege:
        if v.get("ausgeblendet") or v.get("status") == "unbestaetigt" or not v.get("verlauf"):
            continue
        ende = _ende(v, alle)
        erster = v["verlauf"][0]
        for i, j in enumerate(liste):
            # Stichtag: Jahresmitte; laufendes Jahr: heute; folgende Jahre: Jahresanfang
            stichtag = heute if j == jetzt else (f"{j}-07-01" if j < jetzt else f"{j}-01-01")
            if ende and ende < stichtag:
                continue
            if v.get("beginn") and v["beginn"] > f"{j}-12-31":
                continue
            preis = _preis_am(v, stichtag)
            schaetzung = False
            if preis is None:
                # vor dem ersten Dokument: erster bekannter Beitrag (nur wenn der Vertrag schon lief)
                if v.get("vorgaenger") and alle.get(v["vorgaenger"], {}).get("verlauf"):
                    continue
                if v.get("beginn") is None or v["beginn"] <= stichtag:
                    preis, schaetzung = erster["jahresbeitrag"], True
                else:
                    continue
            if j > jetzt and v.get("kuenftig") and v["kuenftig"]["datum"] <= f"{j}-12-31":
                preis = v["kuenftig"]["jahresbeitrag"]
            if v.get("status") == "beitragsfrei" and j >= jetzt:
                preis = 0.0
            if v.get("status") == "unklar" and j >= jetzt:
                continue
            reihen[v.get("kategorie") or "sonstige"][i] += preis
            bekannt[i] += 0 if schaetzung else 1
            if schaetzung:
                geschaetzt[i] += preis
    return {"jahre": liste, "reihen": {k: [round(x, 2) for x in r] for k, r in reihen.items() if any(r)},
            "geschaetzt": [round(x, 2) for x in geschaetzt], "vertraege_bekannt": bekannt, "prognose_ab": jetzt + 1}


def zahlkalender(vertraege: list[dict[str, Any]], heute: str, monate: int = 12) -> dict[str, Any]:
    """Abbuchungen der nächsten Monate je Kategorie (aus Zahlweise und Fälligkeit)."""
    start = heute[:7] + "-01"
    liste = [plus_monate(start, i)[:7] for i in range(monate)]
    reihen = {k: [0.0] * monate for k in wissen.KATEGORIEN}
    posten: list[list[dict[str, Any]]] = [[] for _ in range(monate)]
    for v in vertraege:
        if not _laufend(v) or not v.get("beitrag") or v.get("zahlweise") not in ZAHLMONATE:
            continue
        schritt = ZAHLMONATE[v["zahlweise"]]
        bezug = v.get("hauptfaelligkeit") or (str(v.get("beginn") or "")[5:10] if v.get("beginn") else None)
        bezug_monat = int(bezug[:2]) if bezug and bezug[:2].isdigit() else 1
        for i, m in enumerate(liste):
            monat = int(m[5:7])
            if (monat - bezug_monat) % schritt:
                continue
            betrag = float(v["beitrag"])
            if v.get("kuenftig") and v["kuenftig"]["datum"][:7] <= m and v["kuenftig"].get("beitrag"):
                betrag = float(v["kuenftig"]["beitrag"])
            reihen[v.get("kategorie") or "sonstige"][i] += betrag
            posten[i].append({"vertrag": v["id"], "name": v.get("name"), "betrag": round(betrag, 2)})
    return {"monate": liste, "reihen": {k: [round(x, 2) for x in r] for k, r in reihen.items() if any(r)},
            "posten": posten}


def vermoegen(vertraege: list[dict[str, Any]], krypto: dict[str, Any] | None) -> dict[str, Any]:
    """Werte von Vorsorge- und Sparverträgen (Rückkaufswert, Guthaben, Krypto)."""
    posten = []
    for v in vertraege:
        if v.get("status") in ("beendet", "unbestaetigt") or v.get("ausgeblendet") or v.get("quelle") == "krypto":
            continue
        w = v.get("werte") or {}
        wert = None
        art = None
        for feld, name in (("rueckkaufswert", "Rückkaufswert"), ("guthaben", "Guthaben"), ("wert", "Wert")):
            if w.get(feld) is not None:
                wert, art = float(w[feld]), name
                break
        if wert is None:
            continue
        darlehen = float(w.get("darlehen") or 0)
        posten.append({"vertrag": v["id"], "name": v.get("name"), "wert": round(wert, 2), "art": art,
                       "stand": w.get("stand"), "darlehen": round(darlehen, 2) if darlehen else None,
                       "netto": round(wert - darlehen, 2), "kategorie": v.get("kategorie"),
                       "verlauf": (v.get("werte_verlauf") or {}).get({"Rückkaufswert": "rueckkaufswert",
                                                                       "Guthaben": "guthaben"}.get(art, ""), [])})
    if krypto and krypto.get("wert_eur") is not None:
        posten.append({"vertrag": "krypto", "name": f"{krypto.get('waehrung', 'BTC')} (Coinbase)",
                       "wert": krypto["wert_eur"], "art": "Marktwert", "stand": None, "darlehen": None,
                       "netto": krypto["wert_eur"], "kategorie": "vorsorge", "verlauf": []})
    posten.sort(key=lambda p: -p["netto"])
    return {"posten": posten, "summe": round(sum(p["netto"] for p in posten), 2)}


def fristen(vertraege: list[dict[str, Any]], steuern: dict[str, Any] | None, befunde: list[dict[str, Any]],
            heute: str, tage: int = 400) -> list[dict[str, Any]]:
    """Alle Termine: Kündigungsfristen, Hauptfälligkeiten, Abläufe, Sonderkündigung, Steuer, Krypto."""
    bis = (datetime.date.fromisoformat(heute) + datetime.timedelta(days=tage)).isoformat()
    aus: list[dict[str, Any]] = []
    mit_befund = {vid for b in befunde if b.get("offen") and b["schwere"] in ("hoch", "mittel") for vid in b["vertraege"]}
    for v in vertraege:
        if not _laufend(v):
            continue
        if v.get("kuendigen_bis"):
            aus.append({"datum": v["kuendigen_bis"], "titel": f"Kündigungsfrist: {v['name']}",
                        "text": f"Letzter Tag für die ordentliche Kündigung zum {v.get('naechste_faelligkeit')} "
                                f"({v.get('kuendigung_monate')} Monat(e) vorher"
                                + (", Fälligkeit aus dem Vertragsbeginn abgeleitet" if v.get("hauptfaelligkeit_abgeleitet")
                                   else "") + ").",
                        "vertrag": v["id"], "art": "kuendigung", "wichtig": v["id"] in mit_befund})
        sk = v.get("sonderkuendigung")
        if sk and sk.get("frist_bis") and sk["frist_bis"] >= heute:
            aus.append({"datum": sk["frist_bis"], "titel": f"Sonderkündigung möglich bis ca.: {v['name']}",
                        "text": sk.get("grund") or "", "vertrag": v["id"], "art": "sonderkuendigung", "wichtig": True})
        if v.get("ablauf") and heute <= v["ablauf"] <= bis:
            aus.append({"datum": v["ablauf"], "titel": f"Ablauf: {v['name']}", "text": "Vertrag endet planmäßig.",
                        "vertrag": v["id"], "art": "ablauf", "wichtig": False})
        if v.get("kuenftig") and v["kuenftig"]["datum"] >= heute:
            aus.append({"datum": v["kuenftig"]["datum"], "titel": f"Neuer Beitrag: {v['name']}",
                        "text": f"{v['kuenftig']['jahresbeitrag']:.2f} € im Jahr (bisher {v.get('jahresbeitrag')}).",
                        "vertrag": v["id"], "art": "beitrag", "wichtig": True})
    for f in (steuern or {}).get("fristen") or []:
        aus.append({"datum": f["datum"], "titel": f["titel"], "text": f.get("text") or "", "vertrag": None,
                    "art": f.get("art") or "steuer", "wichtig": f.get("art") == "steuer", "q": f.get("q")})
    aus = sorted([f for f in aus if f["datum"] <= bis], key=lambda f: f["datum"])
    vergeben: set[str] = set()
    for f in aus:
        f["id"] = frist_kennung(f, vergeben)
    return aus


def frist_kennung(f: dict[str, Any], vergeben: set[str]) -> str:
    """Feste Kennung einer Frist – für Rückfragen an Claude und „Weitergeben“ in der Karte.

    Fristen eines Vertrags: Art und Vertrag (bleibt gleich, wenn die Frist ins nächste Jahr rückt, so hängen frühere
    Fragen weiter daran). Sonst Art, Datum und eine Prüfsumme des Titels (ohne Namen in der Kennung); gleiche Fristen
    am selben Tag (z. B. zwei Krypto-Käufe) bekommen „:2“, „:3“ …"""
    if f.get("vertrag"):
        basis = f"{f['art']}:{f['vertrag']}"
    else:
        summe = hashlib.sha1(str(f.get("titel") or "").encode("utf-8")).hexdigest()[:8]
        basis = f"{f['art']}:{f['datum']}:{summe}"
    k, n = basis, 2
    while k in vergeben:
        k, n = f"{basis}:{n}", n + 1
    vergeben.add(k)
    return k


def preisindex(vertraege: list[dict[str, Any]]) -> dict[str, Any]:
    """Preisverlauf je Vertrag als Index (erster bekannter Preis = 100) – dazu der Verbraucherpreisindex."""
    reihen = []
    alle = {v["id"]: v for v in vertraege}
    for v in vertraege:
        if not _laufend(v):
            continue
        punkte = []
        kette = []
        x = v
        while x and len(kette) < 6:  # Vorgänger mitnehmen (z. B. Paket umgestellt)
            kette.insert(0, x)
            x = alle.get(x.get("vorgaenger") or "")
        for k in kette:
            punkte += [p for p in k.get("verlauf") or [] if p.get("jahresbeitrag")]
        if v.get("kuenftig"):
            punkte.append({"datum": v["kuenftig"]["datum"], "jahresbeitrag": v["kuenftig"]["jahresbeitrag"]})
        if len(punkte) < 2:
            continue
        basis = punkte[0]["jahresbeitrag"]
        reihen.append({"vertrag": v["id"], "name": v.get("name"), "kategorie": v.get("kategorie"),
                       "punkte": [{"datum": p["datum"], "index": round(p["jahresbeitrag"] / basis * 100, 1),
                                   "betrag": p["jahresbeitrag"]} for p in punkte]})
    vpi = [{"datum": f"{j}-07-01", "index": w} for j, w in sorted(wissen.VPI.items())]
    return {"reihen": reihen, "vpi": vpi, "vpi_quelle": wissen.quelle("vpi")}


def berechnen(vertraege: list[dict[str, Any]], krypto: dict[str, Any] | None, steuern: dict[str, Any] | None,
              befunde: list[dict[str, Any]], personen: list[str], heute: str) -> dict[str, Any]:
    return {
        "summen": summen(vertraege, personen),
        "jahreskosten": jahreskosten(vertraege, heute),
        "zahlkalender": zahlkalender(vertraege, heute),
        "vermoegen": vermoegen(vertraege, krypto),
        "fristen": fristen(vertraege, steuern, befunde, heute),
        "preisindex": preisindex(vertraege),
        "sparpotenzial": [{"befund": b["id"], "titel": b["titel"], "ersparnis": b["ersparnis"],
                           "art": b.get("ersparnis_art"), "kategorie": b.get("kategorie")}
                          for b in sorted(befunde, key=lambda b: -(b.get("ersparnis") or 0))
                          if b.get("offen") and b.get("ersparnis")],
    }
