# Hinweise für Claude

**Erster Schritt bei jeder Änderung** (Regel des Nutzers vom 2.1.2027): die Prüfliste durchgehen – `docs/pruefliste.md` im Repo
peBs-ha-assistent. Sind alle festen Regeln in dieser Karte enthalten und richtig umgesetzt, und stimmen die Hilfetexte hinter dem
Fragezeichen noch? Was fehlt oder falsch ist, gleich mit ändern und ihm danach sagen. Schnellprüfung (zeigt nur Abweichungen):
`python werkzeuge/karten_pruefen.py <Repo-Ordner>` im Repo peBs-ha-assistent.

## Versionsnummern und Releases

- Umbenannt am 28.12.2026: Das Repo hieß bis dahin `peBs-versicherungs-vertrags-bersicht`. GitHub leitet alte Adressen weiter; der Marketplace
  behält in Home Assistant Ordner, Domain und Karten-Adresse unverändert – dort heißt also nichts neu.
- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein (der Test `tests/test_paket.py` prüft das):
  - `custom_components/pebs_versicherungen/manifest.json` („version“)
  - `custom_components/pebs_versicherungen/const.py` (`VERSION`)
  - `custom_components/pebs_versicherungen/frontend/pebs-versicherungen-karte.js` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“, z. B. `1.0.0`). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes, die Home Assistant im Update-Dialog zeigt – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release, und der Marketplace in Home Assistant bietet kein Update an; die Action schlägt dann fehl. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release in der Liste zeigt (`gh api repos/bryce2071/peBs-ha-versicherungs-vertrags-uebersicht/releases --jq '.[0].tag_name'`), dann im Marketplace `update_information` und `download` für dieses Repo. Den Neustart nie selbst auslösen, sondern in die Neustart-Zentrale eintragen (`pebs_logs_auswertung.neustart`: vor der Installation `aktion: arbeite`, danach `aktion: wunsch`; Regel seit 29.12.2026).
- Andere Chats arbeiten parallel an diesem Repo: vor dem Push `git fetch`. Liegt `main` weiter, darauf rebasen und die
  Nummer über den neuesten Tag heben (am 7.12.2026 wurde so aus 1.4.1 die 1.5.1, weil inzwischen 1.5.0 erschienen war).
- Vor dem Neustart prüfen, ob gerade ein Update installiert wird oder ein Backup läuft (Wunsch des Nutzers) – dann warten
  und Bescheid sagen. `ha_restart` antwortet oft mit „Bad Gateway“, obwohl der Neustart läuft: nicht wiederholen, ein,
  zwei Minuten warten und mit dem Dienst `daten` (`teile: ["version"]`) prüfen, ob die neue Nummer läuft.

## Erklärungen in der Karte

- Jede neue oder geänderte Funktion auch in den zugeklappten Erklärungen der Karte beschreiben – „Wichtig zu wissen“ (`_hilfeAllgemein`) und „So funktioniert's“ des betroffenen Tabs (`_hilfeTab`) –, damit man sie später nachlesen kann.
- Seit 1.34.0 stehen alle Erklärungen nur noch hinter dem Fragezeichen über der Karte (siehe „Fragezeichen und Zahnrad“) – nicht wieder in den Tab bauen.
- Auf jeder beteiligten Seite: Nutzt eine Funktion eine andere Integration (z. B. „Als Aufgabe“ → peBs Familienaufgaben), auch dort in deren Karte erklären.

## Datenschutz

- Das Repo ist öffentlich: keine echten Vertragsnummern, Beiträge, Namen, Kennzeichen oder Dokumenttexte in Code, Tests oder Commits. Tests nutzen erfundene Beispiele.
- Vor jedem Commit den Diff darauf prüfen – auch Commit-Texte und Testdaten, die aus echten Dokumenten abgeschrieben
  sind. Am 7.12.2026 musste deshalb die Git-Historie neu geschrieben werden (1.3.2, alte Releases und Tags gelöscht).
- Die Integration liest nur (Paperless, WebDAV, IMAP mit `readonly`/`BODY.PEEK`) und speichert keine Zugangsdaten.

## Aufbau

- Reine Logik ohne Home Assistant (testbar mit `python -m pytest tests`): `auslesen.py` (Dokumenttext → Fakten), `vertraege.py` (Belege → Verträge mit Preisverlauf), `pruefung.py` (Befunde), `steuern.py`, `krypto.py`, `diagramme.py`, `wissen.py` (Richtwerte und Quellen mit Stand), `rueckfragen.py` (Rückfragen an Claude: Zeitpunkte, Start-Entscheidung, Antworten prüfen, Zusammenhang für die Aufgabe).
- Zahlungen ab 1.23.0: `konto.py` ordnet Abbuchungen zu (Vertragsnummer; „bisher: alte Nummer“ und Vorgänger/Nachfolger →
  der neuere; ohne Nummer nur Versicherer + genau passender Beitrag bei genau einem Vertrag, `wie: "betrag"`).
  `zahlungen.py` beurteilt je Vertrag, seit wann keine Zahlung mehr kam (`v["zahlung"]`: letzte, bezahlt_bis, faellig,
  verpasst, urteil, indizien, text) und setzt bei „vermutlich beendet“ den Status (sicher → beendet, sonst unklar) –
  nie gegen eine eigene Angabe oder ein „Läuft noch“ (Antwort `gewollt` auf den Befund `zahlung:<id>:<letzte>`).
  `beurteilen` läuft in `vertraege.zusammenfuehren` vor `_abgeleitet`, `texte` nach dem Benennen. Wunsch des Nutzers:
  bei Verträgen immer auch prüfen, wie lange es keine Zahlung mehr gab – auch Claude bekommt das mit
  (`rueckfragen.ZAHLUNGEN_PRUEFEN` in `offene_auftraege`).
  Nach einem Neustart fehlt der Finanzguru-Export bis zum ersten Abruf (ab 1.23.1): Solange `konto_laedt` gilt
  (`not status["letzter_abruf"]`), läuft `zusammenfuehren` mit `zahlungen_pruefen=False` (kein Urteil, kein
  Statuswechsel), `_historie` erledigt keine `zahlung:`-Befunde, und die Karte zeigt beim Vertrag einen Lade-Hinweis.
- Sparten ab 1.28.1 (`vertraege._vertrag_bauen`): Ist die häufigste Sparte eine Vorsorge (bAV, Lebensversicherung …),
  zählen nur Vorsorge und Existenz (z. B. BU) – „Kfz“ oder „Rechtsschutz“ stehen in solchen Schreiben nur am Rand. Sonst
  steht „kfz“ wie bisher vorne. Nicht bei Teilen mit Beitrag und nicht bei Sparten aus der Übersicht.
- Beitragserhöhungen ab 1.27.1 (`pruefung._preis`): Am Vertrag steht nur das jüngste Sonderkündigungsrecht;
  `_sonderkuendigung_zu` gibt es nur der Erhöhung, die dem Zugang am nächsten liegt (höchstens `SONDERKUENDIGUNG_TAGE`).
  `_inflation_text` nennt immer das Jahr; ohne neuen Jahreswert in `wissen.VPI` zählt die letzte bekannte Jahresrate.
- Bezahlt, aber kein Vertrag ab 1.24.0: `konto.zuordnen` sammelt Abbuchungen ohne Treffer (`_ohne`, wird in
  `vertraege.zusammenfuehren` herausgenommen), `zahlungen.ohne_vertrag` fasst sie je Nummer im Zweck zusammen
  (`konto["ohne_vertrag"]`, nur laufende Reihen; Umbuchungen, Krypto und `versicherung: False` – reine Sparbuchungen
  aus dem Finanzguru-Export, gesetzt im Koordinator – zählen nicht). Befund `ohne_vertrag:<schluessel>` in
  `pruefung.pruefen(..., konto=...)`; Knopf „Dokument hochladen“ nutzt `window.pebsAssistent.oeffnen` (peBs Assistent
  führt die Karten, die das nutzen, in seiner CLAUDE.md – ändert sich `oeffnen`, hier mitziehen).
- Tarife (bis 1.11.1, Chat vom 8.12.2026): `tarife.py` liest je Vertrag die Tarife mit Kurzfakten (`lesen`; gespeichert
  werden nur diese). Den vollständigen Originalwortlaut („Originalbeschreibung“ in der Karte) liefert `originaltext`
  erst auf Abruf über den Dienst `tarif_text` (`koordinator.async_tarif_text`) – mit Leistungsübersicht (Tabellen:
  `bloecke(…, tabelle=True, koepfe=…)`, Köpfe = Tarifname und Merkmale) und dem passenden Kapitel der Bedingungen
  (`bedingungen_text`). Erkannte Aufbauten und Regeln stehen im Kopf von `tarife.py`, erfundene Beispiele in
  `tests/test_tarife.py`. Karte: `_tarifeHtml`, `_tarifTextLaden`.
- Home-Assistant-Teil: `koordinator.py` (Abläufe, Speicher, Dienste), `auftraege.py` (Rückfragen: Dienste, Zeitplan, Sofort-Start über `pebs_assistent.claude_starten`/`claude_status`, bei älteren Assistenten `sofort_test`; getestet mit den Attrappen in `tests/ha_attrappe.py`), `quellen.py` (Paperless, WebDAV, IMAP), `config_flow.py`, `sensor.py`, `button.py`, `calendar.py`, Karte in `frontend/`.
- `finanzguru.py` (Finanzguru-Export lesen) ist dieselbe Datei wie in peBs Kontoauszüge (dort das Original samt
  `tests/test_finanzguru.py`) und Strom & Wasser – Änderungen dort machen und hierher kopieren. Seit 1.5.2 (7.12.2026)
  verdeckt sie IBANs in Empfänger und Verwendungszweck (`ohne_iban`, „DE…1234“). Abweichung (Stand 27.12.2026): hier
  liefert `krypto_zahlungen` zusätzlich `umbuchung` – beim Übernehmen einer neuen Fassung erhalten.
