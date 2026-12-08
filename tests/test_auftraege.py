"""Rückfragen an Claude in Home Assistant (mit Attrappen): stellen, Sofort-Start über den peBs Assistenten,
abholen, beantworten, Vorschläge übernehmen, Dokument lesen."""

import asyncio
import copy
from datetime import datetime
from types import SimpleNamespace

import ha_attrappe
import pytest
from ha_attrappe import UHR, ZEITZONE, Eintrag, FakeHass, ServiceValidationError

ha_attrappe.installieren()

from custom_components.pebs_versicherungen import auftraege, rueckfragen  # noqa: E402
from custom_components.pebs_versicherungen.const import ASSISTENT_SENSOR  # noqa: E402
from test_rueckfragen import BEFUND, ERGEBNIS  # noqa: E402

TEXT = "Police Kfz\nBeitrag 450,00 EUR jährlich\nIBAN DE12 3456 7890 1234 5678 90\n" + "x" * 30000 + "\nENDE"


class Uebersicht:
    """Nachbau der Teile von koordinator.Uebersicht, die die Rückfragen nutzen."""

    def __init__(self, hass):
        self.hass = hass
        self.daten = {"auftraege": [], "sofort": {},
                      "belege": {"paperless:11": {"meta": {"titel": "Beitragsrechnung Kfz", "datum": "2025-01-01",
                                                           "quelle": "paperless"}}}}
        self.ergebnis = copy.deepcopy(ERGEBNIS)
        self.status = {"rueckfragen_stand": None}
        self.gespeichert = 0
        self.speicher = SimpleNamespace(async_delay_save=self._speichern)
        self.aufrufe = []

    def _speichern(self, funktion, verzoegerung=0):
        funktion()
        self.gespeichert += 1

    async def async_beantworten(self, befund_id, antwort, notiz):
        self.aufrufe.append(("beantworten", befund_id, antwort, notiz))

    async def async_vertrag_speichern(self, vid, felder):
        self.aufrufe.append(("vertrag", vid, felder))

    async def async_dokument_zuordnen(self, dokument, vid):
        self.aufrufe.append(("dokument", dokument, vid))

    async def async_text_holen(self, schluessel):
        return TEXT


def _aufbau(*, assistent=True, token=True, wartet=0, plan="06:33, 19:33"):
    UHR.stellen(datetime(2026, 12, 7, 17, 47, tzinfo=ZEITZONE))
    hass = FakeHass()
    starts = []

    def sofort_test(_daten):
        starts.append(UHR.jetzt)
        return {"ok": True, "session_url": "https://claude.ai/code/session_test"}

    if assistent:
        hass.services.async_register("pebs_assistent", "sofort_test", sofort_test)
        hass.config_entries.liste.append(Eintrag("pebs_assistent", {"plan": plan}))
        hass.states.setzen(ASSISTENT_SENSOR, wartet, {"sofort_start": token, "letzte_auswertung": None,
                                                      "wartet_auf_auswertung": wartet})
    u = Uebersicht(hass)
    r = auftraege.Rueckfragen(u)
    r.async_start()
    return hass, u, r, starts


def _lauf_melden(hass, wartet=0):
    hass.states.setzen(ASSISTENT_SENSOR, wartet, {"sofort_start": True, "letzte_auswertung": UHR.jetzt.isoformat(),
                                                  "wartet_auf_auswertung": wartet})


def laufen(coro):
    return asyncio.run(coro)


def test_sofort_startet_einmal_und_nach_meldung_erneut():
    async def ablauf():
        hass, u, r, starts = _aufbau()
        erg = await r.async_auftrag({"befund_id": BEFUND["id"], "text": "Werden beide noch abgebucht?",
                                     "wann": "sofort"})
        assert erg["ok"] and "gleich" in erg["hinweis"] and "beim Befund" in erg["hinweis"]
        a = u.daten["auftraege"][0]
        assert a["status"] == "faellig" and a["bezug"]["titel"] == BEFUND["titel"]
        assert u.status["rueckfragen_stand"] and hass.signale
        # eine zweite Frage innerhalb der Sammelpause startet keinen zweiten Lauf
        await r.async_auftrag({"text": "Und allgemein?", "wann": "sofort"})
        await hass.zeit_vor(seconds=31)
        assert len(starts) == 1
        assert [x["starts"] for x in u.daten["auftraege"]] == [1, 1]
        assert u.daten["sofort"]["gefeuert"] and u.daten["sofort"]["session_url"]
        # solange der Lauf unterwegs ist: kein weiterer Start
        await hass.zeit_vor(minutes=5)
        await hass.takt()
        assert len(starts) == 1
        # die Aufgabe holt eine Rückfrage ab und meldet den Lauf – die andere wird erneut gestartet
        geholt = await r.async_offene({"max": 1})
        assert geholt["anzahl_offen"] == 2 and len(geholt["auftraege"]) == 1
        assert u.daten["auftraege"][0]["status"] == "laeuft"
        _lauf_melden(hass)
        await hass.zeit_vor(seconds=21)
        assert len(starts) == 2 and u.daten["auftraege"][1]["starts"] == 2
        # höchstens zwei Starts je Rückfrage – danach wartet sie auf den geplanten Lauf
        _lauf_melden(hass)
        await hass.zeit_vor(seconds=21)
        assert len(starts) == 2
        r.async_stop()

    laufen(ablauf())


