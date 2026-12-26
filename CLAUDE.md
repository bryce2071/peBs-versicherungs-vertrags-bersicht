# Hinweise für Claude

## Versionsnummern und Releases

- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein (der Test `tests/test_paket.py` prüft das):
  - `custom_components/pebs_versicherungen/manifest.json` („version“)
  - `custom_components/pebs_versicherungen/const.py` (`VERSION`)
  - `custom_components/pebs_versicherungen/frontend/pebs-versicherungen-karte.js` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“, z. B. `1.0.0`). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes, die Home Assistant im Update-Dialog zeigt – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release, und der Marketplace in Home Assistant bietet kein Update an; die Action schlägt dann fehl. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release in der Liste zeigt (`gh api repos/bryce2071/peBs-versicherungs-vertrags-bersicht/releases --jq '.[0].tag_name'`), dann im Marketplace `update_information` und `download` für dieses Repo, danach Home Assistant neu starten.

## Erklärungen in der Karte

- Jede neue oder geänderte Funktion auch in den zugeklappten Erklärungen der Karte beschreiben – „Wichtig zu wissen“ (`_hilfeAllgemein`) und „So funktioniert's“ des betroffenen Tabs (`_hilfeTab`) –, damit man sie später nachlesen kann.
- Auf jeder beteiligten Seite: Nutzt eine Funktion eine andere Integration (z. B. „Als Aufgabe“ → peBs Familienaufgaben), auch dort in deren Karte erklären.

## Datenschutz

- Das Repo ist öffentlich: keine echten Vertragsnummern, Beiträge, Namen, Kennzeichen oder Dokumenttexte in Code, Tests oder Commits. Tests nutzen erfundene Beispiele.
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
- Bezahlt, aber kein Vertrag ab 1.24.0: `konto.zuordnen` sammelt Abbuchungen ohne Treffer (`_ohne`, wird in
  `vertraege.zusammenfuehren` herausgenommen), `zahlungen.ohne_vertrag` fasst sie je Nummer im Zweck zusammen
  (`konto["ohne_vertrag"]`, nur laufende Reihen; Umbuchungen, Krypto und `versicherung: False` – reine Sparbuchungen
  aus dem Finanzguru-Export, gesetzt im Koordinator – zählen nicht). Befund `ohne_vertrag:<schluessel>` in
  `pruefung.pruefen(..., konto=...)`; Knopf „Dokument hochladen“ nutzt `window.pebsAssistent.oeffnen` (peBs Assistent
  führt die Karten, die das nutzen, in seiner CLAUDE.md – ändert sich `oeffnen`, hier mitziehen).
- Home-Assistant-Teil: `koordinator.py` (Abläufe, Speicher, Dienste), `auftraege.py` (Rückfragen: Dienste, Zeitplan, Sofort-Start über `pebs_assistent.claude_starten`/`claude_status`, bei älteren Assistenten `sofort_test`; getestet mit den Attrappen in `tests/ha_attrappe.py`), `quellen.py` (Paperless, WebDAV, IMAP), `config_flow.py`, `sensor.py`, `button.py`, `calendar.py`, Karte in `frontend/`.
- Drive-Ordner ab 1.21.0 zentral: `ablageorte.py` (gleiche Datei in peBs Kontoauszüge, Krankenkassenleistungen und
  Strom & Wasser – dort mitziehen) fragt `pebs_ordnerstruktur.ablageorte` nach den Ordnern der Themen in
  `const.DRIVE_THEMEN`; eingetragene Ordner kommen dazu, die eigene Namenssuche nur ohne beides. `quellen.webdav_liste`
  überspringt fehlende Ordner (`fehlend`) – Fehler erst, wenn keiner da ist.
- Rückfragen beantwortet die geplante Claude-Aufgabe des peBs Assistenten (Repo peBs-Assistent). Ändern sich die Dienste `offene_auftraege`, `dokument_lesen`, `auftrag_speichern` oder ihre Felder: `docs/rueckfragen-vorlage.md` und die Anweisung der eingerichteten Aufgaben (planmäßig und Sofort) mit anpassen. Die ganze Anweisung muss unter 20.000 Zeichen bleiben (der Editor auf claude.ai schneidet längere ab) – Ergänzungen knapp halten.
- Ändert sich das Auslesen so, dass alte Ergebnisse falsch wären: `LESER_VERSION` in `const.py` erhöhen – dann werden alle Dokumente neu gelesen.
- Zahlen in `wissen.py` (Richtwerte, Steuerwerte, Garantiezins, Verbraucherpreisindex) immer mit Quelle und Stand pflegen; Texte sachlich, keine Produktempfehlungen.

## Bereiche und Zahlen in der Prüfung (ab 1.27.0)

