"""Rückfragen an Claude – reine Logik: Zeitpunkte, Start-Entscheidung, Antworten prüfen, Zusammenhang."""

import copy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.pebs_versicherungen import rueckfragen as rf

TZ = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 12, 7, 17, 47, tzinfo=TZ)
UHR = {"mittag": "12:00", "abend": "18:00", "morgen": "07:00"}

BEFUND = {"id": "doppelt_kfz:XY-AB 123", "regel": "doppelt_kfz", "titel": "Zwei Kfz-Verträge für XY-AB 123",
          "text": "Für das Kennzeichen XY-AB 123 laufen 2 Kfz-Verträge.", "tipp": "Beim Versicherer klären.",
          "schwere": "hoch", "vertraege": ["v_kfz1", "v_kfz2"], "ersparnis": 390.0, "offen": True,
          "quellen": [{"name": "Verbraucherzentrale", "url": "https://www.example.org/vz"}]}
ERGEBNIS = {
    "personen": [{"id": "person.max", "name": "Max"}, {"id": "person.erika", "name": "Erika"}],
    "haushalt": {"veranlagung": "zusammen", "verdiener": ["person.max"], "wohnflaeche": 140.0, "kinder": 1},
    "vertraege": [
        {"id": "v_kfz1", "name": "Kfz · XY-AB 123", "versicherer": "Musterversicherung", "nummer": "4711000001",
         "sparten": ["kfz"], "status": "aktiv", "beitrag": 450.0, "zahlweise": "jährlich", "jahresbeitrag": 450.0,
         "objekt": "XY-AB 123", "beginn": "2015-01-01", "nachfolger": None, "befunde": [BEFUND["id"]],
         "verlauf": [{"datum": "2025-01-01", "jahresbeitrag": 430.0, "beitrag": 430.0, "zahlweise": "jährlich",
                      "dokument": "paperless:11", "art": "beitragsrechnung"}],
         "abbuchungen": [{"datum": "2026-01-02", "betrag": -450.0}],
         "dokumente": [{"schluessel": "paperless:11", "titel": "Beitragsrechnung Kfz", "datum": "2025-01-01",
                        "art": "beitragsrechnung", "url": "https://paperless.local/11"}]},
        {"id": "v_kfz2", "name": "Kfz neu · XY-AB 123", "versicherer": "Musterversicherung", "nummer": "4711000002",
         "sparten": ["kfz"], "status": "aktiv", "jahresbeitrag": 390.0, "objekt": "XY-AB 123",
         "befunde": [BEFUND["id"]]},
        {"id": "v_rs", "name": "Rechtsschutz", "versicherer": "Beispiel-Rechtsschutz", "sparten": ["rechtsschutz"],
         "status": "aktiv", "jahresbeitrag": 650.0, "befunde": []},
        {"id": "v_alt", "name": "Alter Vertrag", "sparten": ["hausrat"], "status": "beendet", "ausgeblendet": True},
    ],
    "dokumente": [{"schluessel": "paperless:11", "titel": "Beitragsrechnung Kfz", "vertraege": ["v_kfz1"]},
                  {"schluessel": "drive:/Versicherungen/Brief.pdf", "titel": "Brief.pdf", "vertraege": []}],
    "pruefung": {"befunde": [BEFUND, {"id": "teuer:v_rs", "titel": "Rechtsschutz teurer als üblich",
                                      "schwere": "mittel", "vertraege": ["v_rs"], "offen": True}],
                 "sparpotenzial": 643.0},
    "diagramme": {"summen": {"jahresbeitraege": 1490.0}},
}
ERLAUBT = rf.erlaubte(ERGEBNIS, {"drive:/Versicherungen/Police.pdf": {"meta": {"titel": "Police.pdf"}}})


# ---------------------------------------------------------------- Zeitpunkte

def test_faellig_ab():
    assert rf.faellig_ab("sofort", None, JETZT, UHR) == ("sofort", JETZT, "")
    assert rf.faellig_ab("lauf", None, JETZT, UHR) == ("lauf", None, "")
    assert rf.faellig_ab("stunden", "2", JETZT, UHR)[1] == JETZT + timedelta(hours=2)
    assert rf.faellig_ab("stunden", "1,5", JETZT, UHR)[1] == JETZT + timedelta(hours=1.5)
    assert rf.faellig_ab("stunden", 0, JETZT, UHR)[2]
    assert rf.faellig_ab("stunden", 49, JETZT, UHR)[2]
    assert rf.faellig_ab("abend", None, JETZT, UHR)[1] == JETZT.replace(hour=18, minute=0)
    assert "vorbei" in rf.faellig_ab("mittag", None, JETZT, UHR)[2]
    assert rf.faellig_ab("morgen", None, JETZT, UHR)[1] == datetime(2026, 12, 8, 7, 0, tzinfo=TZ)
    frueh = JETZT.replace(hour=5)
    assert rf.faellig_ab("morgen", None, frueh, UHR)[1] == datetime(2026, 12, 7, 7, 0, tzinfo=TZ)
    assert rf.faellig_ab("gestern", None, JETZT, UHR)[2]


