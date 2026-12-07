"""Steuern (Freistellungsaufträge, Vorsorgeaufwand) und Diagrammdaten."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import diagramme, freistellung, steuern


def test_freistellung_kurzfassung_und_grenze():
    vs = [{"id": "t", "art": "sparen", "status": "aktiv", "hauptsparte": "tagesgeld", "bank": "Testbank",
           "werte": {"guthaben": 20000}, "zins": 2.0, "name": "Tagesgeld"}]
    eintraege = {"testbank": {"bank": "Testbank", "betrag": 2500}}
    st = steuern.auswerten(vs, None, {"veranlagung": "zusammen"}, eintraege, {}, HEUTE)
    f = st["freistellung"]
    assert f["grenze"] == 2000 and f["summe"] == 2500 and f["frei"] == -500.0
    assert "steuer_fsa:zu_hoch" in {b["id"] for b in st["befunde"]}
    assert any(x["titel"] == "Freistellungsaufträge für 2027 prüfen" and x["q"] == "fsa" for x in st["fristen"])
    t = freistellung.auswerten(vs, eintraege, {}, None, None, {"veranlagung": "zusammen"}, {}, None, None,
                               HEUTE)["inhaber"][0]["banken"][0]
    assert t["bedarf"] == 500  # 400 € erwartet laut Vertrag + Puffer, auf 50 € gerundet
    assert t["vorschlag"] == 2000 and t["aktion"] == "senken auf 2.000 €"


def test_vorsorgeaufwand():
    vs = [{"id": "h", "name": "Haftpflicht", "status": "aktiv", "jahresbeitrag": 60.0, "hauptsparte": "haftpflicht"},
          {"id": "r", "name": "Rechtsschutz", "status": "aktiv", "jahresbeitrag": 300.0, "hauptsparte": "rechtsschutz"},
          {"id": "l", "name": "Altvertrag", "status": "aktiv", "jahresbeitrag": 600.0, "hauptsparte": "kapitalleben",
           "beginn": "1998-08-01"}]
    va = steuern.vorsorgeaufwand(vs)
    p = {x["vertrag"]: x for x in va["positionen"]}
    assert p["h"]["abziehbar"] == "ja" and p["r"]["abziehbar"] == "nein"
    assert p["l"]["betrag"] == 528.0  # 88 %


def test_summen_und_zahlkalender():
    vs = [{"id": "a", "status": "aktiv", "jahresbeitrag": 120.0, "jahresbeitrag_laufend": 120.0, "beitrag": 10.0,
           "zahlweise": "monatlich", "kategorie": "haus", "art": "versicherung", "personen": [], "hauptsparte": "hausrat"},
          {"id": "b", "status": "aktiv", "jahresbeitrag": 400.0, "jahresbeitrag_laufend": 400.0, "beitrag": 400.0,
           "zahlweise": "jährlich", "hauptfaelligkeit": "03-01", "kategorie": "fahrzeug", "art": "versicherung",
           "personen": [], "hauptsparte": "kfz"}]
    s = diagramme.summen(vs, [])
    assert s["jahresbeitraege"] == 520.0 and s["je_kategorie"] == {"haus": 120.0, "fahrzeug": 400.0}
    zk = diagramme.zahlkalender(vs, HEUTE)
    maerz = zk["monate"].index("2027-03")
    assert zk["reihen"]["fahrzeug"][maerz] == 400.0 and sum(zk["reihen"]["haus"]) == 120.0