- `_tab_pruefung`: je Schwere ein `section.gruppe` (Farbe `--f` aus `STATUS_FARBE`) mit Anzahl `.g-zahl` und oben die
  Aufteilung `.g-summe` (Sprung `zu-gruppe`). Die Summe muss `sensor.pebs_versicherungen_offene_befunde` entsprechen –
  dieselbe Zahl zeigt „peBs Menü-Zahlen“ (`www/peBs-menue-zahlen/`) im Menü, am Tab und am Reiter. `.g-zahl` sieht aus wie
  dort Orange; nicht `.zahl` nennen, das färbt „peBs Menü-Zahlen“ grau.

## Position halten (gemeinsamer Baustein)

- `PebsPosition` steht vor den übrigen gemeinsamen Bausteinen und ist in allen peBs-Karten gleich (zuletzt aus peBs
  Kostenaufstellung 1.6.0) – Änderungen in allen Karten mitziehen. Eingebunden mit `PebsPosition.anbinden(this.shadowRoot)`
  direkt nach `attachShadow`: Was angetippt wurde, bleibt beim Neuzeichnen an seiner Stelle (verschwindet es, rückt das
  Nächste nach); ohne Tippen bleibt stehen, was oben im Bild ist. Eigenes Rollen, Mausrad, Tasten und eine Größenänderung
  des Bildes (Handy-Tastatur) beenden den Halt.
- Von selbst rollt die Karte nur über `PebsPosition.zeigen(el)`: nur so weit, dass der Anfang zu sehen ist
  (`{ ganz: true }`: das ganze Element, wenn es passt) – kein `scrollIntoView` mit `block: "start"`/`"center"`, nie von
  selbst ganz nach oben. `{ oben: true }` nur für Sprünge aus einer anderen Karte (Link mit Parameter).
- `PebsPosition` ab 1.26.1: fängt `wurzel.innerHTML = …` ab und hält die Höhe der Karte, bis die neue `ha-card` ihren
  Inhalt zeigt (Lit zeichnet erst im nächsten Microtask – vorher rollte die Seite beim Tippen ganz nach oben); beim
  Tippen gelten zuerst Elemente mit `data-…`/`id`, dann erst Klassen. Gleich in allen peBs-Karten (seit 24.12.2026).

## peBs-Verbund (ab 1.25.0)

- Zentrale im peBs Assistenten (ab 1.69.0, Beschreibung dort in `docs/verbund.md`). `verbund.py` (ohne HA):
  Bezüge je Befund aus seinen Verträgen (`vertragsnr:` nur Buchstaben/Ziffern groß, `paperless:` der Dokumente,
  schwach `haendler:` Versicherer), Thema = Regel, außer `preis` → `preiserhoehung` (wie „Teurer: …“ in peBs
  Kontoauszüge – dieselbe Beitragserhöhung wird gemeinsam erledigt), Stand (`gewollt`/`geaendert` = erledigt, Notiz =
  offen, aus der Zentrale gesetzt mit `antwort.verbund`), `suchen` (Verträge zu `vertragsnr:`/`paperless:`).
  Koordinator: `b["bezuege"]` nach `pruefung.pruefen`, Dienste `verbund_eintraege`, `verbund_status`
  (`async_verbund_status`: erledigt/ignoriert → Antwort `gewollt` mit `verbund`; offen nimmt nur zurück, was die
  Zentrale gesetzt hat), `verbund_suchen`; eigene Antworten meldet `_verbund_melden` an `pebs_assistent.verbund_status`,
  nach jeder Auswertung Ereignis `pebs_verbund_geaendert`. Karte: gemeinsamer Baustein `PebsVerbund` (gleich in allen
  peBs-Karten, nach „Weitergeben“) unter jedem Befund (`_verbundBefund`) und im aufgeklappten Vertrag
  (`_vertragBezuege`), Marke „Erledigt in … am …“, Sprung `?pebs_befund=<id>` / `?pebs_vertrag=<id>`
  (`_sprungLesen`, `_sprungAusfuehren` – wartet auf die Daten). Test: `tests/test_verbund.py`.

## Zeitgeber erst nach dem Start (ab 1.26.2, gemeinsamer Baustein)

- `nach_start.py` ist in allen peBs-Integrationen gleich (Änderungen überall mitziehen): `async_call_later` und
  `async_track_time_interval` von dort statt aus `homeassistant.helpers.event` nehmen – `tests/test_nach_start.py`
  prüft das. Die Zeit läuft erst ab dem fertigen Start. Grund: Home Assistant wartet am Ende des Starts auf alle
  angemeldeten Aufgaben, höchstens 5 Minuten; das Einlesen hielt den Start so lange auf.