- Drive-Ordner ab 1.21.0 zentral: `ablageorte.py` (gleiche Datei in peBs Kontoauszüge, Krankenkassenleistungen und
  Strom & Wasser – dort mitziehen) fragt `pebs_ordnerstruktur.ablageorte` nach den Ordnern der Themen in
  `const.DRIVE_THEMEN`; eingetragene Ordner kommen dazu, die eigene Namenssuche nur ohne beides. `quellen.webdav_liste`
  überspringt fehlende Ordner (`fehlend`) – Fehler erst, wenn keiner da ist.
- Rückfragen beantwortet die geplante Claude-Aufgabe des peBs Assistenten (Repo peBs-ha-assistent). Ändern sich die Dienste `offene_auftraege`, `dokument_lesen`, `auftrag_speichern` oder ihre Felder: `docs/rueckfragen-vorlage.md` und die Anweisung der eingerichteten Aufgaben (planmäßig und Sofort) mit anpassen. Die ganze Anweisung muss unter 20.000 Zeichen bleiben (der Editor auf claude.ai schneidet längere ab) – Ergänzungen knapp halten.
- Ändert sich das Auslesen so, dass alte Ergebnisse falsch wären: `LESER_VERSION` in `const.py` erhöhen – dann werden alle Dokumente neu gelesen.
  Das dauert lange und bremst Home Assistant spürbar (alle Texte aus Paperless und Drive neu holen) – nur erhöhen, wenn
  alte Ergebnisse wirklich falsch wären; zum Ausprobieren den Dienst `probelauf` nehmen (siehe unten).
- Zahlen in `wissen.py` (Richtwerte, Steuerwerte, Garantiezins, Verbraucherpreisindex) immer mit Quelle und Stand pflegen; Texte sachlich, keine Produktempfehlungen.

## Grundregeln des Auslesens (1.0.0 bis 1.0.4, Chat vom 5./6.12.2026)

Gelten weiter; beim Umbau von `auslesen.py`/`vertraege.py` erhalten (Tests in `tests/test_auslesen.py` und
`tests/test_vertraege.py` mit erfundenen Beispielen).

- Quellen der ersten Fassung: Paperless über die Volltextsuche mit Platzhaltern (`const.PAPERLESS_SUCHE`, z. B.
  `*versicherung`, weil Komposita sonst fehlen) plus Abgleich über Titel, Korrespondent und Dokumenttyp aller Dokumente
  (`quellen.paperless_liste`, `META_MUSTER`); Synology Drive per WebDAV (Zugang der webdav-Integration, ohne Angabe der
  erste Eintrag; Ordner heute über `ablageorte.py`, siehe oben); Gmail per IMAP nur lesend für Coinbase-Kaufmails
  (`krypto.kaufmail_lesen`); Bestand und Kurs aus den Coinbase-Sensoren. Die Karte steht im Dashboard „Finanzen“, Tab
  „Versicherungen“.
- Dokumentart (`auslesen.dokument_art`): zuerst Bankauszug, dann die Regeln `_ART_REGELN` auf den Titel, dann
  Angebot/Antrag im Titel, dann dieselben Regeln auf den Textanfang, Angebot/Antrag zuletzt. „Angebot“/„Antrag“ zählen
  nur als ganzes Wort (`_ANGEBOT`, „beantragt“ ist kein Antrag). Ein Titel wie „Versicherungsschein zum Antrag …“ bleibt
  Police.
- Kontoauszüge der Bank (`auslesen.bankauszug`: Kontoauszug/Umsätze + Buchungstag/Kontostand + Lastschrift/Gutschrift;
  nicht bei Bauspar, Versicherungsschein, Depot im Kopf) → Art `bankauszug`, keine Verträge. Ihre Abbuchungen nennen
  Versicherer und Nummern und erzeugten sonst Schein-Verträge. Jahreskontoauszüge von Bausparverträgen bleiben
  `kontoauszug`. (Zahlungen kommen seit 1.23.0 aus dem Finanzguru-Export, nicht aus diesen PDFs.)
- Angebote und Anträge (`vertraege._vertrag_bauen`): Sie hängen am Vertrag, bestimmen ihn aber nur, wenn es sonst kein
  Dokument gibt – sonst würden angebotene Beiträge oder nur angebotene Sparten übernommen. Beispiel: Ein Antrag für einen
  Zweitwagen nennt die Nummer des Erstvertrags; Beginn und Hauptfälligkeit daraus gehören nicht zum Erstvertrag.
  Ausnahme Produktname: aus dem Antrag vor dem der Übersicht.
- Nur aus Angeboten/Anträgen bekannt → Status `unbestaetigt`: zählt nicht zu Beiträgen, Vermögen, Steuern und den
  meisten Prüfungen (Befund `daten_unbestaetigt`). Ausnahme: Ein Änderungs- oder Erhöhungsantrag bzw. „zur Versicherung
  Nr.“ (`_ANGEBOT_BESTAND` → `beleg["bestand"]`) betrifft einen bestehenden Vertrag. `_unbestaetigte_zuordnen` setzt
  `vermutlich_zu`, wenn genau ein bestätigter Vertrag desselben Versicherers mit gemeinsamer Sparte passt; die Karte zeigt
  „Vermutlich“ mit dem Knopf „Dokumente dort zuordnen“ (Dienst `dokument_zuordnen` je Dokument).
- Produktnamen (`_PRODUKTE`) nur, wenn sie zur Sparte passen: BOXflex nur Sach- und Personenversicherungen,
  IndexGarant/bAV Strategie plus nur bAV, CLIP nur Lebensversicherung, mobil komfort nur Kfz.
- Nummern nach „Schaden-“ oder „Vorgangs-“ sind keine Vertragsnummern (`nummern`).
- Feste Laufzeit: Liegt `ablauf` nach der nächsten Hauptfälligkeit, ist erst zum Ablauf ordentlich kündbar
  (`v["mindestlaufzeit"]`, Karte: „feste Laufzeit – vorher nur Sonderkündigung“).
- Hauptfälligkeit (1.0.4) auch in der Form „jeweils zum 01.01.“ bzw. „ist der 1.1.“.

## Dokumente, Dateien und doppelte Verträge (1.1.0 bis 1.5.1, Chat vom 7.12.2026)

- Wünsche des Nutzers: „übernehmen“ nur, wenn man etwas geändert hat; AXA-Policen und -Auskünfte lesen; bei doppelten
  Verträgen in den Kontoauszügen nachsehen, ob der ältere nicht mehr abgebucht wird – „dann wäre es ja gelöst“; im Tab
  Dokumente klar sehen, wo noch etwas zu tun ist; Dateien aus Synology Drive schnell öffnen.
- Zuordnen ohne lesbare Daten (1.1.0): `auslesen.nummern_im_titel` (Vertragsnummer im Titel bzw. Dateinamen, auch in
  Teilstücken; seit 1.3.2 nicht mit einer Jahreszahl daneben verschmolzen) → `vertraege._ohne_daten_verknuepfen`.
  Karte: „übernehmen“ erscheint erst, wenn die Auswahl geändert wurde.
- AXA (1.1.0/1.2.0): Anker „(…versicherung) :“ für Policen; `auslesen._axa_auskunft` liest aus Auskunftsschreiben
  Rückkaufswert und Darlehen (`_betraege_danach`); ein nur angebotenes Policendarlehen (`_DARLEHEN_ANGEBOT`) zählt nicht.
- Kontoauszüge als PDF (1.2.0): `auslesen.kontoauszug_lesen`, Konto aus dem Dateinamen (`konto.konto_aus_titel`),
  abgedeckte Zeiträume `konto.zeitraeume_zusammenlegen` – nur aus Konten mit Abbuchungen (1.3.1: jährliche Auszüge eines
  Sparkontos verlängerten sonst die Abdeckung).
- Doppelte Verträge (1.2.0–1.3.2): `konto._doppelte_pruefen` vergleicht je zwei laufende Verträge gleicher Art
  (`_vergleichen`, Ergebnis in `v["konto_vergleich"]`: `beendet` – der ältere wurde zu einem abgedeckten Termin nicht
  mehr abgebucht –, `offen` – Auszüge reichen nicht –, `beide` – beide werden abgebucht –, `nur_alt` – nur der ältere).
  Bei `beendet` Status „beendet“ und Nachfolger/Vorgänger, nie gegen eine eigene Statusangabe. Texte schreibt
  `konto.hinweise` (nach dem Benennen, mit Namen); `pruefung._konto_hinweise` hängt sie an die Befunde „doppelt“.
- Tab Dokumente (1.3.0): `_dokStatus` – grüner Haken = zugeordnet, nichts offen; rotes Ausrufezeichen = Entscheidung
  nötig, mit Grund; offene oben, ihre Zahl rot am Tab; bei Drive-Dateien der Ordner (`_ordner`).
- Dateien aus Synology Drive öffnen (1.4.0/1.5.1): `datei.py` – Ansicht `/api/pebs_versicherungen/datei/<Kurzform>[/<Name>]`
  mit `requires_auth`, nur für Administratoren und nur für `drive:`-Schlüssel aus `daten["belege"]` (kein freier Zugriff
  auf die NAS); holt die Datei mit dem WebDAV-Zugang. Kurzform = `vertraege.datei_id` (base64url), der Name dahinter ist
  nur für Downloads (Karte: `sicherName`); `Content-Disposition` mit ASCII-`filename` (`vertraege.dateiname_ascii`) und
  `filename*`. Karte: `_linksSignieren` (WS `auth/sign_path`, `LINK_GUELTIG_S` = 6 h, nur für Administratoren),
  Links an Titel (`_dateiTitel`) und Ordnerzeile (`_dateiPfad`). Seit 1.42.0 öffnet die
  gemeinsame Ansicht des Assistenten PDFs, Bilder und Text (`_ansehenDatei`); nur ohne ihn gilt `_dateiOeffnen`: im Browser normaler Link in neuem Tab;
  in der Android-App (`window.externalApp` bzw. User-Agent „Home Assistant/“) `location.assign` – ein Link mit
  `target="_blank"` tat dort nichts; die App gibt die Adresse an den Browser weiter bzw. lädt die Datei herunter.
