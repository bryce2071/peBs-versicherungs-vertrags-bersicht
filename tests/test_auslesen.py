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


GIROKONTO = """Musterbank eG
Kontoauszug Nr. 12/2026 Girokonto IBAN DE00 0000 0000 0000 0000 00
Buchungstag Wert Vorgang Betrag
01.12. 01.12. Lastschrift Beispiel Versicherung AG Unfallversicherung Vertrag Nr. 98765432101 -25,00
02.12. 02.12. Gutschrift Gehalt 2.000,00
Alter Kontostand 1.000,00 Neuer Kontostand 2.975,00"""


def test_kontoauszug_der_bank_ist_kein_vertrag():
    titel = "4711_2026_Nr.012_Kontoauszug_vom_2026.12.31.pdf"
    b = auslesen.beleg_lesen({"id": 7, "titel": titel, "datum": "2026-12-31", "text": GIROKONTO}, NAMEN)
    assert b["art"] == "bankauszug" and b["vertraege"] == []
    assert not auslesen.relevant(b, titel, GIROKONTO)
    # Jahreskontoauszug eines Bausparvertrags bleibt ein Vertragsdokument
    bauspar = "Jahreskontoauszug 2025\nBausparvertrag Nr. 1234567801\nGutschrift Sparrate 50,00\nKontostand 1.234,00"
    assert auslesen.dokument_art("Bausparvertrag Jahreskontoauszug", bauspar) == "kontoauszug"


def test_angebot_und_antrag():
    assert auslesen.dokument_art("Muster_12345678_DV_Antragsunterlagen_signed.pdf", "Versicherungsschein folgt") \
        == "angebot"
    assert auslesen.dokument_art("Versicherungsschein zum Antrag vom 01.02.2022", "") == "police"
    # „beantragt“ ist kein Antrag
    assert auslesen.dokument_art("Schreiben", "Wie von Ihnen beantragt, senden wir Ihnen Unterlagen.") == "sonstiges"
    text = ("Ihre nächsten Schritte: 1. Antrag unterschreiben.\nMit diesem Änderungsantrag wird der Beitrag erhöht.\n"
            "Seite 2 unseres Schreibens zur Versicherung Nr. 1.2 345 678.90\nBetriebliche Altersversorgung\n"
            "Tariflicher Monatsbeitrag 30,00 €")
    b = auslesen.beleg_lesen({"id": 8, "titel": "Brief der Versicherung", "datum": "2026-03-01", "text": text}, NAMEN)
    assert b["art"] == "angebot" and b["bestand"]


def test_produkt_passt_zur_sparte():
    assert auslesen._produkt("Ihr BOXflex-Paket\nKfz-Versicherung", ["kfz"]) is None
    assert auslesen._produkt("Ihr BOXflex-Paket\nHausrat", ["hausrat"]) == "BOXflex"
    assert auslesen._produkt("Tarif mobil komfort", ["kfz"]) == "mobil komfort"


def test_schadennummer_ist_keine_vertragsnummer():
    assert auslesen.nummern("Schaden-Nr. 12345678901 vom 01.02.2026") == []
    assert auslesen.nummern("Versicherungs-Nr. 12345678901") == [(0, "12345678901")]


def test_hauptfaelligkeit_jeweils():
    f = auslesen.abschnitt_lesen("Kfz-Versicherung\nHauptfälligkeit: jeweils zum 01.01.\nBeitrag 300,00 EUR jährlich")
    assert f["hauptfaelligkeit"] == "01-01"


def test_nummern_im_titel():
    # zuerst die ganze Nummer, danach Teilstücke (verknüpft wird nur bei genau einem passenden Vertrag)
    assert auslesen.nummern_im_titel("Police 4711000 001 - 2026-11-08 11-44.pdf")[0] == "4711000001"
    assert auslesen.nummern_im_titel("Police_4711000_003.pdf")[0] == "4711000003"
    assert auslesen.nummern_im_titel("Kfz-Police 98765432109-4") == ["98765432109"]
    # Jahreszahl direkt dahinter: die Nummer allein gehört auch dazu
    assert "1234567890" in auslesen.nummern_im_titel("Bauspar 1234567890 2026-03-07 09-36")
    # Datum, Uhrzeit und Zeitstempel sind keine Nummern
    for titel in ("Brief 2026-12-07 09-36", "Brief vom 08.11.2026", "Scan 20261207093600", "Rechnung 12345"):
        assert auslesen.nummern_im_titel(titel) == [], titel


# Auskunft der AXA Lebensversicherung als Scan: Beschriftungen und Beträge stehen getrennt (erfundene Werte)
AUSKUNFT = """AA
Herrn
Max Mustermann
Sehr geehrter Herr Mustermann,
Depot Beispielfonds
AXA
Leistung Hauptvers icherung
abzügl ich:
Lebensversicherung AG
Unverbindl iche Gesamtleistung
CLIP Fondsgebundene Lebensversicherung): 4711000 001
bei einer angenommenen Wertentwicklung von 6,00 % des bei diesem Vertrag hinter
legten
kann sich zum 01.06.2035 folgende mögliche Leistung ergeben :
Darlehen (Sachdarl ehen - Gegenwert in EUR z.Zt.)
Datum :
10.03. 2026
30.000,00 EUR
9.000, 00 EUR
21.000, 00 EUR
Zu dieser Versicherung wurde ein Policendarlehen gewährt, das mit jeder Leistung
vorrangig verrechnet wird.
Seite 2 zum Schre iben vom 10.03.2026
CLIP (Fondsgebundene Lebensvers icherung): 4711000 001
AA
Sehr geehrter Herr Mustermann,
auf Ihre Anfrage geben wir gerne Auskunft.
Leistung bei Rückkauf
Zwischensumme
abzüglich
CLIP (Fondsgebundene Lebensversicherung): 4711000 001
Rückvergütung insgesamt
Zu Ihrer Versicherung ergibt sich derzeit folgendes Anlageergebnis :
100,000 Anteilse inhe iten aus dem Depot Beispielfonds
Auf der Basis des Anlageergebn isses, bewertet mit dem Kurs vom 20.02.2026, ergibt
sich zum 01. 03.2026 folgender Wert :
Darlehen (Sachdarl ehen - Gegenwert in EUR Z.Zt.)
Datum :
10.03.2026
20.000,00 EUR
20.000,00 EUR
6.000,00 EUR
14.000, 00 EUR
000123456
"""


