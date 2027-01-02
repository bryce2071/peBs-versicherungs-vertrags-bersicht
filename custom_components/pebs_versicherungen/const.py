"""Konstanten von peBs Versicherungen & Verträge."""

from __future__ import annotations

DOMAIN = "pebs_versicherungen"
NAME = "peBs Versicherungen & Verträge"
VERSION = "1.46.2"
REPO = "https://github.com/bryce2071/peBs-ha-versicherungs-vertrags-uebersicht"

# Karte (wird von der Integration ausgeliefert und auf allen Dashboards geladen)
STATIC_URL = "/pebs_versicherungen_dateien"
KARTE_DATEI = "pebs-versicherungen-karte.js"
KARTE_URL = f"{STATIC_URL}/{KARTE_DATEI}?v={VERSION}"
# Dateien aus Synology Drive öffnen (über Home Assistant, nur für Administratoren)
DATEI_URL = "/api/pebs_versicherungen/datei"

SIGNAL_NEU = f"{DOMAIN}_neu"
SPEICHER_VERSION = 1
# Ändert sich das Auslesen, werden alle Dokumente neu gelesen
# 6: Tarife, Bedingungen, Nummern wie „12345678 9X“; 7: Tarife genauer; 8: versicherte Personen;
# 9: Namen in der Zeile darunter nur mit Geburtsdatum
LESER_VERSION = 9
START_VERZOEGERUNG_S = 90
PROBE_TEXT_MAX = 8000  # so viele Zeichen Text zeigt der Probelauf eines vorhandenen Dokuments
TEXT_CACHE_S = 900  # Dokumenttexte für den Originalwortlaut der Tarife so lange im Arbeitsspeicher halten
TEXT_CACHE_MAX = 12
KRYPTO_PAUSE_S = 30  # neue Krypto-Werte: so lange auf weitere warten, dann neu rechnen

# Einstellungen
CONF_PERSONEN = "personen"
CONF_VERDIENER = "verdiener"
CONF_KINDER = "kinder"
CONF_VERANLAGUNG = "veranlagung"
CONF_STEUERBERATER = "steuerberater"
CONF_WOHNFLAECHE = "wohnflaeche"
CONF_WOHNEIGENTUM = "wohneigentum"
CONF_PAPERLESS = "paperless_eintrag"
CONF_PAPERLESS_SUCHE = "paperless_suche"
CONF_WEBDAV = "webdav_eintrag"
CONF_DRIVE_ORDNER = "drive_ordner"
CONF_IMAP = "imap_eintrag"
CONF_KRYPTO_BESTAND = "krypto_bestand"
CONF_KRYPTO_KURS = "krypto_kurs"
CONF_KRYPTO_WAEHRUNG = "krypto_waehrungskurs"
CONF_SPARPLAN = "krypto_sparplan"
CONF_INTERVALL = "intervall_stunden"

KEIN = "keiner"
VERANLAGUNGEN = ("zusammen", "einzeln")
# Volltextsuche (Whoosh): Platzhalter vorn und hinten, damit auch Zusammensetzungen wie „Krankenversicherung“
# oder „Versicherungsübersicht“ gefunden werden
PAPERLESS_SUCHE = (
    "versicher* OR *versicherung OR beitrag* OR police OR nachtrag OR bauspar* OR *rente OR rente* OR vorsorge* OR "
    "altersversorgung OR standmitteilung OR jahressteuerbescheinigung OR freistellungsauftrag OR tagesgeld OR "
    "festgeld OR depot* OR kontoauszug OR coinbase"
)
# Frühere Standardsuche (Version 1.0.0/1.0.1) – wird automatisch durch die neue ersetzt
PAPERLESS_SUCHE_ALT = (
    "versicherung OR versicherungsschein OR beitragsrechnung OR police OR nachtrag OR bauspar* OR "
    "renteninformation OR rentenversicherung OR direktversicherung OR lebensversicherung OR altersversorgung OR "
    "standmitteilung OR jahressteuerbescheinigung OR freistellungsauftrag OR tagesgeld OR festgeld OR depot OR "
    "kontoauszug OR coinbase"
)

