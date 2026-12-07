"""Zusammenführen von Belegen zu Verträgen mit Preisverlauf, Status und eigenen Angaben."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import vertraege


def _beleg(i, datum, art, fakten, titel="Dokument", versicherer="AXA"):
    return {"quelle": "paperless", "id": i, "titel": titel, "datum": datum, "art": art, "versicherer": versicherer,
            "vertraege": fakten}


def _belege():
    return [
        _beleg(1, "2024-05-01", "uebersicht", [
            {"nummer": "11122233344", "sparten": ["kfz"], "beitrag": 250.0, "zahlweise": "halbjährlich",
             "jahresbeitrag": 500.0, "objekt": "XY-AB 123", "beginn": "2019-03-20", "quelle_art": "uebersicht",
             "versicherer": "AXA"},
            {"nummer": "22233344455", "sparten": ["kranken_zusatz"], "beitrag": 20.0, "zahlweise": "jährlich",
             "jahresbeitrag": 20.0, "beginn": "2011-09-10", "quelle_art": "uebersicht", "versicherer": "AXA"},
        ]),
        _beleg(2, "2026-12-01", "uebersicht", [
            {"nummer": "11122233344", "sparten": ["kfz"], "beitrag": 380.0, "zahlweise": "halbjährlich",
             "jahresbeitrag": 760.0, "objekt": "XY-AB 123", "beginn": "2019-03-20", "quelle_art": "uebersicht",
             "versicherer": "AXA"},
            {"nummer": "33344455566", "sparten": ["kranken_zusatz"], "beitrag": 21.0, "zahlweise": "jährlich",
             "jahresbeitrag": 21.0, "beginn": "2011-09-10", "quelle_art": "uebersicht", "versicherer": "AXA"},
        ]),
        _beleg(3, "2026-11-10", "anpassung", [
            {"nummer": "11122233344", "sparten": ["kfz"], "beitrag": 900.0, "zahlweise": "jährlich",
             "jahresbeitrag": 900.0, "gueltig_ab": "2027-01-01", "versicherer": "AXA"}]),
    ]


def test_preisverlauf_und_kuenftig():
    erg = vertraege.zusammenfuehren(_belege(), {}, HEUTE)
    kfz = next(v for v in erg["vertraege"] if v["nummer"] == "11122233344")
    assert kfz["jahresbeitrag"] == 760.0
    assert kfz["kuenftig"]["jahresbeitrag"] == 900.0
    assert [a["neu"] for a in kfz["aenderungen"]] == [760.0, 900.0]
    assert kfz["aenderungen"][0]["prozent"] == 52.0 and kfz["aenderungen"][1]["kuenftig"]
    assert kfz["kategorie"] == "fahrzeug" and kfz["status"] == "aktiv"


def test_nicht_mehr_in_uebersicht_ist_unklar_und_verknuepft():
    erg = vertraege.zusammenfuehren(_belege(), {}, HEUTE)
    alt = next(v for v in erg["vertraege"] if v["nummer"] == "22233344455")
    neu = next(v for v in erg["vertraege"] if v["nummer"] == "33344455566")
    assert alt["status"] == "unklar"
    assert alt["nachfolger"] == neu["id"] and neu["vorgaenger"] == alt["id"]


def test_eingaben_gehen_vor():
    vid = vertraege.vertrag_id("nr:11122233344")
    e = {"vertraege": {vid: {"personen": ["person.max"], "hauptfaelligkeit": "01-01", "notiz": "Zweitwagen"}},
         "manuell": [{"id": "m_1", "name": "Tagesgeld", "sparten": ["tagesgeld"], "bank": "Testbank", "guthaben": 5000,
                      "zins": 2.0}]}
    erg = vertraege.zusammenfuehren(_belege(), e, HEUTE)
    kfz = next(v for v in erg["vertraege"] if v["id"] == vid)
    assert kfz["personen"] == ["person.max"] and kfz["notiz"] == "Zweitwagen"
    assert kfz["naechste_faelligkeit"] == "2028-01-01" and kfz["kuendigen_bis"] == "2027-12-01"
    tg = next(v for v in erg["vertraege"] if v["id"] == "m_1")
    assert tg["art"] == "sparen" and tg["werte"]["guthaben"] == 5000


def test_plus_monate():
    assert vertraege.plus_monate("2026-01-31", 1) == "2026-02-28"
    assert vertraege.plus_monate("2027-01-01", -1) == "2026-12-01"


def test_feste_laufzeit_verschiebt_kuendigung():
    vid = vertraege.vertrag_id("nr:11122233344")
    e = {"vertraege": {vid: {"ablauf": "2029-06-01", "hauptfaelligkeit": "06-01", "kuendigung_monate": 3}}}
    erg = vertraege.zusammenfuehren(_belege(), e, HEUTE)
    v = next(v for v in erg["vertraege"] if v["id"] == vid)
    assert v["naechste_faelligkeit"] == "2029-06-01" and v["kuendigen_bis"] == "2029-03-01" and v["mindestlaufzeit"]


def test_nur_antrag_ist_unbestaetigt():
    belege = [
        _beleg(10, "2022-03-19", "angebot", [
            {"nummer": "55500011", "sparten": ["bav", "bu"], "beitrag": 300.0, "zahlweise": "monatlich",
             "beginn": "2021-11-01", "versicherer": "Beispiel Leben"}], versicherer="Beispiel Leben"),
        _beleg(11, "2026-08-01", "renteninfo", [
            {"nummer": "900800700", "sparten": ["bav"], "beitrag": 322.0, "zahlweise": "monatlich",
             "versicherer": "Beispiel Leben"}], versicherer="Beispiel Leben"),
    ]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE)
    antrag = next(v for v in erg["vertraege"] if v["nummer"] == "55500011")
    echt = next(v for v in erg["vertraege"] if v["nummer"] == "900800700")
    assert antrag["status"] == "unbestaetigt" and antrag["jahresbeitrag_laufend"] == 0.0
    assert antrag["vermutlich_zu"] == echt["id"] and echt["status"] == "aktiv"


def test_aenderungsantrag_zum_bestand():
    belege = [_beleg(12, "2026-03-01", "angebot", [
        {"nummer": "1.2 345 678.90", "sparten": ["bav"], "beitrag": 30.0, "zahlweise": "monatlich",
         "versicherer": "Beispiel Leben"}], versicherer="Beispiel Leben")]
    belege[0]["bestand"] = True
    v = vertraege.zusammenfuehren(belege, {}, HEUTE)["vertraege"][0]
    assert v["status"] == "aktiv" and v["jahresbeitrag"] == 360.0


def test_angebot_aendert_den_beitrag_nicht():
    belege = _belege() + [_beleg(13, "2026-11-20", "angebot", [
        {"nummer": "11122233344", "sparten": ["kfz", "schutzbrief"], "beitrag": 99.0, "zahlweise": "monatlich",
         "versicherer": "AXA"}])]
    kfz = next(v for v in vertraege.zusammenfuehren(belege, {}, HEUTE)["vertraege"] if v["nummer"] == "11122233344")
    assert kfz["jahresbeitrag"] == 760.0 and "schutzbrief" not in kfz["sparten"]
    assert any(d["art"] == "angebot" for d in kfz["dokumente"])


def test_antrag_mit_vorvertrag_aendert_den_vertrag_nicht():
    # Ein Antrag für einen Zweitwagen nennt die Nummer des Erstvertrags – seine Daten gehören nicht dorthin
    belege = _belege() + [_beleg(14, "2025-02-20", "angebot", [
        {"nummer": "11122233344", "sparten": ["kfz"], "hauptfaelligkeit": "08-28", "beginn": "2024-08-28",
         "versicherer": "AXA"}])]
    kfz = next(v for v in vertraege.zusammenfuehren(belege, {}, HEUTE)["vertraege"] if v["nummer"] == "11122233344")
    assert kfz["hauptfaelligkeit"] != "08-28" and kfz["beginn"] == "2019-03-20"


def test_dokument_ohne_daten_nur_verknuepft():
    # Police ohne lesbare Nummer/Beitrag/Werte: über die Nummer im Dateinamen bzw. von Hand verknüpfen
    ohne = [{"sparten": ["kfz"], "versicherer": "AXA"}]
    belege = _belege() + [
        _beleg(20, "2026-11-08", "police", ohne, titel="Kfz 111222 33344 - 2026-11-08 11-44.pdf"),
        _beleg(21, "2026-10-26", "angebot", [{"sparten": ["kfz"]}], titel="Angebot 2026-12-07 09-36"),
        _beleg(22, "2026-11-08", "police", ohne, titel="Kfz 99988877766 - 2026-11-08 11-42.pdf"),
        _beleg(23, "2026-11-08", "police", ohne, titel="Kfz 11122233344 Kopie.pdf"),
    ]
    vid = vertraege.vertrag_id("nr:11122233344")
    vorher = vertraege.zusammenfuehren(_belege(), {}, HEUTE)
    erg = vertraege.zusammenfuehren(belege, {"zuordnung": {"paperless:21": vid, "paperless:23": "ignorieren"}}, HEUTE)
    doks = {d["schluessel"]: d for d in erg["dokumente"]}
    assert doks["paperless:20"]["vertraege"] == [vid] and doks["paperless:20"]["verknuepft"] == "titel"
    assert doks["paperless:21"]["vertraege"] == [vid] and doks["paperless:21"]["verknuepft"] == "hand"
    # unbekannte Nummer: weder ein neuer Vertrag noch eine Verknüpfung; ignoriert bleibt ignoriert
    assert doks["paperless:22"]["vertraege"] == [] and len(erg["vertraege"]) == len(vorher["vertraege"])
    assert doks["paperless:23"]["vertraege"] == [] and doks["paperless:23"]["ignoriert"]
    kfz = next(v for v in erg["vertraege"] if v["id"] == vid)
    alt = next(v for v in vorher["vertraege"] if v["id"] == vid)
    # nur verknüpft: Beitrag, Verlauf und Status bleiben, die Dokumente stehen nach Datum
    assert (kfz["jahresbeitrag"], kfz["verlauf"], kfz["status"]) == (alt["jahresbeitrag"], alt["verlauf"], alt["status"])
    assert [d["datum"] for d in kfz["dokumente"]] == sorted(d["datum"] for d in kfz["dokumente"])
    assert {"paperless:20", "paperless:21"} <= {d["schluessel"] for d in kfz["dokumente"]}


def test_nummer_im_titel_nur_bei_genau_einem_vertrag():
    # „4711000 001“ und „4711000 003“ sind Geschwister: der Titel mit …003 gehört nicht zu …001
    belege = [
        _beleg(30, "2026-08-01", "renteninfo", [{"nummer": "4711000 001", "sparten": ["kapitalleben"],
                                                 "werte": {"rueckkaufswert": 1000.0}}]),
        _beleg(31, "2026-11-08", "police", [{"sparten": ["kapitalleben"]}], titel="LV 4711000 003 - 2026-11-08.pdf"),
        _beleg(32, "2026-11-08", "police", [{"sparten": ["kapitalleben"]}], titel="LV 4711000 001 - 2026-11-08.pdf"),
    ]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE)
    doks = {d["schluessel"]: d for d in erg["dokumente"]}
    assert doks["paperless:31"]["vertraege"] == []
    assert doks["paperless:32"]["vertraege"] == [vertraege.vertrag_id("nr:4711000001")]
