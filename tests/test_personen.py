"""Versicherte Personen und Versicherungsnehmer aus Dokumenten (erfundene Beispiele, keine echten Daten)."""

from conftest import HEUTE, NAMEN

from custom_components.pebs_versicherungen import auslesen, rueckfragen, vertraege

# Beitragsanpassung einer Kranken-/Pflegezusatzversicherung, wie sie die Texterkennung liefert: Anschreiben mit
# „versicherte Person“ in Sätzen, im Nachtrag „Versiherte Persont“ (verlesen) und das Geburtsdatum in der Zeile darunter
KRANKEN_OCR = """Muster Krankenversicherung AG
Herrn
Max Muster
Musterweg 1
12345 Musterstadt
Kranken-/Pflege-Versicherung Nr. 12345678 9X
Guten Tag Herr Muster,
für jede versicherte Person mit Änderungen liegt ein eigener Nachtrag
bei, darin steht nur ihr Beitrag.
Hier alle Beiträge der versicherten
Personen dieses Vertrags:
Kontoinhaber: Muster, Erika
Vrsicherungsnumer
12345678 9X
Nachtrag
Versicherungsnehmer! Max Muster

Versiherte Persont Max Muster

geb. 15,03.1980, mannlich

Tarif/ Tagegeld/ Monatsbeitrag Monatsbeitrag Grund
Stufe Pflegegeld/ alt neu
Summe
Versicherung ab 01.01.2027 :
PFLEGEplus/ 30 300,00 20,00 22,00 1
ZAHN Komfort 30,00 33,00 7
Monatsbeitrag 50,00 55,00
Versicherte Person: Lena Muster
geb. 03.04.2012, weiblich
Tarif/ Tagegeld/ Monatsbeitrag Monatsbeitrag Grund
Stufe Pflegegeld/ alt neu
Summe
Versicherung ab 01.01.2027:
ZAHN Komfort 10,00 11,00 7
Monatsbeitrag 10,00 11,00
Eine Kündigung für eine versicherte Person in Textform schicken.
"""

# Beitragsrechnung einer Unfallversicherung: Liste unter „Versicherte Person(en):“, Kennungen dazwischen
UNFALL = """Musterversicherung AG
Beitragsrechnung
Unfallversicherung mit Beitragsrückzahlung Nr. 4711000 002
Unfallversicherung 48,20
Versicherte Personfen]:
xx731
0004711
20417 Lena Muster, geb. 03.04.12
Tom Probe, geb. 01.02.85
Die Summen stehen im Versicherungsschein.
"""

UEBERSICHT = """Meine Versicherungen
Versicherungsübersicht
Versicherungsnehmer:in Erika Muster
Geburtsdatum 05.05.1975
Anschrift Musterweg 1
Aktive Versicherungen
Unfall-Versicherung
Versicherungsnummer Versicherungsbeginn Vertragsablauf
40000000011 01.07.2003
Beitrag Zahlungsweise Fälligkeit
99,00 Euro Jährlich Einzug zum 1. des Monats
"""


def test_kranken_nachtrag_je_person():
    t = auslesen.normalisieren(KRANKEN_OCR)
    vp = auslesen.versicherte(t, NAMEN)
    assert vp == [
        {"name": "Max Muster", "person": "person.max", "geburt": "1980-03-15",
         "tarife": ["PFLEGEplus/30", "ZAHN Komfort"]},
        {"name": "Lena Muster", "person": "person.lena", "geburt": "2012-04-03", "tarife": ["ZAHN Komfort"]},
    ]
    # „Versicherungsnehmer!“ (verlesener Doppelpunkt); die Kontoinhaberin zählt nicht
    assert auslesen.versicherungsnehmer(t, NAMEN) == {"name": "Max Muster", "person": "person.max"}
    f = auslesen.beleg_lesen({"id": 1, "titel": "Beitragsanpassung", "datum": "2026-11-01", "text": KRANKEN_OCR},
                             NAMEN)["vertraege"][0]
    assert [p["person"] for p in f["versicherte"]] == ["person.max", "person.lena"]
    assert f["versicherungsnehmer"]["name"] == "Max Muster"