def test_ohne_token_ohne_assistent_und_mit_dem_naechsten_lauf():
    async def ablauf():
        hass, u, r, starts = _aufbau(token=False)
        erg = await r.async_auftrag({"vertrag_id": "v_rs", "text": "Wann kündbar?", "wann": "sofort"})
        assert "Ohne Sofort-Start" in erg["hinweis"] and "heute 19:33" in erg["hinweis"]
        erg = await r.async_auftrag({"vertrag_id": "v_rs", "text": "Später", "wann": "stunden", "stunden": 2})
        assert "ab heute 19:47" in erg["hinweis"] and "morgen 06:33" in erg["hinweis"]
        await hass.zeit_vor(minutes=10)
        await hass.takt()
        assert starts == []
        assert r.anzeige()["assistent"] == {"da": True, "aktiv": False, "fehler": "", "letzte_auswertung": "",
                                            "wartet": 0, "naechster_lauf": "2026-12-07T19:33:00+01:00",
                                            "plan": ["06:33", "19:33"]}

        hass, u, r, starts = _aufbau()
        erg = await r.async_auftrag({"text": "Bitte beim Lauf", "wann": "lauf"})
        assert "beim nächsten geplanten Lauf (heute 19:33)" in erg["hinweis"]
        await hass.zeit_vor(minutes=10)
        await hass.takt()
        assert starts == [] and (await r.async_offene({"nur_anzahl": True})) == {"anzahl_offen": 1}

        hass, u, r, starts = _aufbau(assistent=False)
        erg = await r.async_auftrag({"text": "Hallo?"})
        assert "nicht eingerichtet" in erg["hinweis"]
        await hass.zeit_vor(minutes=1)
        assert starts == [] and r.anzeige()["assistent"]["naechster_lauf"] == ""

    laufen(ablauf())


def test_rueckfrage_zum_thema_freistellung():
    async def ablauf():
        _, u, r, starts = _aufbau()
        u.ergebnis["freistellung"] = {"jahr": 2026, "bewertung": "ok", "inhaber": [], "pruefungen": [],
                                      "zukunft": []}
        erg = await r.async_auftrag({"thema": "freistellung", "text": "Passt die Verteilung?", "wann": "lauf"})
        assert erg["hinweis"] == ("Claude beantwortet die Frage beim nächsten geplanten Lauf (heute 19:33) – die "
                                  "Antwort erscheint im Tab „Freistellungsaufträge“.")
        a = r.liste[-1]
        assert a["bezug"] == {"art": "thema", "id": "freistellung", "titel": "Freistellungsaufträge"}
        assert rueckfragen.bezug_schluessel(a["bezug"]) == "thema:freistellung"
        a["faellig"] = UHR.jetzt.isoformat()
        a["status"] = "faellig"
        offen = await r.async_offene({})
        k = offen["auftraege"][0]
        assert k["bezug"]["art"] == "thema" and k["thema"] == "Freistellungsaufträge"
        assert k["freistellung"]["jahr"] == 2026 and starts == []

    laufen(ablauf())


