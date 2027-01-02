# peBs Versicherungen & Verträge

Übersicht über **Versicherungen, Vorsorge- und Sparverträge** in Home Assistant – automatisch aus den Dokumenten
in **Paperless-ngx** und **Synology Drive**, dazu Bitcoin & Co. aus der **Coinbase-Integration** und den
Kaufbestätigungen per Mail. Jeder Vertrag bekommt Beitrag, Preisverlauf, Personen, Werte und Fristen; eine
**Prüfung** meldet, was doppelt, verzichtbar, auffällig teuer oder deutlich teurer geworden ist, wo etwas fehlt und
was in die **Steuererklärung** gehört – jeweils mit Quelle und geschätzter Ersparnis. Dazu ein großer
**Diagrammbereich**.

*English: An overview of insurance policies, pension and savings contracts for Home Assistant, built automatically
from documents in Paperless-ngx and Synology Drive (WebDAV), plus crypto holdings from the Coinbase integration and
purchase confirmations by mail. Each contract gets premium, price history, persons, values and deadlines; a rule-based
check reports duplicates, dispensable or expensive covers, price jumps, gaps and tax items – each with a source and an
estimated saving. German user interface. Not financial, tax or insurance advice.*

> Sachliche Übersicht mit Quellen – **keine Versicherungs-, Anlage- oder Steuerberatung**. Richtwerte und
> Steuerwerte stehen mit Stand und Quelle in `wissen.py`.

> **Start von Home Assistant (ab 1.26.2):** Neu eingelesen wird erst, wenn Home Assistant fertig gestartet ist – so hält das
> Einlesen den Start nicht auf. Ein paar Minuten danach ist alles aktuell.

> **Verbindung getrennt (ab 1.32.1):** Trennt die NAS oder Paperless die Verbindung, wird es gleich noch zweimal versucht
> und bei längerem Ausfall zehn Minuten später noch einmal (höchstens dreimal).

## Funktionen

- **Dokumente lesen:** Volltextsuche in Paperless-ngx (Zugang aus der vorhandenen Integration), optional PDFs aus
  Ordnern in Synology Drive (über die WebDAV-Integration). Welche Ordner, sagt **peBs Ordnerstruktur** (Dienst
  `ablageorte`, Themen Versicherungen, Finanzen, Steuern, Verträge, Rente – in allen Bereichen wie „Meine Dateien“ und
  einem gemeinsamen Ordner); eingetragene Ordner kommen dazu, ohne beides sucht die Integration selbst. Erkannt werden Versicherer, Vertragsnummer, Sparte(n),
  Beitrag und Zahlweise (auch je Baustein, z. B. Wohngebäude/Hausrat/Glas/Haftpflicht), gültig ab, Beginn, Ablauf,
  Hauptfälligkeit, Kündigung, beitragsfrei, Kennzeichen, versicherte Personen, Selbstbeteiligung, Wohnfläche,
  Rückkaufswerte, Ablaufleistungen, Fonds, Policendarlehen, Auszahlung bei Kündigung, Bausparguthaben,
  Renteninformation der DRV – auch aus gescannten Auskünften der AXA Lebensversicherung, bei denen Beschriftungen und
  Beträge getrennt stehen. Ein angebotenes (noch nicht unterschriebenes) Policendarlehen zählt nicht als Darlehen.
  Übersichten wie „My AXA Versicherungsübersicht“ werden mit allen Verträgen gelesen; mehrere Verträge in einem
  Scan werden an den Vertragsnummern getrennt, Lesefehler der Texterkennung zusammengelegt.