def test_liste_mit_kennungen_und_zweistelligen_jahren():
    vp = auslesen.versicherte(auslesen.normalisieren(UNFALL), NAMEN)
    # unbekannte Person (nicht in Home Assistant) zählt mit Geburtsdatum
    assert vp == [{"name": "Lena Muster", "person": "person.lena", "geburt": "2012-04-03"},
                  {"name": "Tom Probe", "geburt": "1985-02-01"}]


def test_keine_namen_aus_saetzen_und_firmen():
    assert auslesen.versicherte("für jede versicherte Person mit Änderungen\nMax Muster", NAMEN) == []
    assert auslesen.versicherte("Fahrerschutz: versicherte Person ist der berechtigte Fahrer", NAMEN) == []
    assert auslesen.versicherte("Versicherte Person Geburtsdatum Tarif\nMax Muster 01.01.1970 ABC", NAMEN) == []
    # Name ohne bekannten Vornamen und ohne Geburtsdatum ist nicht sicher
    assert auslesen.versicherte("Versicherte Person: Tom Probe", NAMEN) == []
    firma = "Versicherungsnehmer: Muster GmbH\nVersicherte Person: Max Muster"
    assert auslesen.versicherungsnehmer(firma, NAMEN) is None
    assert auslesen.versicherungsnehmer("Der Versicherungsnehmer ist verpflichtet\nMax Muster", NAMEN) is None
    assert auslesen.versicherungsnehmer("die Pflichten des Versicherungsnehmers\nMax Muster", NAMEN) is None
    p = auslesen.versicherte("Versicherte Person: Frau Erika Muster-Beispiel, geboren am 05.05.1975", NAMEN)
    assert p == [{"name": "Erika Muster-Beispiel", "person": "person.erika", "geburt": "1975-05-05"}]
    gross = auslesen.versicherte("VERSICHERTE PERSONEN:\nMax Muster, geb. 01.01.1970", NAMEN)
    assert gross[0]["geburt"] == "1970-01-01"
    # Beschriftung hinter dem Namen gehört nicht dazu
    assert auslesen.versicherte("Versicherte Person: Max Muster Beruf: Angestellter", NAMEN)[0]["name"] == "Max Muster"


def test_verschobene_spalten():
    # Direktversicherung: Versicherungsnehmer ist die Firma; im PDF rutscht die Zeile der versicherten Person unter
    # „Versicherungsnehmer:“ und das Etikett „Versicherte Person:“ hängt hinten an der Zeile der Firma
    pdf = ("Renteninformation\nVersicherungsnehmer:\nMax Muster, Musterweg 1, 12345 Musterstadt\n"
           "Muster Maschinenbau GmbH & Co. KG, Werkstr. 1, 12345 MusterstadtVersicherte Person:\n"
           "Guten Tag Herr Muster,\n"
           "Versicherungsnehmer\nVersicherte Person Muster Maschinenbau GmbH & Co. KG\nMax Muster, geb. 15.03.1980\n")
    assert auslesen.versicherungsnehmer(pdf, NAMEN) is None
    assert auslesen.versicherte(pdf, NAMEN) == [{"name": "Max Muster", "person": "person.max", "geburt": "1980-03-15"}]
    # ohne Geburtsdatum zählt ein Name in der Zeile darunter nicht
    assert auslesen.versicherte("Versicherte Person:\nMax Muster, Musterweg 1", NAMEN) == []
    assert auslesen.versicherungsnehmer("Versicherungsnehmer:in\nErika Muster\nGeburtsdatum 05.05.1975", NAMEN) == {
        "name": "Erika Muster", "person": "person.erika", "geburt": "1975-05-05"}


def test_uebersicht_nennt_versicherungsnehmer_fuer_alle():
    b = auslesen.beleg_lesen({"id": 2, "titel": "Versicherungsübersicht", "datum": "2026-12-01", "text": UEBERSICHT},
                             NAMEN)
    assert b["art"] == "uebersicht"
    assert b["vertraege"][0]["versicherungsnehmer"] == {"name": "Erika Muster", "person": "person.erika",
                                                        "geburt": "1975-05-05"}


