"""Freistellungsaufträge – reine Logik mit erfundenen Beispielen: Buchungen → Kapitalerträge, Töpfe je Person,
Prüfung, Vorschlag, Erstattung, künftige Erträge, Fristen."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import freistellung as fs
from custom_components.pebs_versicherungen import wissen

PERSONEN = {"person.max": "Max Mustermann", "person.erika": "Erika Mustermann", "person.lena": "Lena",
            "person.tom": "Tom"}
HAUSHALT = {"veranlagung": "zusammen", "verdiener": ["person.max"]}


def _b(konto, datum, betrag, zweck, gegenpartei="", **extra):
    return {"konto": konto, "datum": datum, "betrag": betrag, "zweck": zweck, "gegenpartei": gegenpartei, **extra}


BUCHUNGEN = [
    # Ehepaar: Tagesgeld bei der Musterbank – ohne Steuerabzug
    _b("Musterbank Tagesgeld Max Erika", "2025-12-30", 300.0, "Zinsen 2025", "Musterbank"),
    _b("Musterbank Tagesgeld Max Erika", "2026-06-30", 200.0, "Habenzinsen", "Musterbank"),
    # Ehepaar: Festgeld bei der Beispielbank – nur die Steuerbuchung nennt den Bruttobetrag
    _b("Beispielbank Festgeld Max Erika", "2026-09-30", -5.00, "Kapitalertragsteuer aus EUR 18,96 Habenzins"),
    # Lena: Sparbuch, Steuer einbehalten
    _b("Volksbank Sparbuch Lena", "2025-12-30", 100.0, "Zinsgutschrift", "Volksbank"),
    _b("Volksbank Sparbuch Lena", "2025-12-30", -26.38, "Kapitalertragsteuer", "Volksbank"),
    # Tom: Dividende netto, die Steuer steht im Text
    _b("VR Bank Anteile Tom", "2026-03-15", 24.73, "Dividende 2025 KESt/Soli 0,27 EUR", "Volksbank"),
    # zählt alles nicht
    _b("Musterbank Giro Max Erika", "2026-05-02", 900.0, "Mietzins Mai", "Mieter"),
    _b("Musterbank Giro Max Erika", "2026-05-03", -12.0, "Sollzinsen", "Musterbank"),
    _b("BTC Wallet", "2026-04-01", 50.0, "Kapitalerträge", "Coinbase"),
    _b("Musterbank Giro Max Erika", "2026-05-10", -80.0, "Kirchensteuer Kapitalertrag", "Finanzamt"),
    _b("Musterbank Giro Max Erika", "2026-05-11", 300.0, "Zinsen Teil", "Max", split="Teilbuchung"),
]


def _auswerten(eintraege=None, ertraege=None, vertraege=None, rollen=None, krypto=None, buchungen=None):
    kapital = fs.kapital_buchungen(BUCHUNGEN if buchungen is None else buchungen)
    quelle = {"art": "finanzguru", "stand": "2026-12-01", "datei": "Export.csv",
              "konten": [{"name": "Musterbank Tagesgeld Max Erika", "kontostand": 15000.0}]}
    return fs.auswerten(vertraege or [], eintraege, ertraege, kapital, quelle, HAUSHALT, PERSONEN, rollen, krypto,
                        HEUTE)


def _topf(erg, inhaber, bank):
    i = next(x for x in erg["inhaber"] if x["id"] == inhaber)
    return i, next(b for b in i["banken"] if b["bank"] == bank)


def test_bank_und_schluessel():
    assert fs.bank("VRB Giro Lena") == ("volksbank", "Volksbank / VR-Bank")
    assert fs.bank("VR Bank Anteile Tom")[0] == "volksbank"
    assert fs.bank("Musterbank Tagesgeld Max Erika") == ("musterbank", "Musterbank")
    assert fs.bank("Max Musterbank", {"max": "person.max"}) == ("musterbank", "Musterbank")
    assert fs.auftrag_schluessel("Musterbank", "person.lena") == "musterbank__lena"
    assert fs.auftrag_schluessel("Muster Bank", "gemeinsam") == fs.auftrag_schluessel("Muster Bank", None) == "muster_bank"


def test_steuer_im_text_ohne_leerzeichen_und_bausparkasse():
    # Finanzguru hängt die Zeilen des Verwendungszwecks ohne Leerzeichen aneinander
    k = fs.kapital_buchungen([_b("Musterbank Max Erika", "2025-05-28", 0.96,
                                 "Prozentsatz Div. 2,50Div.-Zahlungsjahr 2024IBAN DE00 1111 2222 3333 4444 55"
                                 "KESt/Soli/KiSt 0,34 EUR", "Musterbank Geschaeftsanteile 99"),
                              _b("Musterbank Max Erika", "2025-12-30", -0.25, "Zinsen 2025 12345KESt", "Musterbank")])
    assert [(p["art"], p["brutto"], p["steuer"]) for p in k] == [("dividende", 1.3, 0.34), ("steuer", 0.0, 0.25)]
    assert fs.bank("BHW Bausparkasse") == ("bhw", "BHW Bausparkasse")
    assert fs.bank("Kreissparkasse Musterstadt")[0] == fs.bank("Sparkasse")[0] == "sparkasse"


def test_kapital_buchungen():
    k = fs.kapital_buchungen(BUCHUNGEN)
    arten = [(p["konto"].split()[0], p["datum"], p["art"], p["brutto"], p["steuer"]) for p in k]
    assert arten == [
        ("Musterbank", "2025-12-30", "zins", 300.0, 0.0),
        ("Volksbank", "2025-12-30", "zins", 100.0, 0.0),
        ("Volksbank", "2025-12-30", "steuer", 0.0, 26.38),
        ("VR", "2026-03-15", "dividende", 25.0, 0.27),
        ("Musterbank", "2026-06-30", "zins", 200.0, 0.0),
        ("Beispielbank", "2026-09-30", "steuer", 0.0, 5.0),
        ("Beispielbank", "2026-09-30", "zins", 18.96, 0.0),  # aus der Steuerbuchung ergänzt
    ]
    assert k[-1]["aus_steuer"] and k[3]["bank"] == "volksbank"


def test_doppelte_nur_bei_denselben_personen():
    vn = fs.vornamen(PERSONEN)
    posten = fs.kapital_buchungen([
        _b("VR Bank Anteile Lena", "2026-03-15", 18.0, "Dividende"),
        _b("VR Bank Anteile Tom", "2026-03-15", 18.0, "Dividende"),
        _b("VR Bank Giro Tom", "2026-03-16", 18.0, "Dividende Übertrag"),  # dieselbe Dividende auf Toms Girokonto
    ])
    weg = fs.doppelte_weg(posten, vn)
    assert sorted(p["konto"] for p in weg) == ["VR Bank Anteile Lena", "VR Bank Anteile Tom"]


def test_rollen_automatisch_und_eigene_angabe():
    konten = ["Musterbank Tagesgeld Max Erika", "Volksbank Sparbuch Lena", "Giro Max Erika", "Sparen Erika Lena"]
    r = fs.rollen(PERSONEN, HAUSHALT, konten, None)
    assert {p: x["rolle"] for p, x in r.items()} == {"person.max": "paar", "person.erika": "paar",
                                                     "person.lena": "eigen", "person.tom": "eigen"}
    assert r["person.erika"]["auto"] and "Konto" in r["person.erika"]["grund"]
    r = fs.rollen(PERSONEN, HAUSHALT, konten, {"person.tom": "aus", "person.lena": {"rolle": "paar"}})
    assert r["person.tom"] == {"rolle": "aus", "auto": False, "grund": "eigene Angabe"}
    assert r["person.lena"]["rolle"] == "paar"
    r = fs.rollen(PERSONEN, {"veranlagung": "einzeln", "verdiener": ["person.max"]}, konten, None)
    assert {x["rolle"] for x in r.values()} == {"eigen"}


def test_auswerten_toepfe_status_und_befunde():
    erg = _auswerten(eintraege={"musterbank": {"bank": "Musterbank", "betrag": 1500.0, "fuer": "gemeinsam",
                                               "seit": "2024-01-01"}})
    assert [(i["id"], i["name"], i["grenze"]) for i in erg["inhaber"]] == [
        ("paar", "Max & Erika", 2000), ("person.lena", "Lena", 1000), ("person.tom", "Tom", 1000)]
    assert erg["bewertung"] == "handeln" and erg["quelle"]["posten"] == 7

    paar, muster = _topf(erg, "paar", "musterbank")
    assert muster["status"] == "ok" and muster["auftrag"] == 1500 and muster["brutto"] == {"2025": 300.0, "2026": 200.0}
    assert muster["erwartet"] == 500.0 and muster["konten"][0]["kontostand"] == 15000.0
    _, beispiel = _topf(erg, "paar", "beispielbank")
    assert beispiel["status"] == "steuer_ohne_auftrag" and beispiel["steuer"] == {"2026": 5.0}
    # Vorschlag: erwartete Erträge + 25 %, auf 50 € aufgerundet; der bestehende Auftrag bleibt, der Rest geht als
    # Reserve zu der Bank, bei der ohnehin ein Auftrag neu erteilt wird – nie über dem Pauschbetrag
    assert (muster["bedarf"], beispiel["bedarf"]) == (650, 50)
    assert (muster["vorschlag"], beispiel["vorschlag"]) == (1500, 500) and beispiel["reserve"] and not muster["reserve"]
    assert paar["vorschlag_summe"] == 2000 and paar["nachsehen"] == []
    assert (muster["aktion"], muster["schritt"]) == ("passt", "passt")
    assert (beispiel["aktion"], beispiel["schritt"]) == ("neu erteilen: 500 €", "neu")
    # So verteilen: erst die neue Bank (Steuer einbehalten), dann was passt
    assert [(s["bank"], s["art"], s["ziel"]) for s in paar["schritte"]] == [("Beispielbank", "neu", 500),
                                                                            ("Musterbank", "passt", 1500)]
    neu = paar["schritte"][0]
    assert neu["dringend"] and "Nötig wären 50 €, der Rest ist Reserve" in neu["text"]
    assert "gilt er fürs ganze Jahr" in neu["text"] and "beide" in paar["wer"]
    assert paar["plan_text"].startswith("Danach: 2.000 € von 2.000 € verteilt")
    assert paar["erstattung"] == [{"jahr": 2026, "betrag": 5.0, "frist": "2027-01-31",
                                   "wie": paar["erstattung"][0]["wie"]}]
    assert "bis 31.01.2027" in paar["erstattung"][0]["wie"]

    lena, volksbank = _topf(erg, "person.lena", "volksbank")
    assert volksbank["status"] == "steuer_ohne_auftrag" and volksbank["vorschlag"] == 1000
    # Zinsen kamen im Vorjahr am 30.12. – der Auftrag sollte vorher da sein
    schritt = lena["schritte"][0]
    assert (schritt["art"], schritt["ziel"], schritt["dringend"]) == ("neu", 1000, True)
    assert "um den 30.12." in schritt["text"] and "bis 31.01.2027" in schritt["text"]
    assert "Steuer-ID von Lena" in lena["wer"] and "Eltern" in lena["wer"]
    assert lena["erstattung"][0]["jahr"] == 2025 and lena["erstattung"][0]["betrag"] == 26.38
    assert lena["erstattung"][0]["frist"] == "2029-12-31" and "Steuererklärung 2025 für Lena" in lena["erstattung"][0]["wie"]
    tom, tom_vb = _topf(erg, "person.tom", "volksbank")
    assert tom_vb["brutto"] == {"2026": 25.0} and tom_vb["steuer"] == {"2026": 0.27} and tom["bewertung"] == "pruefen"

    befunde = {b["id"]: b for b in erg["befunde"]}
    assert set(befunde) == {"fsa_steuer:paar:beispielbank", "fsa_steuer:person.lena:volksbank",
                            "fsa_steuer:person.tom:volksbank"}
    assert befunde["fsa_steuer:person.lena:volksbank"]["schwere"] == "mittel"
    assert befunde["fsa_steuer:person.lena:volksbank"]["erstattung"] == 26.38
    assert befunde["fsa_steuer:person.tom:volksbank"]["schwere"] == "info"
    assert befunde["fsa_steuer:paar:beispielbank"]["frist"] == "2026-12-31"
    assert "Steuer-ID" in befunde["fsa_steuer:person.lena:volksbank"]["tipp"]
    # Prüfpunkte mit Befund verweisen darauf (die Karte zeigt dann den Befund mit Antwort-Knöpfen)
    mit = {p["befund"] for p in erg["pruefungen"] if p.get("befund")}
    assert mit == set(befunde)
    assert erg["pruefungen"][0]["status"] == "handeln"

    titel = [f["titel"] for f in erg["fristen"]]
    assert titel == ["Freistellungsaufträge für 2027 prüfen", "Letzter Tag: Auftrag für 2026 nachträglich erteilen",
                     "Steuererklärung 2025 für Lena: letzte Frist für die Erstattung"]
    z = erg["zusammenfassung"]
    assert (z["grenze"], z["summe"], z["frei"], z["inhaber"]) == (2000, 1500.0, 500.0, "Max & Erika")
    assert z["eingetragen"][0]["genutzt"] == 200.0 and z["offen"] >= 3


def test_auftraege_zu_hoch_ungenutzt_und_von_hand():
    erg = _auswerten(
        eintraege={"musterbank": {"bank": "Musterbank", "betrag": 1800.0, "fuer": "gemeinsam"},
                   "altbank": {"bank": "Altbank", "betrag": 500.0, "fuer": "gemeinsam"},
                   "volksbank__lena": {"bank": "Volksbank", "betrag": 1000.0, "fuer": "person.lena"}},
        ertraege={"2025": {"volksbank__lena": {"bank": "Volksbank", "betrag": 100.0, "steuer": 0.0,
                                               "fuer": "person.lena"}}})
    befunde = {b["id"] for b in erg["befunde"]}
    assert "steuer_fsa:zu_hoch" in befunde  # 2.300 € beim Ehepaar
    _, alt = _topf(erg, "paar", "altbank")
    assert alt["status"] == "ungenutzt" and alt["vorschlag"] == 0 and alt["aktion"] == "senken auf 0 €"
    # gesenkt wird nur der ungenutzte Auftrag; die Musterbank bleibt, der Rest geht zur neuen Bank
    paar, muster = _topf(erg, "paar", "musterbank")
    _, beispiel = _topf(erg, "paar", "beispielbank")
    assert (muster["vorschlag"], muster["schritt"]) == (1800, "passt")
    assert (beispiel["vorschlag"], beispiel["reserve"]) == (200, True) and paar["vorschlag_summe"] == 2000
    assert [s["art"] for s in paar["schritte"]] == ["neu", "senken", "passt"]
    # Jahressteuerbescheinigung geht vor den Buchungen: 2025 keine Steuer bei Lena
    lena, vb = _topf(erg, "person.lena", "volksbank")
    assert vb["steuer"] == {"2025": 0.0} and vb["manuell"]["2025"]["bank"] == "Volksbank"
    assert vb["manuell"]["2025"]["fuer"] == "person.lena" and vb["status"] == "ok" and lena["erstattung"] == []
    assert "fsa_steuer:person.lena:volksbank" not in befunde


def test_vorschlag_erst_nachsehen_und_vertrag_unbekannt():
    # Musterbank zahlt Zinsen ohne Steuerabzug, eingetragen ist dort nichts – vermutlich liegt ein Auftrag, der hier
    # fehlt. Bei der Bausparkasse liegt ein Auftrag; die Zinsen aus dem Bausparvertrag sind unbekannt.
    vertraege = [{"id": "v_bs", "name": "Bausparen", "hauptsparte": "bausparen", "status": "aktiv",
                  "bank": "Muster Bausparkasse", "personen": ["person.max", "person.erika"]}]
    erg = _auswerten(eintraege={"muster_bausparkasse": {"bank": "Muster Bausparkasse", "betrag": 400.0,
                                                        "fuer": "gemeinsam"}}, vertraege=vertraege)
    paar, muster = _topf(erg, "paar", "musterbank")
    _, bauspar = _topf(erg, "paar", "muster")
    _, beispiel = _topf(erg, "paar", "beispielbank")
    assert muster["status"] == "ohne_auftrag" and muster["schritt"] == "nachsehen"
    assert paar["nachsehen"] == ["Musterbank"] and paar["reserve_bei"] is None
    # nichts als Reserve verteilen, solange der Betrag bei der Musterbank fehlt – sonst ginge die Summe womöglich über
    # 2.000 €; der Auftrag bei der Bausparkasse bleibt
    assert (muster["vorschlag"], bauspar["vorschlag"], beispiel["vorschlag"]) == (650, 400, 50)
    assert bauspar["vertrag_offen"] and bauspar["aktion"] == "passt – behalten, die Zinsen aus dem Vertrag sind nicht bekannt"
    assert [s["art"] for s in paar["schritte"]] == ["nachsehen", "neu", "passt"]
    assert "Online-Banking" in paar["schritte"][0]["text"] and "so lassen" in paar["schritte"][2]["text"]
    assert paar["plan_text"].startswith("Erst bei Musterbank nachsehen") and "1.100 € von 2.000 €" in paar["plan_text"]
    assert fs.kontext(erg)["inhaber"][0]["so_verteilen"][0].startswith("Musterbank: Nachsehen")
    # zusammen zu viel: der größte Überschuss wird nur so weit wie nötig gesenkt, der Bauspar-Auftrag bleibt
    erg = _auswerten(eintraege={"muster_bausparkasse": {"bank": "Muster Bausparkasse", "betrag": 400.0,
                                                        "fuer": "gemeinsam"},
                                "musterbank": {"bank": "Musterbank", "betrag": 2000.0, "fuer": "gemeinsam"}},
                     vertraege=vertraege)
    paar, muster = _topf(erg, "paar", "musterbank")
    _, bauspar = _topf(erg, "paar", "muster")
    _, beispiel = _topf(erg, "paar", "beispielbank")
    assert (muster["vorschlag"], bauspar["vorschlag"], beispiel["vorschlag"]) == (1550, 400, 50)
    assert muster["aktion"] == "senken auf 1.550 €" and paar["vorschlag_summe"] == 2000
    assert [s["art"] for s in paar["schritte"]] == ["neu", "senken", "passt"]


def test_person_nicht_beruecksichtigt():
    erg = _auswerten(rollen={"person.tom": "aus"})
    assert [i["id"] for i in erg["inhaber"]] == ["paar", "person.lena"]
    assert all("Tom" not in k["konto"] for k in erg["konten"])
    assert next(p for p in erg["personen"] if p["id"] == "person.tom")["rolle"] == "aus"


def test_ohne_daten_und_ohne_auftraege():
    erg = fs.auswerten([], {}, {}, None, {"laedt": True}, HAUSHALT, {}, None, None, HEUTE)
    assert erg["quelle"]["laedt"] and erg["pruefungen"][0]["titel"] == "Kontodaten werden gelesen"
    erg = fs.auswerten([], {}, {}, [], {}, HAUSHALT, {}, None, None, HEUTE)
    assert [i["id"] for i in erg["inhaber"]] == ["paar"] and erg["inhaber"][0]["name"] == "Ehepaar"
    assert erg["pruefungen"][0]["titel"] == "Keine Kontodaten"
    assert [b["id"] for b in erg["befunde"]] == ["steuer_fsa:fehlt"]
    alt = _auswerten(buchungen=[])
    assert alt["inhaber"][0]["banken"] == []


def test_vorabpauschale():
    vp = fs.vorabpauschale(10000, 2026)
    assert vp == {"basiszins": 0.032, "basisertrag": 224.0, "steuerpflichtig": 156.8, "zufluss": "2027-01-04"}
    assert fs.vorabpauschale(10000, 2030) is None


def test_zukunft_alternativen_und_quellen():
    vertraege = [
        {"id": "v_ub", "name": "Unfall mit Beitragsrückgewähr", "hauptsparte": "unfall_br", "status": "aktiv",
         "versicherer": "Beispiel-Versicherung", "ablauf": "2027-10-01", "beginn": "2015-10-01",
         "jahresbeitrag": 400.0, "werte": {"ablauf_gesamt": 5000.0}},
        {"id": "v_lv", "name": "Lebensversicherung", "hauptsparte": "kapitalleben", "status": "aktiv",
         "ablauf": "2030-01-01", "beginn": "1999-01-01"},
        {"id": "v_bav", "name": "Betriebsrente", "hauptsparte": "bav", "status": "aktiv"},
        {"id": "v_depot", "name": "ETF-Depot", "hauptsparte": "depot", "status": "aktiv", "bank": "Musterbank",
         "werte": {"guthaben": 10000.0}, "personen": ["person.max", "person.erika"]},
    ]
    erg = _auswerten(vertraege=vertraege, krypto={"posten": [{"menge": 0.01}], "waehrung": "BTC"})
    z = {x.get("vertrag") or x["titel"]: x for x in erg["zukunft"]}
    assert z["v_ub"]["fsa"] is True and "Beiträge insgesamt etwa 4.800 €" in z["v_ub"]["text"]
    assert z["v_lv"]["fsa"] is False and z["Ohne Kapitalerträge"]["fsa"] is False
    assert z["v_depot"]["art"] == "vorabpauschale" and z["v_depot"]["datum"] == "2027-01-04"
    assert z["krypto"]["fsa"] is False
    _, muster = _topf(erg, "paar", "musterbank")
    assert muster["erwartet"] == 656.8  # 500 € Zinsen + Vorabpauschale 156,80 €
    assert "fsa_auszahlung:v_ub" in {b["id"] for b in erg["befunde"]}
    assert any(f["titel"] == "Vor der Auszahlung: Freistellungsauftrag bei Beispiel-Versicherung"
               and f["datum"] == "2027-08-02" for f in erg["fristen"])
    alt = {a["titel"]: a for a in erg["alternativen"]}
    assert alt["Eigener Auftrag für jedes Kind"]["betrifft"] and "Lena" in alt["Eigener Auftrag für jedes Kind"]["warum"]
    assert alt["Krypto und Konten im Ausland"]["betrifft"] and not alt["Günstigerprüfung"]["betrifft"]
    assert erg["alternativen"][0]["betrifft"]  # was zutrifft, steht vorn
    # jede genannte Quelle ist hinterlegt
    schluessel = {q for a in erg["alternativen"] for q in a["q"]} | {q for w in erg["wissen"] for q in w["q"]}
    schluessel |= {q for x in erg["zukunft"] for q in x.get("q") or []}
    assert all(wissen.quelle(q) for q in schluessel)
    assert all(b["quellen"] for b in erg["befunde"])


def test_kontext_fuer_claude():
    k = fs.kontext(_auswerten())
    assert k["jahr"] == 2026 and [i["name"] for i in k["inhaber"]] == ["Max & Erika", "Lena", "Tom"]
    bank = k["inhaber"][1]["banken"][0]
    assert bank["bank"] == "Volksbank / VR-Bank" and bank["steuer"] == {"2025": 26.38}
    assert bank["konten"] == ["Volksbank Sparbuch Lena"] and fs.kontext(None) == {}
