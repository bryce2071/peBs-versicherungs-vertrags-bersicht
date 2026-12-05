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