def test_naechster_lauf_und_zeit_text():
    assert rf.plan_liste("19:33, 6:33; 19:33") == ["06:33", "19:33"]
    assert rf.plan_liste("25:00") is None
    assert rf.naechster_lauf("06:33, 19:33", JETZT) == JETZT.replace(hour=19, minute=33)
    spaet = JETZT.replace(hour=20)
    assert rf.naechster_lauf(["06:33", "19:33"], spaet) == datetime(2026, 12, 8, 6, 33, tzinfo=TZ)
    assert rf.naechster_lauf("", JETZT) is None
    assert rf.zeit_text(JETZT.replace(hour=19, minute=33), JETZT) == "heute 19:33"
    assert rf.zeit_text(datetime(2026, 12, 8, 7, 0, tzinfo=TZ), JETZT) == "morgen 07:00"
    assert rf.zeit_text(datetime(2026, 12, 10, 7, 0, tzinfo=TZ), JETZT) == "10.12. 07:00"


def _a(i, **kw):
    a = {"id": i, "bezug": {"art": "allgemein", "id": ""}, "text": "Frage", "wann": "sofort",
         "faellig": rf.iso(JETZT), "status": "faellig", "erstellt": rf.iso(JETZT), "starts": 0, "versuche": 0}
    a.update(kw)
    return a


def test_faellig_kandidaten_termine():
    geplant = _a("v2", wann="abend", status="geplant", faellig=rf.iso(JETZT.replace(hour=18, minute=0)))
    liste = [_a("v1"), geplant, _a("v3", wann="lauf", faellig=""), _a("v4", starts=2),
             _a("v5", status="beantwortet")]
    assert [a["id"] for a in rf.sofort_kandidaten(liste, JETZT, 2)] == ["v1"]
    assert rf.naechster_termin(liste, JETZT) == JETZT.replace(hour=18, minute=0)
    spaeter = JETZT.replace(hour=18, minute=1)
    assert rf.termine_erreicht(liste, spaeter) and geplant["status"] == "faellig"
    assert [a["id"] for a in rf.sofort_kandidaten(liste, spaeter, 2)] == ["v1", "v2"]
    assert rf.naechster_termin(liste, spaeter) is None
    assert rf.ist_faellig(liste[2], JETZT)  # „mit dem nächsten Lauf“ ist für die Aufgabe sofort fällig


def test_abgelaufene_freigeben():
    alt = rf.iso(JETZT - timedelta(hours=2))
    a1 = _a("v1", status="laeuft", gestartet=alt, versuche=1)
    a2 = _a("v2", status="laeuft", gestartet=alt, versuche=3)
    a3 = _a("v3", status="laeuft", gestartet=rf.iso(JETZT - timedelta(minutes=10)), versuche=1)
    assert rf.abgelaufene_freigeben([a1, a2, a3], JETZT, 3600, 3)
    assert (a1["status"], a2["status"], a3["status"]) == ("faellig", "fehler", "laeuft")
    assert "nicht beantwortet" in a2["fehler"]


def test_aufraeumen():
    befund = {"art": "befund", "id": "b1"}
    liste = [_a(f"v{i}", bezug=befund, status="beantwortet", gelesen=rf.iso(JETZT),
                beantwortet=rf.iso(JETZT - timedelta(days=25 - i))) for i in range(25)]
    liste.append(_a("offen", bezug=befund))
    liste.append(_a("uralt", status="beantwortet", gelesen="x", beantwortet=rf.iso(JETZT - timedelta(days=500))))
    liste.append(_a("ungelesen", status="beantwortet", beantwortet=rf.iso(JETZT - timedelta(days=500))))
    aus = rf.aufraeumen(liste, JETZT, je_bezug=20, gesamt=300, tage=400)
    ids = [a["id"] for a in aus]
    assert "offen" in ids and "uralt" not in ids and "ungelesen" in ids
    assert sum(1 for a in aus if a["bezug"] == befund and a["status"] == "beantwortet") == 19  # 20 je Bezug, 1 offen
    assert "v24" in ids and "v5" not in ids  # die neuesten (zuletzt gestellten) bleiben