STANDARD = {
    CONF_PERSONEN: [],
    CONF_VERDIENER: [],
    CONF_KINDER: 0,
    CONF_VERANLAGUNG: "zusammen",
    CONF_STEUERBERATER: False,
    CONF_WOHNFLAECHE: 0,
    CONF_WOHNEIGENTUM: True,
    CONF_PAPERLESS: "",
    CONF_PAPERLESS_SUCHE: PAPERLESS_SUCHE,
    CONF_WEBDAV: "",
    CONF_DRIVE_ORDNER: "",
    CONF_IMAP: "",
    CONF_KRYPTO_BESTAND: "",
    CONF_KRYPTO_KURS: "",
    CONF_KRYPTO_WAEHRUNG: "",
    CONF_SPARPLAN: 0,
    CONF_INTERVALL: 12,
}

# Dienste
DIENST_AKTUALISIEREN = "aktualisieren"
DIENST_DATEN = "daten"
DIENST_VERTRAG = "vertrag_speichern"
DIENST_VERTRAG_ANLEGEN = "vertrag_anlegen"
DIENST_VERTRAG_LOESCHEN = "vertrag_loeschen"
DIENST_DOKUMENT = "dokument_zuordnen"
DIENST_ANTWORT = "befund_beantworten"
DIENST_ASSISTENT_OFFEN = "assistent_offen"  # ab 1.35.0: Befunde und offene Dokumente für „Zu entscheiden“
DIENST_ASSISTENT_ENTSCHEIDEN = "assistent_entscheiden"  # ab 1.35.0: Antwort aus dem peBs Assistenten
DIENST_FREISTELLUNG = "freistellung_speichern"
DIENST_ROLLE = "freistellung_rolle"  # Person: Ehepaar, eigener Pauschbetrag oder nicht zählen
DIENST_ERTRAG = "ertrag_speichern"
DIENST_KAUF = "krypto_kauf_speichern"
DIENST_PROBELAUF = "probelauf"
DIENST_AUFTRAG = "auftrag"  # Karte: Rückfrage stellen, abbrechen, entfernen, Vorschlag übernehmen, Aufgabe merken
DIENST_OFFENE_AUFTRAEGE = "offene_auftraege"  # Claude-Aufgabe: fällige Rückfragen mit allem Zusammenhang
DIENST_AUFTRAG_SPEICHERN = "auftrag_speichern"  # Claude-Aufgabe: Antwort mit Vorschlägen und Quellen speichern
DIENST_DOKUMENT_LESEN = "dokument_lesen"  # Claude-Aufgabe: Text eines Vertragsdokuments lesen (nur lesen)
DIENST_TARIF_TEXT = "tarif_text"  # Karte: Originalwortlaut der Tarife eines Vertrags (aus den Dokumenten)
# ab 1.30.0 die Zustände von „Zu tun“ im peBs Assistenten (hinweise.STATUS), dazu „spaeter“ (mit Tag) und „notiz“;
# die alten Werte gelten weiter (gewollt = nichts zu tun, geaendert = erledigt, zuruecksetzen = offen)
ANTWORTEN = ("offen", "zu_pruefen", "zu_klaeren", "wartet", "spaeter", "erledigt", "hat_sich_erledigt", "abgelehnt",
             "ignoriert", "falsch", "stimmt_nicht", "notiz", "gewollt", "geaendert", "zuruecksetzen", "ignorieren", "nichts_zu_tun", "nein")
# peBs-Verbund (ab 1.25.0): Zentrale im peBs Assistenten (ab 1.69.0, docs/verbund.md dort)
DIENST_VERBUND_EINTRAEGE = "verbund_eintraege"  # Befunde mit Stand, Thema, Bezügen und Link (nur Antwort)
DIENST_VERBUND_STATUS = "verbund_status"  # Stand aus der Zentrale (in einer anderen Integration erledigt …)
DIENST_VERBUND_KORREKTUR = "verbund_korrektur"  # ab 1.28.0: Dokument zurücknehmen oder anders zuordnen
DIENST_VERBUND_SUCHEN = "verbund_suchen"  # Verträge zu Bezügen anderer Integrationen (nur Antwort)
VERBUND_STATUS = ("offen", "erledigt", "ignoriert", "spaeter")
VERBUND_EREIGNIS = "pebs_verbund_geaendert"
VERBUND_ZENTRALE = "pebs_assistent"
AUFTRAG_AKTIONEN = ("neu", "abbrechen", "entfernen", "gelesen", "uebernehmen", "aufgabe", "erledigt_zurueck")