def test_rueckfrage_zu_dokument_und_wissen():
    async def ablauf():
        _, u, r, starts = _aufbau()
        u.ergebnis["anlage_wissen"] = [{"id": "tagesgeld", "titel": "Tagesgeld", "text": "…", "risiko": "niedrig"}]
        erg = await r.async_auftrag({"dokument": "paperless:11", "text": "Was steht drin?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint beim Dokument.")
        assert r.liste[-1]["bezug"] == {"art": "dokument", "id": "paperless:11", "titel": "Beitragsrechnung Kfz"}
        erg = await r.async_auftrag({"wissen": "tagesgeld", "text": "Was heißt das für uns?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint beim Eintrag im Tab „Wissen“.")
        erg = await r.async_auftrag({"thema": "dokumente", "text": "Was fehlt?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint im Tab „Dokumente“.")
        with pytest.raises(ServiceValidationError, match="Unbekanntes Dokument"):
            await r.async_auftrag({"dokument": "paperless:99", "text": "?", "wann": "lauf"})
        with pytest.raises(ServiceValidationError, match="Unbekannter Eintrag"):
            await r.async_auftrag({"wissen": "gibt_es_nicht", "text": "?", "wann": "lauf"})
        # Frist: Titel mit Datum, Antwort im Tab Fristen; unbekannte Frist → Fehler (vor dem Abholen wieder weg)
        u.ergebnis.setdefault("diagramme", {})["fristen"] = [
            {"id": "kuendigung:v_rs", "datum": "2027-01-01", "titel": "Kündigungsfrist: Rechtsschutz", "text": "…",
             "vertrag": "v_rs", "art": "kuendigung", "wichtig": True}]
        erg = await r.async_auftrag({"frist": "kuendigung:v_rs", "text": "Kündigen?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint bei der Frist im Tab „Fristen“.")
        assert r.liste[-1]["bezug"] == {"art": "frist", "id": "kuendigung:v_rs",
                                        "titel": "Kündigungsfrist: Rechtsschutz (01.01.2027)"}
        with pytest.raises(ServiceValidationError, match="Frist gibt es"):
            await r.async_auftrag({"frist": "weg", "text": "?", "wann": "lauf"})
        erg = await r.async_auftrag({"thema": "fristen", "text": "Was ist wichtig?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint im Tab „Fristen“.")
        await r.async_auftrag({"aktion": "entfernen", "auftrag": r.liste[-1]["id"]})
        await r.async_auftrag({"aktion": "entfernen", "auftrag": r.liste[-1]["id"]})
        # Aufgabe für die Steuererklärung: Titel „Steuererklärung: …“, Antwort im Tab Steuern; unbekannt → Fehler
        u.ergebnis["steuern"] = {"jahr": 2026, "aufgaben": [{"was": "Kapitalerträge", "wo": "Anlage KAP"}]}
        erg = await r.async_auftrag({"steuer": "Kapitalerträge", "text": "Was trage ich ein?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint bei der Aufgabe im Tab „Steuern“.")
        assert r.liste[-1]["bezug"] == {"art": "steuer", "id": "Kapitalerträge", "titel": "Steuererklärung: Kapitalerträge"}
        with pytest.raises(ServiceValidationError, match="Aufgabe gibt es"):
            await r.async_auftrag({"steuer": "weg", "text": "?", "wann": "lauf"})
        erg = await r.async_auftrag({"thema": "steuern", "text": "Was fehlt noch?", "wann": "lauf"})
        assert erg["hinweis"].endswith("die Antwort erscheint im Tab „Steuern“.")
        await r.async_auftrag({"aktion": "entfernen", "auftrag": r.liste[-1]["id"]})
        await r.async_auftrag({"aktion": "entfernen", "auftrag": r.liste[-1]["id"]})
        for a in r.liste:
            a.update(faellig=UHR.jetzt.isoformat(), status="faellig")
        offen = await r.async_offene({"max": 3})
        dok, wis, thema = offen["auftraege"]
        # Der Text des Dokuments kommt gleich mit – ohne IBAN, lange Texte gekürzt
        assert dok["dokument"]["titel"] == "Beitragsrechnung Kfz" and dok["dokument"]["text_gekuerzt"]
        assert "[IBAN]" in dok["dokument"]["text"] and dok["dokument"]["zeichen"] > 30000
        assert wis["wissen"]["titel"] == "Tagesgeld" and "uebersicht" in wis
        assert thema["thema"] == "Dokumente" and len(thema["dokumente"]) == 2 and starts == []

        async def kaputt(_schluessel):
            raise OSError("nicht erreichbar")

        u.async_text_holen = kaputt
        r.liste[0].update(status="faellig")
        offen = await r.async_offene({})
        assert "nicht erreichbar" in offen["auftraege"][0]["dokument"]["text_fehler"]

    laufen(ablauf())


def test_geplant_wird_zum_zeitpunkt_gestartet():
    async def ablauf():
        hass, u, r, starts = _aufbau()
        await r.async_auftrag({"text": "Heute Abend bitte", "wann": "abend"})
        a = u.daten["auftraege"][0]
        assert a["status"] == "geplant" and a["faellig"] == "2026-12-07T18:00:00+01:00"
        assert (await r.async_offene({"nur_anzahl": True}))["anzahl_offen"] == 0
        await hass.zeit_vor(minutes=12)
        assert starts == [] and a["status"] == "geplant"
        await hass.zeit_vor(minutes=2)  # 18:00 erreicht → fällig → nach kurzer Pause gestartet
        assert a["status"] == "faellig" and len(starts) == 1
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"text": "Mittag", "wann": "mittag"})  # 12:00 ist vorbei
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"text": "  ", "wann": "sofort"})
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"befund_id": "gibt:es-nicht", "text": "x"})

    laufen(ablauf())


