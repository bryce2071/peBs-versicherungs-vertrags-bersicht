"""Steuern (ohne Home Assistant): was aus den Verträgen in die Steuererklärung gehört, Freistellungsaufträge, Fristen.

Bewusst sachlich: Die Integration sagt, welche Beträge wo angegeben werden können und warum, und rechnet
Freistellungsaufträge vor. Sie ersetzt keine Steuerberatung – Grenzfälle sind als „prüfen“ markiert.
Stand der Werte: ``wissen.STEUER`` (2026).
"""

from __future__ import annotations

import datetime
import math
from typing import Any

from . import wissen

ANLAGE_SONSTIGE = ("Anlage Vorsorgeaufwand – weitere sonstige Vorsorgeaufwendungen (Haftpflicht-, Unfall-, "
                   "Risikolebens-, Berufsunfähigkeitsversicherungen)")
ANLAGE_KV_ZUSATZ = "Anlage Vorsorgeaufwand – Kranken-/Pflegeversicherung: Beiträge für Wahl- und Zusatzleistungen"
HINWEIS_HOECHST = ("Wirkt sich nur aus, solange die Beiträge zur Basis-Kranken- und Pflegeversicherung unter dem "
                   "Höchstbetrag (Arbeitnehmer 1.900 € je Person) liegen – mit gesetzlicher Krankenversicherung meist "
                   "nicht. Eintragen schadet nicht: Das Finanzamt rechnet die günstigere Variante.")


def _eur(x: float, stellen: int = 2) -> str:
    return f"{x:,.{stellen}f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _jahr(heute: str) -> int:
    return int(heute[:4])