- Diagnose dazu: `datei_abrufe` (letzte 20 Abrufe: Zeit, Programm, Ergebnis – ohne Dateinamen) im Dienst `daten` und in
  der Diagnose; `vertraege.programm` erkennt App, Browser und Download-Manager am User-Agent. Passiert beim Öffnen
  nichts: zeigt, ob und womit die Datei abgerufen wurde.
- Versionshinweis (1.5.1): `_versionHinweis` vergleicht `daten.version` mit der Kartenversion – „Neu laden“, wenn noch eine
  alte Karte läuft, „Home Assistant neu starten“, wenn die Integration älter ist. Drucken meldet sich in der App, statt
  still nichts zu tun (`window.open` liefert dort nichts).
- Dienste für Claude (1.4.0): `daten` mit `teile` (Schlüssel, auch `status.zustand`) und `felder` (`__init__._auswahl`)
  für kleine Abfragen; `probelauf` mit `text` oder `dokument` (Schlüssel bzw. Suche in den gelesenen Belegen,
  `koordinator._belege_suchen`, Text über `async_text_holen`, Ausschnitt mit `ab`) – zeigt, was das Auslesen ergibt,
  ohne etwas zu speichern.
- Tests: `tests/test_auslesen.py`, `tests/test_vertraege.py` (u. a. `test_dateiname_ascii`, `test_programm_aus_user_agent`).
- Erklärt zugeklappt seit 1.32.2: „Wichtig zu wissen“ (Punkte „Doppelte Verträge“ und „Dateien aus Synology Drive
  öffnen“), „So funktioniert's“ im Tab Dokumente (Zuordnen über die Nummer im Dateinamen, Öffnen über Namen und
  Ordnerzeile samt Android-App, „Neu laden“, Drucken nur im Browser) und im Tab Prüfung (Punkt „Doppelte Verträge“).

## Bereiche und Zahlen in der Prüfung (ab 1.27.0)

- `_tab_pruefung`: je Schwere ein `section.gruppe` (Farbe `--f` aus `STATUS_FARBE`) mit Anzahl `.g-zahl` und oben die
  Aufteilung `.g-summe` (Sprung `zu-gruppe`). Die Summe muss `sensor.pebs_versicherungen_offene_befunde` entsprechen –
  dieselbe Zahl zeigt „peBs Menü-Zahlen“ (`www/peBs-menue-zahlen/`) im Menü, am Tab und am Reiter. `.g-zahl` sieht aus wie
  dort Orange; nicht `.zahl` nennen, das färbt „peBs Menü-Zahlen“ grau.

## Position halten (gemeinsamer Baustein)

- `PebsPosition` steht vor den übrigen gemeinsamen Bausteinen und ist in allen peBs-Karten gleich (zuletzt aus peBs
  Einkäufe, Stand 28.12.2026) – Änderungen in allen Karten mitziehen. Eingebunden mit `PebsPosition.anbinden(this.shadowRoot)`
  direkt nach `attachShadow`: Was angetippt wurde, bleibt beim Neuzeichnen an seiner Stelle (verschwindet es, rückt das
  Nächste nach); ohne Tippen bleibt stehen, was oben im Bild ist. Eigenes Rollen, Mausrad, Tasten und eine Größenänderung
  des Bildes (Handy-Tastatur) beenden den Halt.
- Von selbst rollt die Karte nur über `PebsPosition.zeigen(el)`: nur so weit, dass der Anfang zu sehen ist
  (`{ ganz: true }`: das ganze Element, wenn es passt) – kein `scrollIntoView` mit `block: "start"`/`"center"`, nie von
  selbst ganz nach oben. `{ oben: true }` nur für Sprünge aus einer anderen Karte (Link mit Parameter).
- `PebsPosition` ab 1.26.1: fängt `wurzel.innerHTML = …` ab und hält die Höhe der Karte, bis die neue `ha-card` ihren
  Inhalt zeigt (Lit zeichnet erst im nächsten Microtask – vorher rollte die Seite beim Tippen ganz nach oben); beim
  Tippen gelten zuerst Elemente mit `data-…`/`id`, dann erst Klassen. Gleich in allen peBs-Karten (seit 24.12.2026).
- `PebsPosition` ab 1.32.4 (28.12.2026) wieder gleich wie in allen peBs-Karten (aus peBs Einkäufe): kennt „Weitere zeigen“-Knöpfe: Mit dem Attribut `data-pebs-weiter` am Knopf (bei Umschaltern nur zugeklappt) hält er fest, was über dem Knopf steht, und neue Zeilen wachsen nach unten.

## ✕ zum Leeren (ab 1.18.0, gemeinsamer Baustein)

- Wunsch des Nutzers (8.12.2026): in jedem Eingabe- und Suchfeld ein ✕ zum Löschen des Eingetippten. `PebsLeeren` in
  `custom_components/pebs_versicherungen/frontend/pebs-versicherungen-karte.js` steht vor „Markieren und kopieren“ und ist in allen peBs-Karten mit Eingabefeldern gleich (am 8.12.2026 in
  14 Repos eingebaut) – Änderungen in allen Karten mitziehen; für neue Karten unverändert aus einer bestehenden nehmen.
  Eingebunden mit `PebsLeeren.anbinden(this.shadowRoot)` direkt nach `new PebsMarkieren(…)`. Neue Felder brauchen nichts: Der Baustein kennzeichnet sie selbst (MutationObserver, Attribut `data-pebs-x`).
- Verhalten: Steht etwas im Feld, zeigt es rechts ein ✕ – in Suchfeldern immer (`type="search"` oder „such“, „search“,
  „filter“ in Name, Klasse, Platzhalter bzw. `data-*` → `data-pebs-x="suche"`), in anderen Feldern nur mit Fokus, am
  Rechner auch beim Darüberfahren. Schmale Felder (unter 110 px, `data-pebs-x-eng`) bekommen ein kleineres ✕,
  mehrzeilige eins oben rechts (links vom Rollbalken). Tipp aufs ✕: Feld leer, `input` sofort, `change` beim Verlassen
  des Felds wie beim Tippen – oder sofort, wenn es nicht ausgewählt war; ein nicht ausgewähltes Suchfeld bekommt dabei
  keinen Fokus (am Handy geht keine Tastatur auf). Strg+Z gleich danach holt den Text zurück.
- Technik: Das ✕ ist ein Hintergrundbild im Feld (kein zusätzliches Element, das Layout bleibt); der Tipp in seinen
  Bereich wird in der Capture-Phase der Wurzel abgefangen (`pointerdown`, `mousedown`, `click`). Felder ohne Platzhalter
  bekommen `placeholder=" "`, damit `:placeholder-shown` „leer“ erkennt.
- Seit 28.12.2026 (Version 1.32.3): Kommt kein `pointerdown` an, prüft `mousedown` den Tipp – am Handy schluckt der
  Griff zum Vergrößern niedriger Textfelder (unten rechts, für Finger rund 30 px groß) sonst die Berührung, nur
  `mousedown` und `click` kommen an. Das betraf vor allem niedrige Textfelder (etwa 2 Zeilen ohne `min-height`).
- Ohne ✕ bleiben Datum und Uhrzeit, Haken, Schieber und Dateiauswahl, schreibgeschützte Felder und Felder mit
  `data-pebs-x="aus"` – für Felder mit eigenem Knopf zum Leeren (hier keins).
- Erklärt zugeklappt unter „Wichtig zu wissen“ (Punkt „✕ zum Leeren“).

## peBs-Verbund (ab 1.25.0)

- Zentrale im peBs Assistenten (ab 1.69.0, Beschreibung dort in `docs/verbund.md`). `verbund.py` (ohne HA):
  Bezüge je Befund aus seinen Verträgen (`vertragsnr:` nur Buchstaben/Ziffern groß, `paperless:` der Dokumente,
  schwach `haendler:` Versicherer), Thema = Regel, außer `preis` → `preiserhoehung` (wie „Teurer: …“ in peBs
  Kontoauszüge – dieselbe Beitragserhöhung wird gemeinsam erledigt), Stand (ab 1.30.0 aus den Zuständen von „Zu tun“, siehe unten; aus der Zentrale gesetzt mit `antwort.verbund`), `suchen` (Verträge zu `vertragsnr:`/`paperless:`).
  Koordinator: `b["bezuege"]` nach `pruefung.pruefen`, Dienste `verbund_eintraege`, `verbund_status`
  (`async_verbund_status`: erledigt/ignoriert → Antwort mit diesem Zustand und `verbund`; offen nimmt nur zurück, was die
  Zentrale gesetzt hat), `verbund_suchen`; eigene Antworten meldet `_verbund_melden` an `pebs_assistent.verbund_status`,
  nach jeder Auswertung Ereignis `pebs_verbund_geaendert`. Karte: gemeinsamer Baustein `PebsVerbund` (gleich in allen
  peBs-Karten, nach „Weitergeben“) unter jedem Befund (`_verbundBefund`) und im aufgeklappten Vertrag
  (`_vertragBezuege`), Marke „Erledigt in … am …“, Sprung `?pebs_befund=<id>` / `?pebs_vertrag=<id>`
  (`_sprungLesen`, `_sprungAusfuehren` – wartet auf die Daten). Test: `tests/test_verbund.py`.

## Befunde abhaken wie „Zu tun“ (ab 1.30.0)

- Wunsch des Nutzers (20./27.12.2026): Hinweise in allen peBs-Integrationen im gleichen Stil und mit denselben Antworten
  wie „Zu tun“ im peBs Assistenten (Vorlage peBs Krankenkassenleistungen 1.14.0, gleich in peBs Kontoauszüge 1.47.0
  und Strom & Wasser 1.26.0).