- **Dokumente zuordnen:** läuft automatisch über die Vertragsnummer. Ein Dokument ohne lesbare Vertragsdaten wird
  mit dem Vertrag verknüpft, dessen Nummer im Titel bzw. Dateinamen steht („Police 4711000 001.pdf“). Im Tab
  **Dokumente** hat jedes Dokument ein Zeichen: grüner Haken = zugeordnet, nichts offen; rotes Ausrufezeichen =
  Entscheidung nötig (keinem Vertrag zugeordnet, Vertrag nur aus einem Angebot bekannt oder unklar) – mit Grund.
  Offene Dokumente stehen oben, ihre Zahl steht rot am Tab. Dateien aus Synology Drive öffnen sich per Klick auf
  den Namen oder die Ordnerzeile über Home Assistant (nur für Administratoren, nur von der Integration gelesene
  Dateien): PDFs, Bilder und Textdateien gleich in der Karte groß (Zoom, Drucken – mit peBs Assistent ab 1.122), ohne ihn in
  einem neuen Tab, in der Android-App im Browser des Handys bzw. als Download. Läuft nach
  einem Update noch die alte Karte, zeigt sie einen Hinweis mit „Neu laden“.
  Jedes Dokument lässt sich von Hand einem Vertrag zuordnen oder ignorieren – „übernehmen“ erscheint, sobald die
  Auswahl geändert wurde. Übersichten lassen sich nur ignorieren, nicht einem einzelnen Vertrag zuordnen.
- **Kontoauszüge:** Girokonto-Auszüge (z. B. in Synology Drive) werden nur nach Abbuchungen zu Versicherungen und
  Vorsorge durchsucht und über die Vertragsnummer im Verwendungszweck den Verträgen zugeordnet. Bei doppelten
  Verträgen (gleiches Fahrzeug, gleiche Haushalts-Sparte) zeigt das, ob der ältere noch abgebucht wird: Wurde er zu
  einem Fälligkeitstermin, den die Auszüge abdecken, nicht mehr abgebucht, der neuere aber schon, gilt er als beendet
  und der Befund „doppelt“ als erledigt. Reichen die Auszüge dafür nicht, steht das im Befund. Eigene Angaben gehen vor.
- **Finanzguru-Export:** Liegt in einem der Drive-Ordner ein Export von Finanzguru PLUS („Buchungen exportieren“,
  Datei `JJJJMMTT-Export-Alle_Buchungen.xlsx`), liest die Integration den neuesten davon wie einen Kontoauszug aller
  verbundenen Konten: Abbuchungen zu Versicherungen und Sparen werden über die Vertragsnummer den Verträgen
  zugeordnet, dieselbe Abbuchung aus PDF-Auszug und Export zählt nur einmal. Zahlungen an Krypto-Börsen zeigen den
  Sparplan-Betrag und Käufe, zu denen eine Kaufbestätigung fehlt. Ein neuer Export wird beim nächsten Abruf gelesen.
- **Zahlungen prüfen (ab 1.23):** Bei jedem Vertrag sieht die Integration nach, wann er laut Kontoauszügen zuletzt
  bezahlt wurde, welche Termine seitdem fällig gewesen wären (aus der Zahlweise, sonst aus den Abständen der Zahlungen)
  und ob die Auszüge diese Termine abdecken. Daraus folgt nach eigenem Ermessen ein Urteil: läuft, Zahlung fehlt,
  vermutlich beendet, keine Zahlung gefunden oder als beendet bzw. beitragsfrei geführt, aber noch bezahlt. Dafür
  spricht, wenn der Nachfolger jetzt bezahlt wird (neue Nummer), der Ablauf vorbei ist, es eine Kündigung gibt oder die
  Übersicht des Versicherers ihn nicht mehr nennt; dagegen ein neueres Dokument, das ihn noch nennt. In klaren Fällen
  (eins dieser Indizien oder mehr als 90 Tage über das bezahlte Ende hinaus) gilt der Vertrag als „beendet“, sonst als
  „unklar“; nie bezahlt und seit 18 Monaten kein Dokument ebenfalls „unklar“. In der Prüfung steht dazu ein Befund mit
  „Läuft noch“ (gilt, bis wieder eine Zahlung kommt und danach erneut eine ausbleibt) und „Ist beendet“ (trägt den
  Status mit dem bezahlten Ende als Ende ein). Eigene Angaben gehen vor. Keine Abbuchung erwartet bei Betriebsrente,
  gesetzlicher Rente, Verträgen über den Arbeitgeber und Einmalbeiträgen. Beim Zuordnen zählt eine Buchung mit
  „neue Nummer (bisher: alte Nummer)“ beim neuen Vertrag; eine Buchung ganz ohne Nummer beim Vertrag, dessen
  Versicherer im Empfänger steht und dessen Beitrag genau passt – nur, wenn genau einer passt. Rückfragen an Claude
  bekommen die Zahlungen mit, und Claude prüft bei jedem Vertrag, seit wann keine Zahlung mehr kam.