def _beleg(i, datum, art, fakten, titel="Dokument"):
    return {"quelle": "paperless", "id": i, "titel": titel, "datum": datum, "art": art, "versicherer": "Muster",
            "vertraege": fakten}


def test_vertrag_versicherte_personen():
    nr = "12345678 9X"
    belege = [
        _beleg(1, "2025-11-01", "anpassung", [{
            "nummer": nr, "sparten": ["pflege", "zahnzusatz"], "beitrag": 50.0, "zahlweise": "monatlich",
            "jahresbeitrag": 600.0, "personen": ["person.max", "person.erika"],  # Briefkopf nennt beide
            "versicherte": [{"name": "Max Muster", "person": "person.max", "geburt": "1980-03-15",
                             "tarife": ["PFLEGEplus/30"]},
                            {"name": "Lena Muster", "person": "person.lena", "geburt": "2012-04-03"}],
            "versicherungsnehmer": {"name": "Max Muster", "person": "person.max"}}]),
        # jüngerer Nachtrag nur für Max (nur wessen Beitrag sich ändert) – Lena bleibt mit ihrem Stand
        _beleg(2, "2026-11-01", "anpassung", [{
            "nummer": nr, "sparten": ["pflege", "zahnzusatz"], "beitrag": 55.0, "zahlweise": "monatlich",
            "jahresbeitrag": 660.0, "personen": ["person.max", "person.erika"],
            "versicherte": [{"name": "Max Muster", "person": "person.max",
                             "tarife": ["PFLEGEplus/30", "ZAHN Komfort"]}]}], titel="Nachtrag 2027"),
        _beleg(3, "2026-12-01", "uebersicht", [{
            "nummer": nr, "sparten": ["kranken_zusatz"], "quelle_art": "uebersicht",
            "versicherungsnehmer": {"name": "Erika Muster", "person": "person.erika", "geburt": "1975-05-05"}}]),
    ]
    v = vertraege.zusammenfuehren(belege, {}, HEUTE)["vertraege"][0]
    # versicherte Personen bestimmen die Personen des Vertrags (nicht der Briefkopf)
    assert v["personen"] == ["person.max", "person.lena"]
    max_, lena = v["versicherte"]
    assert max_["geburt"] == "1980-03-15" and max_["alter"] == 46 and max_["stand"] == "2026-11-01"
    assert max_["tarife"] == ["PFLEGEplus/30", "ZAHN Komfort"]
    assert max_["quelle"] == {"dokument": "paperless:2", "titel": "Nachtrag 2027", "datum": "2026-11-01",
                              "art": "anpassung"}
    assert lena["alter"] == 14 and lena["stand"] == "2025-11-01"
    # Versicherungsnehmer aus dem eigenen Dokument geht vor die Übersicht
    assert v["versicherungsnehmer"]["name"] == "Max Muster" and v["versicherungsnehmer"]["stand"] == "2025-11-01"
    assert v["personenbezogen"]
    # an Claude: Name, Alter, Tarife – kein Geburtsdatum
    k = rueckfragen.vertrag_kontext(v)
    assert k["versicherte_personen"][1] == {"name": "Lena Muster", "alter": 14}
    assert k["versicherungsnehmer"] == "Max Muster"


def test_gleiche_person_trotz_lesefehler():
    a = {"name": "Lena Muster", "geburt": "2012-04-03"}
    assert auslesen.gleiche_person(a, {"name": "Lcna Muster", "geburt": "2012-04-03"})
    assert not auslesen.gleiche_person(a, {"name": "Lena Muster", "geburt": "2013-04-03"})
    assert not auslesen.gleiche_person({"person": "person.max"}, {"person": "person.lena"})
    assert vertraege.alter("2012-04-03", "2026-04-02") == 13 and vertraege.alter("2012-04-03", "2026-04-03") == 14
