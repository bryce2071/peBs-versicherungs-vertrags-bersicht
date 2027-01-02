"""Finanzguru-Export als Kontoquelle: Zuordnung zu Verträgen, doppelte Abbuchungen, Krypto (erfundene Daten)."""

from test_finanzguru import xlsx, z

from custom_components.pebs_versicherungen import auslesen, finanzguru, konto, krypto


def _vertrag(vid, nummer):
    return {"id": vid, "nummer": nummer, "status": "aktiv", "quelle": "dokumente", "sparten": ["kranken_zusatz"]}


def test_pdf_und_export_doppelt_nur_einmal():
    v = [_vertrag("v1", "9988776655")]
    pdf = {"zeitraum": {"von": "2026-01-01", "bis": "2026-01-31"}, "konto": "1234567",
           "abbuchungen": [{"datum": "2026-01-02", "betrag": 45.1, "empfaenger": "Musterversicherung AG",
                            "zweck": "Krankenvers. 9988776655 BTR. 01/26"}]}
    export = {"zeitraum": {"von": "2025-06-01", "bis": "2026-03-05"}, "konto": "Musterbank Giro", "quelle": "finanzguru",
              "abbuchungen": [{"datum": d, "betrag": 45.1, "empfaenger": "Musterversicherung AG",
                               "zweck": f"Krankenvers. 9988776655 BTR. {d[5:7]}/26"}
                              for d in ("2026-01-05", "2026-02-02", "2026-03-02")]}
    erg = konto.zuordnen(v, [pdf, export])
    assert [a["datum"] for a in v[0]["abbuchungen"]] == ["2026-01-02", "2026-02-02", "2026-03-02"]
    assert erg["zugeordnet"] == 3 and erg["bis"] == "2026-03-05"


def test_vertragszahlung_erkennen():
    assert auslesen.ist_vertragszahlung("Musterversicherung AG", "Beitrag 123456789")
    assert auslesen.ist_vertragszahlung("Bausparkasse Muster", "Sparrate 4711")
    assert not auslesen.ist_vertragszahlung("Versandhaus", "Rechnung 9876543")


def _zahlung(datum, betrag=100.0):
    return {"datum": datum, "betrag_eur": betrag, "art": "kauf", "anbieter": "Coinbase"}


def test_sparplan_aus_konto():
    z = [_zahlung(d) for d in ("2026-08-21", "2026-09-21", "2026-10-21", "2026-11-21")] + [_zahlung("2026-02-02", 300.0)]
    z.sort(key=lambda x: x["datum"])
    assert krypto.sparplan_aus_zahlungen(z, "2026-12-07") == {"betrag_eur": 100.0, "rhythmus": "monatlich",
                                                              "quelle": "konto", "anbieter": "Coinbase"}
    assert krypto.sparplan_aus_zahlungen(z, "2027-03-01") is None  # schon lange keine Rate mehr
    assert krypto.sparplan_aus_zahlungen(z[:2], "2026-12-07") is None


def test_kaeufe_ohne_bestaetigung():
    kaeufe = [{"zeit": "2026-02-02T10:00:00", "art": "kauf", "gesamt_eur": 300.0, "menge": 0.004},
              {"zeit": "2026-10-21T08:00:00", "art": "kauf", "gesamt_eur": 100.0, "menge": 0.0013}]
    zahlungen = [_zahlung("2026-02-02", 300.0), _zahlung("2026-02-02", 200.0), _zahlung("2026-10-23")]
    assert krypto.ohne_bestaetigung(kaeufe, zahlungen) == [_zahlung("2026-02-02", 200.0)]


def test_unlesbare_zeile_wird_gezaehlt():
    """Grundregel ab 1.45.0: nie still weglassen – die Zahl geht an die Karte."""
    zeile = z("2026-05-04", 12.5, "Muster GmbH")
    kaputt = list(zeile)
    kaputt[3] = "##"
    erg = finanzguru.lesen(xlsx([zeile, kaputt]))
    assert len(erg["buchungen"]) == 1 and erg["nicht_uebernommen"] == 1
    assert "Betrag nicht lesbar" in erg["probleme"][0]["gruende"][0]