def test_axa_auskunft_rueckkauf_darlehen_prognose():
    b = auslesen.beleg_lesen({"id": 40, "titel": "Scan", "datum": "2026-11-08", "text": AUSKUNFT}, NAMEN)
    assert [f["nummer"] for f in b["vertraege"]] == ["4711000 001"]
    w = b["vertraege"][0]["werte"]
    assert (w["rueckkaufswert"], w["darlehen"], w["auszahlung"], w["stand"]) == (20000.0, 6000.0, 14000.0, "2026-03-01")
    assert w["ablauf_prognose_6"] == 30000.0 and w["ablauf_datum"] == "2035-06-01"


def test_auskunft_ohne_darlehen():
    text = ("auf Ihre Anfrage geben wir gerne Auskunft.\nLeistung bei Rückkauf\nRückvergütung insgesamt\n"
            "CLIP (Fondsgebundene Lebensversicherung) : 4711000 003\nsich zum 01.03. 2026 folgender Wert :\nDatum :\n"
            "10.03. 2026\n12.345, 67 EUR\n12.345,67 EUR\nAA\n")
    f = auslesen.beleg_lesen({"id": 41, "titel": "Scan", "datum": "2026-11-08", "text": text}, NAMEN)["vertraege"][0]
    assert f["nummer"] == "4711000 003" and "darlehen" not in f["werte"]
    assert f["werte"]["rueckkaufswert"] == 12345.67 and f["werte"]["auszahlung"] == 12345.67


def test_angebotenes_darlehen_ist_kein_bestehendes():
    text = ("Darlehensvertrag\nzur Versicherungsnummer: 4711000 001\nvereinbaren ein Policendarlehen in Höhe von "
            "5.000,00 EUR (Darlehenssumme) zu den\nnachstehenden Bedingungen:\nDie Zinsrate beträgt 20,00 EUR")
    f = auslesen.beleg_lesen({"id": 42, "titel": "Darlehen", "datum": "2026-11-04", "text": text}, NAMEN)["vertraege"][0]
    assert "darlehen" not in (f.get("werte") or {})


# Girokonto-Auszug: Kopf je Blatt, Buchungen mit umbrochenem Verwendungszweck (erfundene Werte)
AUSZUG = """erstellt am Blatt von
Kontonummer
Bitte beachten Sie die Hinweise auf der Rückseite oder am Ende des Dokuments
1234567
 1/2026
 1 1530.01.2026 22:58
Kontoauszug
alter Kontostand vom 30.12.2025
Wert Vorgang
 1.000,00 H
02.01. 31.12. Basislastschrift  80,00 S
 Beispielbank AG
 FINANZIERUNGSNR.123 EREF: 1 MREF: 2 CRED: DE1
02.01. 02.01. Basislastschrift  40,00 S
 AXA Lebensversicherung AG
 Vertrag 4711000 001 40,00. EUR BTR. 01/26 EREF: 12345
 6789012/0001 MREF: 200 CRED: DE00
02.01. 02.01. Basislastschrift  15,00 S
 AXA Versicherung Aktiengesellschaft
 Unfallversicherung mit Beitragsrueckzahlung 1234567890
 5 BTR. 01/26 15,00. EUR EREF: 1 MREF: 2
 Übertrag auf Blatt 2 2.000,00 H
erstellt am Blatt von
Kontonummer
Wert Vorgang
02.01. 02.01. Basislastschrift  312,50 S
 AXA Versicherung Aktiengesellschaft
 Kfz-Versicherung 11122233344 XY-AB 123 BTR. 01/26 312,
 50. EUR EREF: 1
02.01. 02.01. Dauerauftragsbelast 25,00 S
 Erika Mustermann
 Sparen
02.01. 02.01. Überweisungsgutschr. 21,44 H
 AXA Versicherung AG
 Erstattung
neuer Kontostand vom 30.01.2026
"""


def test_kontoauszug_abbuchungen_zu_vertraegen():
    titel = "1234567_2026_Nr.001_Kontoauszug_vom_2026.01.31_20260201.pdf"
    b = auslesen.beleg_lesen({"id": "auszug", "titel": titel, "datum": "2026-02-01", "text": AUSZUG}, NAMEN)
    assert b["art"] == "bankauszug" and b["vertraege"] == []
    assert b["zeitraum"] == {"von": "2025-12-30", "bis": "2026-01-30"}
    ab = b["abbuchungen"]
    assert [(a["datum"], a["betrag"]) for a in ab] == [("2026-01-02", 40.0), ("2026-01-02", 15.0),
                                                       ("2026-01-02", 312.5)]
    # umbrochene Nummer wieder zusammen, Referenzen (EREF/MREF) weggelassen
    assert "12345678905" in ab[1]["zweck"] and "EREF" not in ab[0]["zweck"]


def test_konto_aus_titel():
    from custom_components.pebs_versicherungen import konto

    assert konto.konto_aus_titel("1234567_2026_Nr.001_Kontoauszug_vom_2026.01.31_2026.pdf") == "1234567"
    assert konto.konto_aus_titel("BHW Kontoauszug 2025") is None