- `hinweise.py` (ohne HA, wie in peBs Kontoauszüge; hier zusätzlich `ALIAS`/`ALT` für `gewollt` → `hat_sich_erledigt`
  „nichts zu tun“ und `geaendert` → `erledigt`; eine alte Antwort aus der Zentrale behält deren Stand): Zustände,
  `antwort_neu` („spaeter“ = status offen + Tag, ohne Tag 30 Tage), `stand`, `VERBUND`, `text`, `umstellen`/`neu_lesen`
  (Antworten bis 1.29: {art gewollt|geaendert|notiz}, `async_laden` stellt um).
- `pruefung.pruefen`: `b["antwort"]` = Stand (nur wenn beantwortet), `b["offen"]` = stand.offen. `verbund.status(b, heute)`
  aus gespeicherter Antwort oder Stand. `zahlungen.beurteilen`: „Läuft noch“ = erledigt oder nichts zu tun am Befund
  `zahlung:<id>:<letzte>`. Dienst `befund_beantworten` (Schema `const.ANTWORTEN` mit den alten Werten, Feld `spaeter`)
  → `koordinator.async_beantworten` (Antwort ok, status, spaeter, text, vorher). Vorschläge von Claude in den Rückfragen
  bleiben `gewollt`/`geaendert`/`notiz` (`rueckfragen.BEFUND_ANTWORTEN`) – die Anweisung der Claude-Aufgabe muss nicht
  geändert werden.
- Karte: Konstanten wie in den anderen peBs-Karten mit Hinweisen (`AUFGABE_STATUS` … `statusWahl`); `_hHaken` (Kreis in
  `.b-kopf`), `_befundStand` (Chips, `select.st-wahl[data-hinweis]`, Notiz), `_befundAntwortKnoepfe` (nur noch Knöpfe
  mit eigener Wirkung, nur an nicht abgeschlossenen: „Dokument hochladen“/„Nicht aufnehmen“, „Läuft noch“/„Ist
  beendet“ – „Nicht aufnehmen“ und „Läuft noch“ über `h-setzen` = nichts zu tun mit Notiz), `_hSpaeterHtml`,
  `_hBereichHtml` „Zurückgestellt“/„Erledigt“ im Tab Prüfung (`pr-…`) und bei den Freistellungsaufträgen (`fsa-…`),
  Aktionen `h-…` in `_hAktion`, `_hAntwort` (callWS, Rückgängig), `_meldung(text, aktion)`/`_meldungInhalt`. Hilfe:
  „Wichtig zu wissen“ und Tab Prüfung. Test: `tests/test_hinweise_status.py`.

## Zeitgeber erst nach dem Start (ab 1.26.2, gemeinsamer Baustein)

- `nach_start.py` ist in allen Integrationen mit diesem Baustein gleich (Änderungen überall mitziehen): `async_call_later`
  und `async_track_time_interval` von dort statt aus `homeassistant.helpers.event` nehmen – `tests/test_nach_start.py`
  prüft das. Die Zeit läuft erst ab dem fertigen Start. Grund: Home Assistant wartet am Ende des Starts auf alle
  angemeldeten Aufgaben, höchstens 5 Minuten; das Einlesen hielt den Start so lange auf. Auch der erste Lauf beim Start
  gehört dahin – kein `hass.async_create_task` in `async_start`.
  Eingebaut in (Stand 27.12.2026): Assistent, Kostenaufstellung, Versicherungen, Strom & Wasser, Gehaltsabrechnungen,
  Kontoauszüge, Krankenkassenleistungen, Diabetes-Live, Hausanalyse, Garantieablaufliste, Google Play, Laborwerte,
  Einkäufe, Update-Überwachung, Grundlast, YouTube-Serien, FRITZ!Box-Infos, BVB-Infos, Geräteverwaltung. Bewusst nicht:
  YourLoops und Medikamente (Alarme und Erinnerungen sollen nach einem Neustart nicht später kommen), Warmwasser und
  Aquarium (Steuerung), Logs-Auswertung (misst den Start selbst); Fahrtenbuch und Dawarich warten schon selbst mit
  `async_at_started`; die übrigen haben beim Start keine solche Aufgabe.

## Getrennte Verbindungen zur NAS (ab 1.32.1, gemeinsamer Baustein)

- `verbindung.py` ist in peBs Strom & Wasser, Krankenkassenleistungen, Kontoauszüge und Versicherungen gleich (bis auf den
  ersten Satz; Änderungen in allen vier mitziehen). Anlass (27.12.2026): Kurz nach dem Start trennte die NAS
  Verbindungen; aiohttp wiederholt PROPFIND nicht von selbst, und `aiohttp.ClientError` ist kein `OSError`.
- `@nochmal` an jedem lesenden Abruf in `quellen.py` (neue ebenso): bis zu drei Versuche (`PAUSEN_S`), dann
  `Verbindungsfehler` (ein `OSError`). Nie an Aufrufe, die auf dem Server etwas ändern. Zeitüberschreitungen werden nicht
  sofort wiederholt.
- `koordinator._alles_holen` (Zeitplan): Gab es Ausfälle (`verbindung.ausfaelle()`), holt es nach `NACHHOLEN_S` alles noch
  einmal, höchstens `NACHHOLEN_MAX`-mal. Scheitert die Ordnersuche, wird ihr Ergebnis nicht gemerkt.
- Hier: `_holen` fängt jede Quelle einzeln ab; fehlt der Finanzguru-Export nur wegen eines Ausfalls (`_export_fehlt`),
  gilt `konto_laedt` – sonst sähen Verträge ohne Zahlungen aus wie beendet.
- Tests: `tests/test_verbindung.py`.

## Korrigieren aus dem peBs Assistenten (ab 1.28.0)

- Dienst `verbund_korrektur` (Vertrag: `docs/verbund.md` im Repo peBs-ha-assistent, Punkt 9; `aktion` stand | weg | zurueck |
  aendern | annehmen, `paperless_id`/`dokument`, `id`, `wert`). „Keine Versicherung“ nimmt ein Dokument heraus, „Anderer Vertrag“ ordnet es dem richtigen zu. Code: `koordinator.async_verbund_korrektur`: `zuordnung` „ignorieren“ bzw. Vertrag, die frühere Zuordnung in `zuordnung_vorher`.
  Die Karte des Assistenten zeigt die Knöpfe unter „Verarbeitet und weitergeleitet an“ – ändern sich Felder, dort mitziehen.

## Dubletten (Regel für alle peBs-Integrationen, festgelegt am 27.12.2026)

- Wunsch des Nutzers: Vor jedem automatischen Anlegen oder Übernehmen prüfen, ob es das schon gibt.
  - Sicher doppelt: das neue Exemplar von selbst weg, das ältere bleibt mit allem, was daran hängt. Nur eine Meldung
    „… war eine Dublette“ – keine Aufgabe, zählt nirgends mit –, mit „Zurückholen“, wo es geht.
  - Unsicher: eine Frage „Ist das doppelt?“ mit Ja und Nein und beiden Dokumenten bzw. Einträgen direkt darunter
    (nebeneinander, am Handy untereinander). Nur dann eine Aufgabe.
  - Anderes Datum, anderer Betrag, andere Nummer oder eine andere Person im Haushalt: kein Doppel, keine Frage.
- Dokumente (Paperless, Synology Drive) prüft und löscht nur peBs Assistent; hier geht es um die eigenen Einträge.
  Vorbild: Repo peBs-ha-assistent, `dubletten_logik.py`, `dubletten.py`, in der Karte `_dublettenHtml` und
  `_dubletteFrageHtml` (dort in der CLAUDE.md: „Dubletten ab“).
- Diese Regel ist hier nur festgehalten. Was es in dieser Integration schon gegen Doppeltes gibt, steht oben; bei der
  nächsten passenden Änderung angleichen. Verlangt eine Regel oben ausdrücklich ein OK vor dem Löschen, vorher fragen.

## Aktualisieren-Knopf und „Zuletzt aktualisiert“ (feste Regel für alle peBs-Karten, 27.12.2026)

- Jeder Knopf, der Daten neu holt, nutzt den gemeinsamen Baustein `PebsAktualisieren` (Attribut `data-pebs-ak`, unverändert
  aus den anderen Karten): Solange es läuft, dreht sich das ⟳; danach kurz ✓ (grün) oder rot mit dem Grund. Holt die
  Integration von selbst Daten, setzt die Karte `data-pebs-ak="laeuft"`.
- Beim Knopf steht immer `pebsStand(zeit)`: „Zuletzt aktualisiert: TT.MM.JJJJ, HH:MM Uhr“ – mit Datum, nicht „Stand“,
  „heute“ oder „vor 5 Min.“. `zeit` ist der letzte gelungene Abruf der Integration; lädt der Knopf nur die Ansicht neu,
  der Zeitpunkt dieses Ladens. Nach dem Aktualisieren muss dort die neue Zeit stehen.
- `pebsStand` steht direkt hinter `PebsAktualisieren` und ist in allen peBs-Karten gleich.

## „Antworten“ unter Claudes Antwort (ab 1.26.0, eigene Rückfragen)

- Wunsch des Nutzers (20.12.2026): direkt unter Claudes Antwort antworten können, ohne woandershin zu springen.
- Die Karte hat eigene Rückfragen (kein „Claude fragen“ im Baustein „Weitergeben“). „Antworten“ steht unter der
  letzten Rückfrage zu einem Bezug, wenn sie beantwortet ist (`_antwortenMoeglich`); das Feld (`_antwortFormHtml(x,
  platz)`) öffnet sich nur dort, wo getippt wurde – Schlüssel „Ort|Rückfrage“ in `_antwortAuf` (Ort „oben“ = Kasten
  „Rückfragen an Claude“ in der Prüfung, sonst der Tab), Entwurf unter `antwort:<Ort>:<id>`. Gesendet wird wie
  „Rückfrage an Claude“ (`_fragen` mit `data-auf`/`data-ort`, Dienst `auftrag` mit aktion neu zum selben Bezug);
  Claude bekommt die letzten Fragen und Antworten zum Bezug als `frueher`. Hilfe: „Wichtig zu wissen“ und „So
  funktioniert's“ der Prüfung.