def test_sofort_entscheiden():
    basis = {"jetzt": JETZT, "faellig_seit": [JETZT - timedelta(minutes=1)], "aktiv": True, "gefeuert": None,
             "gemeldet": None, "wartet": 0, "fehler_stand": None, "starts": [], "laeuft_s": 1200, "max_stunde": 4,
             "fehler_pause_s": 1800, "vorrang_s": 1200}
    assert rf.sofort_entscheiden(**basis) == (True, "")
    assert rf.sofort_entscheiden(**{**basis, "faellig_seit": []}) == (False, "")
    assert rf.sofort_entscheiden(**{**basis, "aktiv": False}) == (False, "ohne_token")
    gefeuert = JETZT - timedelta(minutes=5)
    assert rf.sofort_entscheiden(**{**basis, "gefeuert": gefeuert}) == (False, "laeuft")
    assert rf.sofort_entscheiden(**{**basis, "gefeuert": gefeuert, "gemeldet": JETZT - timedelta(minutes=1)}) == \
        (True, "")
    assert rf.sofort_entscheiden(**{**basis, "gefeuert": JETZT - timedelta(minutes=25)}) == (True, "")
    assert rf.sofort_entscheiden(**{**basis, "wartet": 1}) == (False, "assistent")
    assert rf.sofort_entscheiden(**{**basis, "wartet": 1, "faellig_seit": [JETZT - timedelta(minutes=25)]}) == \
        (True, "")
    assert rf.sofort_entscheiden(**{**basis, "fehler_stand": JETZT - timedelta(minutes=5)}) == (False, "fehler")
    starts = [rf.iso(JETZT - timedelta(minutes=m)) for m in (5, 10, 20, 40)]
    assert rf.sofort_entscheiden(**{**basis, "starts": starts}) == (False, "grenze")
    assert rf.sofort_entscheiden(**{**basis, "starts": starts[:3] + [rf.iso(JETZT - timedelta(minutes=70))]}) == \
        (True, "")


# ---------------------------------------------------------------- Antwort prüfen

def test_maskieren():
    t = rf.maskieren("Abbuchung von DE12 3456 7890 1234 5678 90, Karte 1234 5678 9012 3456, Vertrag 4711000001")
    assert "[IBAN]" in t and "[Nummer]" in t and "4711000001" in t and "DE12" not in t


def test_vertrag_felder():
    felder, fehler = rf.vertrag_felder_pruefen({"status": "Gekündigt", "ende": "01.10.2026", "beitrag": "1.234,56",
                                                "zahlweise": "jaehrlich", "hauptfaelligkeit": "1.10.",
                                                "kuendigung_monate": "3", "notiz": "laut Kontoauszug beendet"})
    assert not fehler
    assert felder == {"status": "gekuendigt", "ende": "2026-10-01", "beitrag": 1234.56, "zahlweise": "jährlich",
                      "hauptfaelligkeit": "10-01", "kuendigung_monate": 3, "notiz": "laut Kontoauszug beendet"}
    _, fehler = rf.vertrag_felder_pruefen({"name": "x", "status": "weg", "hauptfaelligkeit": "31-02",
                                           "kuendigung_monate": 2.5, "beitrag": -1, "ende": "morgen"})
    assert len(fehler) == 6
    assert rf.vertrag_felder_pruefen("status")[1]


def test_antwort_pruefen_gut():
    roh = {
        "antwort": "Beide Verträge werden abgebucht (zuletzt 02.01.2026 und 06.03.2026). "
                   "IBAN DE12 3456 7890 1234 5678 90",
        "vorschlaege": [
            {"art": "befund", "befund": BEFUND["id"], "antwort": "geaendert", "notiz": "alter Vertrag gekündigt"},
            {"art": "vertrag", "vertrag": "v_kfz1", "felder": {"status": "beendet", "ende": "2026-10-01"},
             "notiz": "keine Abbuchung mehr seit Oktober"},
            {"art": "dokument", "dokument": "drive:/Versicherungen/Brief.pdf", "vertrag": "v_rs"},
            {"art": "dokument", "dokument": "drive:/Versicherungen/Police.pdf", "vertrag": "ignorieren"},
        ],
        "quellen": [{"titel": "Verbraucherzentrale", "url": "https://www.example.org/kfz"},
                    {"titel": "unsicher", "url": "http://www.example.org"},
                    {"dokument": "paperless:11"}, {"dokument": "paperless:999"},
                    {"titel": "Brief", "paperless_id": "512"}, "kaputt"],
    }
    sauber, fehler = rf.antwort_pruefen(roh, **ERLAUBT)
    assert fehler == []
    assert "[IBAN]" in sauber["antwort"]
    texte = [v["text"] for v in sauber["vorschlaege"]]
    assert texte[0] == "Befund „Zwei Kfz-Verträge für XY-AB 123“: Habe ich geändert – alter Vertrag gekündigt"
    assert texte[1] == ("Vertrag „Kfz · XY-AB 123“: Status → beendet, Ende → 01.10.2026 "
                        "(keine Abbuchung mehr seit Oktober)")
    assert texte[2] == "Dokument „Brief.pdf“ dem Vertrag „Rechtsschutz“ zuordnen"
    assert texte[3] == "Dokument „Police.pdf“ ignorieren"
    assert all(v["uebernommen"] is None for v in sauber["vorschlaege"])
    assert sauber["quellen"] == [{"titel": "Verbraucherzentrale", "url": "https://www.example.org/kfz"},
                                 {"titel": "Beitragsrechnung Kfz", "dokument": "paperless:11"},
                                 {"titel": "Brief", "paperless_id": 512}]