- **Bezahlt, aber kein Vertrag (ab 1.24):** Abbuchungen an Versicherer, Bausparkassen oder Vorsorge, die zu keinem
  Vertrag passen, werden je Nummer im Verwendungszweck zusammengefasst (ohne Nummer: gleicher Empfänger und Betrag, ab
  drei Zahlungen). Wird eine solche Reihe noch bezahlt, steht in der Prüfung „Bezahlt, aber kein Vertrag: …“ mit
  Zahlungen, Rhythmus, Summe im Jahr, Verwendungszweck und – wenn erkennbar – der Art. „Dokument hochladen“ springt
  in peBs Assistent (`window.pebsAssistent.oeffnen`, Ziel `versicherungen`, mit „Zurück zu …“); ist der
  Versicherungsschein gelesen, verschwindet der Befund. „Nicht aufnehmen“ beantwortet ihn. Umbuchungen zwischen
  eigenen Konten, Krypto-Börsen und reine Sparbuchungen ohne Bezug zu Versicherung oder Vorsorge zählen nicht.
- **Verträge zusammenführen:** gleiche Nummer = gleicher Vertrag. Aktueller Stand, **Preisverlauf** mit allen
  Änderungen (auch angekündigte), Vorgänger/Nachfolger (z. B. Paket auf neues Produkt umgestellt), Status
  (aktiv, beitragsfrei, gekündigt, beendet, unklar). Eigene Angaben gehen immer vor.
- **Versicherte Personen:** Aufgeklappt steht über den Tarifen, wer versichert ist – Name, Geburtsdatum und Alter, die
  eigenen Tarife und wer Versicherungsnehmer ist, mit Dokument und Datum. Erkannt wird „Versicherte Person: …“ bzw.
  die Liste unter „Versicherte Person(en):“ in Police, Nachtrag oder Beitragsrechnung (auch verlesen, Kennungen der
  Texterkennung dazwischen werden übersprungen) und „Versicherungsnehmer:“ – in der Übersicht des Versicherers für
  alle ihre Verträge. Ein Name zählt nur mit bekanntem Vornamen (Person in Home Assistant) oder Geburtsdatum – steht
  er erst in der Zeile darunter, nur mit Geburtsdatum (bei verschobenen Spalten im PDF stünde dort sonst leicht die
  falsche Person); Sätze wie „für jede versicherte Person …“ zählen nicht. Folgt einer Person eine Tariftabelle (Nachtrag der Krankenversicherung je
  versicherte Person), gehören deren Tarife zu ihr. Die versicherten Personen bestimmen auch die Personen des Vertrags
  (Filter, Beiträge je Person) – Briefkopf und Anschreiben nennen oft weitere Namen. Bei Haus-, Haftpflicht- und
  Kfz-Verträgen heißt der Abschnitt „Personen“; eigene Angaben gehen vor.