- Von 1.23.0 bis 1.25.0 gab es zwei Methoden `_antwortKnoepfe` (Rückfragen und Befunde) – die zweite ersetzte still
  die erste, und unter Claudes Antworten stand „Antwort zurücksetzen“ statt Kopieren, Teilen, Als Aufgabe. Ab 1.26.0
  heißt die für Befunde `_befundAntwortKnoepfe`; `tests/test_paket.py::test_karte_ohne_doppelte_methoden` prüft jede
  Klasse der Karte auf doppelte Namen.

## Claude hakt Befunde ab (ab 1.31.0, eigene Rückfragen)

- Wunsch des Nutzers (20./27.12.2026): Rückfragen und Einträge in anderen Bereichen soll Claude selbst als erledigt
  markieren, nicht er. Hier ohne `eintrag_erledigt` (die Rückfragen laufen nicht über den peBs Assistenten): Claude
  speichert mit `auftrag_speichern` zusätzlich `"erledigt": "gewollt" | "geaendert"` (true = gewollt;
  `rueckfragen.antwort_pruefen`) – Zustand „nichts zu tun“ bzw. „erledigt“ (`ERLEDIGT_STATUS`, wie `hinweise.ALIAS`).
- Wann: `rueckfragen.abhaken_befund` – Rückfrage zu einem nicht abgeschlossenen Befund (`antwort.zu` false, auch „zu
  prüfen“ oder „später“), nicht `ABHAKEN_NICHT` (zahlung, ohne_vertrag – dort ändert die Antwort mehr, nur
  Vorschläge). `frage_kontext` gibt dann `abhaken` (was, erledigt), `async_offene` die Regeln `ERLEDIGT_ANLEITUNG` als
  `erledigt_anleitung` (Arbeitsanweisung des Assistenten: „Für alle Rückfragen“ lässt `erledigt_anleitung` zu).
- `auftraege.async_antwort_speichern` ist seit 1.31.0 async: erst die Antwort prüfen und speichern, dann `_abhaken` →
  `koordinator.async_antwort_ersetzen(befund, {status, zeit, von: "claude", auftrag, notiz, frueher})` – Notiz „Von
  Claude abgehakt – deine Antwort: …“ (eine Notiz davor bleibt vorne), `frueher` = die Antwort davor. Ergebnis in
  `a["erledigt"]` (ok, text, befund, status, zeit), an Claude nur ok/text; ohne offenen Befund zählt die Antwort
  trotzdem. `hinweise.py` bleibt unverändert; die Marke „· von Claude“ zeigt die Karte schon seit 1.30.0 (`s.von`).
- „Rückgängig“: Dienst `auftrag` mit `aktion: erledigt_zurueck` (`_erledigt_zurueck`) – nur, solange die Antwort noch
  von claude, derselbe auftrag und derselbe Zustand ist; dann steht `frueher` wieder da (ohne: Antwort weg). Beides meldet
  über `async_antwort_ersetzen` wie eine eigene Antwort an die Zentrale.
- Karte: `_erledigtHtml` unter der Antwort (Aktion `erledigt-zurueck`), Zeile „Von Claude abgehakt: …“ im geteilten
  Text, Hilfe „Claude hakt mit ab (neu in 1.31)“. Tests: `test_claude_hakt_befund_ab`, `test_erledigt_in_der_antwort`.
- 1.31.1: Der Knopf „Rückgängig“ in der Zeile `.a-aufgabe` bricht am Handy nicht mehr um (Knopf `flex: none` und
  `nowrap`, der Text daneben `flex: 1`).

## Fragen an Claude als orange Zahl (ab 1.32.0, eigene Rückfragen)

- Wunsch des Nutzers (27.12.2026): Alles, was er in Home Assistant in ein Claude-Feld eingibt, bekommt eine orange Zahl
  und zählt in jedem Bereich mit, wo das geht – vom Absenden, bis die Antwort gesehen ist. Regel für alle peBs-Karten;
  die anderen machen das über „Claude fragen“ im Baustein „Weitergeben“ (Daten vom peBs Assistenten), hier zählen die
  eigenen Rückfragen.
- Zählt: Status `geplant`, `faellig`, `laeuft` oder `beantwortet` ohne `gelesen` – `rueckfragen.zaehler` → `claude`
  (= offen + neu), Attribut `claude_offen` am Status-Sensor (`sensor.pebs_versicherungen_status`). peBs Menü-Zahlen
  (ab 2.5.0, Feld `claude` in KARTEN) zählt es unter „Fragen an Claude“ dieser Karte mit – ändert sich das Attribut,
  dort mitziehen.
- Karte: `_rfZaehlt`, `_rfZiel` (je Rückfrage genau ein Ort: Tab, in dem gefragt wurde, und Schlüssel des Eintrags =
  `_bezugKey`; gibt es den Eintrag nicht mehr → Tab Prüfung, Schlüssel „allgemein“ = Kasten „Rückfragen an Claude“),
  `_rfZaehlen` (je Darstellung in `_render` vor dem Inhalt, `this._rfZ` = {tab, key} mit Kennungen), `_czIds`, `_cz`
  (Klasse `.pebs-claude-zahl` wie im Baustein „Weitergeben“, `data-cz` = Kennungen), `_czAuffrischen` (nach
  `_gelesenMelden`: Zahlen ohne Neuzeichnen kleiner). Orte: Tab, Kopf des Befunds (auch Kurzform in der Übersicht),
  Bereiche der Prüfung (h3, „Zurückgestellt“, „Erledigt“), Kasten „Rückfragen an Claude“ (allgemein) und die Kästen der
  Themen, Kopf des Vertrags (dazu ein Hinweis bei Verträgen, die der Filter ausblendet), „Frage an Claude“ der
  Einträge in Dokumente, Wissen, Fristen, Steuern (`RF_EINTRAG_TAB`), Überschrift der Steuer-Aufgaben. Die grüne Zahl
  „neue Antworten“ am Tab Prüfung ist dafür weg. Hilfe: Punkt in „Wichtig zu wissen“.
- Neue Orte mit „Frage an Claude“ bekommen die Zahl ebenso, Bereiche die Summe ihrer Einträge.

## Rückfragen zu Dokumenten, Wissen und Fristen (ab 1.15.0 bzw. 1.17.0)

- Wunsch des Nutzers (8.12.2026): auch bei Dokumenten, im Tab „Wissen“ und bei den Fristen „Frage an Claude“ sowie
  Kopieren, Teilen und Als Aufgabe – je Eintrag und oben im Tab eine Frage zu allen.
- Bezüge (`rueckfragen.BEZUG_ARTEN`, `bezug_aus`): `dokument` (Schlüssel wie `paperless:123` oder `drive:/…`), `wissen`
  (Kennung aus `wissen.ANLAGE_WISSEN`), `frist` (Kennung aus `diagramme.frist_kennung`), `thema` (`THEMEN`, u. a.
  dokumente, wissen, fristen). Dienst `auftrag` mit den Feldern `dokument`, `wissen`, `frist`, `thema`; unbekannte
  Einträge → Fehler; der Hinweis „die Antwort erscheint …“ nennt den Ort (`auftraege.hinweis`).
- Was Claude bekommt (`frage_kontext`): zum Dokument `dokument` mit Text (`auftraege._dokument_text`, maskiert, Anfang
  und Ende) und die Verträge (mehr als `VOLLE_VERTRAEGE` → `vertrag_kurz`); zu Wissen den Eintrag bzw. alle und
  `uebersicht`; zur Frist `frist` (`frist_kontext`) mit dem Vertrag samt Dokumenten, Abbuchungen und
  `befunde_zum_vertrag`, bei Krypto-Fristen den Vertrag „krypto“, bei Freistellungs-Fristen (`q` „fsa“) `freistellung`,
  bei anderen Steuer-Fristen `steuern_kurz`; ist die Frist weg, `hinweis` und `uebersicht`.
- Feste Kennung je Frist (`diagramme.frist_kennung`): Fristen eines Vertrags `art:vertrag` (bleibt, wenn die Frist ins
  nächste Jahr rückt – frühere Fragen hängen weiter daran), sonst `art:datum:<SHA-1 des Titels, 8 Zeichen>` (keine Namen
  in der Kennung), gleiche am selben Tag `:2`, `:3`. Nicht ändern, sonst verlieren Rückfragen und „Weitergeben“ ihren
  Bezug (Test `test_fristen_mit_fester_kennung`).
- Karte: `_eintragAktionen(art, id)` unter jedem Dokument, Wissen-Eintrag und jeder Frist (Baustein „Weitergeben“,
  darunter Antworten und „Frage an Claude“), `_eintrag`, `_dokumentZeilen`, `_fristZeilen`. Als Aufgabe aus einer Frist
  (`_fristTermin`): Datum als Frist der Aufgabe, bei neuem Beitrag, Ablauf und Krypto (`FRIST_ALS_TERMIN`) als Termin
  (`geplant`), schon vorbei → leer. Sprung aus der Prüfung zum Eintrag: `data-aktion="zu-eintrag"` → `_zuEintrag`
  (kurz hervorgehoben mit `.ziel`).
- Anweisung der Claude-Aufgabe (peBs Assistent, `anweisung/arbeitsanweisung.md`, Schritt Versicherungen): nennt
  Dokumente und Wissen; Fristen deckt „bezug und allem dazu“ ab – die Anweisung ist fast voll, dafür nichts ergänzen.

## „Als Aufgabe angelegt“ auf jedem Gerät (Baustein „Weitergeben“, ab 1.17.0)