def test_antwort_pruefen_fehler():
    roh = {"antwort": "  ", "vorschlaege": [
        {"art": "befund", "befund": "gibt-es-nicht", "antwort": "gewollt"},
        {"art": "befund", "befund": BEFUND["id"], "antwort": "vielleicht"},
        {"art": "befund", "befund": BEFUND["id"], "antwort": "notiz"},
        {"art": "vertrag", "vertrag": "v_x", "felder": {"status": "beendet"}},
        {"art": "vertrag", "vertrag": "v_rs", "felder": {}},
        {"art": "befund", "befund": BEFUND["id"], "antwort": "gewollt"},  # nur 5 Vorschläge zählen
    ]}
    sauber, fehler = rf.antwort_pruefen(roh, **ERLAUBT)
    assert fehler[0] == "antwort fehlt." and len(fehler) == 6 and sauber["vorschlaege"] == []
    roh = {"antwort": "ok", "vorschlaege": [
        {"art": "vertrag", "vertrag": "v_rs", "felder": {"name": "Neu"}},
        {"art": "dokument", "dokument": "paperless:11", "vertrag": "v_x"},
        {"art": "dokument", "dokument": "paperless:404", "vertrag": "v_rs"},
        {"art": "kuendigen"}, "kaputt",
    ]}
    sauber, fehler = rf.antwort_pruefen(roh, **ERLAUBT)
    assert len(fehler) == 5 and sauber["vorschlaege"] == [] and sauber["antwort"] == "ok"
    assert "nicht erlaubt" in fehler[0] and "ignorieren" in fehler[1] and "Objekt erwartet" in fehler[4]
    assert rf.antwort_pruefen({"antwort": "ok", "vorschlaege": "x"}, **ERLAUBT)[1] == \
        ["vorschlaege muss eine Liste sein."]


# ---------------------------------------------------------------- Zusammenhang für die Aufgabe

def test_frage_kontext_befund():
    a = _a("v1", bezug={"art": "befund", "id": BEFUND["id"], "titel": BEFUND["titel"]},
           text="Werden beide noch abgebucht?")
    frueher = _a("v0", bezug={"art": "befund", "id": BEFUND["id"]}, status="beantwortet", antwort="Ja.",
                 beantwortet=rf.iso(JETZT))
    k = rf.frage_kontext(a, ERGEBNIS, [frueher, a])
    assert k["auftrag"] == "v1" and k["frage"] == "Werden beide noch abgebucht?"
    assert k["befund"]["id"] == BEFUND["id"] and k["befund"]["ersparnis"] == 390.0
    assert [v["id"] for v in k["vertraege"]] == ["v_kfz1", "v_kfz2"]
    v1 = k["vertraege"][0]
    assert v1["sparten_namen"] == ["Kfz"] and v1["nummer"] == "4711000001"
    assert v1["abbuchungen"] == [{"datum": "2026-01-02", "betrag": -450.0}] and v1["abbuchungen_anzahl"] == 1
    assert v1["dokumente"] == [{"schluessel": "paperless:11", "titel": "Beitragsrechnung Kfz", "datum": "2025-01-01",
                                "art": "beitragsrechnung"}]
    assert "nachfolger" not in v1  # leere Felder fallen weg
    assert k["frueher"] == [{"frage": "Frage", "antwort": "Ja.", "beantwortet": rf.iso(JETZT)}]


