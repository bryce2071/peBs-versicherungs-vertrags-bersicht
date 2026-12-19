"""Prüfung (ohne Home Assistant): Befunde zu den Verträgen – nötig/unnötig, doppelt, teuer, Preissprünge, Lücken.

Jeder Befund hat eine feste ID (Regel + Vertrag), damit Antworten („gewollt“, „geändert“, Notiz) und der Verlauf
(erstmals/zuletzt gesehen) über Neuberechnungen hinweg erhalten bleiben. Ersparnisse sind Schätzungen mit Quelle –
keine Empfehlung für einen bestimmten Anbieter und keine Anlage-, Steuer- oder Rechtsberatung.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from . import wissen, zahlungen

SCHWERE = ("hoch", "mittel", "info")
_RISIKO_KATEGORIEN = {"haus", "haftung", "fahrzeug", "existenz"}


def _q(*schluessel: str) -> list[dict[str, str]]:
    return [q for q in (wissen.quelle(s) for s in schluessel) if q]


def _eur(x: float | None) -> str:
    if x is None:
        return "–"
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _datum(iso: str | None) -> str:
    if not iso:
        return "–"
    s = str(iso)[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) == 10 else s


def _aktiv(v: dict[str, Any]) -> bool:
    return v.get("status") in ("aktiv", "gekuendigt") and not v.get("ausgeblendet")


def _abdeckung(v: dict[str, Any]) -> dict[str, float | None]:
    """Sparte → Jahresbeitrag (aus Teilen, sonst der ganze Vertrag für die Hauptsparte)."""
    teile = v.get("teile") or {}
    if teile:
        aus: dict[str, float | None] = {}
        for t, w in teile.items():
            sp = {"kfz_haftpflicht": "kfz", "kfz_kasko": "kfz"}.get(t, t)
            aus[sp] = round((aus.get(sp) or 0) + (w.get("jahresbeitrag") or 0), 2)
        for s in v.get("sparten") or []:
            aus.setdefault(s, None)
        return aus
    sp = v.get("sparten") or []
    return {s: (v.get("jahresbeitrag") if i == 0 else None) for i, s in enumerate(sp)}


def _befund(regel: str, schluessel: str, schwere: str, titel: str, text: str, tipp: str, vertraege: list[dict],
            ersparnis: float | None = None, quellen: list | None = None, frist: str | None = None,
            ersparnis_art: str = "geschaetzt", **extra: Any) -> dict[str, Any]:
    kat = vertraege[0].get("kategorie") if vertraege else extra.pop("kategorie", "sonstige")
    personen = sorted({p for v in vertraege for p in v.get("personen") or []})
    b = {"id": f"{regel}:{schluessel}", "regel": regel, "schwere": schwere, "titel": titel, "text": text,
         "tipp": tipp, "vertraege": [v["id"] for v in vertraege], "kategorie": kat or "sonstige", "personen": personen,
         "ersparnis": round(ersparnis, 2) if ersparnis else None, "ersparnis_art": ersparnis_art if ersparnis else None,
         "quellen": quellen or [], "frist": frist}
    b.update(extra)
    return b


# ---------------------------------------------------------------- Regeln

def _konto_hinweise(liste: list[dict]) -> str:
    """Was die Kontoauszüge zu doppelten Verträgen sagen (beide abgebucht / noch offen)."""
    texte = [v["abbuchung_hinweis"] for v in liste if v.get("abbuchung_hinweis")]
    return (" " + " ".join(texte)) if texte else ""


def _doppelte_kfz(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    nach_objekt: dict[str, list[dict]] = {}
    for v in vs:
        if _aktiv(v) and v.get("hauptsparte") == "kfz" and v.get("objekt"):
            nach_objekt.setdefault(re.sub(r"\s+", " ", v["objekt"]).upper(), []).append(v)
    for objekt, liste in nach_objekt.items():
        if len(liste) < 2:
            continue
        liste.sort(key=lambda v: str(v.get("beginn") or ""))
        teile = "; ".join(f"Nr. {v['nummer']} (seit {_datum(v.get('beginn'))}, {_eur(v.get('jahresbeitrag'))}/Jahr)"
                          for v in liste)
        guenstig = min((v.get("jahresbeitrag") or 0) for v in liste)
        aus.append(_befund(
            "doppelt_kfz", objekt, "hoch", f"Zwei Kfz-Verträge für {objekt}",
            f"Für das Kennzeichen {objekt} laufen {len(liste)} Kfz-Verträge: {teile}. Ein Fahrzeug braucht nur eine "
            "Kfz-Versicherung – häufige Ursache ist ein Fahrzeugwechsel, bei dem der alte Vertrag weiterläuft."
            + _konto_hinweise(liste),
            "Beim Versicherer klären, welcher Vertrag zu welchem Fahrzeug gehört. Wird einer überflüssig: vorher die "
            "Schadenfreiheitsklasse auf den bleibenden Vertrag übertragen lassen (die längere zählt).",
            liste, ersparnis=guenstig, quellen=_q("vz_unnoetig"), objekt=objekt))
    return aus


def _doppelte_sparten(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    deckung: dict[str, list[dict]] = {}
    for v in vs:
        if not _aktiv(v):
            continue
        for s in _abdeckung(v):
            if s in wissen.HAUSHALT_SPARTEN or s == "auslandsreise":
                deckung.setdefault(s, []).append(v)
    for s, liste in deckung.items():
        if len(liste) < 2:
            continue
        aus.append(_befund(
            "doppelt", s, "mittel", f"{wissen.sparte_name(s)} mehrfach versichert",
            f"{wissen.sparte_name(s)} steckt in {len(liste)} laufenden Verträgen: "
            + ", ".join(f"{v['name']} (Nr. {v['nummer'] or '–'})" for v in liste) + "." + _konto_hinweise(liste),
            "Bedingungen vergleichen; doppelte Deckung zahlt im Schaden nur einmal. Den schwächeren Baustein "
            "zur nächsten Hauptfälligkeit kündigen bzw. abwählen.", liste,
            ersparnis=min((_abdeckung(v).get(s) or 0) for v in liste) or None, quellen=_q("vz_unnoetig")))
    # Unfall doppelt für dieselbe Person (Unfall + Unfall mit Beitragsrückgewähr)
    for p in {p for v in vs for p in v.get("personen") or []}:
        liste = [v for v in vs if _aktiv(v) and p in (v.get("personen") or []) and v.get("hauptsparte") in
                 ("unfall", "unfall_br")]
        if len({v["hauptsparte"] for v in liste}) > 1:
            aus.append(_befund(
                "doppelt_unfall", p, "info", "Zwei Unfallversicherungen für dieselbe Person",
                "Für diese Person laufen eine Unfallversicherung und eine Unfallversicherung mit Beitragsrückgewähr.",
                "Leistungen addieren sich – sinnvoll nur, wenn die Summen bewusst so gewählt sind.", liste,
                quellen=_q("vz_unfall")))
    return aus


def _verzichtbar(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    texte = {
        "glas": ("Glasversicherung gilt bei Verbraucherschützern als verzichtbar: Glasbruch ist meist günstig zu "
                 "reparieren und selten existenzbedrohend.", "Baustein zur nächsten Hauptfälligkeit abwählen, wenn "
                 "keine großen Glasflächen (Wintergarten, Ceranfeld) wichtig sind."),
        "geraete": ("Handy- und Geräteversicherungen kosten im Verhältnis zum Gerätewert viel und haben viele "
                    "Ausschlüsse.", "Rücklage statt Versicherung erwägen."),
        "sterbegeld": ("Sterbegeldversicherungen zahlen oft kaum mehr als die Summe der Beiträge.",
                       "Rücklage oder Risikolebensversicherung als Alternative vergleichen."),
        "restschuld": ("Restschuldversicherungen sind meist teuer und eng begrenzt.",
                       "Mit einer Risikolebensversicherung vergleichen."),
        "internet": ("Internetschutz (Cyber) ist nur in bestimmten Situationen nötig – vieles deckt die "
                     "Privathaftpflicht oder das Bankrecht (Erstattung bei unautorisierten Zahlungen) ab.",
                     "Prüfen, welche Leistungen konkret gebraucht werden."),
    }
    for v in vs:
        if not _aktiv(v):
            continue
        for s, betrag in _abdeckung(v).items():
            if s not in texte:
                continue
            bewertung = wissen.SPARTEN.get(s, {}).get("bewertung")
            text, tipp = texte[s]
            aus.append(_befund(
                "verzichtbar", f"{v['id']}:{s}", "mittel" if bewertung == "verzichtbar" else "info",
                f"{wissen.sparte_name(s)}: {'eher verzichtbar' if bewertung == 'verzichtbar' else 'nur situativ nötig'}",
                text + (f" Anteil im Vertrag {v['name']}: {_eur(betrag)}/Jahr." if betrag else ""), tipp, [v],
                ersparnis=betrag if bewertung == "verzichtbar" else None, quellen=_q("vz_unnoetig"),
                frist=v.get("kuendigen_bis")))
    return aus


def _teuer(vs: list[dict], heute: str, haushalt: dict[str, Any]) -> list[dict]:
    aus = []
    for v in vs:
        if not _aktiv(v):
            continue
        for s, betrag in _abdeckung(v).items():
            rw = wissen.RICHTWERTE.get(s)
            if not rw or not betrag:
                continue
            n = max(1, len(v.get("personen") or [])) if rw.get("pro_person") else 1
            grenze = rw["teuer_ab"] * n
            if betrag < grenze:
                continue
            typisch = rw["typisch_bis"] * n
            alter = bool(rw.get("altersabhaengig"))
            aus.append(_befund(
                "teuer", f"{v['id']}:{s}", "info" if alter else "mittel",
                f"{wissen.sparte_name(s)} {'vergleichsweise teuer' if alter else 'teurer als üblich'}",
                f"{wissen.sparte_name(s)} kostet {_eur(betrag)} im Jahr ({v['name']}). {rw['text']}",
                "Leistungsumfang notieren (Bausteine, Selbstbeteiligung, Summen) und mit 2–3 Angeboten vergleichen; "
                "Wechsel zur Hauptfälligkeit oder bei Beitragserhöhung."
                + (" Achtung: Ein Wechsel im höheren Alter kann teurer werden, und neue Tarife haben Wartezeiten und "
                   "Leistungsgrenzen in den ersten Jahren." if alter else ""), [v],
                ersparnis=None if alter else betrag - typisch, quellen=_q(rw["q"]), frist=v.get("kuendigen_bis"),
                richtwert={"guenstig": rw["guenstig"] * n, "typisch_bis": typisch, "teuer_ab": grenze, "ist": betrag}))
    return aus


def _vpi_pa(von: str, bis: str) -> float | None:
    j1, j2 = int(von[:4]), int(bis[:4])
    vpi = wissen.VPI
    a = vpi.get(j1) or vpi.get(max((j for j in vpi if j <= j1), default=0))
    b = vpi.get(j2) or vpi.get(max(vpi))
    if not a or not b:
        return None
    jahre = max(1, min(j2, max(vpi)) - j1) if j2 > j1 else 1
    return round(((b / a) ** (1 / jahre) - 1) * 100, 1) if b != a else 0.0


def _preis(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    grenze_alt = (datetime.date.fromisoformat(heute) - datetime.timedelta(days=550)).isoformat()
    for v in vs:
        if not _aktiv(v):
            continue
        for a in v.get("aenderungen") or []:
            if a["bis"] < grenze_alt or a["bis"] > heute or a["differenz"] <= 0 or (a.get("prozent") or 0) < 8:
                continue  # künftige Erhöhungen meldet „preis_kuenftig“
            if a["zahlweise_alt"] != a["zahlweise_neu"] and abs(a["prozent"]) < 12:
                continue  # nur Zahlweise gewechselt
            schwere = "hoch" if a["prozent"] >= 25 else "mittel"
            vergleich = ""
            hs = v.get("hauptsparte")
            jahr = int(a["bis"][:4])
            if hs == "wohngebaeude" and wissen.ANPASSUNGSFAKTOR_WG.get(jahr):
                f = wissen.ANPASSUNGSFAKTOR_WG[jahr] * 100
                vergleich = (f" Der Anpassungsfaktor Wohngebäude lag {jahr} bei +{f:.2f} %"
                             + (" – die Erhöhung liegt darüber, das spricht für ein Sonderkündigungsrecht."
                                if a["prozent"] > f + 1 else "."))
            elif hs == "kfz" and wissen.KFZ_INDEX.get(jahr):
                vergleich = f" Kfz-Versicherungen wurden {jahr} im Schnitt um {wissen.KFZ_INDEX[jahr] * 100:.0f} % teurer."
            inflation = _vpi_pa(a["von"], a["bis"])
            if inflation is not None:
                vergleich += f" Inflation im Zeitraum etwa {inflation:.1f} % pro Jahr."
            sk = v.get("sonderkuendigung")
            frist = None
            if sk and sk.get("frist_bis") and sk["frist_bis"] >= heute:
                frist = sk["frist_bis"]
                tipp = (f"Sonderkündigungsrecht wegen Beitragserhöhung: Kündigung bis etwa {_datum(frist)} (ein Monat "
                        "nach Zugang der Mitteilung), vorher Angebote einholen.")
            elif sk:
                tipp = ("Das Sonderkündigungsrecht (ein Monat nach Zugang) ist vermutlich abgelaufen – nächste "
                        f"Möglichkeit: ordentlich bis {_datum(v.get('kuendigen_bis'))}.")
            else:
                tipp = ("Prüfen, ob es eine reine Beitragserhöhung war (dann Sonderkündigungsrecht nach § 40 VVG, "
                        "ein Monat nach Zugang) oder eine Vertragsänderung. Angebote vergleichen.")
            aus.append(_befund(
                "preis", f"{v['id']}:{a['bis']}", schwere, f"{v['name']}: Beitrag +{a['prozent']:.0f} %",
                f"Der Jahresbeitrag stieg von {_eur(a['alt'])} ({_datum(a['von'])}) auf {_eur(a['neu'])} "
                f"({_datum(a['bis'])}) – {_eur(a['differenz'])} mehr im Jahr.{vergleich}", tipp, [v],
                quellen=_q("vvg40", "vz_kuendigen") + (_q("wg_faktor", "cosmos_faktor") if hs == "wohngebaeude" else [])
                + (_q("kfz_index") if hs == "kfz" else []) + _q("vpi"), frist=frist or v.get("kuendigen_bis"),
                mehrkosten=a["differenz"], aenderung=a))
        k = v.get("kuenftig")
        if k and v.get("jahresbeitrag") and k["jahresbeitrag"] > v["jahresbeitrag"] * 1.05:
            proz = (k["jahresbeitrag"] / v["jahresbeitrag"] - 1) * 100
            aus.append(_befund(
                "preis_kuenftig", f"{v['id']}:{k['datum']}", "hoch" if proz >= 15 else "mittel",
                f"{v['name']}: ab {_datum(k['datum'])} +{proz:.0f} %",
                f"Angekündigt: {_eur(k['jahresbeitrag'])} statt {_eur(v['jahresbeitrag'])} im Jahr.",
                "Bei einer Beitragserhöhung besteht ein Sonderkündigungsrecht (ein Monat nach Zugang der Mitteilung). "
                "Jetzt vergleichen.", [v], quellen=_q("vvg40"),
                frist=(v.get("sonderkuendigung") or {}).get("frist_bis") or v.get("kuendigen_bis"),
                mehrkosten=round(k["jahresbeitrag"] - v["jahresbeitrag"], 2)))
    return aus


def _zahlweise(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    for v in vs:
        zw = v.get("zahlweise")
        if not _aktiv(v) or zw not in wissen.RATENZUSCHLAG or not v.get("jahresbeitrag"):
            continue
        if v.get("kategorie") not in _RISIKO_KATEGORIEN or v.get("art") != "versicherung":
            continue
        z = float(v.get("ratenzuschlag") or wissen.RATENZUSCHLAG[zw])
        ersparnis = v["jahresbeitrag"] * z / (1 + z)
        aus.append(_befund(
            "zahlweise", v["id"], "info", f"{v['name']}: {zw} statt jährlich",
            f"Bei {zw}er Zahlung verlangen Versicherer meist einen Ratenzuschlag (typisch {z * 100:.0f} %). Jährlich "
            f"gezahlt wären es etwa {_eur(v['jahresbeitrag'] - ersparnis)} statt {_eur(v['jahresbeitrag'])}.",
            "Beim Versicherer nach dem Beitrag bei jährlicher Zahlung fragen – die Umstellung ist meist zur nächsten "
            "Fälligkeit möglich.", [v], ersparnis=ersparnis, quellen=_q("ft_raten", "vzhh_raten")))
    return aus


def _wohnen(vs: list[dict], heute: str, haushalt: dict[str, Any]) -> list[dict]:
    aus = []
    qm = haushalt.get("wohnflaeche")
    for v in vs:
        if not _aktiv(v) or not ({"hausrat", "wohngebaeude"} & set(v.get("sparten") or [])):
            continue
        if qm and v.get("wohnflaeche") and v["wohnflaeche"] < float(qm) - 5:
            aus.append(_befund(
                "wohnflaeche", v["id"], "mittel", f"Wohnfläche im Vertrag {v['wohnflaeche']} m², eingetragen {qm:g} m²",
                f"Im Vertrag {v['name']} steht eine Wohnfläche von {v['wohnflaeche']} m², im Haushalt sind {qm:g} m² "
                "eingetragen. Der Unterversicherungsverzicht der Hausrat gilt nur bei richtiger Wohnfläche.",
                "Wohnfläche nach der Definition des Vertrags prüfen (Keller, Hobbyräume, Dachboden zählen je nach "
                "Bedingungen) und ggf. anpassen lassen.", [v], quellen=_q("hausrat_qm")))
        if v.get("sb") == 0:
            aus.append(_befund(
                "selbstbeteiligung", v["id"], "info", f"{v['name']}: ohne Selbstbeteiligung",
                "Der Vertrag hat keine Selbstbeteiligung. Eine Selbstbeteiligung je Schaden senkt den Beitrag; kleine "
                "Schäden zahlt man dann selbst.", "Beitrag mit 150–500 € Selbstbeteiligung anbieten lassen und "
                "vergleichen.", [v], quellen=_q("vz_unnoetig")))
    return aus


def _luecken(vs: list[dict], heute: str, haushalt: dict[str, Any]) -> list[dict]:
    aus = []
    aktiv = [v for v in vs if _aktiv(v)]
    gedeckt = {s for v in aktiv for s in _abdeckung(v)}
    leer: list[dict] = []
    if "haftpflicht" not in gedeckt:
        aus.append(_befund("fehlt", "haftpflicht", "hoch", "Keine Privathaftpflicht gefunden",
                           "Eine Privathaftpflicht schützt vor existenzbedrohenden Forderungen – sie gilt als "
                           "wichtigste Versicherung überhaupt.", "Sehr gute Tarife gibt es ab etwa 50 € im Jahr.",
                           leer, quellen=_q("test_phv", "vz_unnoetig"), kategorie="haftung"))
    if haushalt.get("wohneigentum") and "wohngebaeude" not in gedeckt:
        aus.append(_befund("fehlt", "wohngebaeude", "hoch", "Keine Wohngebäudeversicherung gefunden",
                           "Für Hauseigentümer ist die Wohngebäudeversicherung existenziell.",
                           "Versicherungsschutz prüfen – gegebenenfalls fehlt nur das Dokument.", leer,
                           quellen=_q("vz_unnoetig"), kategorie="haus"))
    for v in aktiv:
        if "wohngebaeude" not in (v.get("sparten") or []):
            continue
        bausteine = " ".join(v.get("bausteine") or []).lower()
        vorg = [x for x in vs if x["id"] == v.get("vorgaenger")]
        vorg_elementar = any("elementar" in " ".join(x.get("bausteine") or []).lower() for x in vorg)
        if bausteine and "elementar" not in bausteine:
            aus.append(_befund("elementar", v["id"], "mittel", "Elementarschaden nicht erkennbar versichert",
                               "In den gelesenen Bausteinen des Wohngebäudevertrags steht kein Elementarschutz "
                               "(Starkregen, Hochwasser, Rückstau). Bund und Länder planen eine Pflicht zur "
                               "Elementarversicherung bei Neuverträgen.",
                               "Beim Versicherer nachfragen, ob Elementar eingeschlossen ist.", [v],
                               quellen=_q("elementar")))
        elif not bausteine:
            aus.append(_befund("elementar", v["id"], "info", "Elementarschutz im aktuellen Vertrag bestätigen",
                               "Die Bausteine des aktuellen Wohngebäudevertrags sind aus den Dokumenten nicht lesbar."
                               + (" Im Vorgängervertrag war Elementar eingeschlossen." if vorg_elementar else ""),
                               "Im Versicherungsschein nachsehen (Baustein „Elementar“ bzw. „weitere Naturgefahren“).",
                               [v], quellen=_q("elementar")))
    verdiener = list(haushalt.get("verdiener") or [])
    for p in verdiener:
        hat_bu = any(v.get("hauptsparte") == "bu" and p in (v.get("personen") or []) for v in aktiv)
        if not hat_bu:
            aus.append(_befund("fehlt_bu", p, "info", "Keine Berufsunfähigkeitsversicherung gefunden",
                               "Für eine Person mit Arbeitseinkommen ist keine BU-Versicherung bekannt. Über 90 % der "
                               "Berufsunfähigkeiten entstehen durch Krankheit, nicht durch Unfall – die "
                               "Erwerbsminderungsrente der Rentenversicherung ist meist deutlich niedriger als das "
                               "Netto.", "Prüfen, ob eine BU (auch über den Arbeitgeber) besteht; Antrag ist "
                               "altersabhängig und gesundheitsabhängig.", leer, quellen=_q("vz_bu"),
                               kategorie="existenz", personen_ziel=[p]))
    if int(haushalt.get("kinder") or 0) > 0 and verdiener and not any(v.get("hauptsparte") == "risikoleben" for v in aktiv):
        aus.append(_befund("fehlt_risikoleben", "haushalt", "info", "Keine Risikolebensversicherung gefunden",
                           "Mit Kindern im Haushalt sichert eine Risikolebensversicherung die Familie beim Tod eines "
                           "Verdieners ab (Laufzeit meist bis das jüngste Kind etwa 25 ist bzw. ein Kredit getilgt ist).",
                           "Bedarf prüfen – günstig, wenn jung und gesund abgeschlossen.", leer,
                           quellen=_q("risikoleben"), kategorie="existenz"))
    if "auslandsreise" not in gedeckt and not any(v.get("hauptsparte") == "kranken_zusatz" for v in aktiv):
        aus.append(_befund("fehlt_ausland", "haushalt", "info", "Auslandsreise-Krankenversicherung nicht erkennbar",
                           "Bei Reisen außerhalb Deutschlands zahlt die gesetzliche Kasse oft nur teilweise, einen "
                           "Rücktransport gar nicht.", "Familientarife kosten etwa 30 € im Jahr.", leer,
                           quellen=_q("ft_ausland", "test_ausland"), kategorie="gesundheit"))
    return aus


def _vorsorge(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    for v in vs:
        if v.get("status") in ("beendet", "unbestaetigt") or v.get("ausgeblendet"):
            continue
        hs = v.get("hauptsparte")
        w = v.get("werte") or {}
        gz = wissen.garantiezins(v.get("beginn"))
        if hs == "unfall_br":
            jb = v.get("jahresbeitrag") or 0
            jahre = None
            if v.get("beginn") and v.get("ablauf"):
                jahre = (datetime.date.fromisoformat(v["ablauf"][:10]) -
                         datetime.date.fromisoformat(v["beginn"][:10])).days / 365.25
            summe = round(jb * jahre, 2) if jb and jahre else None
            text = ("Unfallversicherung mit Beitragsrückgewähr: Ein Teil des Beitrags ist Unfallschutz, der Rest wird "
                    "angespart. Verbraucherschützer halten getrennte Lösungen (Unfallschutz + Sparen) meist für "
                    "günstiger.")
            if w.get("ablauf_garantiert") and summe:
                diff = w["ablauf_garantiert"] - summe
                text += (f" Garantiert ausgezahlt werden {_eur(w['ablauf_garantiert'])} zum "
                         f"{_datum(w.get('ablauf_datum') or v.get('ablauf'))}"
                         f" – bei gleichbleibendem Beitrag zahlt ihr bis dahin etwa {_eur(summe)} ein "
                         f"({'+' if diff >= 0 else ''}{diff / summe * 100:.0f} %).")
                if w.get("ablauf_gesamt"):
                    text += f" Mit Überschüssen prognostiziert: {_eur(w['ablauf_gesamt'])}."
            elif gz is not None:
                text += f" Rechnungszins bei Abschluss ({str(v.get('beginn'))[:4]}): {gz:.2f} %."
            if w.get("rueckkaufswert"):
                text += f" Rückkaufswert zum {_datum(w.get('stand'))}: {_eur(w['rueckkaufswert'])}."
            aus.append(_befund(
                "vorsorge_ubr", v["id"], "mittel", f"{v['name']}: Sparen mit Unfallschutz prüfen", text,
                "Varianten vom Versicherer rechnen lassen: weiterlaufen, beitragsfrei stellen oder kündigen – und mit "
                "einer reinen Kinder-Unfallversicherung plus separatem Sparen vergleichen. Wichtig vor jeder "
                "Entscheidung: den Unfallschutz nicht ersatzlos verlieren.", [v], quellen=_q("vz_unfall", "ft_ubr"),
                ersparnis=None))
        elif hs == "kapitalleben":
            teile = []
            if v.get("fonds"):
                f = v["fonds"][0]
                teile.append(f"Fonds: {f.get('name')} ({f.get('anteile')} Anteile, Kurs {_eur(f.get('kurs'))}).")
            if w.get("rueckkaufswert"):
                teile.append(f"Rückkaufswert {_eur(w['rueckkaufswert'])} (Stand {_datum(w.get('stand'))}).")
            if w.get("ablauf_prognose_4"):
                teile.append(f"Prognose zum Ablauf: {_eur(w['ablauf_prognose_4'])} bei 4 %"
                             + (f", {_eur(w['ablauf_prognose_6'])} bei 6 % Fondsentwicklung." if w.get("ablauf_prognose_6")
                                else "."))
            if w.get("darlehen"):
                teile.append(f"Policendarlehen: {_eur(w['darlehen'])} – dafür fallen Zinsen an.")
            alt = str(v.get("beginn") or "9999") < "2005-01-01"
            text = (("Altvertrag von vor 2005 – die Auszahlung ist unter Bedingungen steuerfrei, deshalb vor einer "
                     "Kündigung gut rechnen. " if alt else "") + " ".join(teile))
            tipp = ("Kosten prüfen: Effektivkosten der Police und laufende Kosten des Fonds (Basisinformationsblatt) "
                    "mit einem breiten Index-ETF (oft 0,1–0,3 % im Jahr) vergleichen; Fondswechsel innerhalb der Police "
                    "ist meist kostenlos möglich.")
            if w.get("darlehen"):
                tipp += " Zins des Policendarlehens erfragen und mit der Rendite vergleichen."
            aus.append(_befund("vorsorge_police", v["id"], "info", f"{v['name']}: Fonds und Kosten prüfen", text,
                               tipp, [v], quellen=_q("garantiezins", "avd")))
        elif hs == "bausparen":
            g = w.get("guthaben")
            if g is not None and g < 1000:
                aus.append(_befund(
                    "vorsorge_bausparen", v["id"], "info", f"{v['name']}: kaum Guthaben",
                    f"Guthaben {_eur(g)} (Stand {_datum(w.get('stand'))})"
                    + (f" bei {_eur(w['bausparsumme'])} Bausparsumme" if w.get("bausparsumme") else "")
                    + ". Ein Bausparvertrag lohnt vor allem für das spätere Darlehen oder mit Wohnungsbauprämie/"
                      "Arbeitnehmer-Sparzulage.",
                    "Prüfen: Kontoführungsgebühr, Zins, Darlehensbedarf. Ohne Bedarf und Förderung: Guthaben anders "
                    "anlegen.", [v], quellen=_q("wop")))
        elif hs == "bav" and v.get("status") == "aktiv":
            aus.append(_befund(
                "vorsorge_bav", v["id"], "info", f"{v['name']}: Arbeitgeberzuschuss prüfen",
                "Bei Entgeltumwandlung muss der Arbeitgeber 15 % des umgewandelten Betrags zuschießen, soweit er "
                "dadurch Sozialabgaben spart." + (f" Garantierte Rente ab {_datum(w.get('rentenbeginn'))}: "
                                                  f"{_eur(w['rente_garantiert'])} im Monat." if w.get("rente_garantiert")
                                                  else ""),
                "Auf der Gehaltsabrechnung bzw. beim Arbeitgeber nachsehen, ob der Zuschuss gezahlt wird.", [v],
                quellen=_q("bav_zuschuss")))
        elif hs == "drv" and w.get("drv_erwerbsminderung"):
            aus.append(_befund(
                "vorsorge_drv", v["id"], "info", "Gesetzliche Rente: Stand der Renteninformation",
                f"Volle Erwerbsminderungsrente heute: {_eur(w['drv_erwerbsminderung'])} im Monat; bisher erreichte "
                f"Altersrente: {_eur(w.get('drv_anwartschaft'))}; hochgerechnet: {_eur(w.get('drv_hochrechnung'))} "
                "(ohne Rentenanpassungen, vor Steuern und Krankenversicherung).",
                "Lücke zum heutigen Netto abschätzen – sie zeigt den Bedarf für Berufsunfähigkeits- und "
                "Altersvorsorge.", [v], quellen=[]))
    return aus


def _krypto(krypto: dict[str, Any] | None, heute: str) -> list[dict]:
    if not krypto or not krypto.get("posten"):
        return []
    aus = []
    leer: list[dict] = []
    gv = krypto.get("gebuehren_vergleich")
    if gv and gv["ersparnis_eur"] > 10:
        aus.append(_befund(
            "krypto_gebuehren", krypto.get("waehrung", "BTC"), "mittel", "Krypto-Käufe: hohe Gebühren",
            f"Bisher gezahlt: {_eur(krypto['gebuehren_eur'])} Gebühren auf {_eur(krypto['investiert_eur'])} "
            f"({gv['satz_aktuell']:.2f} %). Bei {_eur(gv['jahresbetrag_eur'])} im Jahr sind das etwa "
            f"{_eur(gv['kosten_aktuell_eur'])}; mit {gv['satz_vergleich']:.2f} % (Orderbuch, z. B. Coinbase Advanced) "
            f"etwa {_eur(gv['kosten_vergleich_eur'])}.",
            "Gebühr hängt von Kaufweg und Zahlungsart ab: Einfacher Kauf und Sparplan über die App mit PayPal/Karte "
            "kosten am meisten; Einzahlung per SEPA und Kauf über das Orderbuch am wenigsten. Stiftung Warentest "
            "vergleicht Krypto-Broker regelmäßig.", leer, ersparnis=gv["ersparnis_eur"],
            quellen=_q("coinbase_adv", "krypto_kosten"), kategorie="vorsorge"))
    lage = krypto.get("steuer_verkauf_heute") or {}
    if lage.get("lage") == "verlust":
        aus.append(_befund(
            "krypto_verlust", krypto.get("waehrung", "BTC"), "info", "Krypto im Minus – steuerliche Einordnung",
            lage["text"], "Nur zur Einordnung, keine Handlungsempfehlung: Ob verkauft wird, ist eine Anlageentscheidung.",
            leer, quellen=_q("krypto_verlust"), kategorie="vorsorge"))
    nf = krypto.get("naechste_steuerfrei")
    if nf:
        aus.append(_befund(
            "krypto_haltefrist", nf["datum"], "info", f"Ab {_datum(nf['datum'])} erste Käufe steuerfrei",
            f"Der älteste Kaufposten ({nf['menge']:.8f} {krypto.get('waehrung', 'BTC')}) ist ab {_datum(nf['datum'])} "
            "länger als ein Jahr gehalten – Gewinne daraus sind dann steuerfrei. Jede weitere Kaufrate folgt mit "
            "ihrem eigenen Datum.", "Verkauft wird immer der älteste Posten zuerst (je Wallet).", leer,
            quellen=_q("krypto_steuer"), kategorie="vorsorge", frist=nf["datum"]))
    return aus


def _steuer(steuern: dict[str, Any] | None, heute: str) -> list[dict]:
    if not steuern:
        return []
    aus = []
    leer: list[dict] = []
    # Freistellungsaufträge: Befunde kommen fertig aus freistellung.py (über steuern.auswerten)
    aus += [dict(b) for b in steuern.get("befunde") or []]
    for f in steuern.get("fristen") or []:
        if f.get("q") == "fsa":
            continue  # Fristen zu Freistellungsaufträgen stehen schon in deren Befunden
        if f.get("art") == "steuer" and f["titel"].startswith("Steuererklärung") and heute <= f["datum"] and \
                (datetime.date.fromisoformat(f["datum"]) - datetime.date.fromisoformat(heute)).days <= 60:
            aus.append(_befund("steuer_frist", f["datum"], "mittel", f["titel"] + f" bis {_datum(f['datum'])}",
                               f["text"], "Unterlagen sammeln: Lohnsteuerbescheinigung, Beitragsbescheinigungen, "
                               "Jahressteuerbescheinigungen.", leer, quellen=_q("frist"), kategorie="sonstige",
                               frist=f["datum"]))
    return aus


def _zahlung_befund(v: dict[str, Any]) -> bool:
    """Gibt es zu diesem Vertrag einen Befund „Zahlung“ (dann fragt die Prüfung nicht zusätzlich nach dem Status)?"""
    z = v.get("zahlung") or {}
    return z.get("urteil") in zahlungen.MIT_BEFUND and not v.get("ausgeblendet") and (
        z["urteil"] == "weiter_bezahlt" or "status" not in (v.get("eingabe") or {}))


def _zahlung(vs: list[dict], heute: str) -> list[dict]:
    """Seit wann keine Zahlung mehr – und was daraus folgt (Urteil aus ``zahlungen.py``)."""
    aus = []
    namen = {v["id"]: v.get("name") or "" for v in vs}
    for v in vs:
        if not _zahlung_befund(v):
            continue
        z = v["zahlung"]
        u = z["urteil"]
        name = v.get("name") or "Vertrag"
        letzte = z.get("letzte")
        risiko = v.get("art") == "versicherung" and v.get("kategorie") in _RISIKO_KATEGORIEN
        nf = zahlungen.nachfolger(z)
        if u == "vermutlich_beendet":
            if nf:
                titel = (f"{name}: umgestellt – weiter bezahlt wird „{namen.get(nf['vertrag']) or 'der Nachfolger'}“, "
                         f"dieser zuletzt am {_datum(letzte)}")
            elif letzte:
                titel = f"{name}: vermutlich abgelaufen – letzte Zahlung am {_datum(letzte)}"
            else:
                titel = f"{name}: vermutlich beendet – keine Zahlung, kein neues Dokument"
            schwere = "mittel"
            bis = _datum(z["bezahlt_bis"]) if z.get("bezahlt_bis") else ""
            if nf:
                tipp = ("Stimmt das, „Ist beendet“ antippen – dann gilt dieser Eintrag fest als beendet"
                        + (f" (Ende {bis})" if bis else "")
                        + f"; weiter läuft „{namen.get(nf['vertrag']) or 'der Nachfolger'}“.")
            else:
                tipp = ("Stimmt das, „Ist beendet“ antippen – dann gilt er fest als beendet"
                        + (f" (Ende {bis}, so weit ist er bezahlt)" if bis else "")
                        + ". Läuft er doch weiter (anderes Konto, neue Nummer, über den Arbeitgeber), „Läuft noch“ – "
                        "dann zählt er wieder mit, bis erneut eine Zahlung ausbleibt.")
        elif u == "ausgeblieben":
            titel = f"{name}: Zahlung fehlt seit {_datum((z.get('faellig') or [None])[0])}"
            schwere = "hoch" if risiko else "mittel"
            tipp = ("Im Konto bzw. beim Versicherer nachsehen. Läuft er weiter, „Läuft noch“ antippen; ist er vorbei, "
                    "„Ist beendet“.")
        elif u == "nicht_gefunden":
            titel = f"{name}: keine Zahlung in den Kontoauszügen"
            schwere = "info"
            tipp = ("Wird er von einem anderen Konto oder über das Gehalt bezahlt, „Läuft noch“ antippen; ist er "
                    "vorbei, „Ist beendet“.")
        else:  # weiter_bezahlt
            titel = f"{name}: als {v.get('status')} geführt, aber noch bezahlt"
            schwere = "mittel"
            tipp = ("Beim Versicherer klären, wofür noch abgebucht wird – eine SEPA-Lastschrift lässt sich 8 Wochen "
                    "lang ohne Angabe von Gründen zurückgeben. Läuft er doch, unter „Angaben korrigieren“ den Status "
                    "ändern.")
        aktionen = {} if u == "weiter_bezahlt" else {"laeuft": True, "beendet": {"ende": z.get("bezahlt_bis")}}
        aus.append(_befund("zahlung", z["befund"].split(":", 1)[1], schwere, titel, z.get("text") or "", tipp, [v],
                           frist=None, aktionen=aktionen, urteil=u, status_auto=z.get("status_auto")))
    return aus


def _ohne_vertrag(konto: dict | None) -> list[dict]:
    """Laufende Zahlungen an Versicherer, Bausparkassen oder Vorsorge, zu denen kein Vertrag bekannt ist."""
    aus = []
    for r in (konto or {}).get("ohne_vertrag") or []:
        nr = f" Nr. …{r['nummer'][-4:]}" if r.get("nummer") else ""
        eine = r["anzahl"] == 1
        rhythmus = "bisher einmal" if eine else r["zyklus_name"]
        titel = f"Bezahlt, aber kein Vertrag: {r['anbieter']}{nr} – {_eur(r['betrag'])} {rhythmus}"
        if eine:
            text = f"Am {_datum(r['letzte'])} wurden {_eur(r['betrag'])} an {r['empfaenger']} abgebucht."
        else:
            text = (f"Seit {_datum(r['erste'])} {r['anzahl']} Zahlungen an {r['empfaenger']}, zuletzt am "
                    f"{_datum(r['letzte'])} ({_eur(r['betrag'])}) – {r['zyklus_name']}, rund {_eur(r['jahr'])} im Jahr.")
        if r.get("zweck"):
            text += f" Verwendungszweck: „{r['zweck']}“."
        if r.get("art"):
            text += f" Laut Verwendungszweck vermutlich: {r['art']}."
        text += (" Zu dieser Nummer gibt es kein Dokument in Paperless oder Synology Drive – der Vertrag fehlt deshalb "
                 "in der Übersicht, bei den Beiträgen und in der Prüfung (doppelte Verträge, Fristen, Preise)."
                 if r.get("nummer") else
                 " Zu diesen Zahlungen passt kein Vertrag – er fehlt deshalb in der Übersicht, bei den Beiträgen und "
                 "in der Prüfung.")
        tipp = ("Versicherungsschein oder Beitragsrechnung hochladen („Dokument hochladen“ springt in peBs Assistent) – "
                "dann erscheint der Vertrag mit allen Angaben, und die Zahlungen zählen dort. Gehört die Zahlung zu "
                "keinem Vertrag für diese Übersicht, „Nicht aufnehmen“ antippen.")
        aus.append(_befund("ohne_vertrag", r["schluessel"], "info" if eine else "mittel", titel, text, tipp, [],
                           kategorie="sonstige", aktionen={"hochladen": {"nummer": r.get("nummer"),
                                                                         "anbieter": r["anbieter"]}},
                           betrag_jahr=r["jahr"]))
    return aus


def _daten(vs: list[dict], heute: str) -> list[dict]:
    aus = []
    for v in vs:
        if v.get("ausgeblendet") or v.get("status") == "beendet":
            continue
        if v.get("status") == "unbestaetigt":
            aus.append(_befund("daten_unbestaetigt", v["id"], "info", f"{v['name']}: nur Angebot oder Antrag",
                               v.get("hinweis_status") or "Nur aus einem Angebot oder Antrag bekannt.",
                               "Wurde daraus ein Vertrag, das Dokument dem Vertrag zuordnen oder den Status setzen; "
                               "sonst das Dokument ignorieren.", [v]))
            continue
        if v.get("status") == "unklar" and _zahlung_befund(v):
            pass  # der Befund zur Zahlung fragt schon danach
        elif v.get("status") == "unklar":
            aus.append(_befund("daten_status", v["id"], "info", f"{v['name']}: läuft der Vertrag noch?",
                               v.get("hinweis_status") or "Für diesen Vertrag gibt es eine Kündigung bzw. kein "
                               "aktuelles Dokument.", "Status in der Karte setzen (aktiv/beendet).", [v]))
        elif v.get("art") == "versicherung" and v.get("jahresbeitrag") is None:
            aus.append(_befund("daten_beitrag", v["id"], "info", f"{v['name']}: Beitrag unbekannt",
                               "Aus den Dokumenten ließ sich kein Beitrag lesen.",
                               "Beitrag in der Karte eintragen oder eine Beitragsrechnung in Paperless ablegen.", [v]))
        if v.get("hauptsparte") in wissen.PERSONEN_SPARTEN and not v.get("personen") and v.get("status") != "beendet":
            aus.append(_befund("daten_person", v["id"], "info", f"{v['name']}: für wen?",
                               "Die versicherte Person ist nicht erkennbar.",
                               "Person in der Karte zuordnen – dann stimmen die Auswertungen je Person.", [v]))
    return aus


# ---------------------------------------------------------------- Bewertung je Vertrag

BEWERTUNG_TEXT = {
    "existenziell": "unverzichtbar – schützt vor existenzbedrohenden Schäden",
    "pflicht": "gesetzlich",
    "wichtig": "wichtig",
    "sinnvoll": "sinnvoll",
    "situativ": "je nach Lebenslage",
    "verzichtbar": "eher verzichtbar",
}
_RANG = ["existenziell", "pflicht", "wichtig", "sinnvoll", "situativ", "verzichtbar"]


def bewertung(v: dict[str, Any]) -> dict[str, Any]:
    teile = []
    for s in v.get("sparten") or []:
        b = wissen.SPARTEN.get(s, {}).get("bewertung", "situativ")
        teile.append({"sparte": s, "name": wissen.sparte_name(s), "stufe": b, "text": BEWERTUNG_TEXT.get(b, b),
                      "beitrag": _abdeckung(v).get(s)})
    stufe = min((t["stufe"] for t in teile), key=lambda s: _RANG.index(s) if s in _RANG else 9, default="situativ")
    return {"stufe": stufe, "text": BEWERTUNG_TEXT.get(stufe, stufe), "teile": teile}


# ---------------------------------------------------------------- Gesamt

def pruefen(vertraege: list[dict[str, Any]], haushalt: dict[str, Any] | None = None, steuern: dict | None = None,
            krypto: dict | None = None, antworten: dict[str, Any] | None = None, heute: str | None = None,
            konto: dict | None = None) -> dict:
    heute = heute or datetime.date.today().isoformat()
    haushalt = haushalt or {}
    befunde: list[dict] = []
    for regel in (_doppelte_kfz, _doppelte_sparten, _verzichtbar, _preis, _zahlweise, _vorsorge, _zahlung, _daten):
        befunde += regel(vertraege, heute)
    befunde += _teuer(vertraege, heute, haushalt)
    befunde += _wohnen(vertraege, heute, haushalt)
    befunde += _luecken(vertraege, heute, haushalt)
    befunde += _krypto(krypto, heute)
    befunde += _steuer(steuern, heute)
    befunde += _ohne_vertrag(konto)
    # gleiche IDs zusammenfassen (z. B. zwei Regeln für denselben Baustein)
    eindeutig: dict[str, dict] = {}
    for b in befunde:
        eindeutig.setdefault(b["id"], b)
    befunde = list(eindeutig.values())
    antworten = antworten or {}
    for b in befunde:
        a = antworten.get(b["id"])
        if a:
            b["antwort"] = a
        b["offen"] = not a or a.get("art") == "notiz"
    for v in vertraege:
        v["bewertung"] = bewertung(v)
        v["befunde"] = [b["id"] for b in befunde if v["id"] in b["vertraege"]]
    rang = {"hoch": 0, "mittel": 1, "info": 2}
    befunde.sort(key=lambda b: (not b["offen"], rang.get(b["schwere"], 3), -(b.get("ersparnis") or 0)))
    # Sparpotenzial: je Vertrag höchstens dessen Jahresbeitrag (Befunde können sich überschneiden)
    je_vertrag: dict[str, float] = {}
    ohne: float = 0.0
    beitraege = {v["id"]: v.get("jahresbeitrag") or 0 for v in vertraege}
    for b in befunde:
        if not b["offen"] or not b.get("ersparnis"):
            continue
        if b["vertraege"]:
            vid = b["vertraege"][0]
            je_vertrag[vid] = min(je_vertrag.get(vid, 0) + b["ersparnis"], beitraege.get(vid) or b["ersparnis"])
        else:
            ohne += b["ersparnis"]
    sparpotenzial = round(sum(je_vertrag.values()) + ohne, 2)
    return {"befunde": befunde, "sparpotenzial": sparpotenzial,
            "anzahl": {s: sum(1 for b in befunde if b["offen"] and b["schwere"] == s) for s in SCHWERE},
            "hinweis": "Sachliche Prüfung mit Quellen – keine Versicherungs-, Anlage- oder Steuerberatung."}
