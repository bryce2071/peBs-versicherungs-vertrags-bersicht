"""Zusammenführen von Belegen zu Verträgen mit Preisverlauf, Status und eigenen Angaben."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import pruefung, vertraege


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


def _kfz(i, nummer, beginn, datum, hf="01-01"):
    return _beleg(i, datum, "police", [{"nummer": nummer, "sparten": ["kfz"], "objekt": "XY-AB 123", "beitrag": 400.0,
                                        "zahlweise": "jährlich", "beginn": beginn, "hauptfaelligkeit": hf,
                                        "versicherer": "AXA"}])


def _auszug(von, bis, *abbuchungen, konto="1234567"):
    return {"zeitraum": {"von": von, "bis": bis}, "konto": konto,
            "abbuchungen": [{"datum": d, "betrag": b, "empfaenger": "AXA Versicherung AG", "zweck": z}
                            for d, b, z in abbuchungen]}


def test_doppelter_vertrag_laut_kontoauszug_beendet():
    belege = [_kfz(50, "99988877766", "2010-01-01", "2023-11-20"), _kfz(51, "11122233344", "2024-01-01", "2025-11-20")]
    auszuege = [_auszug("2025-11-30", "2025-12-31"),
                _auszug("2025-12-31", "2026-01-31", ("2026-01-02", 400.0, "Kfz-Versicherung 111222 33344 BTR. 01/26")),
                _auszug("2026-01-31", "2026-02-28")]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, auszuege)
    alt = next(v for v in erg["vertraege"] if v["nummer"] == "99988877766")
    neu = next(v for v in erg["vertraege"] if v["nummer"] == "11122233344")
    assert neu["abbuchungen"] == [{"datum": "2026-01-02", "betrag": 400.0}]
    assert alt["status"] == "beendet" and alt["jahresbeitrag_laufend"] == 0.0 and alt["nachfolger"] == neu["id"]
    assert "nicht mehr abgebucht" in alt["hinweis_status"] and "01.01.2026" in alt["hinweis_status"]
    assert erg["konto"]["zugeordnet"] == 1 and erg["konto"]["bis"] == "2026-02-28"
    # der Befund „Zwei Kfz-Verträge“ ist damit erledigt
    assert not [b for b in pruefung.pruefen(erg["vertraege"], {}, None, None, {}, HEUTE)["befunde"]
                if b["regel"] == "doppelt_kfz"]


def test_doppelter_vertrag_auszuege_reichen_nicht_oder_beide_abgebucht():
    belege = [_kfz(50, "99988877766", "2010-01-01", "2023-11-20"), _kfz(51, "11122233344", "2024-01-01", "2025-11-20")]
    neu_ab = ("2026-01-02", 400.0, "Kfz-Versicherung 11122233344")
    # nur der Januar: Fälligkeit 01.01. liegt am Rand, ein Jahr später ist nicht abgedeckt → offen
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug("2025-12-31", "2026-01-31", neu_ab)])
    alt = next(v for v in erg["vertraege"] if v["nummer"] == "99988877766")
    assert alt["status"] == "aktiv" and "zeigt sich erst" in alt["abbuchung_hinweis"]
    # beide abgebucht → bleibt doppelt, der Befund nennt es
    beide = [_auszug("2025-11-30", "2026-02-28", neu_ab, ("2026-01-03", 380.0, "Kfz-Versicherung 99988877766"))]
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, beide)
    alt = next(v for v in erg["vertraege"] if v["nummer"] == "99988877766")
    assert alt["status"] == "aktiv"
    befund = next(b for b in pruefung.pruefen(erg["vertraege"], {}, None, None, {}, HEUTE)["befunde"]
                  if b["regel"] == "doppelt_kfz")
    assert "werden beide abgebucht" in befund["text"]
    # eigene Angabe geht vor
    auszuege = [_auszug("2025-11-30", "2026-02-28", neu_ab)]
    vid = vertraege.vertrag_id("nr:99988877766")
    erg = vertraege.zusammenfuehren(belege, {"vertraege": {vid: {"status": "aktiv"}}}, HEUTE, auszuege)
    assert next(v for v in erg["vertraege"] if v["id"] == vid)["status"] == "aktiv"


def test_auszuege_anderer_konten_zaehlen_nicht_und_nur_alter_abgebucht():
    belege = [_kfz(50, "99988877766", "2010-01-01", "2023-11-20"),
              _kfz(51, "11122233344", "2024-09-15", "2025-11-20", hf="09-15")]
    vid_alt = vertraege.vertrag_id("nr:99988877766")
    # Jahresauszug des Tagesgeldkontos (ohne Abbuchungen) deckt das Girokonto nicht ab → keine Aussage „beendet“
    tagesgeld = _auszug("2024-12-31", "2025-12-31", konto="7654321")
    neu_ab = ("2026-01-02", 400.0, "Kfz-Versicherung 11122233344")
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [tagesgeld, _auszug("2025-12-31", "2026-01-31", neu_ab)])
    assert erg["konto"]["von"] == "2025-12-31"
    assert next(v for v in erg["vertraege"] if v["id"] == vid_alt)["status"] == "aktiv"
    # nur der ältere wird abgebucht, der neue ist erst im August fällig → Hinweis im Befund, nichts beendet
    alt_ab = ("2025-12-10", 420.0, "Kfz-Versicherung 99988877766")
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug("2025-10-31", "2026-02-27", alt_ab)])
    alt = next(v for v in erg["vertraege"] if v["id"] == vid_alt)
    assert alt["status"] == "aktiv" and alt["konto_vergleich"]["ergebnis"] == "nur_alt"
    assert "„Kfz · XY-AB 123 · seit 2010“ noch abgebucht (zuletzt am 10.12.2025)" in alt["abbuchung_hinweis"]
    assert "Termin (15.09.) liegt außerhalb der Auszüge" in alt["abbuchung_hinweis"]
    # ist der neue im abgedeckten Zeitraum fällig gewesen und nicht abgebucht worden, fragt der Hinweis nach
    belege[1] = _kfz(51, "11122233344", "2024-09-15", "2025-11-20", hf="01-01")
    erg = vertraege.zusammenfuehren(belege, {}, HEUTE, [_auszug("2025-10-31", "2026-02-27", alt_ab)])
    alt = next(v for v in erg["vertraege"] if v["id"] == vid_alt)
    assert "obwohl er um den 01.01.2026 fällig gewesen wäre" in alt["abbuchung_hinweis"]


def test_datei_id_hin_und_zurueck():
    k = "drive:/Ordner mit Ümläuten/Police 4711000 001.pdf"
    assert vertraege.schluessel_aus_datei_id(vertraege.datei_id(k)) == k
    assert "/" not in vertraege.datei_id(k) and "=" not in vertraege.datei_id(k)
    assert not vertraege.schluessel_aus_datei_id("%%%")


def test_dateiname_ascii():
    assert vertraege.dateiname_ascii("Bestätigung Größe (2025).pdf") == "Bestaetigung Groesse (2025).pdf"
    assert vertraege.dateiname_ascii('Brief "neu"\\Kopie.pdf') == "Brief _neu_Kopie.pdf"
    assert vertraege.dateiname_ascii("Café Crème.pdf") == "Cafe Creme.pdf"
    assert vertraege.dateiname_ascii("...") == "datei"


def test_programm_aus_user_agent():
    app = ("Mozilla/5.0 (Linux; Android 15; Testgeraet Build/AB1; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Version/4.0 Chrome/140.0 Mobile Safari/537.36 Home Assistant/2026.11.0-full (Android 15; Testgeraet)")
    assert vertraege.programm(app) == "Home-Assistant-App (Android)"
    assert vertraege.programm("AndroidDownloadManager/15 (Linux; U; Android 15; Testgeraet Build/AB1)") == \
        "Download-Manager (Android)"
    assert vertraege.programm("Mozilla/5.0 (Linux; Android 15; K) AppleWebKit/537.36 Chrome/140.0 Mobile "
                              "Safari/537.36") == "Browser (Android)"
    assert vertraege.programm("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 "
                              "Safari/537.36") == "Browser (Windows)"
    assert vertraege.programm("") == "anderes Programm"