def test_frage_kontext_vertrag_allgemein_und_weg():
    k = rf.frage_kontext(_a("v1", bezug={"art": "vertrag", "id": "v_rs"}), ERGEBNIS, [])
    assert [b["id"] for b in k["befunde_zum_vertrag"]] == ["teuer:v_rs"] and k["vertraege"][0]["id"] == "v_rs"
    k = rf.frage_kontext(_a("v2"), ERGEBNIS, [])
    u = k["uebersicht"]
    assert [v["id"] for v in u["vertraege"]] == ["v_kfz1", "v_kfz2", "v_rs"]  # ausgeblendete nicht
    assert u["sparpotenzial"] == 643.0 and u["jahresbeitraege"] == 1490.0
    assert u["dokumente_ohne_vertrag"] == [{"schluessel": "drive:/Versicherungen/Brief.pdf", "titel": "Brief.pdf"}]
    k = rf.frage_kontext(_a("v3", bezug={"art": "befund", "id": "weg:1"}), ERGEBNIS, [])
    assert "nicht mehr" in k["hinweis"] and k["vertraege"] == []


def test_haushalt_befunde_bezug():
    h = rf.haushalt_kontext(ERGEBNIS)
    assert h["personen"] == ["Max", "Erika"] and h["verdiener"] == ["Max"] and h["kinder"] == 1
    assert [b["id"] for b in rf.befunde_liste(ERGEBNIS)] == [BEFUND["id"], "teuer:v_rs"]
    assert rf.bezug_aus("", "v_rs") == {"art": "vertrag", "id": "v_rs"}
    assert rf.bezug_aus(None, None) == {"art": "allgemein", "id": ""}
    assert rf.bezug_titel({"art": "befund", "id": BEFUND["id"]}, ERGEBNIS) == BEFUND["titel"]
    assert rf.bezug_titel({"art": "vertrag", "id": "v_x"}, ERGEBNIS) == ""
    assert rf.bezug_schluessel({"art": "befund", "id": "b1"}) == "befund:b1"
    assert rf.bezug_schluessel(None) == "allgemein"
    ergebnis = copy.deepcopy(ERGEBNIS)
    ergebnis["pruefung"]["befunde"] = []
    assert rf.befunde_liste(ergebnis) == []


def test_thema_freistellung():
    assert rf.bezug_aus(None, None, "freistellung") == {"art": "thema", "id": "freistellung"}
    assert rf.bezug_aus(None, None, "gibt_es_nicht") == {"art": "allgemein", "id": ""}
    assert rf.bezug_aus("b1", None, "freistellung") == {"art": "befund", "id": "b1"}
    assert rf.bezug_schluessel({"art": "thema", "id": "freistellung"}) == "thema:freistellung"
    assert rf.bezug_titel({"art": "thema", "id": "freistellung"}, ERGEBNIS) == "Freistellungsaufträge"
    ergebnis = copy.deepcopy(ERGEBNIS)
    fsa = {"id": "fsa_steuer:person.lena:volksbank", "regel": "fsa_steuer", "titel": "Lena: Steuer einbehalten",
           "text": "Steuer einbehalten (2025: 26,38 €) – kein Auftrag eingetragen.", "schwere": "mittel",
           "vertraege": [], "offen": True}
    ergebnis["pruefung"]["befunde"].append(fsa)
    ergebnis["freistellung"] = {"jahr": 2026, "veranlagung": "zusammen", "bewertung": "handeln",
                                "quelle": {"art": "finanzguru", "posten": 7}, "inhaber": [],
                                "pruefungen": [{"status": "handeln", "titel": "Lena: Steuer bei Volksbank",
                                                "text": "…", "tipp": ""}], "zukunft": []}
    k = rf.frage_kontext(_a("v1", bezug={"art": "thema", "id": "freistellung", "titel": "Freistellungsaufträge"}),
                         ergebnis, [])
    assert k["thema"] == "Freistellungsaufträge" and k["freistellung"]["bewertung"] == "handeln"
    assert k["freistellung"]["pruefungen"] == [{"status": "handeln", "titel": "Lena: Steuer bei Volksbank",
                                                "text": "…"}]
    assert [b["id"] for b in k["befunde_zum_thema"]] == [fsa["id"]] and k["vertraege"] == []
    k = rf.frage_kontext(_a("v2", bezug={"art": "befund", "id": fsa["id"]}), ergebnis, [])
    assert k["befund"]["id"] == fsa["id"] and k["freistellung"]["jahr"] == 2026
    k = rf.frage_kontext(_a("v3", bezug={"art": "befund", "id": BEFUND["id"]}), ergebnis, [])
    assert "freistellung" not in k


