"""Krypto (ohne Home Assistant): Kaufposten, Haltefrist, Gebühren und Steuer – jede Kaufrate einzeln.

Steuerlich (Deutschland, Stand 2026) gilt je Kaufposten: Verkauf nach mehr als einem Jahr ist steuerfrei, davor ist der
Gewinn ein privates Veräußerungsgeschäft (§ 23 EStG; Freigrenze 1.000 € im Jahr je Person). Verkauft wird in der
Reihenfolge des Kaufs (zuerst gekauft, zuerst verkauft – je Wallet). Belohnungen (Rewards, Staking) sind sonstige
Einkünfte (§ 22 Nr. 3 EStG, Freigrenze 256 € im Jahr) und starten eine eigene Haltefrist.

Eingaben: Käufe (aus den Kaufbestätigungen per Mail oder von Hand), der aktuelle Bestand und der Kurs in Euro.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from . import wissen

_ZAHL = r"(\d{1,3}(?:\.\d{3})*,\d{1,8}|\d+(?:,\d{1,8})?)"


def _zahl(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def kaufmail_lesen(betreff: str, text: str, datum: str | None = None) -> dict[str, Any] | None:
    """Kauf-/Verkaufsbestätigung von Coinbase (deutsch) → Posten in Euro.

    Betreff „Sie haben 200,00€ von BTC gekauft.“ bzw. „Ihr Sparplan-Kauf über 100,00 € in BTC ist abgeschlossen.“,
    im Text: Referenzcode, Betrag (Menge), Preis/Kurs, Zwischensumme, Gebühr, Total. Die Uhrzeit im Text hat kein
    AM/PM – maßgeblich ist das Datum der Mail.
    """
    b = str(betreff or "")
    t = re.sub(r"&nbsp;|\u00a0", " ", str(text or ""))
    art = None
    if re.search(r"gekauft|sparplan-kauf|kauf über", b, re.IGNORECASE):
        art = "kauf"
    elif re.search(r"verkauft", b, re.IGNORECASE):
        art = "verkauf"
    if not art:
        return None
    menge = re.search(r"betrag\s*" + _ZAHL + r"\s*([A-Z]{2,6})\b", t, re.IGNORECASE)
    if not menge:
        return None
    waehrung = menge.group(2).upper()
    kurs = re.search(r"@\s*" + _ZAHL + r"\s*€", t)
    zwischen = re.search(r"zwischensumme\s*" + _ZAHL + r"\s*€", t, re.IGNORECASE)
    gebuehr = re.search(r"geb[üu]hr\s*" + _ZAHL + r"\s*€", t, re.IGNORECASE)
    total = re.search(r"\btotal\s*" + _ZAHL + r"\s*€", t, re.IGNORECASE)
    ref = re.search(r"referenz-?code\s*([A-Z0-9]{6,})", t, re.IGNORECASE)
    zahlungsart = re.search(r"zahlungsart\s*([^\n]{2,40})", t, re.IGNORECASE)
    gesamt = _zahl(total.group(1)) if total else None
    if gesamt is None:
        m = re.search(r"(?:haben|über)\s*" + _ZAHL + r"\s*€", b, re.IGNORECASE)
        gesamt = _zahl(m.group(1)) if m else None
    posten = {
        "art": art, "waehrung": waehrung, "menge": _zahl(menge.group(1)), "zeit": datum,
        "kurs_eur": _zahl(kurs.group(1)) if kurs else None,
        "zwischensumme_eur": _zahl(zwischen.group(1)) if zwischen else None,
        "gebuehr_eur": _zahl(gebuehr.group(1)) if gebuehr else None,
        "gesamt_eur": gesamt, "referenz": ref.group(1) if ref else None,
        "zahlungsart": re.sub(r"\s*-\s*\S+@\S+", "", zahlungsart.group(1)).strip() if zahlungsart else None,
        "sparplan": bool(re.search(r"sparplan", b, re.IGNORECASE)), "quelle": "mail",
    }
    if not posten["menge"]:
        return None
    return posten

# Vergleichsgebühr für die Ersparnis-Rechnung: Coinbase Advanced, Taker (Orderbuch, ohne Spread)
VERGLEICH_GEBUEHR = 0.006


def sparplan_aus_zahlungen(zahlungen: list[dict[str, Any]], heute: str) -> dict[str, Any] | None:
    """Sparplan aus dem Konto erkennen: mindestens drei Käufe gleicher Höhe im Monatsabstand, der letzte vor
    höchstens 45 Tagen."""
    kaeufe = sorted((z for z in zahlungen or [] if z.get("art") == "kauf" and z.get("betrag_eur")),
                    key=lambda z: z["datum"])
    if len(kaeufe) < 3:
        return None
    letzter = kaeufe[-1]
    gleich = [z for z in kaeufe if z["betrag_eur"] == letzter["betrag_eur"]]
    if len(gleich) < 3 or (datetime.date.fromisoformat(heute) - datetime.date.fromisoformat(letzter["datum"])).days > 45:
        return None
    abstaende = [(datetime.date.fromisoformat(b["datum"]) - datetime.date.fromisoformat(a["datum"])).days
                 for a, b in zip(gleich[-4:], gleich[-3:], strict=False)]
    if not all(25 <= t <= 36 for t in abstaende):
        return None
    return {"betrag_eur": letzter["betrag_eur"], "rhythmus": "monatlich", "quelle": "konto",
            "anbieter": letzter.get("anbieter")}


def ohne_bestaetigung(kaeufe: list[dict[str, Any]], zahlungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Käufe laut Konto, zu denen es keine Kaufbestätigung (Mail oder eigener Eintrag) gibt – ±3 Tage, gleicher
    Betrag. Bei mehreren Käufen am selben Tag zählt jeder einzeln."""
    offen = [k for k in kaeufe or [] if k.get("art", "kauf") == "kauf" and k.get("gesamt_eur")]
    aus = []
    for z in zahlungen or []:
        if z.get("art") != "kauf":
            continue
        tag = datetime.date.fromisoformat(z["datum"])
        passend = next((k for k in offen if abs(float(k["gesamt_eur"]) - z["betrag_eur"]) < 0.02 and abs(
            (datetime.date.fromisoformat(str(k.get("zeit") or k.get("datum"))[:10]) - tag).days) <= 3), None)
        if passend:
            offen.remove(passend)
        else:
            aus.append(z)
    return aus