# Rückfragen an Claude – beantwortet von der geplanten Claude-Aufgabe des peBs Assistenten, die auch dessen
# Dokumente auswertet. Sofort-Start über dessen Dienst sofort_test (API-Token liegt nur dort).
ASSISTENT_DOMAIN = "pebs_assistent"
ASSISTENT_STARTEN = "claude_starten"  # ab peBs Assistent 1.4.0: Start mit Sammelpause, nach laufendem Lauf, Grenze
ASSISTENT_STATUS = "claude_status"  # ab 1.4.0: Sofort-Start möglich, Lauf unterwegs, wartende Start-Bitten
ASSISTENT_START = "sofort_test"  # ältere Fassungen: Start über den Test-Start
ASSISTENT_SENSOR = "sensor.pebs_assistent_in_arbeit"  # sofort_start, letzte_auswertung, naechster_lauf, wartet_…
AUFTRAG_UHRZEITEN = {"mittag": "12:00", "abend": "18:00", "morgen": "07:00"}  # heute Mittag, heute Abend, morgen früh
AUFTRAG_STUNDEN = (1, 2, 3, 6, 12)  # Auswahl „in … Stunden“ in der Karte (der Dienst nimmt 1–48)
AUFTRAG_LAEUFT_S = 60 * 60  # so lange gilt eine abgeholte Rückfrage als in Arbeit; danach ist sie wieder fällig
MAX_AUFTRAG_VERSUCHE = 3  # so oft wird eine Rückfrage abgeholt, danach gilt sie als gescheitert
MAX_SOFORT_JE_AUFTRAG = 2  # Sofort-Starts je Rückfrage, danach wartet sie auf den nächsten geplanten Lauf
MAX_AUFTRAEGE_JE_BEZUG = 20  # erledigte Rückfragen je Befund bzw. Vertrag
MAX_AUFTRAEGE = 300
AUFTRAEGE_AUFHEBEN_TAGE = 400
MAX_AUFTRAEGE_JE_ABRUF = 3
SOFORT_PAUSE_S = 30  # sammeln, damit mehrere Rückfragen kurz hintereinander nur einen Lauf starten
SOFORT_NACH_LAUF_S = 20  # nach der Meldung eines Laufs: noch offene Rückfragen erneut starten
SOFORT_LAEUFT_S = 20 * 60  # so lange gilt ein von hier gestarteter Lauf als unterwegs, wenn er sich nicht meldet
SOFORT_VORRANG_S = 20 * 60  # warten Dokumente im Assistenten, startet er selbst – so lange nicht zusätzlich starten
SOFORT_FEHLER_PAUSE_S = 30 * 60
SOFORT_MAX_STUNDE = 4  # eigene Bremse
RUECKFRAGEN_TAKT_S = 300
DOKUMENT_TEXT_KOPF = 20000  # Zeichen vom Anfang eines Dokuments für die Claude-Aufgabe
DOKUMENT_TEXT_ENDE = 3000  # und vom Ende, wenn es länger ist

# Paperless, WebDAV, IMAP
PAPERLESS_DOMAIN = "paperless_ngx"
WEBDAV_DOMAIN = "webdav"
IMAP_DOMAIN = "imap"
PAPERLESS_SEITE = 100
PAPERLESS_MAX = 600  # höchstens so viele Treffer der Suche prüfen
DRIVE_MAX_DATEIEN = 400
DRIVE_MAX_GROESSE = 150 * 1024 * 1024  # bis 1.46.1 15 MB – große Scans fehlten still

# Lange Läufe zwischendurch speichern (je so viele neu gelesene Dokumente), damit ein Neustart den Fortschritt nicht verliert
ZWISCHENSPEICHERN_JE = 10
DRIVE_TIEFE = 4
# Themen in peBs Ordnerstruktur (Dienst „ablageorte“), deren Ordner diese Integration in Synology Drive liest
DRIVE_THEMEN = ["versicherungen", "finanzen", "steuern", "vertraege", "behoerden/rente"]
DRIVE_ENDUNGEN = (".pdf", ".txt")
IMAP_SUCHE_GMAIL = "from:coinbase.com (subject:gekauft OR subject:verkauft OR subject:Sparplan)"
IMAP_MAX_NEU = 120
ZEITLIMIT_S = 60