def test_assistent_hat_vorrang_und_fehler_pausiert():
    async def ablauf():
        hass, u, r, starts = _aufbau(wartet=1)
        await r.async_auftrag({"text": "Frage", "wann": "sofort"})
        await hass.zeit_vor(seconds=31)
        assert starts == []  # der Assistent startet für sein Dokument ohnehin einen Lauf
        _lauf_melden(hass, wartet=0)  # dessen Lauf hat die Frage nicht abgeholt
        await hass.zeit_vor(seconds=21)
        assert len(starts) == 1

        hass, u, r, starts = _aufbau()
        hass.services.async_register("pebs_assistent", "sofort_test",
                                     lambda _d: {"ok": False, "fehler": "Der Token wurde abgelehnt."})
        await r.async_auftrag({"text": "Frage", "wann": "sofort"})
        await hass.zeit_vor(seconds=31)
        assert u.daten["sofort"]["fehler"] == "Der Token wurde abgelehnt." and u.daten["auftraege"][0]["starts"] == 0
        assert r.anzeige()["sofort"]["fehler"] == "Der Token wurde abgelehnt."
        anzahl = len(hass.services.aufrufe)
        await hass.zeit_vor(minutes=10)
        await hass.takt()
        assert len(hass.services.aufrufe) == anzahl  # Pause nach einem Fehler

    laufen(ablauf())


def test_abholen_antworten_uebernehmen():
    async def ablauf():
        hass, u, r, starts = _aufbau(token=False)
        await r.async_auftrag({"befund_id": BEFUND["id"], "text": "Werden beide noch abgebucht?"})
        kennung = u.daten["auftraege"][0]["id"]
        geholt = await r.async_offene({})
        f = geholt["auftraege"][0]
        assert f["auftrag"] == kennung and f["befund"]["id"] == BEFUND["id"]
        assert [v["id"] for v in f["vertraege"]] == ["v_kfz1", "v_kfz2"]
        assert geholt["haushalt"]["personen"] == ["Max", "Erika"] and len(geholt["befunde"]) == 2
        assert (await r.async_offene({}))["anzahl_offen"] == 0  # „in Arbeit“
        assert not r.async_antwort_speichern({"auftrag": kennung})["ok"]  # antwort fehlt
        assert not r.async_antwort_speichern({"auftrag": "v0000"})["ok"]
        erg = r.async_antwort_speichern({
            "auftrag": kennung, "antwort": "Ja, beide werden abgebucht.",
            "vorschlaege": [{"art": "befund", "befund": BEFUND["id"], "antwort": "notiz", "notiz": "beide abgebucht"},
                            {"art": "vertrag", "vertrag": "v_kfz1", "felder": {"status": "gekuendigt",
                                                                               "notiz": "Kündigung geschickt"}},
                            {"art": "dokument", "dokument": "paperless:11", "vertrag": "v_kfz2"}],
            "quellen": [{"titel": "Beitragsrechnung", "dokument": "paperless:11"}]})
        assert erg == {"ok": True}
        a = u.daten["auftraege"][0]
        assert a["status"] == "beantwortet" and a["gelesen"] is None and len(a["vorschlaege"]) == 3
        assert r.anzeige()["zaehler"] == {"offen": 0, "neu": 1}
        u.ergebnis["vertraege"][0]["eingabe"] = {"notiz": "eigene Notiz"}
        for nr in range(3):
            await r.async_auftrag({"aktion": "uebernehmen", "auftrag": kennung, "vorschlag": nr})
        assert u.aufrufe == [("beantworten", BEFUND["id"], "notiz", "beide abgebucht"),
                             ("vertrag", "v_kfz1", {"status": "gekuendigt",
                                                    "notiz": "eigene Notiz\nKündigung geschickt"}),
                             ("dokument", "paperless:11", "v_kfz2")]
        assert all(v["uebernommen"] for v in a["vorschlaege"]) and a["gelesen"]
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"aktion": "uebernehmen", "auftrag": kennung, "vorschlag": 0})
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"aktion": "abbrechen", "auftrag": kennung})
        await r.async_auftrag({"aktion": "entfernen", "auftrag": kennung})
        assert u.daten["auftraege"] == []

    laufen(ablauf())