def test_dokument_und_wissen():
    ergebnis = copy.deepcopy(ERGEBNIS)
    ergebnis["dokumente"][0].update(datum="2025-01-01", art="beitragsrechnung", versicherer="Musterversicherung",
                                    quelle="paperless")
    ergebnis["dokumente"].append({"schluessel": "paperless:12", "titel": "Übersicht aller Verträge", "art": "uebersicht",
                                  "vertraege": ["v_kfz1", "v_kfz2", "v_rs", "v_alt"]})
    ergebnis["dokumente"].append({"schluessel": "paperless:13", "titel": "Werbung", "vertraege": [], "ignoriert": True})
    ergebnis["anlage_wissen"] = [{"id": "tagesgeld", "titel": "Tagesgeld", "text": "Einlagensicherung …",
                                  "risiko": "niedrig", "verfuegbar": "täglich"},
                                 {"id": "etf", "titel": "ETFs", "text": "Schwankungen …", "risiko": "mittel",
                                  "verfuegbar": "börsentäglich", "q": "avd"}]
    ergebnis["quellen"] = {"avd": {"name": "Beispielquelle", "url": "https://www.example.org/avd"}}

    assert rf.bezug_aus(None, None, None, "paperless:11") == {"art": "dokument", "id": "paperless:11"}
    assert rf.bezug_aus(None, None, "wissen", None, "etf") == {"art": "wissen", "id": "etf"}
    assert rf.bezug_aus(None, None, "dokumente") == {"art": "thema", "id": "dokumente"}
    assert rf.bezug_schluessel({"art": "dokument", "id": "paperless:11"}) == "dokument:paperless:11"
    assert rf.bezug_schluessel({"art": "wissen", "id": "etf"}) == "wissen:etf"
    assert rf.bezug_titel({"art": "dokument", "id": "paperless:11"}, ergebnis) == "Beitragsrechnung Kfz"
    assert rf.bezug_titel({"art": "dokument", "id": "paperless:99"}, ergebnis) == ""
    assert rf.bezug_titel({"art": "wissen", "id": "etf"}, ergebnis) == "ETFs"
    assert rf.bezug_titel({"art": "thema", "id": "wissen"}, ergebnis) == "Wissen"

    # Dokument mit einem Vertrag: Dokument kurz und der Vertrag mit allem
    k = rf.frage_kontext(_a("v1", bezug={"art": "dokument", "id": "paperless:11"}), ergebnis, [])
    assert k["dokument"] == {"schluessel": "paperless:11", "titel": "Beitragsrechnung Kfz", "datum": "2025-01-01",
                             "art": "beitragsrechnung", "versicherer": "Musterversicherung", "quelle": "paperless",
                             "vertraege": ["Kfz · XY-AB 123"]}
    assert [v["id"] for v in k["vertraege"]] == ["v_kfz1"] and "abbuchungen" in k["vertraege"][0]
    # Übersicht mit vielen Verträgen: nur kurz
    k = rf.frage_kontext(_a("v2", bezug={"art": "dokument", "id": "paperless:12"}), ergebnis, [])
    assert [v["id"] for v in k["vertraege"]] == ["v_kfz1", "v_kfz2", "v_rs", "v_alt"]
    assert "abbuchungen" not in k["vertraege"][0] and "verwandte_vertraege" not in k
    # Dokument nicht mehr da
    k = rf.frage_kontext(_a("v3", bezug={"art": "dokument", "id": "paperless:99"}), ergebnis, [])
    assert k["dokument"] == {"schluessel": "paperless:99"} and "nicht mehr" in k["hinweis"] and k["vertraege"] == []
    # Eintrag im Tab Wissen: mit Quelle und der Übersicht des Haushalts
    k = rf.frage_kontext(_a("v4", bezug={"art": "wissen", "id": "etf"}), ergebnis, [])
    assert k["wissen"] == {"id": "etf", "titel": "ETFs", "risiko": "mittel", "verfuegbar": "börsentäglich",
                           "text": "Schwankungen …",
                           "quellen": [{"name": "Beispielquelle", "url": "https://www.example.org/avd"}]}
    assert [v["id"] for v in k["uebersicht"]["vertraege"]] == ["v_kfz1", "v_kfz2", "v_rs"]
    k = rf.frage_kontext(_a("v5", bezug={"art": "wissen", "id": "weg"}), ergebnis, [])
    assert "nicht mehr" in k["hinweis"] and "wissen" not in k
    # Themen Dokumente und Wissen: alles kurz
    k = rf.frage_kontext(_a("v6", bezug={"art": "thema", "id": "dokumente"}), ergebnis, [])
    assert k["thema"] == "Dokumente" and k["dokumente_anzahl"] == 4
    assert k["dokumente"][3] == {"schluessel": "paperless:13", "titel": "Werbung", "ignoriert": True}
    k = rf.frage_kontext(_a("v7", bezug={"art": "thema", "id": "wissen"}), ergebnis, [])
    assert [w["id"] for w in k["wissen"]] == ["tagesgeld", "etf"] and k["uebersicht"]["sparpotenzial"] == 643.0
    # frühere Antworten zum selben Dokument
    frueher = _a("v0", bezug={"art": "dokument", "id": "paperless:11"}, status="beantwortet", antwort="Ja.")
    k = rf.frage_kontext(_a("v8", bezug={"art": "dokument", "id": "paperless:11"}), ergebnis, [frueher])
    assert [x["antwort"] for x in k["frueher"]] == ["Ja."]