- **Tarife und versicherte Risiken:** Jeder Vertrag nennt seine Tarife (in der Liste unter dem Namen), aufgeklappt je
  Tarif: „Was ist versichert?“ in den Worten des Versicherers, versicherte Gefahren, Umfang und Bausteine
  (versichert / nicht versichert), Leistungsgrenzen, Selbstbeteiligung und der Beitrag des Teils. Erkannt werden
  Sachversicherungen mit Sparten-Abschnitten (z. B. AXA BOXflex: Abschnitt je Sparte, Beitragsrechnung,
  Leistungsübersicht), Kfz („Welchen Versicherungsschutz haben Sie gewählt?“ je Versicherungsart) und die
  Tariftabelle mit Kurzerläuterung der Krankenversicherung, sonst Zeilen „Tarif: …“. Die Angaben stammen aus dem
  jüngsten Dokument; „nicht versichert“ aus einem älteren bleibt stehen, bis ein Baustein dazukommt. Teile, die nur
  die Übersicht des Versicherers nennt (z. B. „Schutzbrief“), stehen als Tarif ohne Text dabei; nennt eine jüngere
  Übersicht etwas anderes (Vollkasko statt Teilkasko) oder einen Teil nicht mehr, steht das beim Tarif.
  **Originalbeschreibung** klappt den vollständigen Wortlaut aus dem Dokument auf, mit Quelle und Datum: Abschnitt aus
  Police oder Nachtrag (das ausführlichste Dokument, nicht die Rechnung), die beigefügte Leistungsübersicht, bei Kfz
  das passende Kapitel der AKB aus einem Dokument, das sie enthält (meist der Antrag – auch eines anderen Vertrags
  mit denselben Bedingungen), bei Kranken Tarifzeile und Kurzerläuterung. Der Text wird dafür aus Paperless bzw.
  Drive geholt (Dienst `tarif_text`), eine Viertelstunde im Arbeitsspeicher gehalten und nicht gespeichert.
- **Springen:** In der Übersicht führt ein Tipp auf einen der wichtigsten offenen Befunde in die Prüfung – der Befund
  steht bündig oben unter der Kopfleiste von Home Assistant und ist kurz umrandet. Der Sprung zu einem Vertrag landet
  ebenso unter der Kopfleiste.
- **Bereiche in der Prüfung (ab 1.27):** „Wichtig“, „Prüfen“ und „Hinweise“ sind farbig hinterlegte Bereiche mit ihrer
  Anzahl in Orange; oben steht, wie sich die Zahl am Reiter darauf aufteilt – antippen springt zum Bereich.
- **Prüfung (Befunde):** zwei Kfz-Verträge für ein Fahrzeug, doppelt versicherte Sparten, verzichtbare Bausteine
  (z. B. Glas), Beitrag über Richtwerten (Stiftung Warentest, Finanztip …), Preissprünge im Vergleich zu
  Anpassungsfaktor, Kfz-Index und Inflation, Sonderkündigungsrecht mit Frist, Ratenzuschlag bei unterjähriger
  Zahlung, Wohnfläche im Vertrag zu klein, Elementarschutz, fehlende Haftpflicht/BU/Risikoleben, Unfall mit
  Beitragsrückgewähr (garantierte Leistung gegen Einzahlungen), Fondspolicen (Kosten, Policendarlehen), Bausparen,
  Betriebsrente (Arbeitgeberzuschuss), Krypto-Gebühren. Jeder Befund lässt sich abhaken wie „Zu tun“ im peBs
  Assistenten (ab 1.30.0: offen, zu prüfen, zu klären, wartet auf Antwort, später … bis zu einem Tag, erledigt, nichts zu tun –
  früher „ist so gewollt“ –, nein – mache ich nicht, ignoriert; mit „Rückgängig“ und Notiz) und bleibt im Verlauf.