def _eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def steuerfrei_ab(kaufdatum: str) -> str:
    """Kauf am 20.12.2025 → steuerfreier Verkauf ab 21.12.2026 (Haltedauer mehr als ein Jahr)."""
    d = datetime.date.fromisoformat(str(kaufdatum)[:10])
    try:
        jahr_spaeter = d.replace(year=d.year + 1)
    except ValueError:  # 29. Februar
        jahr_spaeter = d.replace(year=d.year + 1, day=28)
    return (jahr_spaeter + datetime.timedelta(days=1)).isoformat()


def auswerten(kaeufe: list[dict[str, Any]], bestand: float | None, kurs_eur: float | None,
              heute: str | None = None, sparplan: dict[str, Any] | None = None, waehrung: str = "BTC") -> dict[str, Any]:
    """Käufe → Kaufposten mit Haltefrist, Wert, Gewinn; dazu Gebühren, Steuer-Lage und Kalender."""
    heute = heute or datetime.date.today().isoformat()
    posten = []
    verkaeufe = []
    for k in sorted(kaeufe or [], key=lambda k: str(k.get("zeit") or k.get("datum") or "")):
        menge = float(k.get("menge") or k.get("btc") or 0)
        if menge <= 0:
            continue
        if k.get("art") == "verkauf":
            verkaeufe.append({"datum": str(k.get("zeit") or k.get("datum"))[:10], "menge": menge,
                              "erloes_eur": (k.get("gesamt_eur") or 0) if k.get("gesamt_eur") is not None else None,
                              "gebuehr_eur": k.get("gebuehr_eur"), "referenz": k.get("referenz")})
            continue
        datum = str(k.get("zeit") or k.get("datum"))[:10]
        kosten = k.get("gesamt_eur")
        gebuehr = k.get("gebuehr_eur")
        if kosten is None and k.get("art") == "reward" and k.get("wert_eur") is not None:
            kosten = k["wert_eur"]
        posten.append({
            "datum": datum, "menge": menge, "art": k.get("art") or "kauf", "kosten_eur": kosten,
            "gebuehr_eur": gebuehr, "kurs_kauf_eur": round((kosten - (gebuehr or 0)) / menge, 2) if kosten else None,
            "steuerfrei_ab": steuerfrei_ab(datum), "referenz": k.get("referenz"), "quelle": k.get("quelle"),
        })

    # Verkäufe mit Beleg: ältester Posten zuerst (FIFO), Gewinn je Verkauf und ob innerhalb der Haltefrist
    realisiert = []
    for vk in verkaeufe:
        rest = vk["menge"]
        kosten = 0.0
        frei_menge = 0.0
        kosten_pflichtig = 0.0
        pflichtig_menge = 0.0
        for p in posten:
            if rest <= 1e-12 or p["menge"] <= 1e-12 or p["datum"] > vk["datum"]:
                continue
            weg = min(p["menge"], rest)
            # Kosten anteilig zur ursprünglichen Menge
            ursprung = p.get("menge_ursprung") or p["menge"]
            p["menge_ursprung"] = ursprung
            anteil_kosten = (p["kosten_eur"] or 0) * weg / ursprung
            kosten += anteil_kosten
            if vk["datum"] >= p["steuerfrei_ab"]:
                frei_menge += weg
            else:
                pflichtig_menge += weg
                kosten_pflichtig += anteil_kosten
            p["menge"] = round(p["menge"] - weg, 8)
            p["verkauft"] = round(p.get("verkauft", 0) + weg, 8)
            rest -= weg
        erloes = vk["erloes_eur"]
        g = None
        g_pflichtig = None
        if erloes is not None:
            g = round(erloes - kosten, 2)
            g_pflichtig = round(erloes * (pflichtig_menge / vk["menge"]) - kosten_pflichtig, 2) if vk["menge"] else 0
        realisiert.append({**vk, "kosten_eur": round(kosten, 2), "gewinn_eur": g, "gewinn_pflichtig_eur": g_pflichtig,
                           "menge_steuerfrei": round(frei_menge, 8), "menge_pflichtig": round(pflichtig_menge, 8),
                           "jahr": vk["datum"][:4]})

    # Abgänge (Verkäufe/Überweisungen ohne Beleg): ältester Posten zuerst
    summe = sum(p["menge"] for p in posten)
    abgang = round(summe - bestand, 8) if bestand is not None else 0.0
    hinweise = []
    if bestand is not None and abgang > 1e-8:
        rest = abgang
        for p in posten:
            if rest <= 0:
                break
            weg = min(p["menge"], rest)
            p["abgang"] = round(weg, 8)
            p["menge"] = round(p["menge"] - weg, 8)
            rest -= weg
        hinweise.append(f"Bestand {bestand:.8f} {waehrung} ist kleiner als die Summe der Käufe ({summe:.8f}) – "
                        f"{abgang:.8f} {waehrung} wurden verkauft oder übertragen, dazu fehlt ein Beleg.")
    elif bestand is not None and abgang < -1e-8:
        hinweise.append(f"Bestand {bestand:.8f} {waehrung} ist größer als die Summe der bekannten Käufe – "
                        f"{-abgang:.8f} {waehrung} ohne Kaufbeleg (Anschaffungskosten unbekannt).")

    aktiv = [p for p in posten if p["menge"] > 1e-10]
    for p in aktiv:
        ursprung = p.get("menge_ursprung") or (p["menge"] + p.get("abgang", 0))
        anteil = p["menge"] / ursprung if ursprung else 1.0
        p["kosten_rest_eur"] = round(p["kosten_eur"] * anteil, 2) if p["kosten_eur"] is not None else None
        p["steuerfrei"] = heute >= p["steuerfrei_ab"]
        p["tage_bis_steuerfrei"] = max(0, (datetime.date.fromisoformat(p["steuerfrei_ab"]) -
                                           datetime.date.fromisoformat(heute)).days)
        if kurs_eur:
            p["wert_eur"] = round(p["menge"] * kurs_eur, 2)
            p["gewinn_eur"] = round(p["wert_eur"] - p["kosten_rest_eur"], 2) if p["kosten_rest_eur"] is not None else None

    def summe_von(liste: list[dict], feld: str) -> float:
        return round(sum(p.get(feld) or 0 for p in liste), 2)

    kaeufe_nur = [p for p in posten if p["art"] == "kauf"]
    investiert = summe_von(kaeufe_nur, "kosten_eur")
    # Bestand ohne Kaufbeleg (z. B. Mails noch nicht gelesen): Wert ja, Gewinn und Haltefrist unbekannt
    ohne_beleg = round(max(0.0, (bestand or 0) - sum(p["menge"] for p in aktiv)), 8) if bestand is not None else 0.0
    gebuehren = summe_von(kaeufe_nur, "gebuehr_eur")
    frei = [p for p in aktiv if p["steuerfrei"]]
    gebunden = [p for p in aktiv if not p["steuerfrei"]]
    ergebnis: dict[str, Any] = {
        "waehrung": waehrung, "posten": posten, "bestand": bestand if bestand is not None else round(summe, 8),
        "kurs_eur": kurs_eur, "investiert_eur": investiert, "gebuehren_eur": gebuehren,
        "gebuehren_prozent": round(gebuehren / investiert * 100, 2) if investiert else None,
        "wert_eur": round(summe_von(aktiv, "wert_eur") + ohne_beleg * kurs_eur, 2) if kurs_eur else None,
        "ohne_beleg_menge": ohne_beleg,
        "kosten_bestand_eur": summe_von(aktiv, "kosten_rest_eur"),
        "steuerfrei_menge": round(sum(p["menge"] for p in frei), 8),
        "steuerfrei_wert_eur": summe_von(frei, "wert_eur") if kurs_eur else None,
        "gebunden_menge": round(sum(p["menge"] for p in gebunden), 8),
        "gebunden_wert_eur": summe_von(gebunden, "wert_eur") if kurs_eur else None,
        "gebunden_gewinn_eur": summe_von(gebunden, "gewinn_eur") if kurs_eur else None,
        "hinweise": hinweise,
    }
    if kurs_eur and aktiv:
        ergebnis["gewinn_eur"] = round(summe_von(aktiv, "wert_eur") - ergebnis["kosten_bestand_eur"], 2)
        ergebnis["gewinn_prozent"] = round(ergebnis["gewinn_eur"] / ergebnis["kosten_bestand_eur"] * 100, 1) \
            if ergebnis["kosten_bestand_eur"] else None
        # Gewinn bzw. Verlust, wenn heute alles verkauft würde – nur der Teil innerhalb der Haltefrist zählt steuerlich
        g = ergebnis["gebunden_gewinn_eur"]
        freigrenze = wissen.STEUER["freigrenze_23"]
        if g > 0:
            lage = "frei" if g < freigrenze else "pflichtig"
            text = (f"Bei Verkauf heute: {_eur(g)} Gewinn innerhalb der Haltefrist – "
                    + ("unter der Freigrenze von 1.000 € (steuerfrei, wenn sonst keine privaten Veräußerungsgewinne "
                       "im Jahr anfallen)." if lage == "frei" else "über der Freigrenze, voll steuerpflichtig (Anlage SO)."))
        elif g < 0:
            lage = "verlust"
            text = (f"Bei Verkauf heute: {_eur(-g)} Verlust innerhalb der Haltefrist – mit Gewinnen aus privaten "
                    "Veräußerungsgeschäften verrechenbar (auch per Verlustvortrag, Anlage SO). Nach Ablauf der "
                    "Haltefrist spielt ein Verlust steuerlich keine Rolle mehr.")
        else:
            lage, text = "neutral", "Bei Verkauf heute entstünde innerhalb der Haltefrist weder Gewinn noch Verlust."
        ergebnis["steuer_verkauf_heute"] = {"lage": lage, "betrag": g, "text": text, "q": "krypto_verlust" if g < 0
                                            else "krypto_steuer"}
    # Belohnungen je Jahr (§ 22 Nr. 3 EStG)
    rewards: dict[str, float] = {}
    for p in posten:
        if p["art"] in ("reward", "staking", "belohnung") and p.get("kosten_eur") is not None:
            rewards[p["datum"][:4]] = round(rewards.get(p["datum"][:4], 0) + p["kosten_eur"], 2)
    ergebnis["belohnungen"] = rewards
    # Realisierte Gewinne je Jahr (nur der Teil innerhalb der Haltefrist ist steuerlich relevant)
    je_jahr: dict[str, dict[str, float]] = {}
    for r in realisiert:
        j = je_jahr.setdefault(r["jahr"], {"gewinn_pflichtig_eur": 0.0, "erloes_eur": 0.0, "verkaeufe": 0})
        j["gewinn_pflichtig_eur"] = round(j["gewinn_pflichtig_eur"] + (r.get("gewinn_pflichtig_eur") or 0), 2)
        j["erloes_eur"] = round(j["erloes_eur"] + (r.get("erloes_eur") or 0), 2)
        j["verkaeufe"] += 1
    for j in je_jahr.values():
        j["freigrenze"] = wissen.STEUER["freigrenze_23"]
        j["steuerpflichtig"] = j["gewinn_pflichtig_eur"] >= wissen.STEUER["freigrenze_23"]
    ergebnis["verkaeufe"] = realisiert
    ergebnis["veraeusserung_je_jahr"] = je_jahr

    # Kalender: wann wird welcher Posten steuerfrei
    ergebnis["kalender"] = [{"datum": p["steuerfrei_ab"], "menge": p["menge"], "kosten_eur": p.get("kosten_rest_eur"),
                             "wert_eur": p.get("wert_eur")} for p in gebunden]
    naechster = min(gebunden, key=lambda p: p["steuerfrei_ab"]) if gebunden else None
    ergebnis["naechste_steuerfrei"] = {"datum": naechster["steuerfrei_ab"], "menge": naechster["menge"]} \
        if naechster else None

    # Gebühren im Vergleich (Sparplan über die App vs. Orderbuch)
    if investiert and gebuehren:
        satz = gebuehren / investiert
        jahresbetrag = None
        if sparplan and sparplan.get("betrag_eur"):
            n = wissen.ZAHLUNGEN_PRO_JAHR.get(sparplan.get("rhythmus") or "monatlich", 12) or 12
            jahresbetrag = float(sparplan["betrag_eur"]) * n
        else:
            ein_jahr = (datetime.date.fromisoformat(heute) - datetime.timedelta(days=365)).isoformat()
            jahresbetrag = sum(p["kosten_eur"] or 0 for p in kaeufe_nur if p["datum"] >= ein_jahr) or None
        if jahresbetrag:
            ergebnis["gebuehren_vergleich"] = {
                "satz_aktuell": round(satz * 100, 2), "satz_vergleich": VERGLEICH_GEBUEHR * 100,
                "jahresbetrag_eur": round(jahresbetrag, 2),
                "kosten_aktuell_eur": round(jahresbetrag * satz, 2),
                "kosten_vergleich_eur": round(jahresbetrag * VERGLEICH_GEBUEHR, 2),
                "ersparnis_eur": round(jahresbetrag * (satz - VERGLEICH_GEBUEHR), 2),
                "q": "coinbase_adv",
            }
    return ergebnis