def test_fristen():
    ergebnis = copy.deepcopy(ERGEBNIS)
    ergebnis["vertraege"].append({"id": "krypto", "name": "Bitcoin", "sparten": ["krypto"], "status": "aktiv",
                                  "verlauf": [{"datum": "2025-12-01", "beitrag": 100.0}]})
    ergebnis["freistellung"] = None
    ergebnis["steuern"] = {"jahr": 2026, "veranlagung": "zusammen",
                           "aufgaben": [{"was": "Vorsorgeaufwand", "wo": "Anlage Vorsorgeaufwand", "betrag": 650.0}],
                           "fristen": [{"datum": "2027-07-31", "titel": "Steuererklärung 2026 abgeben"}]}
    ergebnis["diagramme"]["fristen"] = [
        {"id": "kuendigung:v_rs", "datum": "2027-01-01", "titel": "Kündigungsfrist: Rechtsschutz",
         "text": "Letzter Tag …", "vertrag": "v_rs", "art": "kuendigung", "wichtig": True},
        {"id": "krypto:2027-02-03:abc", "datum": "2027-02-03", "titel": "BTC-Kauf wird steuerfrei",
         "text": "0.001 BTC …", "vertrag": None, "art": "krypto", "wichtig": False, "q": "krypto_steuer"},
        {"id": "steuer:2026-12-31:def", "datum": "2026-12-31", "titel": "Freistellungsaufträge für 2027 prüfen",
         "text": "…", "vertrag": None, "art": "steuer", "wichtig": True, "q": "fsa"},
        {"id": "steuer:2027-07-31:123", "datum": "2027-07-31", "titel": "Steuererklärung 2026 abgeben",
         "text": "…", "vertrag": None, "art": "steuer", "wichtig": True, "q": "frist"},
    ]
    assert rf.bezug_aus(None, None, None, None, None, "kuendigung:v_rs") == {"art": "frist", "id": "kuendigung:v_rs"}
    assert rf.bezug_aus(None, None, "fristen") == {"art": "thema", "id": "fristen"}
    assert rf.bezug_schluessel({"art": "frist", "id": "kuendigung:v_rs"}) == "frist:kuendigung:v_rs"
    assert rf.bezug_titel({"art": "frist", "id": "kuendigung:v_rs"}, ergebnis) == \
        "Kündigungsfrist: Rechtsschutz (01.01.2027)"
    assert rf.bezug_titel({"art": "frist", "id": "weg"}, ergebnis) == ""
    assert rf.bezug_titel({"art": "thema", "id": "fristen"}, ergebnis) == "Fristen"

    # Frist eines Vertrags: die Frist, der Vertrag mit allem und seine Befunde
    k = rf.frage_kontext(_a("v1", bezug={"art": "frist", "id": "kuendigung:v_rs"}), ergebnis, [])
    assert k["frist"] == {"id": "kuendigung:v_rs", "datum": "2027-01-01", "titel": "Kündigungsfrist: Rechtsschutz",
                          "text": "Letzter Tag …", "art": "Kündigungsfrist", "wichtig": True,
                          "vertrag": "Rechtsschutz"}
    assert [v["id"] for v in k["vertraege"]] == ["v_rs"]
    assert [b["id"] for b in k["befunde_zum_vertrag"]] == ["teuer:v_rs"]
    # Krypto: der Krypto-Vertrag (Kaufposten); Freistellungsaufträge: deren Auswertung; Steuer: Kurzfassung
    k = rf.frage_kontext(_a("v2", bezug={"art": "frist", "id": "krypto:2027-02-03:abc"}), ergebnis, [])
    assert k["frist"]["art"] == "Krypto steuerfrei" and [v["id"] for v in k["vertraege"]] == ["krypto"]
    k = rf.frage_kontext(_a("v3", bezug={"art": "frist", "id": "steuer:2026-12-31:def"}), ergebnis, [])
    assert "freistellung" in k and k["vertraege"] == [] and "steuern" not in k
    k = rf.frage_kontext(_a("v4", bezug={"art": "frist", "id": "steuer:2027-07-31:123"}), ergebnis, [])
    assert k["steuern"]["jahr"] == 2026 and k["steuern"]["aufgaben"][0]["was"] == "Vorsorgeaufwand"
    # Frist nicht mehr da: Hinweis und die Übersicht
    k = rf.frage_kontext(_a("v5", bezug={"art": "frist", "id": "weg"}), ergebnis, [])
    assert "nicht mehr" in k["hinweis"] and "frist" not in k and "uebersicht" in k
    # Thema Fristen: alle Fristen kurz und die Übersicht
    k = rf.frage_kontext(_a("v6", bezug={"art": "thema", "id": "fristen"}), ergebnis, [])
    assert k["thema"] == "Fristen" and [f["id"] for f in k["fristen"]][0] == "kuendigung:v_rs"
    assert k["fristen"][0]["vertrag"] == "Rechtsschutz" and "uebersicht" in k
    # frühere Antworten zur selben Frist
    frueher = _a("v0", bezug={"art": "frist", "id": "kuendigung:v_rs"}, status="beantwortet", antwort="Bis 1.1.")
    k = rf.frage_kontext(_a("v7", bezug={"art": "frist", "id": "kuendigung:v_rs"}), ergebnis, [frueher])
    assert [x["antwort"] for x in k["frueher"]] == ["Bis 1.1."]