- **Rückfrage an Claude:** Zu jedem Befund, zu jedem Vertrag (im Vertrag unter „Verträge“), zu jedem Dokument
  (Tab „Dokumente“ – Claude bekommt dessen Text), zu jeder Anlageform im Tab „Wissen“ (mit der Übersicht der
  Verträge), zu jeder Frist (Tab „Fristen“ – mit dem Vertrag bzw. den Zahlen zu Steuer und Krypto), zu jeder Aufgabe
  für die Steuererklärung (Tab „Steuern“ – mit Betrag, Positionen und den Verträgen dazu), zu den
  Freistellungsaufträgen, allen Dokumenten, dem Wissen, allen Fristen und der Steuererklärung (je oben im Tab bzw.
  über den Aufgaben) und allgemein (oben in der
  Prüfung) eine Frage oder einen Auftrag an Claude stellen – sofort, in 1–12 Stunden, heute Mittag, heute Abend,
  morgen früh oder mit dem nächsten geplanten Lauf. Beantwortet wird sie von der geplanten Claude-Aufgabe des
  [peBs Assistenten](https://github.com/bryce2071/peBs-ha-assistent) (ohne eigene Aufgabe und ohne eigenen Token; den
  Sofort-Start übernimmt der Assistent ab 1.4.0 mit `pebs_assistent.claude_starten` – mit Sammelpause und erst nach
  einem gerade laufenden Lauf). Claude liest dafür die Vertragsdaten, Preisverlauf, Abbuchungen und bei
  Bedarf die Vertragsdokumente, sucht in peBs Kontoauszüge und Paperless und schlägt allgemeines Wissen nach – nur
  lesend. Die Antwort steht beim Befund, Vertrag, Dokument, Eintrag, bei der Frist bzw. der Aufgabe, mit Quellen und Vorschlägen (Befund beantworten,
  Vertragsangaben ändern, Dokument zuordnen), die man mit einem Tipp übernimmt. Neue Antworten zählt der Tab
  „Prüfung“. Die Ergänzung für die Claude-Aufgabe steht in [docs/rueckfragen-vorlage.md](docs/rueckfragen-vorlage.md).
- **Claude antworten (ab 1.26):** Unter der letzten Antwort von Claude zu einem Befund, Vertrag, Dokument oder Thema
  steht „Antworten“ – das Feld öffnet sich direkt darunter, auch oben im Kasten „Rückfragen an Claude“. Die Antwort geht
  als neue Rückfrage zum selben Thema; Claude bekommt dabei die letzten Fragen und Antworten dazu (`frueher`).
