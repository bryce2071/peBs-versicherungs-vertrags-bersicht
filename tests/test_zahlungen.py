"""Zahlungen je Vertrag: seit wann keine Zahlung mehr kam – und was daraus folgt (nur erfundene Beispiele)."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import pruefung, rueckfragen, vertraege

STAND = "2026-11-30"  # Ende der Kontoauszüge (HEUTE ist der 05.12.2026)


def _beleg(i, datum, art, fakten, versicherer="Musterschutz"):
    return {"quelle": "paperless", "id": i, "titel": f"Dokument {i}", "datum": datum, "art": art,
            "versicherer": versicherer, "vertraege": fakten}


def _fakt(nummer, sparte="haftpflicht", beitrag=10.0, zahlweise="monatlich", beginn="2015-01-01", **mehr):
    return {"nummer": nummer, "sparten": [sparte], "beitrag": beitrag, "zahlweise": zahlweise, "beginn": beginn,
            "versicherer": mehr.pop("versicherer", "Musterschutz"), **mehr}


def _auszug(*abbuchungen, von="2022-06-01", bis=STAND, empfaenger="Musterschutz Versicherung AG"):
    return {"zeitraum": {"von": von, "bis": bis}, "konto": "1234567",
            "abbuchungen": [{"datum": d, "betrag": b, "empfaenger": empfaenger, "zweck": z} for d, b, z in abbuchungen]}


def _monatlich(nummer, von, bis, betrag=10.0):
    """Abbuchungen am Ersten jedes Monats von ``von`` bis ``bis`` (je einschließlich, „JJJJ-MM“)."""
    aus, j, m = [], int(von[:4]), int(von[5:7])
    while f"{j:04d}-{m:02d}" <= bis:
        aus.append((f"{j:04d}-{m:02d}-01", betrag, f"Beitrag {nummer} BTR. {m:02d}/{j % 100:02d}"))
        j, m = (j + 1, 1) if m == 12 else (j, m + 1)
    return aus


def _v(erg, nummer):
    return next(v for v in erg["vertraege"] if v["nummer"] == nummer)


def _befunde(erg, antworten=None):
    return pruefung.pruefen(erg["vertraege"], {}, None, None, antworten or {}, HEUTE)["befunde"]


def test_bezahlt_wie_erwartet_laeuft():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*_monatlich("11100022233", "2024-01", "2026-11"))])
    v = _v(erg, "11100022233")
    z = v["zahlung"]
    assert z["urteil"] == "laeuft" and z["letzte"] == "2026-11-01" and z["naechste"] == "2026-12-01"
    assert z["anzahl"] == 35 and z["bezahlt_bis"] == "2026-11-30" and v["status"] == "aktiv"
    assert "Zuletzt bezahlt am 01.11.2026 (10,00 €), monatlich" in z["text"]
    assert not [b for b in _befunde(erg) if b["regel"] == "zahlung"]


def test_lange_keine_zahlung_gilt_als_beendet_laeuft_noch_und_eigene_angabe():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    auszuege = [_auszug(*_monatlich("11100022233", "2025-01", "2026-07"))]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege)
    v = _v(erg, "11100022233")
    z = v["zahlung"]
    # bezahlt bis 31.07., seither vier Termine ohne Zahlung und mehr als 90 Tage → beendet
    assert z["urteil"] == "vermutlich_beendet" and z["sicher"] and z["verpasst"] == 4
    assert z["faellig"][0] == "2026-08-01" and z["luecke_tage"] == 122
    assert v["status"] == "beendet" and z["status_auto"] == "beendet" and v["jahresbeitrag_laufend"] == 0.0
    assert "Fällig gewesen um den 01.08.2026 und 3 weitere Termine" in z["text"]
    assert "zählt deshalb als beendet" in z["text"]
    assert v["hinweis_status"].startswith("Laut Konto vermutlich abgelaufen: seit 01.07.2026 keine Zahlung")
    befund = next(b for b in _befunde(erg) if b["regel"] == "zahlung")
    assert befund["id"] == f"zahlung:{v['id']}:2026-07-01" == z["befund"] and befund["offen"]
    assert befund["titel"].endswith("vermutlich abgelaufen – letzte Zahlung am 01.07.2026")
    assert befund["aktionen"] == {"laeuft": True, "beendet": {"ende": "2026-07-31"}}
    # „Läuft noch“: Status bleibt, der Befund gilt als beantwortet
    antworten = {befund["id"]: {"art": "gewollt", "notiz": "Läuft noch"}}
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege, antworten)
    v = _v(erg, "11100022233")
    assert v["status"] == "aktiv" and v["zahlung"]["laeuft_bestaetigt"] and "„Läuft noch“" in v["zahlung"]["text"]
    assert not next(b for b in _befunde(erg, antworten) if b["regel"] == "zahlung")["offen"]
    # eigene Angabe geht vor: kein Befund mehr
    erg = vertraege.zusammenfuehren(belege, {"vertraege": {v["id"]: {"status": "aktiv"}}}, HEUTE, auszuege)
    assert _v(erg, "11100022233")["status"] == "aktiv"
    assert not [b for b in _befunde(erg) if b["regel"] == "zahlung"]


def test_ein_monat_fehlt_nur_ausgeblieben_mit_hoher_schwere_bei_haftpflicht():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*_monatlich("11100022233", "2025-01", "2026-10"))])
    v = _v(erg, "11100022233")
    assert v["zahlung"]["urteil"] == "ausgeblieben" and v["status"] == "aktiv"
    befund = next(b for b in _befunde(erg) if b["regel"] == "zahlung")
    assert befund["schwere"] == "hoch" and befund["titel"].endswith("Zahlung fehlt seit 01.11.2026")
    assert "Ohne Beitrag kann der Schutz entfallen" in befund["text"]


def test_neueres_dokument_nennt_den_vertrag_noch():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")]),
              _beleg(2, "2026-11-15", "uebersicht", [_fakt("11100022233", quelle_art="uebersicht")])]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*_monatlich("11100022233", "2025-01", "2026-07"))])
    v = _v(erg, "11100022233")
    assert v["zahlung"]["urteil"] == "ausgeblieben" and v["status"] == "aktiv"
    assert "noch im Dokument „Übersicht des Versicherers“ vom 15.11.2026" in v["zahlung"]["text"]


def test_neue_nummer_bisher_alte_nummer():
    belege = [_beleg(1, "2024-05-01", "uebersicht", [_fakt("22233344455", "kranken_zusatz", 20.0, "jährlich",
                                                            "2011-09-10", quelle_art="uebersicht")]),
              _beleg(2, "2026-12-01", "uebersicht", [_fakt("33344455566", "kranken_zusatz", 21.0, "jährlich",
                                                            "2011-09-10", quelle_art="uebersicht")])]
    auszug = _auszug(("2023-10-02", 20.0, "Krankenvers. 22233344455 BTR. 10/23"),
                     ("2024-10-01", 20.0, "Krankenvers. 22233344455 BTR. 10/24"),
                     ("2025-10-01", 20.0, "Krankenvers. 22233344455 BTR. 10/25"),
                     ("2026-10-01", 21.0, "Krankenvers. 33344455566 (bisher:022233344455) BTR. 10/26"))
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [auszug])
    alt, neu = _v(erg, "22233344455"), _v(erg, "33344455566")
    # die Buchung mit beiden Nummern gehört dem neuen Vertrag
    assert neu["abbuchungen"] == [{"datum": "2026-10-01", "betrag": 21.0}] and len(alt["abbuchungen"]) == 3
    assert neu["zahlung"]["urteil"] == "laeuft" and neu["zahlung"]["naechste"] == "2027-10-01"
    z = alt["zahlung"]
    assert z["urteil"] == "vermutlich_beendet" and z["sicher"] and alt["status"] == "beendet"
    assert z["status_vorher"] == "unklar" and {i["art"] for i in z["indizien"]} == {"nachfolger", "uebersicht"}
    assert "Weiter bezahlt wird „Krankenzusatz · …566“ (zuletzt am 01.10.2026)" in z["text"]
    assert alt["hinweis_status"].startswith("Nicht in der Übersicht von Musterschutz vom 01.12.2026 – vermutlich")
    assert "Laut Konto umgestellt: Weiter bezahlt wird „Krankenzusatz · …566“" in alt["hinweis_status"]
    assert "läuft also unter der neuen Nummer weiter" in z["text"]
    befunde = _befunde(erg)
    assert not [b for b in befunde if b["regel"] == "daten_status"]
    assert next(b for b in befunde if b["regel"] == "zahlung")["titel"] == (
        "Krankenzusatz · …455: umgestellt – weiter bezahlt wird „Krankenzusatz · …566“, dieser zuletzt am 01.10.2025")


def test_nie_bezahlt_und_lange_kein_dokument_ist_unklar():
    bauspar = {"nummer": "55566677788", "sparten": ["bausparen"], "versicherer": "Beispiel Bausparkasse"}
    belege = [_beleg(1, "2023-01-02", "kontoauszug", [bauspar], "Beispiel Bausparkasse"),
              _beleg(2, "2024-02-04", "kontoauszug", [bauspar], "Beispiel Bausparkasse"),
              _beleg(3, "2025-03-01", "police", [_fakt("11100022233")])]
    auszuege = [_auszug(*_monatlich("11100022233", "2022-06", "2026-11"))]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege)
    v = _v(erg, "55566677788")
    z = v["zahlung"]
    assert z["urteil"] == "vermutlich_beendet" and not z["sicher"] and v["status"] == "unklar"
    assert "In den Kontoauszügen vom 01.06.2022 bis 30.11.2026 keine Zahlung" in z["text"]
    assert "Das letzte Dokument dazu ist vom 04.02.2024." in z["text"] and "steht er auf „unklar“" in z["text"]
    assert v["hinweis_status"].startswith("Vermutlich beendet: in den Kontoauszügen nie bezahlt, das letzte Dokument "
                                          "ist vom 04.02.2024.")
    befunde = [b for b in _befunde(erg) if v["id"] in b["vertraege"]]
    assert [b["regel"] for b in befunde if b["regel"] in ("zahlung", "daten_status")] == ["zahlung"]
    assert befunde[0]["titel"].endswith("vermutlich beendet – keine Zahlung, kein neues Dokument")
    assert befunde[0]["aktionen"]["beendet"] == {"ende": None}
    # ein neueres Dokument: nur der Hinweis „keine Zahlung gefunden“, der Status bleibt
    belege.append(_beleg(4, "2026-02-01", "kontoauszug", [bauspar], "Beispiel Bausparkasse"))
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege)
    v = _v(erg, "55566677788")
    assert v["zahlung"]["urteil"] == "nicht_gefunden" and v["status"] == "aktiv"
    assert next(b for b in _befunde(erg) if b["regel"] == "zahlung" and v["id"] in b["vertraege"])["schwere"] == "info"


def test_arbeitgeber_und_zu_kurze_auszuege():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("44455566677", "bav", 100.0)]),
              _beleg(2, "2025-03-01", "police", [_fakt("11100022233", zahlweise="jährlich")])]
    # (ein Auszug zählt nur mit Abbuchungen – hier eine zu einem anderen Vertrag)
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(("2026-07-01", 5.0, "Beitrag 99900011122"),
                                                                von="2026-06-01")])
    assert _v(erg, "44455566677")["zahlung"]["urteil"] == "nicht_erwartet"
    assert "Arbeitgeber" in _v(erg, "44455566677")["zahlung"]["text"]
    # ein halbes Jahr Auszüge reicht für einen jährlichen Vertrag nicht
    assert _v(erg, "11100022233")["zahlung"]["urteil"] == "offen"
    assert not [b for b in _befunde(erg) if b["regel"] == "zahlung"]


def test_luecke_in_den_auszuegen_zaehlt_nicht_als_ausgeblieben():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    auszuege = [_auszug(*_monatlich("11100022233", "2025-01", "2026-06"), bis="2026-06-30"),
                _auszug(von="2026-11-10")]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege)
    z = _v(erg, "11100022233")["zahlung"]
    assert z["urteil"] == "offen" and "Lücke um den 01.07.2026" in z["text"]


def test_ohne_nummer_ueber_versicherer_und_betrag():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("77788899900", beitrag=12.34)])]
    auszug = _auszug(("2026-10-01", 12.34, "Beitrag Oktober"), ("2026-11-02", 12.34, "Beitrag November"),
                     ("2026-11-03", 12.34, "Vertrag 12345678901 Beitrag"))  # andere Nummer → anderer Vertrag
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [auszug])
    v = _v(erg, "77788899900")
    assert [a["datum"] for a in v["abbuchungen"]] == ["2026-10-01", "2026-11-02"]
    assert {a.get("wie") for a in v["abbuchungen"]} == {"betrag"} and erg["konto"]["ueber_betrag"] == 2
    assert "Ohne Vertragsnummer in der Buchung erkannt" in v["zahlung"]["text"]
    # zwei Verträge mit demselben Beitrag: keine Zuordnung
    belege.append(_beleg(2, "2025-03-01", "police", [_fakt("77788899911", "hausrat", beitrag=12.34)]))
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [auszug])
    assert not _v(erg, "77788899900").get("abbuchungen")


def test_beitragsfrei_aber_weiter_bezahlt():
    belege = [_beleg(1, "2020-03-01", "police", [_fakt("66677788899", "kapitalleben", 50.0)]),
              _beleg(2, "2025-06-15", "renteninfo", [_fakt("66677788899", "kapitalleben", 0.0, status="beitragsfrei")])]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*_monatlich("66677788899", "2025-01", "2025-09", 50.0))])
    v = _v(erg, "66677788899")
    assert v["status"] == "beitragsfrei" and v["zahlung"]["urteil"] == "weiter_bezahlt" and v["zahlung"]["danach"] == 3
    befund = next(b for b in _befunde(erg) if b["regel"] == "zahlung")
    assert befund["titel"].endswith("als beitragsfrei geführt, aber noch bezahlt") and befund["aktionen"] == {}
    assert "laut Dokument vom 15.06.2025" in befund["text"] and "zusammen 150,00 €" in befund["text"]


def test_kuendigung_reicht_fuer_beendet_und_claude_bekommt_die_zahlungen():
    belege = [_beleg(1, "2024-03-01", "police", [_fakt("88899900011", zahlweise="jährlich", beitrag=80.0)]),
              _beleg(2, "2025-08-20", "kuendigung", [_fakt("88899900011", zahlweise="jährlich", beitrag=80.0)])]
    auszug = _auszug(("2024-10-01", 80.0, "Beitrag 88899900011"), ("2025-10-01", 80.0, "Beitrag 88899900011"))
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [auszug])
    v = _v(erg, "88899900011")
    assert v["zahlung"]["urteil"] == "vermutlich_beendet" and v["zahlung"]["sicher"] and v["status"] == "beendet"
    assert "Es gibt eine Kündigung vom 20.08.2025." in v["zahlung"]["text"]
    k = rueckfragen.vertrag_kontext(v)
    assert k["zahlung"]["urteil"] == "vermutlich_beendet" and k["zahlung"]["letzte"] == "2025-10-01"
    assert rueckfragen.vertrag_kurz(v)["zahlung"] == "seit 01.10.2025 keine Zahlung (vermutlich_beendet)"


def test_direkt_nach_dem_neustart_noch_nicht_beurteilen():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    auszuege = [_auszug(*_monatlich("11100022233", "2025-01", "2026-07"))]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege, zahlungen_pruefen=False)
    v = _v(erg, "11100022233")
    assert "zahlung" not in v and v["status"] == "aktiv" and len(v["abbuchungen"]) == 19
    assert not [b for b in _befunde(erg) if b["regel"] == "zahlung"]


def test_bezahlt_aber_kein_vertrag():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("11100022233")])]
    fremd = [(d, 51.0, f"SEPA-BASISLASTSCHRIFT SVWZ+ OTHR sonstige Zahlung RV 00987654321 51,00. EUR Btr. {d[5:7]}/{d[2:4]} "
                       "EREF+ 123456789012/0001 MREF+ 99988877766 CRED+ DE00ZZZ00000000000")
             for d, _, _ in _monatlich("x", "2025-01", "2026-11")]
    alt = [("2023-03-01", 30.0, "Unfall-Versicherung 44433322211 BTR. 03/23")]  # vorbei – keine Meldung
    jaehrlich = [("2025-06-02", 123.0, "Unfall-Versicherung 55544433322 BTR. 06/25"),
                 ("2026-06-01", 123.0, "Unfall-Versicherung 55544433322 BTR. 06/26")]
    ohne_nummer = [(d, 7.5, "Beitrag Schutzbrief") for d in ("2026-09-15", "2026-10-15", "2026-11-16")]
    umbuchung = {"datum": "2026-11-20", "betrag": 99.0, "empfaenger": "Musterschutz", "zweck": "Vertrag 1231231231",
                 "umbuchung": True}
    krypto = {"datum": "2026-11-21", "betrag": 25.0, "empfaenger": "Coinbase Versicherung", "zweck": "Sparplan 4564564564"}
    sparen = {"datum": "2026-11-22", "betrag": 50.0, "empfaenger": "Fondsbank", "zweck": "Sparplan 7897897897",
              "versicherung": False}
    auszug = _auszug(*_monatlich("11100022233", "2025-01", "2026-11"), *fremd, *alt, *jaehrlich, *ohne_nummer)
    auszug["abbuchungen"] += [umbuchung, krypto, sparen]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [auszug])
    reihen = {r["schluessel"]: r for r in erg["konto"]["ohne_vertrag"]}
    assert set(reihen) == {"987654321", "55544433322", "musterschutz-versicherung-ag|7.50"}
    rv = reihen["987654321"]
    assert rv["nummer"] == "00987654321" and rv["anzahl"] == 23 and rv["zyklus_name"] == "monatlich"
    assert rv["zweck"] == "RV 00987654321 51,00. EUR Btr. 11/26" and rv["art"] == "Rentenversicherung"
    assert rv["jahr"] == 612.0 and rv["anbieter"] == "Musterschutz Versicherung AG" and len(rv["zahlungen"]) == 6
    assert reihen["55544433322"]["zyklus_name"] == "jährlich" and reihen["55544433322"]["art"] == "Unfallversicherung"
    befunde = {b["id"]: b for b in pruefung.pruefen(erg["vertraege"], {}, None, None, {}, HEUTE,
                                                    konto=erg["konto"])["befunde"] if b["regel"] == "ohne_vertrag"}
    b = befunde["ohne_vertrag:987654321"]
    assert b["titel"] == "Bezahlt, aber kein Vertrag: Musterschutz Versicherung AG Nr. …4321 – 51,00 € monatlich"
    assert b["schwere"] == "mittel" and b["vertraege"] == [] and b["betrag_jahr"] == 612.0
    assert "Seit 01.01.2025 23 Zahlungen an Musterschutz Versicherung AG, zuletzt am 01.11.2026 (51,00 €)" in b["text"]
    assert "vermutlich: Rentenversicherung" in b["text"] and "EREF" not in b["text"]
    assert b["aktionen"] == {"hochladen": {"nummer": "00987654321", "anbieter": "Musterschutz Versicherung AG"}}
    # „Nicht aufnehmen“ beantwortet den Befund
    antw = {"ohne_vertrag:987654321": {"art": "gewollt"}}
    befunde = pruefung.pruefen(erg["vertraege"], {}, None, None, antw, HEUTE, konto=erg["konto"])["befunde"]
    assert not next(b for b in befunde if b["id"] == "ohne_vertrag:987654321")["offen"]


def test_kein_hinweis_wenn_der_vertrag_bekannt_ist():
    belege = [_beleg(1, "2025-03-01", "police", [_fakt("00987654321", "rente", 51.0)])]
    fremd = [(d, 51.0, "RV 00987654321 Btr.") for d, _, _ in _monatlich("x", "2025-01", "2026-11")]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*fremd)])
    assert erg["konto"]["ohne_vertrag"] == [] and _v(erg, "00987654321")["zahlung"]["urteil"] == "laeuft"
    # direkt nach dem Neustart: noch keine Liste
    assert "ohne_vertrag" not in vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug(*fremd)],
                                                           zahlungen_pruefen=False)["konto"]