- Wunsch des Nutzers (8.12.2026): den Hinweis „Als Aufgabe angelegt: …“ auf jedem Gerät sehen, nicht nur auf dem, mit
  dem die Aufgabe angelegt wurde. Der Baustein gibt beim Anlegen `verweis` (= `PebsWeitergeben.schluessel`) und Frist
  bzw. Termin (`frist`, `geplant`, JJJJ-MM-TT) an peBs Familienaufgaben (ab 1.13.0); `verweiseLaden` holt
  `familienaufgaben.verweise` für alle Karten der Seite (höchstens einmal je Minute, sofort nach dem Anlegen) und
  ersetzt nur den Hinweis; `angelegt(k)`: Liste aus Familienaufgaben vor dem Speicher des Geräts, erledigt → „· erledigt“,
  gelöscht → kein Hinweis. Gleich in allen peBs-Karten mit diesem Baustein – beim Übernehmen in neue Karten mitnehmen.
  Beschreibung samt Abgleich für Karten mit älterem Baustein: CLAUDE.md im Repo peBs-ha-familienaufgaben.

## Veröffentlichung: Lizenz, Haftungsausschluss, keine echten Daten

Das Repo ist öffentlich. Seit 6.12.2026 gilt (so für alle peBs-Repos festgelegt):

- Lizenz MIT (Datei `LICENSE`). Die README endet mit dem Abschnitt „Haftungsausschluss“ (privates Hobbyprojekt,
  kostenlos und ohne Gewähr, Nutzung auf eigene Gefahr, darunter eine englische Zeile) – beim Überarbeiten der
  README stehen lassen.
- Tests, Beispiele und Kommentare nur mit erfundenen Namen und Orten (z. B. „Musterstadt“): keine echten Namen,
  Adressen, Koordinaten, Kennzeichen, Vertrags- oder Versichertennummern, Zugangsdaten oder Messwerte.

## Auswahllisten von A bis Z (gemeinsamer Baustein, ab 1.33.0)

- Regel für alle peBs-Karten (Wunsch des Nutzers vom 30.12.2026): alle Pull-Down-Felder alphabetisch von A bis Z – deutsch
  sortiert, Groß/klein egal, Umlaute beim Grundbuchstaben, Zahlen nach ihrem Wert.
- Baustein `PebsAz` (steht vor „✕ zum Leeren“, in allen peBs-Karten gleich – Änderungen überall mitziehen), eingebunden mit
  `PebsAz.anbinden(…)` direkt nach `PebsLeeren.anbinden(…)`. Er sortiert nach jedem Zeichnen jede `<datalist>` und jedes
  `<select>` mit dem Attribut `data-pebs-az`; die Auswahl bleibt erhalten. Oben bleiben Einträge mit leerem Wert („alle“,
  „automatisch“, „bitte wählen“), unten Einträge zum Neuanlegen (Wert beginnt mit „+“ oder „__“, oder ist „-“).
- Kein `data-pebs-az` bekommen Listen mit eigener Reihenfolge: Zeiträume, Jahre, Sortierung, Zustand, Einheiten, Stufen,
  Ja/Nein. Eine `<datalist>` mit eigener Reihenfolge bekommt `data-pebs-az="aus"`.
- Hier gekennzeichnet – `pebs-versicherungen-karte.js`: `data-filter="person"`, `data-filter="kategorie"`, `name="sparte"`, `name="fuer"`, `data-rolle=`.
- Neue Auswahllisten mit Namen (Personen, Kategorien, Konten, Gruppen …) immer mit `data-pebs-az` anlegen. Vorbild für
  Sortieren schon beim Erzeugen: peBs Geräteverwaltung (`az`, `azPaare`). Erklärt zugeklappt in der Hilfe der Karte
  („Auswahllisten von A bis Z“).

## Fragezeichen und Zahnrad (ab 1.34.0, gemeinsamer Baustein `PebsLeiste`)

- Regel des Nutzers für alle peBs-Karten (30.12.2026, Muster: peBs FRITZ!Box-Infos 1.14.0): Erklärungen stehen nur hinter
  einem Fragezeichen, Einstellungen nur hinter einem Zahnrad – beide rechts außen in einer schmalen Zeile über der Karte.
  Der Bereich geht direkt darunter auf: Erklärungen grün umrandet, Einstellungen blau (`#1976d2`), Kopf- und Fußzeile in
  der Rahmenfarbe, beide schließen auf ganzer Breite; Abschnitte als Balken („Zum Reiter …“ – nur der offene –, „Allgemein“).
- Bausteine `PebsKlappen` und `PebsLeiste` (Blöcke „Auf- und Zuklappen“ und „Fragezeichen und Zahnrad (gleich in allen
  peBs-Karten)“, unverändert aus peBs Familienaufgaben 1.25.0, Stand wie peBs-ha-youtube 1.26.5) stehen nach
  „Auswahllisten von A bis Z“. `PebsKlappen.anbinden(shadowRoot)` im Konstruktor – gilt für jedes `<details>` der Karte;
  keine eigene `summary::after`-Gestaltung, kein eigener Pfeil in `_hilfe`.
- In dieser Karte: `_render()` ruft nach `shadowRoot.innerHTML = …` `_plZeichnen()`: `hilfe` = [„Zum Reiter „…““,
  `_hilfeTab(tab)`], [„Allgemein“, `_hilfeAllgemein()`], `neu` = `_render`. Der Zustand offen/zu der Erklärungen bleibt
  über `_merkerEinrichten` (`data-hilfe`).
- Eigene Einstellungen hat die Karte nicht: kein `einst`. `pebsEinstellungenPlatz()` = `PebsLeiste.platz(this)` – das
  Zahnrad erscheint nur, wenn „peBs Menü-Zahlen“ Schalter für die Karte hat. Beim Drucken ist `#pl` ausgeblendet.
- Bewusst im Tab geblieben (Daten bzw. Nachschlagewerte, keine Erklärung der Karte): „Einstellungen und Daten“ der
  Freistellungsaufträge (`_fsaEinstellungen`: Personen zuordnen, Kapitalerträge von Hand, Konten) und „Regeln und aktuelle
  Werte“ (`fsa-wissen`). Offen, ob der Nutzer `_fsaEinstellungen` hinter dem Zahnrad haben will (31.12.2026 gefragt).
- Geprüft am 31.12.2026 im Test-Browser (echtes Chrome) nur das Gerüst: alle 10 Reiter mit ihren Erklärungen, Auf- und
  Zuklappen übersteht das Neuzeichnen, Schließen. Die Reiter-Inhalte hatten dabei keine Beispieldaten – wie die übrigen
  aufklappbaren Zeilen (Rückfragen, Notiz, „Angaben korrigieren“ …) mit dem Doppelpfeil aussehen, ist nicht geprüft.

## Entscheiden im peBs Assistenten (ab 1.35.0)

- Wunsch des Nutzers (31.12.2026/1.1.2027): Fragen und Entscheidungen stehen nur noch im Persönlichen Assistenten
  (peBs Assistent ab 1.114.0, „Zu entscheiden“). Aus dieser Integration: Reiter „Prüfung“ (Befunde), Reiter
  „Dokumente“ (Dokumente, die eine Entscheidung brauchen) und die Markierungen am Vertrag im Reiter „Verträge“
  („Wichtig“/„Prüfen“, „keine Zahlung …“) – die bleiben als Anzeige mit Sprung und verschwinden, sobald der Befund
  im Assistenten beantwortet ist (`_zahlungZeile` zeigt mit Assistent nur noch, solange ein Befund `zahlung` offen ist).
- Es bleiben in der Karte: Zuordnung eines Dokuments nachträglich ändern (Auswahl bei zugeordneten/ignorierten),
  Vertrag bearbeiten, Rückfragen an Claude samt „Übernehmen“, „Dokument hochladen“ am Befund `ohne_vertrag`.
- Regel „jedes Thema nur einmal“ (Nutzer, 1.1.2027): Ein Dokument, das nur wegen „nur Angebot/Antrag“ oder „unklar“
  offen ist, steht nicht in der Gruppe `dokumente`, solange der Befund `daten_unbestaetigt:<Vertrag>` bzw.
  `daten_status:<Vertrag>` offen ist – die Karte springt dann zum Befund (`_offenerBefund`, `assistent.dokument_status`).
- Logik: `assistent.py` (ohne Home Assistant, Test `tests/test_assistent.py`) – Gruppen `pruefung` und `dokumente`;
  Dokument-Kennung = `kennung()` (FNV-1a, in der Karte `_dokKennung` – beide gleich halten, die Schlüssel sind für den
  Sprung zu lang). Sonder-Aktionen: `laeuft`, `beendet` (Befund `zahlung`), `nicht_aufnehmen` (`ohne_vertrag`),
  `zuordnen`/`ignorieren` (Dokument). Dienste `assistent_offen`/`assistent_entscheiden`; gespeichert wird über
  `async_beantworten`, `async_vertrag_speichern`, `async_dokument_zuordnen` wie aus der Karte.
- Karte: `_imBerater()`, `_zumBerater(gruppe, id)`, `_beraterKnopf`; `_befund` zeichnet mit Assistent nur Titel,
  Stand, Vertrag, Rückfragen und den Knopf. In der Karte erklärt unter „Wichtig zu wissen“, „Prüfung“, „Dokumente“.
- Ab 1.36.0 (wie peBs Hausanalyse Live 1.27.0): Claudes Vorschläge unter seinen Antworten stehen auch im Assistenten –
  Gruppe `vorschlaege` (Aktionen `uebernehmen`, `nicht`); ein Vorschlag der Art `befund` zu einem offenen Befund ist
  dort die Aktion `vorschlag:<Rückfrage>:<Nr>`, zu einem beantworteten Befund entfällt er (`assistent.vorschlag_ziele`
  → Feld `berater` in `rueckfragen.anzeige`, Karte `_vorschlagBerater`). „Nicht übernehmen“ = `auftrag` mit aktion
  `vorschlag_ablehnen` (setzt `abgelehnt`). Gleichnamige Verträge stehen in der Unterzeile eines Befunds nur einmal.

