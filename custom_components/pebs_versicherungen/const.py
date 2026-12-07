"""Konstanten von peBs Versicherungen & Verträge."""

from __future__ import annotations

DOMAIN = "pebs_versicherungen"
NAME = "peBs Versicherungen & Verträge"
VERSION = "1.5.1"
REPO = "https://github.com/bryce2071/peBs-versicherungs-vertrags-bersicht"

# Karte (wird von der Integration ausgeliefert und auf allen Dashboards geladen)
STATIC_URL = "/pebs_versicherungen_dateien"
KARTE_DATEI = "pebs-versicherungen-karte.js"
KARTE_URL = f"{STATIC_URL}/{KARTE_DATEI}?v={VERSION}"
# Dateien aus Synology Drive öffnen (über Home Assistant, nur für Administratoren)
DATEI_URL = "/api/pebs_versicherungen/datei"

SIGNAL_NEU = f"{DOMAIN}_neu"
SPEICHER_VERSION = 1
# Ändert sich das Auslesen, werden alle Dokumente neu gelesen
LESER_VERSION = 5
START_VERZOEGERUNG_S = 90
PROBE_TEXT_MAX = 8000  # so viele Zeichen Text zeigt der Probelauf eines vorhandenen Dokuments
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
DIENST_FREISTELLUNG = "freistellung_speichern"
DIENST_ERTRAG = "ertrag_speichern"
DIENST_KAUF = "krypto_kauf_speichern"
DIENST_PROBELAUF = "probelauf"
ANTWORTEN = ("gewollt", "geaendert", "notiz", "zuruecksetzen")

# Paperless, WebDAV, IMAP
PAPERLESS_DOMAIN = "paperless_ngx"
WEBDAV_DOMAIN = "webdav"
IMAP_DOMAIN = "imap"
PAPERLESS_SEITE = 100
PAPERLESS_MAX = 600  # höchstens so viele Treffer der Suche prüfen
DRIVE_MAX_DATEIEN = 400
DRIVE_TIEFE = 4
DRIVE_ENDUNGEN = (".pdf", ".txt")
IMAP_SUCHE_GMAIL = "from:coinbase.com (subject:gekauft OR subject:verkauft OR subject:Sparplan)"
IMAP_MAX_NEU = 120
ZEITLIMIT_S = 60
