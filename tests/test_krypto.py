"""Krypto: Kaufbestätigungen lesen, Haltefrist, FIFO-Verkäufe, Gebühren."""

from custom_components.pebs_versicherungen import krypto

MAIL = ("Ihr Sparplan-Kauf über 100,00 € in BTC ist abgeschlossen.\nReferenzcode\nABCDEF1234\nZahlungsart\n"
        "PayPal - x***@example.com\nDatum und Uhrzeit\n2026/11/21 04:43 CET\nBetrag\n0,0017409 BTC\nKurs\n"
        "@ 55.235,8 € / BTC\nZwischensumme\n96,16 €\nCoinbase-Gebühr&nbsp;Gebühr\n3,84 €\nTotal\n100,00 €")


def test_kaufmail():
    p = krypto.kaufmail_lesen("Ihr Sparplan-Kauf über 100,00 € in BTC ist abgeschlossen.", MAIL, "2026-11-21T16:43:58+01:00")
    assert p["menge"] == 0.0017409 and p["gesamt_eur"] == 100.0 and p["gebuehr_eur"] == 3.84
    assert p["referenz"] == "ABCDEF1234" and p["zahlungsart"] == "PayPal" and p["sparplan"]


def test_haltefrist():
    assert krypto.steuerfrei_ab("2025-12-20") == "2026-12-21"
    assert krypto.steuerfrei_ab("2024-02-29") == "2025-03-01"


def test_fifo_und_freigrenze():
    kaeufe = [{"art": "kauf", "menge": 0.002, "gesamt_eur": 200.0, "gebuehr_eur": 8.0, "zeit": "2025-01-10"},
              {"art": "verkauf", "menge": 0.001, "gesamt_eur": 150.0, "zeit": "2025-06-01"}]
    e = krypto.auswerten(kaeufe, 0.001, 50000.0, "2026-06-01")
    v = e["verkaeufe"][0]
    assert v["kosten_eur"] == 100.0 and v["gewinn_pflichtig_eur"] == 50.0
    assert not e["veraeusserung_je_jahr"]["2025"]["steuerpflichtig"]
    assert e["posten"][0]["steuerfrei"]  # Rest nach mehr als einem Jahr


def test_gebuehrenvergleich_und_verlust():
    kaeufe = [{"art": "kauf", "menge": 0.001, "gesamt_eur": 100.0, "gebuehr_eur": 3.84, "zeit": "2026-11-21"}]
    e = krypto.auswerten(kaeufe, 0.001, 60000.0, "2026-12-05", {"betrag_eur": 100, "rhythmus": "monatlich"})
    assert e["gebuehren_vergleich"]["ersparnis_eur"] == round(1200 * (0.0384 - 0.006), 2)
    assert e["steuer_verkauf_heute"]["lage"] == "verlust"