def test_steuern():
    ergebnis = copy.deepcopy(ERGEBNIS)
    ergebnis["freistellung"] = None
    ergebnis["steuern"] = {"jahr": 2026, "veranlagung": "zusammen",
                           "aufgaben": [{"was": "Vorsorgeaufwand", "wo": "Anlage Vorsorgeaufwand", "betrag": 650.0,
                                         "positionen": ["Beispiel-Haftpflicht 120 €"], "vertraege": ["v_rs", "weg"]},
                                        {"was": "Kapitalerträge", "wo": "Anlage KAP", "warum": "Beispiel"}],
                           "fristen": [{"datum": "2027-07-31", "titel": "Steuererklärung 2026 abgeben"}]}
    assert rf.bezug_aus(None, None, None, None, None, None, "Vorsorgeaufwand") == {"art": "steuer", "id": "Vorsorgeaufwand"}
    assert rf.bezug_aus(None, None, "steuern") == {"art": "thema", "id": "steuern"}
    assert rf.bezug_schluessel({"art": "steuer", "id": "Vorsorgeaufwand"}) == "steuer:Vorsorgeaufwand"
    assert rf.bezug_titel({"art": "steuer", "id": "Vorsorgeaufwand"}, ergebnis) == "Steuererklärung: Vorsorgeaufwand"
    assert rf.bezug_titel({"art": "steuer", "id": "weg"}, ergebnis) == ""
    assert rf.bezug_titel({"art": "thema", "id": "steuern"}, ergebnis) == "Steuern"
    # Aufgabe: sie selbst, die Kurzfassung aller Aufgaben und die Verträge dazu (nur vorhandene)
    k = rf.frage_kontext(_a("s1", bezug={"art": "steuer", "id": "Vorsorgeaufwand"}), ergebnis, [])
    assert k["steuer"] == {"was": "Vorsorgeaufwand", "wo": "Anlage Vorsorgeaufwand", "betrag": 650.0,
                           "positionen": ["Beispiel-Haftpflicht 120 €"]}
    assert k["steuern"]["jahr"] == 2026 and [a["was"] for a in k["steuern"]["aufgaben"]] == ["Vorsorgeaufwand", "Kapitalerträge"]
    assert [v["id"] for v in k["vertraege"]] == ["v_rs"]
    # nicht mehr da: Hinweis, aber die Kurzfassung
    k = rf.frage_kontext(_a("s2", bezug={"art": "steuer", "id": "weg"}), ergebnis, [])
    assert "nicht mehr" in k["hinweis"] and "steuer" not in k and k["steuern"]["jahr"] == 2026
    # Thema Steuern: Kurzfassung und Übersicht
    k = rf.frage_kontext(_a("s3", bezug={"art": "thema", "id": "steuern"}), ergebnis, [])
    assert k["thema"] == "Steuern" and len(k["steuern"]["aufgaben"]) == 2 and "uebersicht" in k


def test_text_und_zaehler():
    assert rf.mehrzeilig("  a\r\n\r\n\r\n b \x07") == "a\n\nb"
    assert rf.text_kuerzen("x" * 100, 10, 10) == ("x" * 100, False)
    kurz, gekuerzt = rf.text_kuerzen("a" * 500 + "b" * 500, 100, 50)
    assert gekuerzt and kurz.startswith("a" * 100) and kurz.endswith("b" * 50) and "gekürzt" in kurz
    liste = [_a("v1"), _a("v2", status="beantwortet"), _a("v3", status="beantwortet", gelesen="x")]
    assert rf.zaehler(liste) == {"offen": 1, "neu": 1}
    assert rf.datum_sauber("2026-02-30") is None and rf.datum_sauber("1.2.2026") == "2026-02-01"