## Zustand als helles Feld mit Liste (ab 1.37.0, gemeinsamer Baustein `PebsAuswahl`)

- Wunsch des Nutzers (1.1.2027): Auswahlfelder sollen überall aussehen wie „Gerätekategorie“ in peBs Geräteverwaltung –
  helles Feld mit Wert und Pfeil, darunter klappt die Liste auf. Vorlage war „Stand“ in peBs Hausanalyse Live 1.31.0; nach
  seiner Freigabe am 1.1.2027 in allen Karten mit Zustands-Auswahl in einem Rutsch eingebaut (Krankenkassenleistungen,
  Kontoauszüge, Strom & Wasser, Versicherungen, Google Play, Update-Überwachung, Logs-Auswertung, Assistent).
- `PebsAuswahl` steht vor „✕ zum Leeren“ und ist in allen diesen Karten gleich – Änderungen überall mitziehen. Eingebunden
  mit `PebsAuswahl.anbinden(this.shadowRoot, "select.st-wahl")` direkt nach `PebsLeeren.anbinden(…)`.
- Das `<select class="st-wahl">` bleibt im HTML der Karte und in den Tests, wie es ist: Der Baustein blendet es aus
  (`pebs-aw-quelle`), stellt dahinter `button.pebs-aw-knopf` und beim Antippen `.pebs-aw-box` (ab 9 Einträgen mit
  Suchfeld, Gruppen aus `<optgroup>`), setzt beim Antippen einer Zeile den Wert und löst `change` aus. Nach dem
  Neuzeichnen der Karte öffnet er eine offene Liste wieder (Schlüssel aus den `data-…`-Attributen des Felds).
- Weitere Auswahlfelder der Karte bekommen den Baustein über die Auswahl im zweiten Argument von `anbinden` – bisher
  bewusst nur der Zustand; die übrigen Felder (Zeitraum, Sortierung, Filter …) sind normale Auswahlfelder geblieben.
- Hilfe: „Wichtig zu wissen“ (Punkt „Zustand als helles Feld mit Liste“). Geprüft am 1.1.2027 nur der Baustein allein im
  Test-Browser (Handybreite), nicht diese Karte im Bild.

## Auswahl als helles Feld mit Liste (ab 1.38.0, gemeinsamer Baustein `PebsAuswahl`, Fassung 2)

- Entscheidung des Nutzers (1.1.2027, aus der Liste aller 166 Auswahlfelder): Nur die von ihm genannten Felder bekommen
  das helle Feld mit Liste wie „Gerätekategorie“ in peBs Geräteverwaltung – hier: Art/Sparte beim Anlegen eines Vertrags (`name="sparte"`), dazu wie bisher der Zustand (`select.st-wahl`). Alle anderen Auswahlfelder
  (Filter, Sortierung, Person, Einstellungen, Einheiten …) bleiben normale Auswahlfelder – nicht von selbst umbauen.
- `PebsAuswahl` (Fassung 2) steht vor „✕ zum Leeren“ und ist in allen Karten mit diesem Baustein gleich – Änderungen
  überall mitziehen. Eingebunden mit `PebsAuswahl.anbinden(wurzel, "<Auswahl>")` nach `PebsLeeren.anbinden(…)`; welche
  Felder, steht nur in dieser Auswahl. Das `<select>` bzw. `<input list>` bleibt im HTML, der Baustein blendet es aus
  und löst beim Wählen `change` (bei Feldern auch `input`) aus.
- Fassung 2 kann: `<input list="…">` (Vorschläge als Liste, Neues über „Suchen oder neu …“, leeren über die erste
  Zeile; `data-pebs-aw-neu="aus"` = nur Vorhandenes), `<select data-pebs-aw-neu>` (Neues über das Suchfeld, die neue
  `<option>` trägt `data-pebs-aw-eigen`; der Wert des Attributs nennt eine Option, die nicht gezeigt wird),
  `data-pebs-aw-schmal` (nur so breit wie der Text).
- Geprüft am 1.1.2027: der Baustein allein im Test-Browser (Handybreite); diese Karte nicht im Bild.

## „Stimmt nicht“ und eigene Antworten (ab 1.39.0)

- Wunsch des Nutzers (1.1.2027): „stimmt nicht“ und eigene Antworten nicht nur in der Hausanalyse, sondern in jeder
  Karte mit „Stand“/„Zustand“. In einem Rutsch eingebaut in Krankenkassenleistungen, Kontoauszüge, Strom & Wasser,
  Versicherungen, Google Play, Update-Überwachung und Logs-Auswertung (Vorlage: peBs Hausanalyse Live 1.28.0).
- `hinweise.py` (Block gleich in allen diesen Integrationen – Änderungen überall mitziehen): Zustand `falsch`
  („stimmt nicht“, Alias `stimmt_nicht`; Abschluss ohne Tun; Verbund: ignoriert). Eigene Antwort = Dienst-Wert
  `eigen:<Text>` (höchstens 60 Zeichen): `deuten` (Muster `DEUTUNG`, Reihenfolge zählt) → Zustand, sonst „zu klären“;
  „später“ ohne Tag = 30 Tage. Der Text steht als `eigen` an der Antwort und im Stand (`stand()`).
- Dienstschema: Der Zustand nimmt zusätzlich `eigen:…` (`vol.Match`). Mit Assistent: `assistent.py` – `FORM_ZUSTAND`
  mit `falsch`, Feld `eigene_antwort` (geht vor dem Zustand).
- Karte: `AUFGABE_STATUS` mit „stimmt nicht“; `select.st-wahl` trägt `data-pebs-aw-neu` (Neues über das Suchfeld von
  `PebsAuswahl`), `_hStatusWahl` schickt dann `eigen:<Text>`; `statusWahl(st, spaeter, eigen)` zeigt die Gruppe „eigene
  Antworten“ aus `EIGENE_ANTWORTEN` (gesammelt aus den Hinweisen, die eine tragen – keine eigene Liste im Speicher).
- Seit 1.40.0 wird daraus gelernt und nach Unklarem gefragt (nächster Abschnitt) – bis dahin bewusst nicht.
- Test: `tests/test_stimmt_nicht.py`. Karte nur mit `node --check` geprüft, nicht im Bild.

## Aus Antworten lernen, nach unklaren fragen (ab 1.40.0)

- Wunsch des Nutzers (1.1.2027): Die Karten sollen immer aus seinen Antworten lernen, und bei unklaren eigenen Antworten
  soll der Persönliche Assistent nachfragen – in allen eigenen Integrationen mit „Stand“/„Zustand“.
- `lernen.py` (gleich in Krankenkassenleistungen, Kontoauszüge, Strom & Wasser, Versicherungen, Google Play,
  Update-Überwachung, Logs-Auswertung, Assistent – Änderungen überall mitziehen; Vorlage Hausanalyse 1.28.0/1.30.0):
  Speicher `daten["lernen"]` = `wissen` (Antworten von Hand mit „stimmt nicht“, Notiz oder eigenem Text, höchstens 300) und
  `eigene` (Bedeutungen). Dieselbe Sache = Kennung ohne Datum (`spur`) oder gleicher Titel ohne Zahlen (`titel_spur`, nur zum
  Anzeigen). Ab zweimal „stimmt nicht“ zur selben Kennung: mittlere Stufe → Info, wichtige nie. Wird eine Antwort ersetzt
  oder zurückgenommen, fällt ihr Eintrag weg (`@lernend`).
- Unklar (`hinweise.deuten` leer) → Gruppe `antworten` in `assistent_offen` („Was bedeutet deine Antwort …?“, nur wenn es
  etwas zu fragen gibt); die Wahl gilt für alle gleichen Antworten, steht in `hinweise.GELERNT` und geht als Ereignis
  `pebs_antwort_bedeutung` an die anderen peBs-Integrationen – jede Frage nur einmal.
- Hier: `async_aktualisieren` → `lernen.anwenden` (danach `pruefung.anzahl` neu gezählt); `async_beantworten` trägt
  `@lernend`; Claudes Rückfragen bekommen `frueher_geantwortet`. Zurückgestuft wird `schwere` mittel → info.
- Karte: `wissenHtml` (blauer Kasten `.pebs-wissen`, Feld `wissen.satz`). Erklärt unter „Wichtig zu wissen“ („Lernt aus deinen
  Antworten“) samt Aufbewahrung. Neue Integrationen mit Hinweisen: `lernen.py` ebenso einbauen.
- Test: `tests/test_lernen.py`.

## Jede Frage bringt ihre Belege mit (ab 1.41.0)

- Regel des Nutzers vom 2.1.2027 für alle peBs-Integrationen: Was er entscheiden soll, muss er dort ansehen können, wo er
  entscheidet – Dokumente, Vertragsdaten, Zahlungen, Quellen. Kein „ansehen in der Karte“, kein bloßer Dateiname; und
  erst selbst nachsehen, dann fragen.
- `assistent.befund_belege(b, erg)`: `tabelle` (Vertrag), `details` (bis 8 Dokumente mit `paperless_id` bzw. `datei` aus
  Synology Drive, bei Beitragserhöhungen die neue und alte Rechnung zuerst; bei `ohne_vertrag` die Zahlungen, bei Krypto
  die Käufe), `quellen` (anklickbar ab peBs Assistent 1.119.0). `dokument_eintrag` trägt die Datei selbst.
- Antworten statt „in der Karte zuordnen“: `daten_person` → `person:<id>`, `daten_unbestaetigt`/`daten_status` →
  `status:aktiv`/`status:beendet`, `ohne_vertrag` → Hochladen. Neue Regeln in `pruefung.py` müssen hier Belege haben.
  Test: `test_jede_frage_bringt_ihre_belege_mit`.

### „Was bedeutet deine Antwort …?“ zeigt die Hinweise dazu (ab 1.41.1)