- **Antwort weitergeben:** Unter jeder Antwort **Kopieren** (nur die Antwort – auch ohne HTTPS), **Teilen** (Frage,
  Antwort und Quellen an eine App; in der Android-App von Home Assistant über die Android-Auswahl, im Browser über
  die Teilen-Funktion des Systems, sonst wird kopiert) und **Als Aufgabe**: Das Formular von
  [peBs Familienaufgaben](https://github.com/bryce2071/peBs-ha-familienaufgaben) (ab 1.10.0) öffnet sich über der Karte,
  vorausgefüllt mit Befund bzw. Vertrag, Frage, kompletter Antwort, Vorschlägen und Quellen – ergänzen, speichern.
  Danach steht unter der Antwort ein Link, der direkt zur Aufgabe springt.
- **Dokument oder Wissen weitergeben:** Jedes Dokument hat dieselben Knöpfe **Kopieren**, **Teilen** (weiterleiten
  an eine App) und **Als Aufgabe** – mit Titel, Datum, Art, Versicherer, Verträgen und dem Link zu Paperless bzw. dem
  Ordner in Synology Drive (die Datei selbst nicht). Ebenso jeder Eintrag im Tab „Wissen“ (Text, Risiko,
  Verfügbarkeit, Quelle und Stand) und jede Frist (Datum, Art, Erklärung, Vertrag – als Aufgabe gleich mit dem Datum
  als Frist bzw. bei neuem Beitrag, Ablauf und Krypto als Termin; ab peBs Familienaufgaben 1.13.0).
  „Als Aufgabe angelegt: …“ steht danach auf jedem Gerät: Die Aufgabe merkt sich in peBs Familienaufgaben (ab
  1.13.0), aus welchem Eintrag sie kommt (Dienst `familienaufgaben.verweise`).
- **Steuern:** Was gehört wo in die Steuererklärung, wann und warum (Vorsorgeaufwand, Anlage KAP, Anlage SO,
  Altverträge, Betriebsrente, Wohnungsbauprämie), Abgabefristen und eine Kurzfassung der Freistellungsaufträge.
- **Freistellungsaufträge (eigener Tab):** Je Sparer-Pauschbetrag („Topf“) – Ehepaar gemeinsam 2.000 €, jedes Kind
  bzw. jede weitere Person 1.000 € – die Aufträge je Bank, die Kapitalerträge (Zinsen, Dividenden, Ausschüttungen) und
  die einbehaltene Kapitalertragsteuer je Jahr. Die Erträge kommen aus dem Finanzguru-Export bzw. aus
  [peBs Kontoauszüge](https://github.com/bryce2071/peBs-ha-kontoauszuege) (Dienst `buchungen`, nur lesend), Erträge laut
  Jahressteuerbescheinigung lassen sich von Hand eintragen und gehen vor. Wem ein Konto gehört, zeigt der Kontoname
  (Vornamen); wer zum Ehepaar gehört und wer einen eigenen Pauschbetrag hat, lässt sich festlegen.
  **Passt noch alles?** prüft je Bank: Steuer einbehalten ohne Auftrag oder trotz Auftrag, Auftrag zu klein, fast
  aufgebraucht oder ungenutzt, Erträge ohne eingetragenen Auftrag, Summe über dem Pauschbetrag, veraltete Kontodaten –
  als Befunde mit Frist (Auftrag fürs laufende Jahr bis 31.01. des Folgejahres, die Bank erstattet dann selbst).
  **Vorschlag:** erwartete Erträge der nächsten zwölf Monate (ohne Zinsen von inzwischen leeren Konten, mit
  Vorabpauschale für Fonds) plus 25 % Puffer. Bestehende Aufträge bleiben, solange der Pauschbetrag reicht; der Rest
  kommt als Reserve zu der Bank, bei der ohnehin ein Auftrag geändert wird – fehlt noch der Betrag eines bestehenden
  Auftrags, erst nach dem Eintragen. Mit einem Tipp übernehmen, sobald die Aufträge bei den Banken so erteilt sind.
  In jeder Kachel aufklappbar: die Aufträge je Bank, Erträge und Steuer je Bank und Konto (mit den Buchungen des
  Jahres) und **So verteilen** – die Schritte je Bank in der richtigen Reihenfolge, mit Betrag und wer unterschreibt.
  Dazu: **Steuer zurückholen** (laufendes Jahr über die Bank, ältere Jahre über die
  Steuererklärung, für Kinder mit einer eigenen – bis zu vier Jahre rückwirkend), Erträge und Steuer je Jahr als
  Diagramm, **was künftig kommt** (Auszahlungen von Versicherungen mit Kapitalertrag, Vorabpauschale, was keinen
  Auftrag braucht), **Alternativen** (eigener Auftrag je Kind, NV-Bescheinigung, gemeinsamer Auftrag und
  Verlustverrechnung, Verlustbescheinigung, Zinstermine, Fonds, Günstigerprüfung, Krypto und Auslandskonten – was euch
  betrifft, steht vorn) und die Regeln mit aktuellen Werten und Quellen.
- **Krypto:** jede Kaufrate einzeln mit Haltefrist (steuerfrei nach einem Jahr), Wert, Gewinn/Verlust, Gebühren und
  Vergleich mit dem Orderbuch, Verkäufe nach FIFO mit Freigrenze, Belohnungen. Käufe kommen aus den
  Kaufbestätigungen von Coinbase per Mail (IMAP, nur lesend) oder von Hand.
- **Diagramme:** Beiträge je Jahr und Kategorie, Abbuchungen der nächsten 12 Monate, Beiträge je Person,
  Preisentwicklung als Index gegen den Verbraucherpreisindex, Sparpotenzial als Wasserfall, Beiträge nach
  Notwendigkeit, Vermögen (Rückkaufswerte, Guthaben, Krypto) mit Entwicklung, Krypto-Kaufposten, Fristen-Zeitleiste,
  Langzeitverlauf (monatlich gespeichert). Jedes Diagramm mit Tooltip und Tabellenansicht, hell und dunkel.
- **Fristen:** Kündigungsfristen zur Hauptfälligkeit, Sonderkündigung, neue Beiträge, Abläufe, Steuertermine,
  steuerfreie Krypto-Posten – auch als Kalender `calendar.pebs_versicherungen_fristen`.
- **Kasten „Für dich“** (ab 1.46): Listen, die nur etwas zeigen, sagen in einem Satz, was sie sind, und darunter farbig, was das für
  dich heißt – grün = nichts zu tun, blau = freiwillig, orange = eine Antwort fehlt, mit dem Weg dorthin.

## Installation

1. Im Home-Assistant-Marketplace (HACS) dieses Repository als benutzerdefiniertes Repository (Integration) hinzufügen
   und herunterladen, Home Assistant neu starten.
2. Einstellungen → Geräte & Dienste → Integration hinzufügen → **peBs Versicherungen & Verträge**.
3. Schritte: Haushalt (Personen, Verdiener, Kinder, Veranlagung, Wohnfläche, Wohneigentum) → Quellen (Paperless-ngx,
   Synology Drive/WebDAV mit Ordnern, IMAP-Postfach) → Krypto (Bestand, Kurs, Umrechnung in Euro).
4. Karte auf einem Dashboard: `type: custom:pebs-versicherungen-karte` (wird automatisch geladen, keine Ressource
   nötig).

Voraussetzungen je nach Quelle: Integration **Paperless-ngx**, **WebDAV** (z. B. Synology Drive), **IMAP**,
**Coinbase**. Es werden nur deren Zugänge genutzt; die Integration speichert keine Zugangsdaten und verändert nichts
(Mails werden mit `BODY.PEEK` und schreibgeschützt gelesen).

## Entitäten

| Entität | Inhalt |
|---|---|
| `sensor.pebs_versicherungen_jahresbeitraege` | Beiträge pro Jahr (Attribute: monatlich, je Kategorie, je Person) |
| `sensor.pebs_versicherungen_sparpotenzial` | geschätztes Sparpotenzial pro Jahr |
| `sensor.pebs_versicherungen_offene_befunde` | Zahl der offenen Befunde (wichtig/prüfen/Hinweis) |
| `sensor.pebs_versicherungen_naechste_frist` | nächste wichtige Frist |
| `sensor.pebs_versicherungen_vorsorgevermoegen` | Rückkaufswerte, Guthaben, Krypto |
| `sensor.pebs_versicherungen_krypto_wert` | Krypto-Wert in Euro (Attribute: Bestand, Gewinn, Gebühren, Haltefrist) |
| `sensor.pebs_versicherungen_freistellung_frei` | noch nicht verteilter Sparer-Pauschbetrag (Attribute: Aufträge, Bewertung, je Person Pauschbetrag, Erträge, Steuer) |
| `sensor.pebs_versicherungen_status` | Status der Quellen und letzter Lauf, offene Rückfragen, neue Antworten |
| `button.pebs_versicherungen_aktualisieren` | Dokumente jetzt neu holen |
| `calendar.pebs_versicherungen_fristen` | alle Fristen als Kalender |

## Dienste

`aktualisieren`, `daten` (Ergebnis als Antwort – ganz oder nur bestimmte Teile und Felder), `vertrag_speichern` (eigene Angaben: Personen, Status,
Beitrag, Zahlweise, Hauptfälligkeit, Aufteilung, Notiz, ausblenden), `vertrag_anlegen` (z. B. Tagesgeld, Depot,
Versicherung ohne Dokument), `vertrag_loeschen`, `dokument_zuordnen`, `befund_beantworten`,
`freistellung_speichern` (Auftrag je Bank und Person, `fuer`: `gemeinsam` oder `person.…`), `freistellung_rolle`
(Person: Ehepaar, eigener Pauschbetrag oder nicht berücksichtigen), `ertrag_speichern` (Kapitalerträge und Steuer laut
Jahressteuerbescheinigung), `krypto_kauf_speichern`, `probelauf` (eingefügten Text oder ein
vorhandenes Dokument testweise auslesen – mit Textauszug ab Zeichen `ab`, erkannten Nummern, Tarifen und Zuordnung),
`tarif_text` (Originalwortlaut der Tarife eines Vertrags aus den Dokumenten, für die Karte), `auftrag` (Rückfrage an
Claude stellen – zu `befund_id`, `vertrag_id`, `dokument`, `wissen`, `thema` oder allgemein –, abbrechen, entfernen,
Vorschlag übernehmen, daraus angelegte Aufgabe merken). Für die Claude-Aufgabe: `offene_auftraege` (fällige
Rückfragen mit Befund, Verträgen, Dokument samt Text bzw. Wissen-Eintrag und früheren Antworten; mit `nur_anzahl` nur
die Zahl), `dokument_lesen` (Text eines
Vertragsdokuments, nur lesen), `auftrag_speichern` (Antwort mit Vorschlägen und Quellen; ab 1.31.0 mit `erledigt`
– `gewollt` (nichts zu tun) oder `geaendert` (erledigt) – hakt Claude den Befund der Rückfrage gleich selbst ab,
„Rückgängig“ in der Karte über `auftrag` mit `aktion: erledigt_zurueck`).

## Datenschutz

Alles bleibt in Home Assistant (`.storage/pebs_versicherungen.*`). Gespeichert werden die ausgelesenen Fakten, nicht
die Dokumenttexte – zu den Fakten gehören die Tarife mit Namen, versicherten Gefahren, Bausteinen und dem kurzen Satz
„Was ist versichert?“; den vollständigen Originalwortlaut holt die Karte erst beim Aufklappen aus Paperless bzw. Drive
und hält ihn nur kurz im Arbeitsspeicher. Von Kontoauszügen nur die Abbuchungen zu Versicherungen und Vorsorge (Datum, Betrag, Empfänger,
Verwendungszweck ohne Referenzen). Der Finanzguru-Export und die Buchungen aus peBs Kontoauszüge werden nur im
Arbeitsspeicher ausgewertet und nicht gespeichert; IBANs und Kontonummern werden daraus gar nicht erst gelesen.
Gespeichert werden nur eigene Angaben (Freistellungsaufträge, Erträge von Hand, Zuordnung der Personen). Für Rückfragen bekommt die Claude-Aufgabe
die betroffenen Vertragsdaten und auf Anfrage (bzw. bei einer Frage zu einem Dokument gleich) den Text eines
Vertragsdokuments – IBANs und lange Nummern (Konto-,
Kartennummern) sind darin unkenntlich gemacht, Vertragsnummern bleiben. Claude ändert nichts selbst; Vorschläge
übernimmt man in der Karte. Das Repository enthält nur erfundene Beispieldaten.

## Lizenz

MIT

## Haftungsausschluss

Privates Hobbyprojekt – kostenlos und ohne Gewähr. Die Nutzung erfolgt auf eigene Gefahr; prüfe Ergebnisse und
Einstellungen selbst, bevor du dich darauf verlässt.

*Private hobby project, provided free of charge and without any warranty – use at your own risk.*
