"""Auslesen von Dokumenttexten (erfundene Beispiele, keine echten Daten)."""

from conftest import NAMEN

from custom_components.pebs_versicherungen import auslesen

UEBERSICHT = """Meine Versicherungen
Versicherungsübersicht
Aktive Versicherungen
Krankenversicherung
Versicherungsnummer
12345678X
Versicherungsbeginn
01.09.2011
Vertragsablauf
Beitrag
50,10 Euro
Zahlungsweise
Monatlich
Fälligkeit
Einzug zum 1. des Monats
Kfz-Versicherung / XY-AB 123
Kfz-Haftpflichtversicherung | Vollkasko
Versicherungsnummer
11122233344
Versicherungsbeginn
20.03.2019
Vertragsablauf
Beitrag
300,00 Euro
Zahlungsweise
Halbjährlich
Fälligkeit
Einzug zum 1. des Monats
Archivierte Versicherungen
Rund ums Haus
Wohngebäudeversicherung | Hausratversicherung
Versicherungsnummer
99988877766
Versicherungsbeginn
Vertragsablauf
Beitrag
0,00 Euro
"""


def test_uebersicht_axa():
    b = auslesen.beleg_lesen({"id": 1, "titel": "My AXA Versicherungsübersicht", "datum": "2026-12-01",
                              "text": "AXA\n" + UEBERSICHT}, NAMEN)
    assert b["art"] == "uebersicht"
    nr = {f["nummer"]: f for f in b["vertraege"]}
    assert set(nr) == {"12345678X", "11122233344", "99988877766"}
    assert nr["12345678X"]["jahresbeitrag"] == 601.2
    kfz = nr["11122233344"]
    assert kfz["objekt"] == "XY-AB 123" and kfz["zahlweise"] == "halbjährlich" and kfz["jahresbeitrag"] == 600.0
    assert kfz["umfang"] == ["Kfz-Haftpflichtversicherung", "Vollkasko"]
    assert nr["99988877766"]["status"] == "beendet"


def test_beitragserhoehung_mit_sonderkuendigung():
    text = ("AXA Versicherung AG\nBeitragsrechnung zum 28.08.2026\nKfz-Versicherung Nr. 55566677788\n"
            "Amtliches Kennzeichen XY-AB 123\nIhr neuer Jahresbeitrag (Gesamtbeitrag inkl. 19% Versicherungsteuer) 456,78\n"
            "gilt ab dem 28.08.2026. Sie haben ein Sonderkündigungsrecht, da der Beitrag über dem Vergleichsbeitrag von "
            "400,00 EUR liegt.")
    b = auslesen.beleg_lesen({"id": 2, "titel": "Beitragsrechnung", "datum": "2026-06-01", "text": text}, NAMEN)
    f = b["vertraege"][0]
    assert f["nummer"] == "55566677788"
    assert f["jahresbeitrag"] == 456.78 and f["gueltig_ab"] == "2026-08-28"
    assert f["sonderkuendigung"]["vergleichsbeitrag"] == 400.0


def test_geschwister_nummern_bleiben_getrennt():
    text = ("Lebensversicherung AG\nVersicherungsschein Nr.: 4711000 001\nVersicherte Person: Max Muster\n"
            "Fondsgebundene Lebensversicherung\nLeistung bei Rückkauf zum 01.01.2024 25.000,00 EUR\n"
            "Leistungsübersicht der Fondsgebundenen Lebensversicherung Nr.: 4711000 003\nVersicherte Person: Max Muster\n"
            "Leistung bei Rückkauf zum 01.01.2024 20.000,00 EUR\nDie Versicherung ist beitragsfrei.")
    b = auslesen.beleg_lesen({"id": 3, "titel": "Standmitteilung", "datum": "2024-01-01", "text": text}, NAMEN)
    werte = sorted(f["werte"]["rueckkaufswert"] for f in b["vertraege"])
    assert werte == [20000.0, 25000.0]
    assert {f["nummer"] for f in b["vertraege"]} == {"4711000 001", "4711000 003"}


def test_ocr_varianten():
    assert auslesen._aehnlich("56007654321", "68007654321")  # 5↔6, 6↔8: typische Verwechslung
    assert not auslesen._aehnlich("12340389023", "12340288023")  # 3↔2: zwei echte Verträge
    assert auslesen.geschwister("4711000 001", "4711000 003")


def test_beginn_nicht_aus_kleingedrucktem():
    text = ("BHW Bausparkasse\nBausparvertrag Nr. 1234567890\nKontostand per 31.12.2025 107,07\n"
            "Ausnahmen: Für Verträge mit Vertragsbeginn bis 31.12.2008 wird die WoP angefordert.")
    f = auslesen.beleg_lesen({"id": 4, "titel": "Kontoauszug", "datum": "2025-12-31", "text": text}, NAMEN)["vertraege"][0]
    assert "beginn" not in f
    assert f["werte"]["guthaben"] == 107.07


def test_renteninformation():
    text = ("Deutsche Rentenversicherung\nRenteninformation\nWären Sie heute voll erwerbsgemindert, bekämen Sie von uns "
            "eine monatliche Rente von: 1.700,00 EUR\nHöhe Ihrer künftigen Regelaltersrente\nIhre bislang erreichte "
            "Rentenanwartschaft entspräche einer monatlichen Rente von: 1.400,00 EUR\nSollten bis zum Rentenbeginn Beiträge "
            "wie im Durchschnitt der letzten fünf Kalenderjahre gezahlt werden, bekämen Sie ohne Berücksichtigung von "
            "Rentenanpassungen von uns eine monatliche Rente von: 2.000,00 EUR\nMax Muster")
    dok = {"id": 5, "titel": "Renteninformation", "datum": "2024-09-20", "text": text}
    f = auslesen.beleg_lesen(dok, NAMEN)["vertraege"][0]
    assert f["werte"]["drv_erwerbsminderung"] == 1700.0
    assert f["werte"]["drv_anwartschaft"] == 1400.0
    assert f["werte"]["drv_hochrechnung"] == 2000.0


def test_nicht_relevant():
    b = auslesen.beleg_lesen({"id": 6, "titel": "Lohnabrechnung Mai", "datum": "2026-05-31",
                              "text": "Lohnabrechnung\nKrankenversicherung 300,00\nRentenversicherung 400,00"}, NAMEN)
    assert not auslesen.relevant(b, "Lohnabrechnung Mai", "Lohnabrechnung")