def test_aufgabe_aus_antwort_merken():
    """Aus der Antwort angelegte Aufgabe (peBs Familienaufgaben) – die Karte zeigt dann den Sprunglink."""
    async def ablauf():
        hass, u, r, starts = _aufbau(token=False)
        await r.async_auftrag({"befund_id": BEFUND["id"], "text": "Werden beide noch abgebucht?"})
        a = u.daten["auftraege"][0]
        with pytest.raises(ServiceValidationError):  # noch keine Antwort
            await r.async_auftrag({"aktion": "aufgabe", "auftrag": a["id"], "aufgabe_id": "6ab9143404"})
        a.update(status="beantwortet", antwort="Ja.")
        stand = u.status["rueckfragen_stand"]
        await hass.zeit_vor(minutes=1)
        assert await r.async_auftrag({"aktion": "aufgabe", "auftrag": a["id"], "aufgabe_id": "6ab9143404",
                                      "aufgabe_titel": "  Kfz-Verträge\nklären "}) == {"ok": True}
        assert [(t["id"], t["titel"]) for t in a["aufgaben"]] == [("6ab9143404", "Kfz-Verträge klären")]
        assert u.status["rueckfragen_stand"] != stand  # Karte lädt neu und zeigt den Link
        # dieselbe Aufgabe nur einmal (neuer Titel), höchstens fünf
        await r.async_auftrag({"aktion": "aufgabe", "auftrag": a["id"], "aufgabe_id": "6ab9143404",
                               "aufgabe_titel": "Bei AXA klären"})
        assert [t["titel"] for t in a["aufgaben"]] == ["Bei AXA klären"]
        for i in range(6):
            await r.async_auftrag({"aktion": "aufgabe", "auftrag": a["id"], "aufgabe_id": f"a{i}"})
        assert [t["id"] for t in a["aufgaben"]] == ["a1", "a2", "a3", "a4", "a5"]
        assert a["aufgaben"][-1]["titel"] == "Aufgabe"
        for falsch in ("", "a b", "x" * 41, "<script>"):
            with pytest.raises(ServiceValidationError):
                await r.async_auftrag({"aktion": "aufgabe", "auftrag": a["id"], "aufgabe_id": falsch})
        with pytest.raises(ServiceValidationError):
            await r.async_auftrag({"aktion": "aufgabe", "auftrag": "v0000", "aufgabe_id": "a9"})
        assert any(t["id"] == "a5" for t in r.anzeige()["auftraege"][0]["aufgaben"])  # geht an die Karte

    laufen(ablauf())


def test_abbrechen_gelesen_und_liegengebliebene():
    async def ablauf():
        hass, u, r, starts = _aufbau(token=False)
        await r.async_auftrag({"text": "eins"})
        await r.async_auftrag({"text": "zwei"})
        eins, zwei = u.daten["auftraege"]
        await r.async_auftrag({"aktion": "abbrechen", "auftrag": eins["id"]})
        assert eins["status"] == "abgebrochen"
        assert not r.async_antwort_speichern({"auftrag": eins["id"], "antwort": "zu spät"})["ok"]
        await r.async_offene({})
        assert zwei["status"] == "laeuft" and zwei["versuche"] == 1
        await hass.zeit_vor(minutes=61)
        await hass.takt()
        assert zwei["status"] == "faellig"
        for _ in range(2):
            await r.async_offene({})
            await hass.zeit_vor(minutes=61)
            await hass.takt()
        assert zwei["status"] == "fehler" and "nicht beantwortet" in zwei["fehler"]
        stand = u.status["rueckfragen_stand"]
        zwei.update(status="beantwortet", antwort="ok")
        await hass.zeit_vor(minutes=1)
        await r.async_auftrag({"aktion": "gelesen", "auftrag": zwei["id"]})
        assert zwei["gelesen"] and u.status["rueckfragen_stand"] == stand  # Karte muss nicht neu laden

    laufen(ablauf())


