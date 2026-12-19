# Rückfragen an Claude – Ergänzung der geplanten Claude-Aufgabe

Rückfragen aus „peBs Versicherungen & Verträge“ (zu einem Befund, einem Vertrag, einem Dokument, einem Eintrag im
Tab „Wissen“, einer Frist, einer Aufgabe für die Steuererklärung, zu den Freistellungsaufträgen, allen Dokumenten, dem
Wissen, allen Fristen, der Steuererklärung oder allgemein; zu einer Frist liefert `offene_auftraege` die Frist mit dem
Vertrag bzw. den Zahlen zu Steuer, Freistellungsaufträgen oder Krypto, zu einer Aufgabe für die Steuererklärung die
Aufgabe mit den übrigen Aufgaben und den Verträgen dazu – „bezug und allem dazu“ in der Anweisung deckt das ab)
beantwortet die
geplante Claude-Aufgabe des **peBs Assistenten** – dieselbe, die dort die Dokumente auswertet und dessen eigene
Rückfragen beantwortet (Vorlage: `docs/auswertung-vorlage.md` im Repository peBs-Assistent). Eine eigene Aufgabe oder
ein eigener Token ist nicht nötig:

- **Sofort:** Die Integration bittet den Assistenten über `pebs_assistent.claude_starten` (ab peBs Assistent 1.4.0),
  die Aufgabe zu starten. Er startet nach einer kurzen Sammelpause, bei einem laufenden Lauf direkt danach, und fragt
  vorher mit `offene_auftraege` (`nur_anzahl`) nach, ob noch etwas offen ist; im Text des Starts steht dann
  „versicherungen-auftraege ids=…“. Der API-Token bleibt im Assistenten. Ältere Fassungen des Assistenten startet die
  Integration über `pebs_assistent.sofort_test`. Ohne Token kommen Rückfragen beim nächsten geplanten Lauf dran.
- **Mit dem nächsten Lauf / zu einem Zeitpunkt:** Die Uhrzeiten der geplanten Läufe kommen aus den Einstellungen des
  Assistenten.

Damit die Aufgabe die Rückfragen kennt, gehören die folgenden Teile in ihre Anweisung – in **beide** Aufgaben, falls es
eine planmäßige und eine Sofort-Aufgabe (mit API-Auslöser) gibt. `<Name>` anpassen. In der Vorlage des Assistenten
sind sie schon enthalten (dort Schritt 5).

---

Die Anweisung muss unter **20.000 Zeichen** bleiben – der Editor auf claude.ai schneidet längere beim Einfügen ohne
Hinweis ab. Deshalb die kurze Schreibweise der Vorlage: Dienste als `domain.service {data}` (aufgerufen mit
`ha_call_service(…, return_response=true)`), Antwortfelder nur grob genannt.

**Einleitung, erlaubte Dienste** – ergänzen:

> … zu Befunden und Verträgen in „peBs Versicherungen & Verträge“ …
> … pebs_versicherungen: offene_auftraege, dokument_lesen, auftrag_speichern …

**Schritt 1** – nach `offene_dokumente` zusätzlich (ohne Nebenwirkungen, nur die Zahl):
`pebs_versicherungen.offene_auftraege {"nur_anzahl": true}` → anzahl_offen = versicherungen_offen (gibt es den Dienst
nicht oder kommt ein Fehler: 0). Ein planmäßiger Lauf hört nur auf, wenn alle gemeldeten Zahlen 0 sind.

**Schritt 4** – die gemeinsamen Regeln für alle Rückfragen (nur lesen, nichts kündigen oder ändern, Web ohne
persönliche Angaben, keine Versicherungs-, Anlage- oder Steuerberatung, höchstens 10 Rückfragen je Integration und
Lauf) gelten auch hier.

**Schritt 5** (nach den Rückfragen zu Dokumenten, vor den Rückfragen zur Hausanalyse und „Lauf melden“):