def vorsorgeaufwand(vertraege: list[dict[str, Any]]) -> dict[str, Any]:
    """Je laufendem Vertrag: abziehbar ja/teilweise/nein, wo eintragen, warum."""
    positionen = []
    for v in vertraege:
        if v.get("status") not in ("aktiv", "gekuendigt") or not v.get("jahresbeitrag"):
            continue
        art = wissen.SPARTEN.get(v.get("hauptsparte") or "", {}).get("steuer", "keine")
        teile = v.get("teile") or {}
        name = v.get("name")
        jb = float(v["jahresbeitrag"])
        if teile:
            for teil, t in teile.items():
                sp = {"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(teil, teil)
                a = wissen.SPARTEN.get(sp, {}).get("steuer", "keine")
                if teil == "kfz_kasko":
                    a = "keine"
                teil_name = wissen.sparte_name(sp) if teil != "kfz_haftpflicht" else "Kfz-Haftpflicht"
                positionen.append(_position(v, f"{name} – {teil_name}"
                                            + (" (Kasko)" if teil == "kfz_kasko" else ""),
                                            a if teil != "kfz_haftpflicht" else "sonstige", t.get("jahresbeitrag")))
            continue
        if art == "haftpflicht_anteil":
            alt_teile = (v.get("teile_alt") or {}).get("teile") or {}
            hinweis = None
            if alt_teile.get("kfz_haftpflicht"):
                hinweis = (f"Nur der Kfz-Haftpflicht-Anteil zählt (laut Beitragsrechnung vom "
                           f"{str(v['teile_alt'].get('stand') or '')[:10]}: "
                           f"{alt_teile['kfz_haftpflicht'].get('jahresbeitrag')} € – aktuelle Rechnung prüfen).")
            positionen.append(_position(v, name, "haftpflicht_anteil", None, gesamt=jb, hinweis=hinweis))
        elif art == "altvertrag":
            fonds = bool(v.get("fonds")) or "fonds" in str(v.get("produkt") or "").lower()
            alt = str(v.get("beginn") or "9999") < "2005-01-01"
            if fonds:
                positionen.append(_position(v, name, "keine", jb, hinweis="Fondsgebundene Lebensversicherung: Beiträge "
                                            "sind nicht als Vorsorgeaufwand abziehbar."))
            elif alt:
                positionen.append(_position(v, name, "altvertrag", round(jb * 0.88, 2), gesamt=jb))
            else:
                positionen.append(_position(v, name, "keine", jb, hinweis="Kapitallebensversicherung ab 2005: "
                                            "Beiträge nicht abziehbar."))
        elif v.get("hauptsparte") == "unfall_br":
            positionen.append(_position(v, name, "teilweise", None, gesamt=jb))
        else:
            positionen.append(_position(v, name, art, jb))
    summe = round(sum(p["betrag"] or 0 for p in positionen if p["abziehbar"] in ("ja",)), 2)
    return {"positionen": positionen, "summe_ja": summe, "hoechstbetrag_person": wissen.STEUER["vorsorge_hoechst_an"],
            "hinweis": HINWEIS_HOECHST, "q": "vorsorge"}


def _position(v: dict[str, Any], name: str, art: str, betrag: float | None, gesamt: float | None = None,
              hinweis: str | None = None) -> dict[str, Any]:
    regeln = {
        "sonstige": ("ja", ANLAGE_SONSTIGE, "Versicherung gegen Haftungs-, Unfall- oder Lebensrisiken"),
        "kv_zusatz": ("ja", ANLAGE_KV_ZUSATZ, "Zusatzversicherung zur Kranken-/Pflegeversicherung"),
        "haftpflicht_anteil": ("teilweise", ANLAGE_SONSTIGE,
                               "Nur der Kfz-Haftpflicht-Anteil zählt, nicht Kasko oder Schutzbrief – der Anteil steht "
                               "auf der Beitragsrechnung."),
        "altvertrag": ("ja", ANLAGE_SONSTIGE,
                       "Kapitallebensversicherung mit Beginn vor 2005 und mindestens 12 Jahren Laufzeit: 88 % der "
                       "Beiträge zählen."),
        "teilweise": ("teilweise", ANLAGE_SONSTIGE,
                      "Nur der Unfall-Anteil (ohne Sparanteil) zählt – der Versicherer weist ihn auf Anfrage bzw. in "
                      "der Beitragsbescheinigung aus."),
        "bav": ("nein", "Nichts eintragen – läuft über die Gehaltsabrechnung",
                "Betriebsrente: Beiträge sind bis 8 % der Beitragsbemessungsgrenze steuerfrei (bis 4 % auch "
                "sozialversicherungsfrei) und stehen auf der Lohnsteuerbescheinigung."),
        "kapital": ("nein", "Anlage KAP (nur Zinsen/Erträge, nicht die Einzahlungen)",
                    "Einzahlungen sind nicht abziehbar; Zinsen sind Kapitalerträge."),
        "riester": ("ja", "Anlage AV", "Riester-Beiträge als Sonderausgaben (Günstigerprüfung mit der Zulage)."),
        "basis": ("ja", "Anlage Vorsorgeaufwand – Beiträge zur Basisrente", "Rürup/Basisrente: Altersvorsorgeaufwand."),
        "krypto": ("nein", "Anlage SO (nur Verkäufe innerhalb eines Jahres)", "Käufe selbst sind nicht abziehbar."),
        "keine": ("nein", "–", "Privat nicht abziehbar (Ausnahmen: beruflicher Anteil, z. B. Berufs-Rechtsschutz als "
                               "Werbungskosten in Anlage N, oder ein Arbeitszimmer-Anteil)."),
    }
    abziehbar, wo, warum = regeln.get(art, regeln["keine"])
    return {"vertrag": v.get("id"), "name": name, "steuerart": art, "abziehbar": abziehbar, "wo": wo,
            "warum": hinweis or warum, "betrag": round(betrag, 2) if betrag is not None else None,
            "gesamt": round(gesamt, 2) if gesamt is not None else None,
            "personen": v.get("personen") or []}


# ---------------------------------------------------------------- Freistellungsaufträge

def freistellung(vertraege: list[dict[str, Any]], eintraege: dict[str, Any], ertraege: dict[str, Any],
                 veranlagung: str, heute: str) -> dict[str, Any]:
    """Eingetragene Aufträge, Verbrauch je Bank, Vorschlag für die Verteilung des Sparer-Pauschbetrags."""
    jahr = str(_jahr(heute))
    grenze = wissen.STEUER["sparerpauschbetrag"]["zusammen" if veranlagung == "zusammen" else "einzeln"]
    eingetragen = []
    for schluessel, e in (eintraege or {}).items():
        genutzt = ((ertraege or {}).get(jahr) or {}).get(schluessel)
        eingetragen.append({"bank": e.get("bank") or schluessel, "schluessel": schluessel,
                            "betrag": float(e.get("betrag") or 0), "seit": e.get("seit"),
                            "fuer": e.get("fuer") or ("gemeinsam" if veranlagung == "zusammen" else "einzeln"),
                            "genutzt": genutzt,
                            "rest": round(float(e.get("betrag") or 0) - float(genutzt or 0), 2)
                            if genutzt is not None else None})
    summe = round(sum(e["betrag"] for e in eingetragen), 2)

    # Erwartete Erträge je Bank aus Konten/Verträgen (Guthaben × Zins), sonst unbekannt
    banken: dict[str, dict[str, Any]] = {}
    for v in vertraege:
        if v.get("art") != "sparen" or v.get("status") in ("beendet", "unbestaetigt") or \
                v.get("hauptsparte") == "krypto":
            continue
        bank = v.get("bank") or v.get("versicherer") or "Unbekannt"
        b = banken.setdefault(bank, {"bank": bank, "erwartet_eur": 0.0, "bekannt": True, "konten": []})
        guthaben = (v.get("werte") or {}).get("guthaben") or v.get("guthaben")
        zins = v.get("zins")
        if zins is None and v.get("hauptsparte") == "bausparen":
            zins = None
        if guthaben is not None and zins is not None:
            b["erwartet_eur"] += float(guthaben) * float(zins) / 100
        elif (v.get("werte") or {}).get("guthabenzinsen") is not None:
            b["erwartet_eur"] += float(v["werte"]["guthabenzinsen"])
        else:
            b["bekannt"] = False
        b["konten"].append({"vertrag": v["id"], "name": v.get("name"), "guthaben": guthaben, "zins": zins})
    plan = []
    rest = grenze
    for b in sorted(banken.values(), key=lambda b: -b["erwartet_eur"]):
        if b["bekannt"]:
            vorschlag = min(rest, max(0, math.ceil(b["erwartet_eur"] * 1.25 / 50) * 50))
            grund = (f"erwartet etwa {b['erwartet_eur']:.2f} € Erträge im Jahr (Guthaben × Zins), mit Puffer"
                     if b["erwartet_eur"] else "keine nennenswerten Erträge zu erwarten")
        else:
            vorschlag = None
            grund = "Guthaben oder Zins unbekannt – bitte in der Karte eintragen"
        if vorschlag:
            rest -= vorschlag
        plan.append({"bank": b["bank"], "erwartet_eur": round(b["erwartet_eur"], 2), "vorschlag_eur": vorschlag,
                     "grund": grund, "konten": b["konten"]})
    hinweise = [
        f"Sparer-Pauschbetrag: {grenze:,.0f} €".replace(",", ".") + (" gemeinsam (Zusammenveranlagung) – ein "
                                                                     "gemeinsamer Auftrag je Bank, beide unterschreiben."
                                                                     if veranlagung == "zusammen" else "."),
        "Aufträge lassen sich jederzeit ändern und auf beliebig viele Banken verteilen – die Summe darf den "
        "Pauschbetrag nicht übersteigen.",
        "Ohne Auftrag behält die Bank Abgeltungsteuer ein; das lässt sich über die Steuererklärung (Anlage KAP) "
        "zurückholen.",
    ]
    if summe > grenze:
        hinweise.insert(0, f"Achtung: Eingetragen sind {summe:.0f} € – mehr als die erlaubten {grenze} €.")
    return {"grenze": grenze, "eingetragen": eingetragen, "summe": summe, "frei": round(grenze - summe, 2),
            "plan": plan, "rest_ungeplant": rest, "hinweise": hinweise, "q": "fsa"}


# ---------------------------------------------------------------- Aufgaben, Fristen

def auswerten(vertraege: list[dict[str, Any]], krypto: dict[str, Any] | None, haushalt: dict[str, Any],
              eintraege_fsa: dict[str, Any] | None, ertraege: dict[str, Any] | None, heute: str | None = None
              ) -> dict[str, Any]:
    heute = heute or datetime.date.today().isoformat()
    jahr = _jahr(heute)
    veranlagung = haushalt.get("veranlagung") or "zusammen"
    beraten = bool(haushalt.get("steuerberater"))
    va = vorsorgeaufwand(vertraege)
    fsa = freistellung(vertraege, eintraege_fsa or {}, ertraege or {}, veranlagung, heute)
    aufgaben: list[dict[str, Any]] = []
    fristen: list[dict[str, Any]] = []

    # Abgabefristen
    for vz in (jahr - 1, jahr):
        frist = wissen.abgabefrist(vz, beraten)
        fristen.append({"datum": frist, "titel": f"Steuererklärung {vz} abgeben",
                        "text": ("Frist bei Abgabepflicht (z. B. Steuerklassen III/V, Nebeneinkünfte über 410 €)"
                                 + (" mit Steuerberater" if beraten else "") +
                                 f". Ohne Pflicht: freiwillig bis Ende {vz + 4}."),
                        "q": "frist", "art": "steuer"})

    # Vorsorgeaufwand
    ja = [p for p in va["positionen"] if p["abziehbar"] in ("ja", "teilweise")]
    if ja:
        aufgaben.append({
            "was": "Versicherungsbeiträge als sonstige Vorsorgeaufwendungen",
            "wo": "Anlage Vorsorgeaufwand",
            "wann": f"mit der Steuererklärung {jahr - 1} bzw. {jahr}",
            "warum": "Haftpflicht-, Unfall- und Zusatz-Krankenversicherungen sind Sonderausgaben. " + HINWEIS_HOECHST,
            "betrag": va["summe_ja"], "positionen": [p["name"] for p in ja], "q": "vorsorge",
        })
    # Kapitalerträge
    aufgaben.append({
        "was": "Kapitalerträge (Zinsen, Bausparzinsen, Fonds außerhalb von Versicherungen)",
        "wo": "Anlage KAP – nur nötig, wenn Abgeltungsteuer einbehalten wurde (dann Erstattung) oder Erträge ohne "
              "Steuerabzug (z. B. ausländischer Broker)",
        "wann": "mit der Steuererklärung; Grundlage: Jahressteuerbescheinigung der Banken (kommt Jan.–März)",
        "warum": f"Bis {_eur(fsa['grenze'], 0)} Erträge sind steuerfrei (Sparer-Pauschbetrag). Mit passenden "
                 "Freistellungsaufträgen bleibt nichts einbehalten.",
        "betrag": None, "q": "sparerpb",
    })
    # Krypto
    if krypto and (krypto.get("posten") or []):
        lage = (krypto.get("steuer_verkauf_heute") or {})
        aufgaben.append({
            "was": "Krypto: Verkäufe innerhalb eines Jahres",
            "wo": "Anlage SO (private Veräußerungsgeschäfte)",
            "wann": "für das Jahr des Verkaufs",
            "warum": "Nur Verkäufe (auch Tausch in andere Coins oder Bezahlen mit Krypto) innerhalb eines Jahres nach "
                     "dem Kauf sind steuerpflichtig; Gewinne unter 1.000 € im Jahr bleiben frei (Freigrenze je Person). "
                     "Reines Halten und Kaufen muss nicht angegeben werden. "
                     + (lage.get("text") or ""),
            "betrag": None, "q": "krypto_steuer",
        })
        for j, betrag in (krypto.get("belohnungen") or {}).items():
            aufgaben.append({
                "was": f"Krypto-Belohnungen {j}", "wo": "Anlage SO – sonstige Einkünfte (§ 22 Nr. 3 EStG)",
                "wann": f"mit der Steuererklärung {j}",
                "warum": f"Belohnungen ({_eur(betrag)}) sind sonstige Einkünfte; bis 256 € im Jahr (alle sonstigen "
                         "Leistungen zusammen) bleiben sie steuerfrei.",
                "betrag": betrag, "q": "krypto_steuer",
            })
        for k in (krypto.get("kalender") or [])[:6]:
            fristen.append({"datum": k["datum"], "titel": f"{krypto.get('waehrung', 'BTC')}-Kauf wird steuerfrei",
                            "text": f"{k['menge']:.8f} {krypto.get('waehrung', 'BTC')} (gekauft für "
                                    f"{_eur(k.get('kosten_eur') or 0)}) – ab diesem Tag steuerfrei verkaufbar.",
                            "q": "krypto_steuer", "art": "krypto"})
    # Altverträge, Betriebsrente, Bausparen, Auszahlungen
    for v in vertraege:
        if v.get("status") in ("beendet", "unbestaetigt"):
            continue
        hs = v.get("hauptsparte")
        if hs == "kapitalleben" and str(v.get("beginn") or "9999") < "2005-01-01":
            text = ("Vertrag von vor 2005: Die Auszahlung ist steuerfrei, wenn er mindestens 12 Jahre lief, "
                    "mindestens 5 Jahre Beiträge gezahlt wurden und der Todesfallschutz ausreichte.")
            if (v.get("werte") or {}).get("darlehen"):
                text += (f" Es besteht ein Policendarlehen ({v['werte']['darlehen']:.2f} €): prüfen, ob die "
                         "Verwendung steuerunschädlich war (§ 10 Abs. 2 Satz 2 EStG alte Fassung), sonst können die "
                         "Erträge steuerpflichtig werden.")
            aufgaben.append({"was": f"Auszahlung {v.get('name')}", "wo": "nichts eintragen, wenn steuerfrei",
                             "wann": f"bei Ablauf {str(v.get('ablauf') or '')[:4]}", "warum": text, "betrag": None,
                             "vertraege": [v["id"]]})
        if hs == "unfall_br" and v.get("ablauf"):
            aufgaben.append({
                "was": f"Auszahlung {v.get('name')}", "wo": "Anlage KAP (meist schon über die Versicherung abgerechnet)",
                "wann": f"im Jahr der Auszahlung {str(v['ablauf'])[:4]}",
                "warum": "Steuerpflichtig ist nur der Unterschied zwischen Auszahlung und eingezahltem Sparanteil "
                         "(Kapitalertrag) – liegt die Auszahlung unter den Beiträgen, fällt nichts an.",
                "betrag": None, "vertraege": [v["id"]]})
        if hs == "bausparen" and v.get("status") in ("aktiv", "beitragsfrei"):
            aufgaben.append({
                "was": f"Wohnungsbauprämie / Arbeitnehmer-Sparzulage ({v.get('name')})",
                "wo": "Antrag über die Bausparkasse (Prämie) bzw. Steuererklärung (Sparzulage)",
                "wann": "Prämie bis zu zwei Jahre rückwirkend",
                "warum": f"10 % Prämie auf bis zu {wissen.STEUER['wop_max_sparbetrag']['zusammen']:,} € Einzahlungen im "
                         "Jahr (Ehepaare), wenn das zu versteuernde Einkommen unter "
                         f"{wissen.STEUER['wop_grenze']['zusammen']:,} € liegt – nur bei Einzahlungen im Jahr."
                         .replace(",", "."),
                "betrag": None, "vertraege": [v["id"]], "q": "wop"})
    bav = [v for v in vertraege if v.get("hauptsparte") == "bav" and v.get("status") == "aktiv" and v.get("jahresbeitrag")]
    if bav:
        summe_bav = round(sum(v["jahresbeitrag"] for v in bav), 2)
        sv = wissen.STEUER["bav_sv_frei"]
        st = wissen.STEUER["bav_steuer_frei"]
        ueber = (" – die Summe liegt darüber: auf den Rest fallen Sozialabgaben an (steht auf der Gehaltsabrechnung; "
                 "Arbeitgeberanteile zählen mit)." if summe_bav > sv else ".")
        aufgaben.append({
            "was": "Betriebsrente (Entgeltumwandlung)", "wo": "nichts eintragen – steht auf der Lohnsteuerbescheinigung",
            "wann": "–",
            "warum": f"Beiträge zusammen {_eur(summe_bav)} im Jahr. Steuerfrei bis {_eur(st, 0)}, "
                     f"sozialversicherungsfrei bis {_eur(sv, 0)} (2026)" + ueber
                     + " Bei Entgeltumwandlung muss der Arbeitgeber 15 % zuschießen, soweit er Sozialabgaben spart.",
            "betrag": summe_bav, "vertraege": [v["id"] for v in bav], "q": "bav_zuschuss"})
    fristen.append({"datum": f"{jahr + 1}-01-15", "titel": "Freistellungsaufträge prüfen",
                    "text": "Vor den ersten Zinsgutschriften des neuen Jahres: Aufträge zur erwarteten Verteilung "
                            "der Erträge passend machen.", "q": "fsa", "art": "steuer"})
    fristen.sort(key=lambda f: f["datum"])
    return {"jahr": jahr, "veranlagung": veranlagung, "vorsorgeaufwand": va, "freistellung": fsa,
            "aufgaben": aufgaben, "fristen": [f for f in fristen if f["datum"] >= heute or f.get("art") == "steuer"],
            "hinweis": "Sachliche Übersicht, keine Steuerberatung – im Zweifel Lohnsteuerhilfeverein oder "
                       "Steuerberater fragen."}