def test_dokument_lesen():
    async def ablauf():
        hass, u, r, starts = _aufbau()
        assert not (await r.async_dokument_lesen({"dokument": "drive:/geheim.pdf"}))["ok"]
        erg = await r.async_dokument_lesen({"dokument": "paperless:11"})
        assert erg["ok"] and erg["titel"] == "Beitragsrechnung Kfz" and erg["text_gekuerzt"]
        assert "[IBAN]" in erg["text"] and "DE12" not in erg["text"] and erg["text"].endswith("ENDE")
        assert len(erg["text"]) < 23500

        async def kaputt(_schluessel):
            raise OSError("nicht erreichbar")

        u.async_text_holen = kaputt
        erg = await r.async_dokument_lesen({"dokument": "paperless:11"})
        assert not erg["ok"] and "nicht erreichbar" in erg["fehler"]

    laufen(ablauf())


def test_start_stop_raeumt_auf():
    hass, u, r, starts = _aufbau()
    assert hass.intervalle and hass.zustand_hoerer and hass.spaeter
    r.async_stop()
    assert not hass.intervalle and not hass.zustand_hoerer and not hass.spaeter


def _assistent_ab_14(hass):
    """Nachbau des peBs Assistenten ab 1.4.0: claude_starten merkt sich die Bitte, claude_status meldet den Stand."""
    stand = {"aktiv": True, "wartet": {}, "letzter_start": "", "gemeldet": "", "laeuft": False}
    bitten = []

    def starten(daten):
        bitten.append(copy.deepcopy(daten))
        if not stand["aktiv"]:
            return {"ok": True, "start": "aus", "hinweis": "Kein Sofort-Start eingerichtet."}
        stand["wartet"].setdefault(daten["quelle"], []).extend(daten["ids"])
        return {"ok": True, "start": "geplant", "laeuft": stand["laeuft"], "hinweis": "Die Aufgabe startet gleich."}

    def feuern():  # der Assistent startet die Aufgabe für die wartenden Bitten
        stand.update(wartet={}, letzter_start=UHR.jetzt.isoformat(), laeuft=True)

    def melden():  # die Aufgabe meldet sich am Ende des Laufs
        stand.update(gemeldet=UHR.jetzt.isoformat(), laeuft=False)
        _lauf_melden(hass)

    hass.services.async_register("pebs_assistent", "claude_starten", starten)
    hass.services.async_register("pebs_assistent", "claude_status", lambda _d: {"ok": True, **copy.deepcopy(stand)})
    return stand, bitten, feuern, melden


def test_start_ueber_claude_starten_des_assistenten():
    async def ablauf():
        hass, u, r, starts = _aufbau(wartet=1)  # der Assistent hat selbst Dokumente – er stimmt den Start ab
        stand, bitten, feuern, melden = _assistent_ab_14(hass)
        await r.async_auftrag({"befund_id": BEFUND["id"], "text": "Werden beide noch abgebucht?", "wann": "sofort"})
        eins = u.daten["auftraege"][0]
        await hass.zeit_vor(seconds=31)
        assert bitten == [{"quelle": "pebs_versicherungen", "ids": [eins["id"]]}] and starts == []
        assert eins["starts"] == 1 and u.daten["sofort"]["gefeuert"]
        # solange die Bitte beim Assistenten wartet, bittet eine weitere Frage nicht noch einmal
        await r.async_auftrag({"text": "Und allgemein?", "wann": "sofort"})
        zwei = u.daten["auftraege"][1]
        await hass.zeit_vor(seconds=31)
        assert len(bitten) == 1
        # der Assistent startet; solange dieser Lauf unterwegs ist, kommt keine neue Bitte
        feuern()
        await hass.zeit_vor(minutes=5)
        await hass.takt()
        assert len(bitten) == 1
        # der Lauf holt eine Rückfrage ab und meldet sich – für die andere kommt eine neue Bitte
        await r.async_offene({"max": 1})
        assert eins["status"] == "laeuft"
        melden()
        await hass.zeit_vor(seconds=21)
        assert bitten[1] == {"quelle": "pebs_versicherungen", "ids": [zwei["id"]]} and zwei["starts"] == 1
        # ohne Sofort-Start im Assistenten: keine Bitte, kein Start gezählt, kein Fehler
        stand.update(wartet={}, aktiv=False)
        await r.async_auftrag({"text": "Noch eine", "wann": "sofort"})
        await hass.zeit_vor(seconds=31)
        assert len(bitten) == 2 and u.daten["auftraege"][2]["starts"] == 0 and not u.daten["sofort"].get("fehler")
        assert starts == []
        r.async_stop()

    laufen(ablauf())