## 5. Rückfragen zu Versicherungen & Verträgen (nur wenn versicherungen_offen größer als 0 ist)

<Name> kann in „peBs Versicherungen & Verträge“ zu Befunden, Verträgen, Dokumenten, Wissen, Freistellungsaufträgen
oder allgemein fragen. `pebs_versicherungen.offene_auftraege {"max": 3}` → befunde (alle mit Kennung) und auftraege[]
mit auftrag (Kennung v…), frage, bezug und allem dazu: befund (mit der bisherigen Antwort), vertraege[] (mit
Abbuchungen und dokumente[] mit schluessel), frueher; bei Freistellungsaufträgen auch freistellung (Grenze, Aufträge,
Erträge und Steuer je Bank und Jahr); zu einem Dokument dokument mit text (schon gelesen); zu Wissen der Eintrag bzw.
alle und uebersicht der Verträge.

- **Vertragsdokumente lesen:** `pebs_versicherungen.dokument_lesen {"dokument": "<schluessel>"}` → titel, datum, text;
  höchstens etwa 4 je Rückfrage.
- **Wissen:** aktuelle Werte (Zinsen, Grenzen) im Web prüfen.
- **Abbuchungen** mit kontoauszug_suchen (z. B. Vertragsnummer als suche, richtung „aus“), **weitere Dokumente** mit
  paperless_suchen – wie in Schritt 4.
- **Zahlungen (ab 1.23.0):** Jeder Vertrag hat `zahlung` (letzte, bezahlt_bis, faellig, verpasst, urteil, indizien,
  text); `offene_auftraege` liefert dazu `zahlungen_pruefen`: bei jedem Vertrag immer auch prüfen, seit wann keine
  Zahlung mehr kam, bei Lücken mit kontoauszug_suchen nachsehen und nach eigenem Ermessen beurteilen, ob er abgelaufen
  ist (Vorschlag status beendet mit ende). Steht so in der Antwort des Dienstes – die Anweisung muss dafür nicht
  geändert werden.
- **Freistellungsaufträge:** aus freistellung antworten (wo wurde Steuer einbehalten, passt die Verteilung, was ist bis
  wann zu tun); Zinsen und Steuer bei Bedarf mit kontoauszug_suchen („Kapitalertragsteuer“, „Zinsen“); aktuelle Werte
  (Sparer-Pauschbetrag, Basiszins) im Web prüfen. Aufträge trägt <Name> selbst ein – dafür gibt es keinen Vorschlag.
- Höchstens etwa 10 Suchen je Rückfrage.

Speichern: `pebs_versicherungen.auftrag_speichern {"auftrag": "<v…>", "antwort": "…", "vorschlaege": [...], "quellen":
[...]}`
- antwort: 2–8 Sätze mit Beträgen und Daten.
- vorschlaege (optional, höchstens 5, nur mit klarem Beleg – <Name> übernimmt sie in der Karte):
  - `{"art": "befund", "befund": "<id>", "antwort": "gewollt" | "geaendert" | "notiz", "notiz": "kurz mit Beleg"}`
  - `{"art": "vertrag", "vertrag": "<id>", "felder": {"status": "beendet", "ende": "2026-10-01"}, "notiz": "Grund"}` –
    Felder: status (aktiv, beitragsfrei, gekuendigt, beendet, unklar), ende, beitrag (je Zahlung), zahlweise,
    hauptfaelligkeit (MM-TT), kuendigung_monate, notiz
  - `{"art": "dokument", "dokument": "<schluessel>", "vertrag": "<id>" oder "ignorieren", "notiz": "Grund"}`
- quellen (optional, höchstens 10): `{"titel": "…", "url": "https://…"}`, `{"titel": "…", "dokument": "<schluessel>"}`
  oder `{"titel": "…", "paperless_id": 512}`.

**Lauf melden** – bei `anzahl` die beantworteten Rückfragen aller Integrationen mitzählen.