- `lernen.py` (gleich in allen Integrationen damit): Die Frage bringt unter `details` die Hinweise mit, bei denen so geantwortet
  wurde – Titel, Tag, Text, Notiz (Regel vom 2.1.2027: Jede Frage bringt alles zum Beantworten mit).

## Groß ansehen und drucken (ab 1.42.0, gemeinsame Ansicht im peBs Assistenten)

- Wunsch des Nutzers vom 2.1.2027: „Drucken“ und Zoomen mit zwei Fingern überall, wo ein Dokument, ein Foto „oder sonst
  irgendwas“ angezeigt oder geöffnet wird. Die Ansicht liegt einmal im peBs Assistenten (ab 1.122.0,
  `frontend/pebs-ansehen.js`; Abschnitt „Gemeinsame Ansicht“ in dessen CLAUDE.md, Angaben in dessen README).
- Hier nur das Merkmal `data-pebs-ansehen` (Helfer `pebsAnsehen`, `pebsAnsehenDa`, `pebsPaperless` – gleich in allen
  peBs-Karten): Den Tipp fängt der Assistent am `document` ab, die Karte sieht ihn nicht. Ohne Assistenten bleibt alles wie
  vorher. Stellen: `_dateiTitel`, `_dateiPfad`, `_quelleLink`; `_ansehenDatei` nur für PDF, Bilder und Text.
- Neue Stellen, die eine Datei zeigen oder öffnen, ebenso bauen – nicht mit `window.open` auf eine Datei. Ausdrückliche
  Knöpfe „In Paperless“ und „Öffnen“ bleiben.
- Liste drucken ab 1.43.0 (Wunsch des Nutzers vom 2.1.2027; vorher `window.open` + `print()`, ging in der App nicht): `_drucken()` baut
  `html` (Überschriften, Absätze, `ul`, Tabellen mit `<thead>` – ohne eigenes CSS) und gibt es an `pebsListe` →
  `window.pebsAssistent.liste(hass, { titel, html, quer })` (Assistent ab 1.124.0). Die Ansicht setzt daraus Seiten (Kopf der Tabelle
  und „Seite x von y“ auf jeder) und öffnet gleich die Druckangaben. Ohne den Assistenten bleibt das Browserfenster.

## Aufklappen statt Springen, Doppelpfeil an jeder Zeile (ab 1.44.0)

- Regeln des Nutzers (2.1.2027) für alle peBs-Karten: (1) „So wenig wie möglich rumspringen“ – was er antippt, öffnet sich
  genau dort als aufklappender Bereich; springen darf nur der Weg in den Persönlichen Berater. (2) Jede aufklappbare Zeile
  hat rechts einen Doppelpfeil (kein einfacher Pfeil links – der sieht aus wie ein Haken), reagiert auf ganzer Breite und
  hat unten eine Zeile „Zuklappen“, ebenfalls auf ganzer Breite.
- Baustein `PebsKlappen` (Stand 02.01.2027, gleich in allen Karten) kann das auch für Bereiche mit eigenem Verfahren:
  `${PebsKlappen.kopf(offen)}` in die Zeile oben (`kopf(offen, true)` mit dem Wort „aufklappen“, `kopf(offen, false, true)`,
  wenn der Inhalt in derselben Zeile steckt), `${PebsKlappen.fuss('data-aktion="…"')}` ans Ende mit denselben data-Angaben,
  `${PebsKlappen.kopfKlein(offen)}` an kleine Knöpfe. Keine eigenen `mdi:chevron-up/down` mehr in solche Zeilen.
- Baustein `PebsEinblenden` („An Ort und Stelle aufklappen“, gleich in allen Karten): `PebsEinblenden.fuer(this)` mit `.aktionen` (wer
  bekommt den Doppelpfeil) und `.orte`; beim Antippen `.umschalten(el, () => html)`, nach jedem Zeichnen und vor dem Anbinden der
  Klicks `.zeichnen()`, beim Wechsel des Reiters `.leeren()`.
- Aktion `reiter-hier`: blendet `_tab_<name>()` an Ort und Stelle ein.

## Volle Breite

Regel des Nutzers (30.12.2026) für alle peBs-Karten: Die Karte nutzt immer die ganze Breite, passend zum Gerät. Keine feste
Höchstbreite (`max-width` in Pixeln) und kein `margin: 0 auto` am äußeren Rahmen (`:host`, `ha-card`, äußerster Behälter); begrenzt
werden dürfen nur Teile im Inneren. Steht eine Karte allein auf einer Ansicht, gehört sie in eine Ansicht vom Typ `panel`.
In der Karte hinter dem Fragezeichen erklärt („Volle Breite“).

## Keine Zeile still weglassen (ab 1.45.0)

- Grundregel des Nutzers (2.1.2027) für jedes Einlesen in jeder peBs-Integration: nie eine nicht lesbare Zeile weglassen, ohne es zu
  sagen. `finanzguru.py` ist wieder dieselbe Datei wie in peBs Kontoauszüge (Stand 1.65.0; einziger Unterschied hier: `umbuchung` in `auszuege`); `lesen` liefert `nicht_uebernommen`.
- `_finanzguru_lesen` gibt die Anzahl als `nicht_lesbar` weiter (Status der Quelle, Karte orange beim Export). Gefragt wird nur in
  peBs Kontoauszüge (Gruppe `import_zeilen` im Berater); eine dort ergänzte Buchung kennt diese Integration nicht.

## Rückweg aus dem peBs Assistenten (Erklärung ab 1.45.1)

- Regel des Nutzers vom 2.1.2027 für alle peBs-Karten: Ein Sprung in den Berater endet genau beim Eintrag, „Zurück zu …“ und die
  Zurück-Geste führen wieder an dieselbe Stelle hier – ist der Eintrag dort erledigt, zum nächsten.
- Das macht allein `pebs-rueckweg.js` im Repo peBs-ha-assistent (ab 1.126.0, Abschnitt „Sprung direkt zum Eintrag“ in dessen
  CLAUDE.md); hier ist dafür kein Code nötig. Voraussetzung: Der Knopf trägt die Kennung in einem `data-`Merkmal, und dieselbe geht
  als `eintrag` an `oeffnen`. Neue Felder für Reiter oder Filter dort in `FELDER` aufnehmen oder in `pebsZustand()` nennen.
- Erklärt hinter dem Fragezeichen („Sprung in den Berater – und genau dorthin zurück“); `werkzeuge/karten_pruefen.py` prüft das.

## Kasten „Für dich“ (ab 1.46.0, gemeinsamer Baustein `PebsFuerDich`)

- Wunsch des Nutzers (2.1.2027, Anlass: „Lücken im Export“ in peBs Kontoauszüge – „welchen Zweck hat das, was soll ich tun?“):
  Jeder Abschnitt, der nur etwas auflistet, sagt zuerst in einem Satz, was er zeigt, und dann im Kasten „Für dich“, was das
  heißt: `nichts` (grün, nichts zu tun), `kann` (blau, freiwillig), `frage` (orange, wartet auf eine Antwort – immer mit dem
  Weg dorthin). Neue Listen nicht ohne diesen Kasten ausliefern.
- `PebsFuerDich.html(art, text)`; eingebunden mit `PebsFuerDich.anbinden(this.shadowRoot)` nach `PebsLeeren.anbinden(…)`. Der
  Baustein steht vor „✕ zum Leeren“ und ist in allen Karten damit gleich – Änderungen überall mitziehen (peBs Kontoauszüge
  hat seit 1.62.0 dafür die eigene Methode `_fuerDich`).
- Hier: „Sparpotenzial nach Befund“ (`_fuerDichSparen`: orange mit Sprung je offenem Befund, sonst grün); „Beiträge nach Notwendigkeit“ (grün).
- `frage` nur, wenn es wirklich einen offenen Eintrag gibt – sonst entsteht eine Aufforderung ohne Ziel. Der Kasten zählt in
  keiner orangen Zahl mit.

## Reiterleiste halten (ab 1.46.1, gemeinsamer Baustein `PebsReiter`)

- Anlass (2.1.2027, zuerst in peBs Kontoauszüge 1.69.1 aufgefallen): Passt die Reiterleiste `.tabs` nicht ins Bild, sprang sie bei jedem
  Neuzeichnen an den Anfang zurück, der angetippte Reiter war nicht mehr zu sehen.
- `PebsReiter` steht vor „✕ zum Leeren“ und ist in allen Karten damit gleich – Änderungen überall mitziehen. Eingebunden mit
  `PebsReiter.anbinden(this.shadowRoot)` nach `PebsLeeren.anbinden(…)`. Er merkt sich, wie weit die Leiste gerollt ist, setzt das vor dem
  nächsten Bild wieder ein und rollt nach einem Reiterwechsel nur so weit, dass der gewählte ganz zu sehen ist.
- Der gewählte Reiter muss `an`, `aktiv` oder `aria-selected="true"` tragen. Karten, deren Leiste beim Neuzeichnen dasselbe Element bleibt
  (BVB, FRITZ!Box, Kaufwünsche), brauchen ihn nicht. Kontoauszüge hat dafür `_reiterHalten`.
- Geprüft am 2.1.2027 im Test-Browser (echtes Chrome, leere Inhalte, 360, 390 und 820 px breit), nicht auf einem echten Gerät.

## Große Dateien aus Synology Drive (ab 1.46.2)

- Regel des Nutzers vom 2.1.2027 für alle peBs-Integrationen: Eine zu große Datei wird verkleinert bzw. trotzdem gelesen, nie still
  übergangen. Bis 1.46.1 nahm `quellen.webdav_liste` PDFs über 15 MB nicht in die Liste – das war die Grenze von Home Assistant fürs
  Hochladen und gilt beim Lesen nicht. Jetzt `DRIVE_MAX_GROESSE` 150 MB, Größeres kommt über `gross` in die Meldungen.
- Verkleinern macht nur der peBs Assistent (`zu_gross.auf_groesse`, CLAUDE.md dort: „Zu große Dateien ab 1.129.0“).
