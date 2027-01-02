/* peBs Versicherungen & Verträge – Karte
 * Wird von der Integration ausgeliefert und auf allen Dashboards geladen: type: custom:pebs-versicherungen-karte
 * Daten kommen über den Dienst pebs_versicherungen.daten (Antwort), Änderungen über die übrigen Dienste.
 * Diagramme: eigenes SVG, feste Farbreihenfolge je Kategorie (hell/dunkel), Tooltip, Tabellenansicht.
 * Rückfragen an Claude (je Befund, Vertrag, Dokument, Eintrag im Tab Wissen, Frist, zu Freistellungsaufträgen,
 * Dokumenten, Wissen, Fristen oder allgemein) über den Dienst auftrag; beantwortet werden sie von der Claude-Aufgabe des peBs
 * Assistenten. Antworten lassen sich kopieren, teilen (Android: Auswahl der App) und als Aufgabe in peBs
 * Familienaufgaben anlegen (deren Formular, vorausgefüllt über dieser Seite). Dieselben Knöpfe hat jede Einschätzung
 * (Baustein „Weitergeben“): Befunde, Prüfpunkte und Möglichkeiten der Freistellungsaufträge, Steuer-Aufgaben, Eckdaten
 * eines Vertrags, die Krypto-Steuerlage, jedes Dokument, jeder Eintrag im Tab Wissen und jede Frist (als Aufgabe mit
 * Frist bzw. Termin = Datum der Frist).
 * Tab „Freistellungsaufträge“: Töpfe je Person (Ehepaar gemeinsam, Kinder eigen), je Bank Auftrag, Erträge und
 * einbehaltene Steuer aus den Buchungen, Prüfpunkte, Vorschlag, künftige Erträge, Alternativen und Wissen.
 * Verträge: aufgeklappt zuerst die versicherten Personen (Geburtsdatum, Alter, Tarife, Versicherungsnehmer), dann die
 * Tarife mit versicherten Risiken; der Originalwortlaut kommt beim Aufklappen über den Dienst tarif_text.
 * Übersicht: ein Befund antippen springt in die Prüfung – bündig unter der Kopfleiste von Home Assistant.
 */
const VERSION = "1.46.2";
const DOMAIN = "pebs_versicherungen";
const STATUS_SENSOR = "sensor.pebs_versicherungen_status";
// peBs Familienaufgaben: Karte (Formular „Neue Aufgabe“ für andere Karten) und Sensor mit dem Link auf ihre Seite
const FA_KARTE = "familienaufgaben-karte";
const FA_SENSOR = "sensor.familienaufgaben";
const FA_NOTIZ_MAX = 5000;
const HERKUNFT = "peBs Versicherungen & Verträge";

// Kategorien in fester Reihenfolge = feste Farbe (Farbe folgt der Kategorie, nie dem Rang)
const KAT_REIHE = ["haus", "haftung", "fahrzeug", "gesundheit", "existenz", "vorsorge", "sonstige"];
const FARBEN = {
  hell: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
  dunkel: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
};
const STATUS_FARBE = { hoch: "#dc3c3d", mittel: "#f18a59", info: "#8a8a8a", gut: "#0aac23" };
const SCHWERE_TEXT = { hoch: "Wichtig", mittel: "Prüfen", info: "Hinweis" };
const SCHWERE_ICON = { hoch: "mdi:alert-circle", mittel: "mdi:alert", info: "mdi:information-outline" };
// Befunde abhaken (ab 1.30.0) – dieselben Zustände wie „Zu tun“ im peBs Assistenten, gleich in den peBs-Karten mit
// Hinweisen. Abgeschlossen sind erledigt und die drei ohne Tun (nichts zu tun, nein – mache ich nicht, ignoriert);
// „später“ stellt einen Befund bis zu einem Tag zurück.
const AUFGABE_STATUS = [["offen", "offen"], ["zu_pruefen", "zu prüfen"], ["zu_klaeren", "zu klären"], ["wartet", "wartet auf Antwort"], ["erledigt", "erledigt"], ["hat_sich_erledigt", "nichts zu tun"], ["abgelehnt", "nein – mache ich nicht"], ["ignoriert", "ignoriert"], ["falsch", "stimmt nicht"]];
const STATUS_NAME = { ...Object.fromEntries(AUFGABE_STATUS), spaeter: "später" };
const STATUS_ABSCHLUSS = ["erledigt", "hat_sich_erledigt", "abgelehnt", "ignoriert", "falsch"];
const STATUS_OHNE_TUN = { hat_sich_erledigt: "mdi:minus-circle-outline", abgelehnt: "mdi:close-circle-outline", ignoriert: "mdi:cancel", falsch: "mdi:alert-remove-outline" };
const tagIso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const tagPlus = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + n); return tagIso(d); };
const monatPlus = (n) => {
  const d = new Date(); d.setHours(12, 0, 0, 0);
  const t = d.getDate(); d.setDate(1); d.setMonth(d.getMonth() + n);
  d.setDate(Math.min(t, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate()));
  return tagIso(d);
};
const tagText = (iso) => new Date(`${String(iso).slice(0, 10)}T12:00:00`).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", year: String(iso).slice(0, 4) === String(new Date().getFullYear()) ? undefined : "2-digit" });
const SPAETER_WAHL = [["Morgen", () => tagPlus(1)], ["In 3 Tagen", () => tagPlus(3)], ["In 1 Woche", () => tagPlus(7)], ["In 2 Wochen", () => tagPlus(14)], ["In 1 Monat", () => monatPlus(1)]];
// Auswahl an jedem Befund: was noch zu tun ist (mit „später …“), darunter die Abschlüsse – wie im Assistenten
const EIGENE_ANTWORTEN = new Set();
const stEsc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// eigene Antworten (ab 1.39): Wert „eigen:<Text>“, gesammelt aus den Hinweisen, die eine tragen
const statusWahl = (st, spaeter = "", eigen = "") => {
  if (eigen) EIGENE_ANTWORTEN.add(String(eigen));
  const eigene = [...EIGENE_ANTWORTEN].sort((a, b) => a.localeCompare(b, "de")).map((t) => [`eigen:${t}`, t]);
  const wahl = eigen ? `eigen:${eigen}` : st;
  return [
    ["noch zu tun", [...AUFGABE_STATUS.filter(([k]) => !STATUS_ABSCHLUSS.includes(k)), ["spaeter", st === "spaeter" && spaeter ? `später – ab ${tagText(spaeter)}` : "später …"]]],
    ["abschließen", AUFGABE_STATUS.filter(([k]) => STATUS_ABSCHLUSS.includes(k))],
    ...(eigene.length ? [["eigene Antworten", eigene]] : []),
  ].map(([titel, liste]) => `<optgroup label="${titel}">${liste.map(([k, n]) => `<option value="${stEsc(k)}" ${k === wahl ? "selected" : ""}>${stEsc(n)}</option>`).join("")}</optgroup>`).join("");
};
const STATUS_TEXT = { aktiv: "aktiv", beitragsfrei: "beitragsfrei", gekuendigt: "gekündigt", beendet: "beendet",
  unklar: "unklar", unbestaetigt: "unbestätigt" };
const ZAHLWEISEN = ["monatlich", "vierteljährlich", "halbjährlich", "jährlich", "einmalig"];
// Einschätzung „seit wann keine Zahlung mehr“ (zahlungen.py): Beschriftung und Farbe; ohne Eintrag ohne Beschriftung
const ZAHLUNG_MARKE = { laeuft: ["Läuft", "z-gut"], ausgeblieben: ["Zahlung fehlt", "z-warn"],
  vermutlich_beendet: ["Vermutlich beendet", "z-warn"], nicht_gefunden: ["Keine Zahlung gefunden", "z-info"],
  weiter_bezahlt: ["Noch bezahlt", "z-warn"] };
const ZAHLUNG_PROBLEM = ["ausgeblieben", "vermutlich_beendet", "nicht_gefunden", "weiter_bezahlt"];
const TABS = [
  ["uebersicht", "Übersicht", "mdi:view-dashboard-outline"], ["vertraege", "Verträge", "mdi:file-document-multiple-outline"],
  ["pruefung", "Prüfung", "mdi:clipboard-check-outline"], ["diagramme", "Diagramme", "mdi:chart-bar"],
  ["fristen", "Fristen", "mdi:calendar-clock"], ["steuern", "Steuern", "mdi:bank-transfer"],
  ["freistellung", "Freistellungsaufträge", "mdi:cash-check"],
  ["vermoegen", "Vermögen & Krypto", "mdi:piggy-bank-outline"], ["dokumente", "Dokumente", "mdi:folder-open-outline"],
  ["wissen", "Wissen", "mdi:lightbulb-on-outline"],
];

const fmtEur = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
const fmtEur0 = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const fmtZahl = (x, n = 2) => new Intl.NumberFormat("de-DE", { maximumFractionDigits: n }).format(x);
const eur = (x) => (x === null || x === undefined || Number.isNaN(x) ? "–" : fmtEur.format(x));
const eur0 = (x) => (x === null || x === undefined || Number.isNaN(x) ? "–" : fmtEur0.format(x));
const datum = (iso) => {
  if (!iso) return "–";
  const s = String(iso).slice(0, 10);
  return s.length === 10 ? `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}` : s;
};
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
/* Groß ansehen, zoomen und drucken in der gemeinsamen Ansicht des peBs Assistenten (ab dessen 1.122.0; gleich in allen
   peBs-Karten): Merkmal für einen Link, Knopf oder ein Bild, den Tipp fängt der Assistent ab. Ohne ihn bleibt ein Link ein
   gewöhnlicher Link. pebsPaperless: Merkmal für einen Link nach Paperless. */
const pebsAnsehen = (o) => ` data-pebs-ansehen="${esc(JSON.stringify(o))}"`;
/* Liste drucken (ab peBs Assistent 1.124.0, gleich in allen peBs-Karten mit einer Druck-Liste): Seiten in der gemeinsamen
   Ansicht, gleich mit den Druckangaben – geht auch in der App. Ohne den Assistenten false: dann das Browserfenster. */
const pebsListe = (hass, o) => {
  const pa = window.pebsAssistent;
  if (typeof pa?.liste !== "function" || !pa.da(hass)) return false;
  pa.liste(hass, o);
  return true;
};
const pebsPaperless = (link, titel) => {
  const m = /\/documents\/(\d+)\/(?:details|preview)/.exec(link || "");
  return m ? pebsAnsehen({ paperless_id: Number(m[1]), titel: titel || `Paperless #${m[1]}`, link }) : "";
};
// Was du früher zur selben Sache geantwortet hast (lernen.py)
const wissenHtml = (x) => (x?.wissen?.satz ? `<p class="pebs-wissen"><ha-icon icon="mdi:school-outline"></ha-icon><span>${esc(x.wissen.satz)}</span></p>` : "");
// Kurzform eines Dokumentschlüssels für den Link (base64url, wie vertraege.datei_id)
const b64url = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const LINK_GUELTIG_S = 6 * 3600; // signierte Links auf Dateien aus Synology Drive
// Dateiname am Ende des Links (nur unbedenkliche Zeichen) – damit heißt ein Download wie die Datei; die Integration
// liest nur die Kurzform davor
const UMLAUTE = { ä: "ae", ö: "oe", ü: "ue", Ä: "Ae", Ö: "Oe", Ü: "Ue", ß: "ss" };
const sicherName = (k) => (String(k).split("/").pop() || "").replace(/[äöüÄÖÜß]/g, (c) => UMLAUTE[c]).normalize("NFKD")
  .replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._]+/, "").slice(-120) || "datei";
// Versionen „x.y.z“ vergleichen (> 0: a ist neuer als b)
const versionVergleich = (a, b) => {
  const x = String(a).split(".").map(Number); const y = String(b).split(".").map(Number);
  for (let i = 0; i < 3; i += 1) { const d = (x[i] || 0) - (y[i] || 0); if (d) return d; }
  return 0;
};
// Zeitpunkt als „heute 19:33“, „morgen 07:00“, „gestern 18:02“ oder „09.12.2026 07:00“
const zeitText = (iso) => {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  const uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const tag = (versatz) => { const t = new Date(); t.setDate(t.getDate() + versatz); return t.toDateString(); };
  if (d.toDateString() === tag(0)) return `heute ${uhr}`;
  if (d.toDateString() === tag(1)) return `morgen ${uhr}`;
  if (d.toDateString() === tag(-1)) return `gestern ${uhr}`;
  return `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })} ${uhr}`;
};
const mehrzeilig = (s) => esc(s).replace(/\n/g, "<br>");
// Zeitpunkt fest als „07.12.2026 21:06“ (für Texte, die später gelesen werden – „heute“ stimmt dann nicht mehr)
const datumUhr = (iso) => {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return "";
  return `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })} ${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}`;
};
const kuerzen = (t, n) => { const x = String(t || "").trim(); return x.length <= n ? x : `${x.slice(0, n - 1).trimEnd()}…`; };
// Innerhalb von Home Assistant zu einem Pfad wechseln (wie navigate() im Frontend)
const navigieren = (pfad) => {
  if (!pfad) return;
  if (/^https?:/i.test(pfad)) { window.location.assign(pfad); return; }
  window.history.pushState(null, "", pfad);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
};
const RF_PLATZHALTER = {
  befund: "z. B. „Prüf in den Kontoauszügen, ob beide Verträge noch abgebucht werden.“",
  vertrag: "z. B. „Bis wann kann ich kündigen, und was steht in der Police zur Selbstbeteiligung?“",
  allgemein: "z. B. „Welche Verträge laufen doppelt oder können weg – und bis wann müsste ich kündigen?“",
  thema: "z. B. „Bei welcher Bank wurde dieses Jahr Steuer einbehalten, und wie verteile ich die 2.000 € am besten?“",
  "thema:dokumente": "z. B. „Welche Unterlagen fehlen noch, und auf welche Schreiben muss ich antworten?“",
  "thema:wissen": "z. B. „Wie unterscheiden sich Tagesgeld und Geldmarktfonds bei der Einlagensicherung?“",
  dokument: "z. B. „Was steht in diesem Schreiben, und muss ich etwas tun – bis wann?“",
  wissen: "z. B. „Was bedeutet das für unsere Verträge und Konten?“",
  frist: "z. B. „Lohnt sich die Kündigung zu diesem Termin, und was muss ich bis dahin tun?“",
  "thema:fristen": "z. B. „Welche Fristen der nächsten drei Monate sind wirklich wichtig – und was ist jeweils zu tun?“",
  steuer: "z. B. „Was genau trage ich hier ein, und welche Belege brauche ich dafür?“",
  "thema:steuern": "z. B. „Was ist für die Steuererklärung noch offen – und was davon bringt am meisten?“",
};
// Themen für Rückfragen und der Tab, in dem sie stehen
// Tab der Einträge mit eigener „Frage an Claude“ (für die orange Zahl, ab 1.32.0)
const RF_EINTRAG_TAB = { dokument: "dokumente", wissen: "wissen", frist: "fristen", steuer: "steuern" };
const RF_THEMEN = { freistellung: ["Freistellungsaufträge", "freistellung"], dokumente: ["Dokumente", "dokumente"], wissen: ["Wissen", "wissen"], fristen: ["Fristen", "fristen"], steuern: ["Steuern", "steuern"] };
// Fristen: Art wie in der Legende; als Aufgabe wird das Datum zur Frist der Aufgabe (bis dahin erledigen) bzw. zum
// Termin (ab dann möglich oder wirksam: neuer Beitrag, Ablauf, Krypto steuerfrei)
const FRIST_ART = { kuendigung: "Kündigungsfrist", sonderkuendigung: "Sonderkündigung", beitrag: "neuer Beitrag", ablauf: "Ablauf", steuer: "Steuer", krypto: "Krypto steuerfrei" };
const FRIST_ALS_TERMIN = ["beitrag", "ablauf", "krypto"];
// Freistellungsaufträge: Ampel und Prüfpunkte
const FSA_STATUS = {
  handeln: { text: "Handlungsbedarf", icon: "mdi:alert-circle", farbe: "#dc3c3d" },
  pruefen: { text: "bitte prüfen", icon: "mdi:alert", farbe: "#f18a59" },
  info: { text: "Hinweis", icon: "mdi:information-outline", farbe: "#8a8a8a" },
  ok: { text: "passt", icon: "mdi:check-circle", farbe: "#0aac23" },
};
const FSA_REGEL = /^(fsa_|steuer_fsa)/;
const prozent = (x) => `${fmtZahl(x, 1)} %`;
const tageBis = (iso) => Math.round((new Date(String(iso).slice(0, 10)) - new Date(new Date().toISOString().slice(0, 10))) / 86400000);
// Dokumentarten in Texten („laut Nachtrag vom …“)
const ART_TEXT = { police: "Versicherungsschein", nachtrag: "Nachtrag", anpassung: "Beitragsanpassung", beitragsrechnung: "Beitragsrechnung",
  angebot: "Antrag", uebersicht: "Übersicht des Versicherers", renteninfo: "Standmitteilung", kuendigung: "Kündigung", kontoauszug: "Kontoauszug" };
// Namen vergleichen (ohne Groß-/Kleinschreibung und Satzzeichen)
const nameNorm = (s) => String(s || "").toLowerCase().replace(/[^a-zäöüß ]/g, " ").split(/\s+/).filter(Boolean).join(" ");
// Alter in vollen Jahren heute („1985-02-01“ → 41 im Dezember 2026)
const alterAm = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!m) return null;
  const h = new Date();
  const [j, mo, t] = [Number(m[1]), Number(m[2]), Number(m[3])];
  return h.getFullYear() - j - ((h.getMonth() + 1 < mo || (h.getMonth() + 1 === mo && h.getDate() < t)) ? 1 : 0);
};

// ------------------------------------------------------------------ Position halten (gleich in allen peBs-Karten)
// Was man antippt, bleibt beim Neuzeichnen der Karte genau an seiner Stelle auf dem Bildschirm – auch wenn sie kurz
// nachlädt (solange hält die Karte ihre Höhe). Verschwindet es (z. B. ein erledigter Eintrag), rückt das Nächste an
// seine Stelle. Zeichnet die Karte ohne Tippen neu (neue Daten), bleibt stehen, was oben im Bild ist. Rollt man selbst
// (Wischen, Mausrad, Tasten), tippt man außerhalb der Karte oder ändert sich die Größe des Bildes (Tastatur auf dem
// Handy), hält der Baustein nichts mehr fest; Elemente in einem Fenster über der Seite hält er nie. Von selbst rollt
// eine Karte nie mehr ganz nach oben: PebsPosition.zeigen(el) bringt Aufgeklapptes nur so weit ins Bild, dass sein
// Anfang zu sehen ist ({ ganz: true }: das ganze Element, wenn es passt); nur Sprünge aus einer anderen Karte dürfen
// mit { oben: true } an den oberen Rand. Erkannt werden Elemente am Merkmal (data-…, id, name, for, href; sonst Tag und
// Klassen) und ihrer Nummer darunter – so übersteht der Halt das Neuzeichnen (innerHTML).
// „Weitere zeigen“ (Attribut data-pebs-weiter am Knopf, bei Umschaltern nur im zugeklappten Zustand): gehalten wird,
// was über dem Knopf steht, nicht der Knopf oder das Nächste – neue Zeilen wachsen nach unten, die Ansicht bleibt stehen.
// Einbinden: PebsPosition.anbinden(this.shadowRoot) direkt nach attachShadow; mehrfaches Anbinden schadet nicht.
class PebsPosition {
  static anbinden(wurzel) {
    if (!wurzel || typeof MutationObserver === "undefined" || typeof wurzel.addEventListener !== "function") return null;
    let p = PebsPosition.gebunden.get(wurzel);
    if (!p) {
      try {
        p = new PebsPosition(wurzel);
      } catch (_e) {
        return null; // Tests ohne echtes DOM: ohne Halt
      }
      PebsPosition.gebunden.set(wurzel, p);
    }
    return p;
  }

  // Element ins Bild bringen, ohne zu springen: nur wenn sein Anfang nicht zu sehen ist, und nur so weit wie nötig.
  static zeigen(el, { oben = false, ganz = false, glatt = true } = {}) {
    if (!el?.isConnected || typeof el.getBoundingClientRect !== "function") return;
    for (const w of [el.shadowRoot, el.getRootNode?.()]) {
      const p = w && PebsPosition.gebunden.get(w);
      if (!p) continue;
      p.loslassen(); // die Karte will selbst dorthin – nichts mehr festhalten …
      p.frei = Date.now() + 1200; // … auch nicht beim gleich folgenden Neuzeichnen
    }
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return;
    const kopf = PebsPosition.kopf(el);
    const hoehe = window.innerHeight || document.documentElement.clientHeight || 0;
    let dy = 0;
    if (oben || r.top < kopf) dy = r.top - kopf - 8;
    else {
      // so viel vom Anfang soll zu sehen sein: ein Drittel des Bildes – mit ganz das ganze Element, wenn es passt
      const passt = ganz && r.height <= hoehe - kopf - 16;
      const anfang = passt ? r.height : Math.min(r.height, Math.max(80, (hoehe - kopf) * 0.33));
      if (r.top + anfang > hoehe) dy = Math.min(r.top + anfang - hoehe + 8, r.top - kopf - 8);
    }
    if (Math.abs(dy) >= 1) PebsPosition.rollen(el, dy, glatt);
  }

  // Unterkante der Kopfleiste von Home Assistant (Titel und Tabs) – darunter beginnt das Sichtbare
  static kopf(start) {
    let n = start;
    for (let i = 0; i < 40 && n; i += 1) {
      const host = n.getRootNode?.()?.host;
      if (!host) break;
      if (host.localName === "hui-root") {
        const r = host.shadowRoot?.querySelector(".header")?.getBoundingClientRect();
        if (r) return r.height > 0 ? Math.max(0, r.bottom) : 0;
        break;
      }
      n = host;
    }
    try {
      const h = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-height"));
      return Number.isFinite(h) && h > 0 ? h : 56;
    } catch (_e) {
      return 56;
    }
  }

  // Der Bereich, in dem die Karte rollt (in Home Assistant meist die ganze Seite)
  static rollbar(start) {
    for (let n = start; n;) {
      n = n.assignedSlot || n.parentElement || n.parentNode?.host || null;
      if (!n || n === document.body || n === document.documentElement) break;
      let oy = "";
      try {
        oy = getComputedStyle(n).overflowY;
      } catch (_e) {
        oy = "";
      }
      if (["auto", "scroll", "overlay"].includes(oy) && n.scrollHeight > n.clientHeight + 1) return n;
    }
    return document.scrollingElement || document.documentElement;
  }

  // Rollen; gibt den Bereich zurück und wie weit er sich (sofort) bewegt hat
  static rollen(start, dy, glatt = false) {
    const s = PebsPosition.rollbar(start);
    const vorher = s.scrollTop;
    let ruhig = false;
    try {
      ruhig = matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch (_e) {
      ruhig = false;
    }
    try {
      s.scrollBy({ top: dy, behavior: glatt && !ruhig ? "smooth" : "instant" });
    } catch (_e) {
      s.scrollTop += dy;
    }
    return { s, bewegt: s.scrollTop - vorher };
  }

  // Merkmal eines Elements, das das Neuzeichnen übersteht (leer: keins)
  static merkmal(el) {
    if (!el || el.nodeType !== 1 || !el.attributes) return "";
    const teile = [];
    for (const a of el.attributes) {
      const stark = (a.name.startsWith("data-") && !a.name.startsWith("data-pebs")) ||
        ["id", "name", "for", "href"].includes(a.name);
      if (stark && a.value.length <= 300) teile.push(`[${a.name}="${window.CSS.escape(a.value)}"]`);
    }
    if (teile.length) return el.localName + teile.join("");
    const klassen = [...(el.classList || [])].filter((k) => !/^(auf|zu|offen|aktiv|an|aus|busy|laeuft|neu|gewaehlt|markiert)$/.test(k));
    return klassen.length ? el.localName + klassen.map((k) => `.${window.CSS.escape(k)}`).join("") : "";
  }

  static global() {
    if (PebsPosition.angemeldet) return;
    PebsPosition.angemeldet = true;
    const nutzer = () => {
      const t = Date.now();
      for (const p of PebsPosition.alle) {
        if (!p.wurzel.host?.isConnected) PebsPosition.alle.delete(p); // kommt beim nächsten Tippen wieder dazu
        p.bewegt = t;
        p.loslassen();
      }
    };
    let startY = null;
    window.addEventListener("wheel", nutzer, { passive: true, capture: true });
    window.addEventListener("touchstart", (ev) => { startY = ev.touches?.[0]?.clientY ?? null; }, { passive: true, capture: true });
    window.addEventListener("touchmove", (ev) => {
      const y = ev.touches?.[0]?.clientY;
      if (startY === null || y === undefined || Math.abs(y - startY) > 10) nutzer(); // kleines Zittern beim Tippen zählt nicht
    }, { passive: true, capture: true });
    window.addEventListener("keydown", (ev) => {
      const t = ev.composedPath?.()[0];
      if (t && (t.isContentEditable || ["input", "textarea", "select"].includes(t.localName))) return;
      if (["PageDown", "PageUp", "ArrowDown", "ArrowUp", "Home", "End", " "].includes(ev.key)) nutzer();
    }, true);
    // Ein Tipp außerhalb einer Karte (auch auf die Bildlaufleiste) beendet ihren Halt
    window.addEventListener("pointerdown", (ev) => {
      const pfad = ev.composedPath?.() || [];
      for (const p of PebsPosition.alle) if (!pfad.includes(p.wurzel)) p.loslassen();
    }, { passive: true, capture: true });
    // Tastatur auf dem Handy, Drehen, anderes Fenster: das Bild ändert sich – der Browser rollt dann selbst
    window.addEventListener("resize", nutzer, { passive: true });
    window.visualViewport?.addEventListener("resize", nutzer, { passive: true });
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.halt = null; // nach dem Tippen: { kette, seit, ende, max, hoehe }
    this.oben = null; // ohne Tippen: was oben im Bild ist
    this.bewegt = 0;
    this.gerollt = 0;
    this.min = null;
    this.box = null;
    this.uhr = null;
    this.bild = 0;
    this.frei = 0; // bis dahin hält der Baustein nichts fest (die Karte rollt selbst, zeigen)
    const merken = (ev) => this.tippen(ev);
    wurzel.addEventListener("pointerdown", merken, true);
    wurzel.addEventListener("click", merken, true);
    wurzel.addEventListener("change", merken, true);
    wurzel.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") merken(ev); }, true);
    PebsPosition.global();
    this.zeichnenAbfangen();
    this.beob = new MutationObserver(() => this.neu());
    this.beob.observe(wurzel, { childList: true, subtree: true });
  }

  // Zeichnet die Karte alles neu (wurzel.innerHTML = …), ist die neue ha-card einen Moment lang leer. Der Browser
  // rollte dann ganz nach oben. Deshalb vorher die Höhe festhalten; neu() gibt sie wieder frei.
  zeichnenAbfangen() {
    const art = typeof ShadowRoot === "undefined" ? null : Object.getOwnPropertyDescriptor(ShadowRoot.prototype, "innerHTML")
      || Object.getOwnPropertyDescriptor(window.Element?.prototype || {}, "innerHTML");
    if (!art?.set || !(this.wurzel instanceof ShadowRoot)) return;
    const p = this;
    Object.defineProperty(this.wurzel, "innerHTML", {
      configurable: true,
      get() { return art.get.call(this); },
      set(html) {
        const host = this.host;
        if (!p.min && host?.isConnected && host.style) {
          const h = host.getBoundingClientRect().height;
          if (h && PebsPosition.rollbar(host).scrollTop >= 1) {
            p.min = { alt: host.style.minHeight };
            host.style.minHeight = `${Math.round(h)}px`;
          }
        }
        art.set.call(this, html);
      },
    });
  }

  // Die neue ha-card, solange sie ihren Inhalt noch nicht zeigt (Lit zeichnet erst im nächsten Schritt)
  unfertig() {
    const k = this.wurzel.querySelector("ha-card");
    return k?.shadowRoot && !k.shadowRoot.querySelector("slot") ? k : null;
  }

  tippen(ev) {
    const jetzt = Date.now();
    if (ev.type !== "pointerdown" && this.halt && jetzt - this.halt.seit < 800) return; // schon gemerkt
    const host = this.wurzel.host;
    if (!host?.isConnected) return;
    const pfad = ev.composedPath?.() || [];
    const ziel = pfad.find((n) => n?.nodeType === 1 && n.getRootNode?.() === this.wurzel);
    const kette = [];
    for (let el = ziel; el && kette.length < 8; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) kette.push(k);
    }
    // Eindeutige Merkmale (data-…, id) zuerst: Klassen allein treffen nach dem Aufklappen leicht die nächste Zeile
    kette.sort((a, b) => b.sel.includes("[") - a.sel.includes("["));
    const oben = this.obenFinden();
    if (oben) kette.push(oben); // zur Not: was oben im Bild ist
    const weiter = pfad.find((n) => n?.nodeType === 1 && n.hasAttribute?.("data-pebs-weiter"));
    const fest = weiter ? this.darueber(weiter) : null;
    if (fest) kette.splice(0, kette.length, fest);
    if (!kette.length) return;
    PebsPosition.alle.add(this);
    this.anschliessen();
    this.mindestEnde();
    this.halt = { kette, seit: jetzt, ende: jetzt + PebsPosition.FENSTER, max: jetzt + PebsPosition.MAX,
      hoehe: host.getBoundingClientRect().height || 0 };
    this.wecker();
  }

  // Was über einem Knopf „Weitere zeigen“ steht (am Knopf hochsteigen, bis davor etwas mit Merkmal kommt)
  darueber(knopf) {
    for (let n = knopf; n && n.getRootNode?.() === this.wurzel; n = n.parentElement) {
      const oben = n.getBoundingClientRect().top;
      for (let v = n.previousElementSibling; v; v = v.previousElementSibling) {
        const k = v.getBoundingClientRect().bottom <= oben + 1 ? this.eintrag(v) : null;
        if (k) return { ...k, danach: null, davor: null };
      }
    }
    return null;
  }

  eintrag(el) {
    const sel = PebsPosition.merkmal(el);
    if (!sel) return null;
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return null;
    return { sel, nr: this.nummer(el, sel), top: r.top, danach: this.nachbar(el, "nextElementSibling"),
      davor: this.nachbar(el, "previousElementSibling") };
  }

  nachbar(el, richtung) {
    let n = el[richtung];
    for (let i = 0; n && i < 6; i += 1, n = n[richtung]) {
      const sel = PebsPosition.merkmal(n);
      const r = n.getBoundingClientRect();
      if (sel && (r.height || r.width)) return { sel, nr: this.nummer(n, sel), top: r.top };
    }
    return null;
  }

  nummer(el, sel) {
    try {
      return Math.max(0, [...this.wurzel.querySelectorAll(sel)].indexOf(el));
    } catch (_e) {
      return 0;
    }
  }

  finden(sel, nr) {
    try {
      return this.wurzel.querySelectorAll(sel)[nr] || null;
    } catch (_e) {
      return null;
    }
  }

  // Nach dem Neuzeichnen (MutationObserver – noch vor dem nächsten Bild)
  neu(versuch = 0) {
    const jetzt = Date.now();
    if (this.halt && jetzt > this.halt.ende) this.loslassen(false);
    const host = this.wurzel.host;
    if (!host?.isConnected) {
      this.mindestEnde();
      return;
    }
    const karte = versuch < 5 ? this.unfertig() : null;
    if (karte) { // erst messen, wenn die ha-card fertig ist – noch vor dem nächsten Bild, notfalls im nächsten
      const weiter = () => this.neu(versuch + 1);
      if (versuch < 4) Promise.resolve(karte.updateComplete).then(weiter, weiter);
      else requestAnimationFrame(weiter);
      return;
    }
    PebsPosition.alle.add(this);
    this.anschliessen(); // ab jetzt merkt sich der Baustein beim Rollen, was oben im Bild ist
    if (jetzt < this.frei) {
      // die Karte rollt gerade selbst (zeigen) – nichts festhalten
    } else if (this.halt) {
      this.halt.ende = Math.min(this.halt.max, Math.max(this.halt.ende, jetzt + PebsPosition.NACHLAUF));
      this.mindestHalten(); // erst die Höhe halten, dann messen – sonst rollt der Browser schon nach oben
      if (this.halten(this.halt.kette, true)) this.mindestEnde();
      this.wecker();
    } else if (this.oben && jetzt - this.bewegt > 400 && jetzt - this.gerollt > 200) {
      this.halten([this.oben], false); // nicht, während die Seite noch rollt (Schwung nach dem Wischen)
    }
    if (!this.halt) this.mindestEnde();
    this.oben = this.obenFinden();
  }

  halten(kette, tipp) {
    for (const k of kette) {
      let el = this.finden(k.sel, k.nr);
      let soll = k.top;
      if (!el && k.danach) el = this.finden(k.danach.sel, k.danach.nr); // das Nächste rückt an die Stelle
      if (!el && k.davor) {
        el = this.finden(k.davor.sel, k.davor.nr);
        soll = k.davor.top;
      }
      if (!el) continue;
      const r = el.getBoundingClientRect();
      if (!r.height && !r.width) continue;
      const dy = r.top - soll;
      if (Math.abs(dy) < 1) return true;
      const { s, bewegt } = PebsPosition.rollen(this.wurzel.host, dy, false);
      if (Math.abs(bewegt) >= 1 && Math.abs(el.getBoundingClientRect().top - r.top) < 0.5) {
        // bleibt beim Rollen stehen (z. B. in einem Fenster über der Seite): zurück, das Nächste versuchen
        try {
          s.scrollBy({ top: -bewegt, behavior: "instant" });
        } catch (_e) {
          s.scrollTop -= bewegt;
        }
        continue;
      }
      return true;
    }
    return !tipp;
  }

  // Was oben im Bild ist (nur wenn die Karte oben aus dem Bild ragt)
  obenFinden() {
    const host = this.wurzel.host;
    if (!host?.isConnected || typeof this.wurzel.elementFromPoint !== "function") return null;
    const kopf = PebsPosition.kopf(host);
    const h = host.getBoundingClientRect();
    if (h.top >= kopf || h.bottom <= kopf + 20) return null;
    const x = Math.min(Math.max(h.left + h.width / 2, 1), (window.innerWidth || 1) - 1);
    let el = this.wurzel.elementFromPoint(x, kopf + 12);
    for (; el && el.getRootNode?.() === this.wurzel; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) return k;
    }
    return null;
  }

  anschliessen() {
    const s = PebsPosition.rollbar(this.wurzel.host);
    if (s === this.box) return;
    const auf = s === document.scrollingElement || s === document.documentElement ? window : s;
    if (this.box) (this.box === document.scrollingElement || this.box === document.documentElement ? window : this.box)
      .removeEventListener("scroll", this.beimRollen);
    this.beimRollen = this.beimRollen || (() => {
      this.gerollt = Date.now();
      if (this.bild) return;
      this.bild = requestAnimationFrame(() => {
        this.bild = 0;
        if (!this.halt) this.oben = this.obenFinden();
      });
    });
    auf.addEventListener("scroll", this.beimRollen, { passive: true });
    this.box = s;
  }

  mindestHalten() {
    const host = this.wurzel.host;
    if (this.min || !host?.style || !this.halt?.hoehe) return;
    this.min = { alt: host.style.minHeight };
    host.style.minHeight = `${Math.round(this.halt.hoehe)}px`;
  }

  mindestEnde() {
    const host = this.wurzel.host;
    if (!this.min) return;
    if (host?.style) host.style.minHeight = this.min.alt;
    this.min = null;
  }

  wecker() {
    clearTimeout(this.uhr);
    const h = this.halt;
    if (!h) return;
    this.uhr = setTimeout(() => {
      if (this.halt === h && Date.now() >= h.ende) this.loslassen();
      else if (this.halt === h) this.wecker();
    }, Math.max(50, h.ende - Date.now() + 20));
  }

  loslassen(freigeben = true) {
    this.halt = null;
    clearTimeout(this.uhr);
    if (freigeben) this.mindestEnde();
  }
}
PebsPosition.gebunden = new WeakMap();
PebsPosition.alle = new Set();
PebsPosition.angemeldet = false;
PebsPosition.FENSTER = 2500; // so lange nach dem Tippen hält der Baustein fest …
PebsPosition.NACHLAUF = 1500; // … und nach jedem Neuzeichnen noch so lange (die Antwort des Diensts kommt später) …
PebsPosition.MAX = 10000; // … höchstens aber so lange

// ------------------------------------------------------------------ Rückmeldung beim Speichern (gleich in allen peBs-Karten)
// Der gedrückte Knopf blinkt „Wird gespeichert …“, danach steht dort „✓ Gespeichert“ oder „✗ Nicht gespeichert“ mit dem
// Grund darunter. Der Zustand hängt am Merkmal des Knopfs (Aktion, Formular, Kennung, Beschriftung) und übersteht so
// das Neuzeichnen der Karte. arbeit() meldet: false = nicht gespeichert, Text = nicht gespeichert mit Grund,
// Fehler werfen = nicht gespeichert mit Fehlertext, null = abgebrochen bzw. Rückfrage (keine Anzeige),
// alles andere = gespeichert.
class PebsSpeichern {
  constructor(wurzel) {
    this.wurzel = wurzel;
    this.stand = null;
    this.geaendert = new Set();
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsSpeichern.STIL);
      wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
    } catch (e) {
      /* ohne eigenen Stil: nur der Text am Knopf wechselt */
    }
    this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
  }

  static merkmal(knopf) {
    const attr = (el) => [...el.attributes]
      .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name))
      .map((a) => `${a.name}=${a.value}`).join(",");
    const teile = [`${knopf.tagName}[${attr(knopf)}]`];
    const form = knopf.closest("form");
    if (form) {
      teile.push(`form[${attr(form)}]`);
      form.querySelectorAll('input[type="hidden"]').forEach((i) => teile.push(`${i.name}=${i.value}`));
    }
    for (let el = knopf.parentElement; el; el = el.parentElement) {
      const d = el.dataset || {};
      if (el !== form && (d.id || d.key || d.uid)) {
        teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
        break;
      }
    }
    teile.push(knopf._pebsSp ? knopf._pebsSp.text : (knopf.textContent || "").trim());
    return teile.join("|");
  }

  // arbeit ausführen und den Stand am Knopf zeigen; texte: {laeuft, ok, fehler} ersetzt die Standardtexte
  async speichern(knopf, arbeit, texte = {}) {
    if (!knopf || !knopf.isConnected) return arbeit();
    const merkmal = PebsSpeichern.merkmal(knopf);
    if (this.stand && this.stand.merkmal === merkmal && this.stand.phase === "laeuft") return undefined; // läuft schon
    this.beenden();
    const s = {
      merkmal, phase: "laeuft", grund: "",
      texte: { laeuft: "Wird gespeichert …", ok: "✓ Gespeichert", fehler: "✗ Nicht gespeichert", ...texte },
    };
    this.stand = s;
    this.anwenden();
    const beginn = Date.now();
    let ergebnis;
    let grund = "";
    try {
      ergebnis = await arbeit();
    } catch (e) {
      ergebnis = false;
      grund = String(e?.message || e || "");
    }
    if (ergebnis === null && !grund) {
      if (this.stand === s) this.beenden();
      return null;
    }
    if (typeof ergebnis === "string") grund = ergebnis;
    const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
    const rest = 450 - (Date.now() - beginn); // „Wird gespeichert …“ kurz sichtbar lassen
    if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
    if (this.stand !== s) return ergebnis;
    s.phase = ok ? "ok" : "fehler";
    s.grund = ok ? "" : grund;
    this.anwenden();
    clearTimeout(this.uhr);
    this.uhr = setTimeout(() => {
      if (this.stand === s) this.beenden();
    }, ok ? 2500 : 6000);
    return ergebnis;
  }

  anwenden() {
    const s = this.stand;
    if (!s || !this.wurzel) return;
    this.beobachter?.disconnect();
    try {
      for (const k of this.wurzel.querySelectorAll("button")) {
        const merk = k._pebsSp ? k._pebsSp.merkmal : PebsSpeichern.merkmal(k);
        if (merk === s.merkmal) this.zeigen(k, s);
      }
    } finally {
      this.beobachter?.observe(this.wurzel, { childList: true, subtree: true });
    }
  }

  zeigen(k, s) {
    if (!k._pebsSp) {
      k._pebsSp = { merkmal: s.merkmal, html: k.innerHTML, text: (k.textContent || "").trim(), phase: "" };
      this.geaendert.add(k);
    }
    if (k._pebsSp.phase === s.phase) return;
    k._pebsSp.phase = s.phase;
    k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
    k.classList.add(`pebs-sp-${s.phase}`);
    k.textContent = s.texte[s.phase];
    if (s.phase === "laeuft") k.setAttribute("aria-busy", "true");
    else k.removeAttribute("aria-busy");
    // Liegt der Knopf nach dem Neuzeichnen in einem zugeklappten Bereich, steht der Stand an dessen Überschrift
    let zu = null;
    for (let el = k.parentElement; el && el !== this.wurzel; el = el.parentElement) {
      if (el.tagName === "DETAILS" && !el.open) zu = el;
    }
    const ueberschrift = zu && zu.querySelector(":scope > summary");
    k._pebsSpMarke?.remove();
    k._pebsSpMarke = null;
    if (ueberschrift) {
      const m = document.createElement("span");
      m.className = `pebs-sp-marke pebs-sp-${s.phase}`;
      m.textContent = s.texte[s.phase];
      ueberschrift.appendChild(m);
      k._pebsSpMarke = m;
    }
    k._pebsSpGrund?.remove();
    if (s.phase === "fehler" && s.grund) {
      const g = document.createElement("span");
      g.className = "pebs-sp-grund";
      g.setAttribute("role", "alert");
      g.textContent = s.grund;
      if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
      else k.insertAdjacentElement("afterend", g);
      k._pebsSpGrund = g;
    }
  }

  beenden() {
    clearTimeout(this.uhr);
    this.stand = null;
    this.beobachter?.disconnect();
    for (const k of this.geaendert) {
      k._pebsSpGrund?.remove();
      k._pebsSpMarke?.remove();
      if (k.isConnected && k._pebsSp) {
        k.innerHTML = k._pebsSp.html;
        k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
        k.removeAttribute("aria-busy");
      }
      delete k._pebsSp;
      delete k._pebsSpGrund;
      delete k._pebsSpMarke;
    }
    this.geaendert.clear();
  }
}
PebsSpeichern.STIL = `
  .pebs-sp-laeuft { pointer-events:none; cursor:progress; animation:pebs-sp-blinken .9s ease-in-out infinite; }
  .pebs-sp-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
  .pebs-sp-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important; }
  .pebs-sp-marke { display:inline-block; margin-left:8px; padding:1px 8px; border-radius:10px; font-size:.78rem; font-weight:600; vertical-align:middle; }
  .pebs-sp-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
  @keyframes pebs-sp-blinken { 50% { opacity:.35; } }
  @media (prefers-reduced-motion: reduce) { .pebs-sp-laeuft { animation:none; opacity:.6; } }
`;

// ------------------------------------------------------------------ Animierter Aktualisieren-Knopf (gleich in allen peBs-Karten)
// Knöpfe, die Daten neu holen, tragen data-pebs-ak. Gedrückt dreht sich das ⟳, ein Lichtstreifen läuft über den Knopf und
// dort steht „Wird aktualisiert …“; danach steht kurz „Aktualisiert“ mit ✓ (grün) oder „Nicht aktualisiert“ (rot, Grund
// darunter). Läuft eine Aktualisierung im Hintergrund (Zeitplan, anderes Gerät), setzt die Karte data-pebs-ak="laeuft" –
// dann dreht sich der Knopf ebenso (ohne ✓ am Ende). Der Zustand hängt am Merkmal des Knopfs (Aktion,
// Kennung, Beschriftung) und übersteht das Neuzeichnen der Karte; die Drehung läuft dabei ohne Sprung weiter. Eigene
// Texte: data-pebs-ak-text="Wird eingelesen …|Eingelesen|Nicht eingelesen" am Knopf oder optionen beim Drücken.
// Einbinden: PebsAktualisieren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
// Drücken: PebsAktualisieren.anbinden(wurzel).aktualisieren(knopf, arbeit, optionen). arbeit() meldet: false = nicht
// aktualisiert, Text = nicht aktualisiert mit Grund, Fehler werfen = nicht aktualisiert mit Fehlertext, null = abgebrochen
// (keine Anzeige), alles andere = aktualisiert. optionen: { laeuft, ok, fehler } ersetzt die Texte; warten (ms, Standard
// 15 s): so lange weiterdrehen, wie die Karte den Knopf danach noch als laufend zeigt.
class PebsAktualisieren {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let a = PebsAktualisieren.gebunden.get(wurzel);
    if (!a) {
      a = new PebsAktualisieren(wurzel);
      PebsAktualisieren.gebunden.set(wurzel, a);
    }
    return a;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.staende = new Map(); // Merkmal → { phase, beginn, texte, grund }
    this.extern = new Map(); // Merkmal → Beginn einer Aktualisierung, die die Karte als laufend zeigt
    this.geaendert = new Set();
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsAktualisieren.STIL);
      wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
    } catch (e) {
      /* ohne eigenen Stil: nur Symbol und Text wechseln */
    }
    this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
    this.anwenden();
  }

  static merkmal(knopf) {
    if (knopf._pebsAk) return knopf._pebsAk.merkmal;
    const attr = (el) => [...el.attributes]
      .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name) && !a.name.startsWith("data-pebs-"))
      .map((a) => `${a.name}=${a.value}`).join(",");
    const teile = [`${knopf.tagName}[${attr(knopf)}]`];
    for (let el = knopf.parentElement; el; el = el.parentElement) {
      const d = el.dataset || {};
      if (d.id || d.key || d.uid) {
        teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
        break;
      }
    }
    teile.push((knopf.textContent || "").trim());
    return teile.join("|");
  }

  static texte(knopf, s) {
    const [laeuft, ok, fehler] = String(knopf.getAttribute("data-pebs-ak-text") || "").split("|");
    const eigen = Object.fromEntries(Object.entries({ laeuft, ok, fehler }).filter(([, t]) => t));
    return { ...PebsAktualisieren.TEXTE, ...eigen, ...(s ? s.texte : {}) };
  }

  // Zeigt die Karte den Knopf (nach dem Neuzeichnen) als laufend?
  laeuftExtern(merkmal) {
    if (typeof this.wurzel.querySelectorAll !== "function") return false;
    return [...this.wurzel.querySelectorAll('[data-pebs-ak="laeuft"]')].some((k) => PebsAktualisieren.merkmal(k) === merkmal);
  }

  // arbeit ausführen und den Stand am Knopf zeigen
  async aktualisieren(knopf, arbeit, optionen = {}) {
    if (!knopf || !knopf.isConnected) return arbeit();
    if (!knopf.hasAttribute("data-pebs-ak")) knopf.setAttribute("data-pebs-ak", "");
    const merkmal = PebsAktualisieren.merkmal(knopf);
    const alt = this.staende.get(merkmal);
    if (alt && alt.phase === "laeuft") return undefined; // läuft schon
    clearTimeout(alt?.uhr);
    const { warten = 15000, ...texte } = optionen || {};
    const s = { merkmal, phase: "laeuft", beginn: this.extern.get(merkmal) ?? Date.now(), grund: "", texte };
    this.staende.set(merkmal, s);
    this.anwenden();
    const start = Date.now();
    let ergebnis;
    let grund = "";
    try {
      ergebnis = await arbeit();
    } catch (e) {
      ergebnis = false;
      grund = String(e?.message || e || "");
    }
    if (ergebnis === null && !grund) {
      if (this.staende.get(merkmal) === s) this.loesen(merkmal);
      return null;
    }
    if (typeof ergebnis === "string") grund = ergebnis;
    const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
    const rest = 1000 - (Date.now() - start); // mindestens eine Umdrehung – man sieht, dass der Druck ankam
    if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
    // Zeigt die Karte noch „läuft“ (Arbeit im Hintergrund), weiterdrehen, bis sie fertig meldet
    const bis = Date.now() + warten;
    while (ok && this.staende.get(merkmal) === s && Date.now() < bis && this.laeuftExtern(merkmal)) {
      await new Promise((fertig) => setTimeout(fertig, 250));
    }
    if (this.staende.get(merkmal) !== s) return ergebnis;
    this.extern.delete(merkmal); // das ✓ kommt von hier, nicht noch einmal vom Ende im Hintergrund
    s.phase = ok ? "ok" : "fehler";
    s.grund = ok ? "" : grund;
    this.anwenden();
    s.uhr = setTimeout(() => {
      if (this.staende.get(merkmal) === s) this.loesen(merkmal);
    }, ok ? 2200 : 6000);
    return ergebnis;
  }

  loesen(merkmal) {
    clearTimeout(this.staende.get(merkmal)?.uhr);
    this.staende.delete(merkmal);
    this.anwenden();
  }

  anwenden() {
    if (!this.wurzel || typeof this.wurzel.querySelectorAll !== "function") return;
    this.beobachter?.disconnect();
    try {
      const jetzt = Date.now();
      const knoepfe = [...this.wurzel.querySelectorAll("[data-pebs-ak]")];
      const gesehen = new Map(); // Merkmal → läuft laut Karte
      for (const k of knoepfe) {
        const m = PebsAktualisieren.merkmal(k);
        gesehen.set(m, gesehen.get(m) || k.getAttribute("data-pebs-ak") === "laeuft");
      }
      // Lauf im Hintergrund zu Ende (oder Knopf nicht mehr zu sehen): einfach wieder normal – das ✓ gibt es nur nach dem Drücken
      for (const m of this.extern.keys()) {
        if (!gesehen.get(m)) this.extern.delete(m);
      }
      for (const [m, laeuft] of gesehen) {
        if (laeuft && !this.extern.has(m)) this.extern.set(m, this.staende.get(m)?.beginn ?? jetzt);
      }
      for (const k of this.geaendert) {
        if (!k.isConnected) {
          k._pebsAkGrund?.remove();
          this.geaendert.delete(k);
        }
      }
      for (const k of knoepfe) {
        const m = PebsAktualisieren.merkmal(k);
        const s = this.staende.get(m);
        const phase = s ? s.phase : this.extern.has(m) ? "laeuft" : "";
        this.zeigen(k, phase, s, s?.beginn ?? this.extern.get(m) ?? jetzt);
      }
    } finally {
      this.beobachter?.observe(this.wurzel, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-pebs-ak"] });
    }
  }

  zeigen(k, phase, s, beginn) {
    if (!phase) {
      if (k._pebsAk) this.zuruecksetzen(k);
      return;
    }
    const grund = phase === "fehler" && s ? s.grund : "";
    if (!k._pebsAk) {
      k._pebsAk = {
        merkmal: PebsAktualisieren.merkmal(k), html: k.innerHTML, phase: "", grund: "",
        titel: k.getAttribute("title"), aria: k.getAttribute("aria-label"),
      };
      this.geaendert.add(k);
    }
    if (k._pebsAk.phase === phase && k._pebsAk.grund === grund) return;
    if (phase === "laeuft" && k._pebsAk.phase !== "laeuft") {
      k.style.setProperty("--pebs-ak-phase", `-${(Date.now() - beginn) % 1000}ms`); // Drehung ohne Sprung fortsetzen
    }
    k._pebsAk.phase = phase;
    k._pebsAk.grund = grund;
    const texte = PebsAktualisieren.texte(k, s);
    const vorlage = document.createElement("template");
    vorlage.innerHTML = k._pebsAk.html;
    const inhalt = vorlage.content;
    const symbol = { laeuft: "mdi:refresh", ok: "mdi:check", fehler: "mdi:alert-circle-outline" }[phase];
    let ikon = inhalt.querySelector("ha-icon");
    if (!ikon) {
      ikon = document.createElement("ha-icon");
      const anderes = inhalt.querySelector("ha-svg-icon, svg");
      if (anderes) anderes.replaceWith(ikon);
      else inhalt.prepend(ikon);
    }
    ikon.setAttribute("icon", symbol);
    ikon.classList.add("pebs-ak-ikon");
    // Beschriftung: der erste Text außerhalb des Symbols bekommt den neuen Text (Leerzeichen davor und danach bleiben),
    // weitere Texte werden leer
    let beschriftet = false;
    const gang = document.createTreeWalker(inhalt, NodeFilter.SHOW_TEXT);
    for (let t = gang.nextNode(); t; t = gang.nextNode()) {
      if (ikon.contains(t) || !t.nodeValue.trim()) continue;
      const [, vor, , nach] = t.nodeValue.match(/^(\s*)([\s\S]*?)(\s*)$/);
      t.nodeValue = beschriftet ? "" : vor + texte[phase] + nach;
      beschriftet = true;
    }
    k.replaceChildren(inhalt);
    k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler");
    k.classList.add(`pebs-ak-${phase}`);
    k.classList.toggle("pebs-ak-rund", !beschriftet);
    if (phase === "laeuft") k.setAttribute("aria-busy", "true");
    else k.removeAttribute("aria-busy");
    const titel = grund ? `${texte[phase]}: ${grund}` : texte[phase];
    k.setAttribute("title", titel);
    if (!beschriftet) k.setAttribute("aria-label", titel);
    k._pebsAkGrund?.remove();
    k._pebsAkGrund = null;
    if (grund && beschriftet) {
      const g = document.createElement("span");
      g.className = "pebs-ak-grund";
      g.setAttribute("role", "alert");
      g.textContent = grund;
      if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
      else k.insertAdjacentElement("afterend", g);
      k._pebsAkGrund = g;
    }
  }

  zuruecksetzen(k) {
    const a = k._pebsAk;
    k._pebsAkGrund?.remove();
    k.innerHTML = a.html;
    k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler", "pebs-ak-rund");
    k.removeAttribute("aria-busy");
    k.style.removeProperty("--pebs-ak-phase");
    if (a.titel === null) k.removeAttribute("title");
    else k.setAttribute("title", a.titel);
    if (a.aria === null) k.removeAttribute("aria-label");
    else k.setAttribute("aria-label", a.aria);
    delete k._pebsAk;
    delete k._pebsAkGrund;
    this.geaendert.delete(k);
  }
}
PebsAktualisieren.gebunden = new WeakMap();
PebsAktualisieren.TEXTE = { laeuft: "Wird aktualisiert …", ok: "Aktualisiert", fehler: "Nicht aktualisiert" };
PebsAktualisieren.STIL = `
  [data-pebs-ak] { transition:transform .12s ease, background-color .25s ease, border-color .25s ease, color .25s ease; }
  [data-pebs-ak]:active { transform:scale(.94); }
  [data-pebs-ak] ha-icon { display:inline-flex; transition:transform .45s ease; }
  @media (hover: hover) {
    [data-pebs-ak]:not(.pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler, :disabled):hover ha-icon { transform:rotate(180deg); }
  }
  .pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler { position:relative; overflow:hidden; opacity:1 !important; }
  .pebs-ak-laeuft { pointer-events:none; cursor:progress; }
  .pebs-ak-laeuft .pebs-ak-ikon { animation:pebs-ak-drehen 1s linear infinite; animation-delay:var(--pebs-ak-phase, 0ms); }
  .pebs-ak-laeuft:not(.pebs-ak-rund)::after {
    content:""; position:absolute; inset:0; border-radius:inherit; pointer-events:none;
    background:linear-gradient(105deg, transparent 30%, rgba(255,255,255,.5) 50%, transparent 70%) no-repeat;
    background:linear-gradient(105deg, transparent 30%, color-mix(in srgb, currentColor 40%, transparent) 50%, transparent 70%) no-repeat;
    background-size:250% 100%; animation:pebs-ak-streifen 1.4s ease-in-out infinite;
  }
  .pebs-ak-laeuft.pebs-ak-rund { color:var(--primary-color, #03a9f4) !important; animation:pebs-ak-puls 1.2s ease-out infinite; }
  .pebs-ak-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
  .pebs-ak-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important;
    animation:pebs-ak-wackeln .45s ease-in-out; }
  .pebs-ak-ok .pebs-ak-ikon { animation:pebs-ak-hupf .5s cubic-bezier(.3, 1.6, .5, 1) both; }
  .pebs-ak-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
  @keyframes pebs-ak-drehen { to { transform:rotate(360deg); } }
  @keyframes pebs-ak-streifen { from { background-position:130% 0; } to { background-position:-30% 0; } }
  @keyframes pebs-ak-puls {
    from { box-shadow:0 0 0 0 rgba(3, 169, 244, .45); box-shadow:0 0 0 0 color-mix(in srgb, var(--primary-color, #03a9f4) 45%, transparent); }
    to { box-shadow:0 0 0 10px rgba(3, 169, 244, 0); box-shadow:0 0 0 10px color-mix(in srgb, var(--primary-color, #03a9f4) 0%, transparent); }
  }
  @keyframes pebs-ak-hupf { from { transform:scale(.2) rotate(-120deg); opacity:0; } to { transform:none; opacity:1; } }
  @keyframes pebs-ak-wackeln { 20%, 60% { transform:translateX(-3px); } 40%, 80% { transform:translateX(3px); } }
  @media (prefers-reduced-motion: reduce) {
    .pebs-ak-laeuft .pebs-ak-ikon { animation-duration:2.5s; }
    .pebs-ak-laeuft::after, .pebs-ak-laeuft.pebs-ak-rund, .pebs-ak-ok .pebs-ak-ikon, .pebs-ak-fehler { animation:none; }
  }
`;

// ------------------------------------------------------------------ Zeile „Zuletzt aktualisiert“ (gleich in allen peBs-Karten)
// Steht neben jedem Aktualisieren-Knopf: immer mit Datum und Uhrzeit, z. B. „Zuletzt aktualisiert: 27.12.2026, 17:13 Uhr“.
// zeit: ISO-Text, Millisekunden oder leer (dann „noch nie“). Reiner Text ohne HTML.
const pebsStand = (zeit) => {
  const d = new Date(typeof zeit === "string" ? zeit.trim().replace(/^(\d{4}-\d{2}-\d{2}) (?=\d)/, "$1T") : zeit || NaN);
  if (Number.isNaN(d.getTime())) return "Zuletzt aktualisiert: noch nie";
  const z = (n) => String(n).padStart(2, "0");
  return `Zuletzt aktualisiert: ${z(d.getDate())}.${z(d.getMonth() + 1)}.${d.getFullYear()}, ${z(d.getHours())}:${z(d.getMinutes())} Uhr`;
};
// ------------------------------------------------------------------ Ende „Animierter Aktualisieren-Knopf“

// ------------------------------------------------------------------ Auswahllisten von A bis Z (gleich in allen peBs-Karten)
// Regel des Nutzers (30.12.2026): Auswahllisten sind alphabetisch von A bis Z sortiert – deutsch, Groß/klein egal, Umlaute
// beim Grundbuchstaben, Zahlen nach ihrem Wert. Sortiert werden alle <datalist> (Vorschläge beim Tippen) und jedes
// <select> mit dem Attribut data-pebs-az. Oben bleiben Einträge mit leerem Wert („alle“, „automatisch“, „bitte wählen“),
// unten Einträge zum Neuanlegen (Wert beginnt mit „+“ oder „__“, oder ist „-“). Die Auswahl bleibt erhalten. Kein
// data-pebs-az bekommen Listen mit eigener Reihenfolge: Zeiträume, Jahre, Sortierung, Zustand, Einheiten, Stufen.
// Eine <datalist> mit eigener Reihenfolge bekommt data-pebs-az="aus".
// Einbinden: PebsAz.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsAz {
  static vergleich(a, b) {
    return String(a ?? "").localeCompare(String(b ?? ""), "de", { sensitivity: "base", numeric: true });
  }

  static ordnen(wurzel) {
    for (const liste of wurzel.querySelectorAll("select[data-pebs-az], datalist")) {
      if (liste.getAttribute("data-pebs-az") === "aus") continue;
      const wahl = liste.tagName === "SELECT";
      const vorher = wahl ? liste.value : null;
      let bewegt = false;
      for (const eltern of [liste, ...liste.querySelectorAll("optgroup")]) {
        const alt = [...eltern.children].filter((o) => o.tagName === "OPTION");
        if (alt.length < 2) continue;
        const neu = alt.map((o, i) => {
          const wert = o.hasAttribute("value") ? o.getAttribute("value") : o.textContent.trim();
          const rang = !wahl ? 1 : wert === "" ? 0 : /^(\+|__)|^-$/.test(wert) ? 2 : 1;
          return { o, i, rang, text: (wahl ? o.textContent : wert || o.textContent).trim() };
        }).sort((a, b) => a.rang - b.rang || (a.rang === 1 ? PebsAz.vergleich(a.text, b.text) : 0) || a.i - b.i).map((x) => x.o);
        if (neu.every((o, i) => o === alt[i])) continue;
        const platz = alt.map((o) => { const p = document.createComment(""); eltern.replaceChild(p, o); return p; });
        platz.forEach((p, i) => eltern.replaceChild(neu[i], p));
        bewegt = true;
      }
      if (bewegt && wahl && liste.value !== vorher) liste.value = vorher;
    }
  }

  static anbinden(wurzel) {
    if (!wurzel || PebsAz.gebunden.has(wurzel) || typeof MutationObserver === "undefined") return;
    PebsAz.gebunden.add(wurzel);
    const beobachter = new MutationObserver(() => lauf());
    const lauf = () => {
      beobachter.disconnect(); // das eigene Umsortieren nicht wieder beobachten
      try { PebsAz.ordnen(wurzel); } catch (_e) { /* eine Liste, die sich nicht sortieren lässt, bleibt, wie sie ist */ }
      beobachter.observe(wurzel, { childList: true, subtree: true });
    };
    lauf();
  }
}
PebsAz.gebunden = new WeakSet();
// ------------------------------------------------------------------ Ende „Auswahllisten von A bis Z“

// ------------------------------------------------------------------ Auf- und Zuklappen (gleich in allen peBs-Karten)
// Jeder aufklappbare Bereich (<details>) zeigt rechts in seiner Überschrift einen Doppelpfeil als Markierung: nach unten =
// lässt sich aufklappen, nach oben = ist offen. Die ganze Zeile der Überschrift reagiert auf Tipp und Klick, ein Tipp auf
// eine offene Überschrift klappt den Bereich wieder zu. Ist ein Bereich offen, steht an seinem Ende die Zeile „Zuklappen“
// mit Doppelpfeil nach oben – auch sie reagiert auf ganzer Breite. Danach rollt die Überschrift wieder ins Bild, falls sie
// nach oben hinausgeschoben war. Am Aufbau der Karte ändert sich nichts: Pfeil und Zeile unten sind reine Gestaltung
// (::after), der Tipp auf die Zeile unten wird an der Wurzel abgefangen; die Karte erfährt das Zuklappen wie gewohnt über
// „toggle“. Ausnehmen: <details data-pebs-klapp="aus"> (z. B. Menüs, die nur wie ein Aufklapp-Bereich gebaut sind).
// Bereiche mit eigenem Verfahren (die Karte merkt sich selbst, was offen ist, und zeichnet neu; ab 02.01.2027): In die Zeile
// oben kommt ${PebsKlappen.kopf(offen)} – Doppelpfeil rechts, mit kopf(offen, true) steht davor „aufklappen“ bzw.
// „zuklappen“, mit kopf(offen, false, true) sitzt der Pfeil oben (der aufgeklappte Inhalt steckt in derselben Zeile). Ans
// Ende des offenen Bereichs kommt ${PebsKlappen.fuss(`data-aktion="…"`)} mit genau den data-Angaben der Zeile oben: eine
// Zeile über die ganze Breite, die dasselbe auslöst; danach rollt die Zeile oben wieder ins Bild. Ein kleiner Knopf oder Link,
// der darunter etwas aufklappt, bekommt ${PebsKlappen.kopfKlein(offen)}: kleiner Doppelpfeil hinter dem Text.
// Einbinden: PebsKlappen.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsKlappen {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let k = PebsKlappen.gebunden.get(wurzel);
    if (!k) {
      k = new PebsKlappen(wurzel);
      PebsKlappen.gebunden.set(wurzel, k);
    }
    return k;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsKlappen.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      return; // ältere Browser oder Tests ohne echtes DOM: ohne Pfeil und ohne Zeile unten
    }
    if (typeof wurzel.addEventListener !== "function") return;
    wurzel.addEventListener("click", (e) => this.klick(e));
    wurzel.addEventListener("click", (e) => this.fussKlick(e), true);
    wurzel.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || (e.key !== "Enter" && e.key !== " ") || !e.target?.classList?.contains("pebs-klapp-fuss")) return;
      e.preventDefault();
      e.target.click();
    });
  }

  // Angaben für die Zeile oben eines Bereichs mit eigenem Verfahren
  static kopf(auf, wort = false, innen = false) {
    return ` data-pebs-kopf="${auf ? "auf" : "zu"}"${wort ? " data-pebs-wort" : ""}${innen ? " data-pebs-innen" : ""}`;
  }

  // kleiner Doppelpfeil hinter einem Knopf oder Link, der darunter etwas aufklappt
  static kopfKlein(auf) {
    return ` data-pebs-auf="${auf ? "auf" : "zu"}"`;
  }

  // Zeile „Zuklappen“ unten; angaben = dieselben data-Angaben wie in der Zeile oben
  static fuss(angaben, text = "Zuklappen") {
    return `<div class="pebs-klapp-fuss" role="button" tabindex="0" ${angaben}>${text}</div>`;
  }

  // Tipp auf „Zuklappen“ unten: Die Karte klappt selbst zu (gleiche data-Angaben) – hier rollt nur die Zeile oben ins Bild
  fussKlick(e) {
    const f = e.target?.closest?.(".pebs-klapp-fuss");
    if (!f || typeof requestAnimationFrame !== "function") return;
    const daten = [...f.attributes].filter((a) => a.name.startsWith("data-") && !/^data-pebs-(kopf|auf|wort|innen|weiter)$/.test(a.name));
    if (!daten.length) return;
    const passt = (el) => daten.every((a) => el.getAttribute(a.name) === a.value);
    const wahl = daten.map((a) => `[${a.name}]`).join("");
    const zeigen = (rest) => {
      const kopf = [...this.wurzel.querySelectorAll(`[data-pebs-kopf]${wahl}, [data-pebs-auf]${wahl}`)].find(passt);
      if (kopf && (kopf.getAttribute("data-pebs-kopf") || kopf.getAttribute("data-pebs-auf")) === "zu") {
        if (typeof PebsPosition !== "undefined" && PebsPosition.zeigen) return PebsPosition.zeigen(kopf);
        const r = kopf.getBoundingClientRect();
        const hoehe = window.innerHeight || document.documentElement.clientHeight;
        if (r.top < 64 || r.top > hoehe - 40) kopf.scrollIntoView({ block: "center", behavior: "auto" });
      } else if (rest) setTimeout(() => zeigen(rest - 1), 120);
    };
    requestAnimationFrame(() => requestAnimationFrame(() => zeigen(5)));
  }

  // Ein Klick, der den Bereich selbst trifft (nicht seinen Inhalt), und zwar in der Zeile ganz unten
  klick(e) {
    const d = e.target;
    if (!d || d.localName !== "details" || !d.open || d.getAttribute("data-pebs-klapp") === "aus") return;
    if (!PebsKlappen.inZeileUnten(d, e.clientY)) return;
    e.preventDefault();
    d.open = false;
    const kopf = d.querySelector(":scope > summary") || d;
    const zeigen = () => {
      const r = kopf.getBoundingClientRect();
      const hoehe = window.innerHeight || document.documentElement.clientHeight;
      if (r.top < 64 || r.bottom > hoehe) kopf.scrollIntoView({ block: "center", behavior: "auto" });
    };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(zeigen);
    else zeigen();
  }

  static inZeileUnten(d, y) {
    const r = d.getBoundingClientRect();
    let hoehe = 40, rand = 0;
    try {
      const zeile = getComputedStyle(d, "::after"), eigen = getComputedStyle(d);
      const px = (v) => parseFloat(v) || 0;
      hoehe = (px(zeile.height) || 20) + px(zeile.paddingTop) + px(zeile.paddingBottom) + px(zeile.borderTopWidth);
      rand = px(eigen.paddingBottom) + px(eigen.borderBottomWidth);
    } catch (e) {
      /* dann mit den üblichen Maßen */
    }
    return y >= r.bottom - rand - hoehe - 1 && y <= r.bottom;
  }

  static pfeil(pfad) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#8a8a8a" d="${pfad}"/></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  }

  static stil() {
    const K = `details:not([data-pebs-klapp="aus"])`;
    const runter = PebsKlappen.pfeil("M16.59,5.59L18,7L12,13L6,7L7.41,5.59L12,10.17L16.59,5.59M16.59,11.59L18,13L12,19L6,13L7.41,11.59L12,16.17L16.59,11.59Z");
    const hoch = PebsKlappen.pfeil("M7.41,18.41L6,17L12,11L18,17L16.59,18.41L12,13.83L7.41,18.41M7.41,12.41L6,11L12,5L18,11L16.59,12.41L12,7.83L7.41,12.41Z");
    return `
      ${K} > summary { cursor: pointer; list-style: none; position: relative; box-sizing: border-box; padding-right: 30px;
        min-height: 28px; -webkit-tap-highlight-color: transparent; }
      ${K} > summary::-webkit-details-marker { display: none; }
      ${K} > summary::marker { content: ""; }
      ${K} > summary::after { content: ""; position: absolute; right: 4px; top: 50%; width: 22px; height: 22px;
        margin: -11px 0 0; padding: 0; border: 0; transform: none; background: ${runter} center / 22px 22px no-repeat; }
      ${K}[open] > summary::after { background-image: ${hoch}; }
      ${K}[open]::after { content: "Zuklappen"; display: block; box-sizing: content-box; height: 20px; line-height: 20px;
        margin: 8px 0 0; padding: 10px 30px 10px 4px; border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.3));
        color: var(--secondary-text-color, #727272); font-size: 13px; font-weight: 400; text-align: left; cursor: pointer;
        background: ${hoch} right 4px center / 22px 22px no-repeat; -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf] { position: relative; box-sizing: border-box; cursor: pointer; padding-right: 34px !important;
        -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf][data-pebs-innen] { padding-right: 0 !important; }
      [data-pebs-kopf]::after { content: ""; position: absolute; right: 6px; top: 50%; width: 22px; height: 22px; margin: -11px 0 0;
        padding: 0; border: 0; transform: none; background: #8a8a8a; pointer-events: none;
        -webkit-mask: ${runter} center / 22px 22px no-repeat; mask: ${runter} center / 22px 22px no-repeat; }
      [data-pebs-kopf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      [data-pebs-kopf][data-pebs-innen]::after { top: 10px; margin: 0; }
      [data-pebs-kopf][data-pebs-wort] { padding-right: 112px !important; }
      [data-pebs-kopf][data-pebs-wort]::before { content: "aufklappen"; position: absolute; right: 31px; top: 50%; height: 20px;
        margin: -10px 0 0; line-height: 20px; font-size: 12px; font-weight: 600; color: var(--primary-color, #03a9f4);
        white-space: nowrap; pointer-events: none; }
      [data-pebs-kopf="auf"][data-pebs-wort]::before { content: "zuklappen"; }
      [data-pebs-kopf][data-pebs-wort]::after { background: var(--primary-color, #03a9f4); }
      [data-pebs-auf]::after { content: ""; display: inline-block; flex: none; width: 16px; height: 16px; margin: 0 -2px 0 4px; padding: 0;
        border: 0; vertical-align: -3px; background: currentColor; -webkit-mask: ${runter} center / 16px 16px no-repeat;
        mask: ${runter} center / 16px 16px no-repeat; }
      [data-pebs-auf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      :is(.kpi, .kachel)[data-pebs-auf] { position: relative; }
      :is(.kpi, .kachel)[data-pebs-auf]::after { position: absolute; top: 7px; right: 8px; margin: 0; background: #8a8a8a; }
      .pebs-klapp-fuss { display: block; box-sizing: border-box; width: 100%; margin: 8px 0 2px; padding: 8px 34px 8px 10px;
        min-height: 36px; line-height: 20px; border: 0; border-radius: 8px; font-size: 13px; font-weight: 600; text-align: left;
        color: var(--secondary-text-color, #727272); cursor: pointer; user-select: none; -webkit-user-select: none;
        background: ${hoch} right 6px center / 22px 22px no-repeat rgba(127, 127, 127, 0.14);
        -webkit-tap-highlight-color: transparent; }
      @media (max-width: 480px) {
        [data-pebs-kopf][data-pebs-wort] { padding-right: 34px !important; }
        [data-pebs-kopf][data-pebs-wort]::before { display: none; }
      }
    `;
  }
}
PebsKlappen.gebunden = new WeakMap();
// ------------------------------------------------------------------ Ende „Auf- und Zuklappen“

// ------------------------------------------------------------------ An Ort und Stelle aufklappen (gleich in allen peBs-Karten)
// Was früher in einen anderen Reiter oder eine andere Karte sprang, öffnet sich direkt unter der angetippten Stelle (Regel vom
// 02.01.2027: „so wenig wie möglich rumspringen“, springen darf nur der Weg in den Persönlichen Berater). Ein zweiter Tipp oder
// „Zuklappen“ unten schließt wieder. Karte:
// - PebsEinblenden.fuer(this) gibt die Instanz der Karte; im Konstruktor einmal .orte = "…" setzen (Selektoren, hinter deren
//   nächstem Vorfahren des Auslösers der Bereich stehen soll) und .aktionen = (el) => true/false (wer bekommt den Doppelpfeil).
// - Beim Antippen: .umschalten(el, () => html, laden) – html wird bei jedem Zeichnen neu geholt; laden (freiwillig, async) läuft
//   einmal beim Öffnen, danach wird gezeichnet.
// - Nach jedem Zeichnen der Karte, vor dem Anbinden der Klicks: .zeichnen(). Beim Wechsel des Reiters: .leeren().
// Der Auslöser wird an seinen data-Angaben und seiner Nummer unter gleichen wiedererkannt, in Bereichen mit dem äußeren.
class PebsEinblenden {
  static fuer(karte) {
    let e = PebsEinblenden.alle.get(karte);
    if (!e) {
      e = new PebsEinblenden(karte);
      PebsEinblenden.alle.set(karte, e);
    }
    return e;
  }

  constructor(karte) {
    this.karte = karte;
    this.offen = new Map();
    this.nr = 0;
    this.orte = ".knoepfe, .links, .chips, li, .klein, p";
    this.aktionen = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(`.pebs-ein { margin: 6px 0 10px; padding: 8px 10px; border: 2px solid var(--primary-color, #03a9f4); border-radius: 10px;
          background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); cursor: default; grid-column: 1 / -1; min-width: 0;
          box-sizing: border-box; text-align: left; }
        .pebs-ein .pebs-ein { border-width: 1px; } tr.pebs-ein-zeile > td { padding: 0 !important; }`);
      const w = karte.shadowRoot;
      w.adoptedStyleSheets = [...(w.adoptedStyleSheets || []), blatt];
    } catch (e) {
      /* ohne eigenen Stil (Tests ohne echtes DOM) */
    }
  }

  static daten(el) {
    return [...el.attributes].filter((a) => a.name.startsWith("data-") && !a.name.startsWith("data-pebs")).map((a) => [a.name, a.value]);
  }

  static merkmal(el) {
    return PebsEinblenden.daten(el).map((x) => x.join("=")).join("\n");
  }

  gleiche(innen, merkmal) {
    const w = innen || this.karte.shadowRoot;
    return [...w.querySelectorAll("[data-aktion], [data-a]")].filter((x) => !x.classList.contains("pebs-klapp-fuss") && (x.closest(".pebs-ein") || null) === (innen || null) && PebsEinblenden.merkmal(x) === merkmal);
  }

  neuZeichnen() {
    const k = this.karte;
    const f = k._darstellen || k._render || k._zeichnen;
    if (f) f.call(k);
  }

  zu(nr) {
    const weg = new Set([nr]);
    for (const [k, e] of this.offen) if (weg.has(e.innen)) weg.add(k);
    weg.forEach((k) => this.offen.delete(k));
  }

  leeren() {
    this.offen.clear();
  }

  umschalten(el, inhalt, laden = null) {
    const innen = el.closest(".pebs-ein");
    const in_ = innen ? Number(innen.getAttribute("data-pebs-ein")) : 0;
    if (innen && el.classList.contains("pebs-klapp-fuss")) {
      this.zu(in_);
      this.neuZeichnen();
      return;
    }
    const merkmal = PebsEinblenden.merkmal(el);
    const n = Math.max(0, this.gleiche(innen, merkmal).indexOf(el));
    const da = [...this.offen].find(([, e]) => e.innen === in_ && e.merkmal === merkmal && e.n === n);
    if (da) {
      this.zu(da[0]);
      this.neuZeichnen();
      return;
    }
    this.nr += 1;
    const nr = this.nr;
    this.offen.set(nr, { innen: in_, merkmal, n, inhalt, daten: PebsEinblenden.daten(el) });
    this.neuZeichnen();
    if (typeof PebsPosition !== "undefined") PebsPosition.zeigen(this.karte.shadowRoot.querySelector(`.pebs-ein[data-pebs-ein="${nr}"]`));
    if (laden) Promise.resolve(laden()).then(() => { if (this.offen.has(nr)) this.neuZeichnen(); });
  }

  zeichnen() {
    const w = this.karte.shadowRoot;
    if (!w || typeof w.querySelectorAll !== "function") return;
    w.querySelectorAll(".pebs-ein, tr.pebs-ein-zeile").forEach((x) => x.remove());
    this.marken(w);
    for (const [nr, e] of this.offen) {
      const innen = e.innen ? w.querySelector(`.pebs-ein[data-pebs-ein="${e.innen}"]`) : null;
      if (e.innen && !innen) continue;
      const el = this.gleiche(innen, e.merkmal)[e.n];
      if (!el) continue;
      for (const a of ["data-pebs-kopf", "data-pebs-auf"]) if (el.hasAttribute(a)) el.setAttribute(a, "auf");
      el.setAttribute("aria-expanded", "true");
      let html = "";
      try {
        html = e.inhalt();
      } catch (x) {
        html = `<div>Nicht darstellbar: ${String(x.message || x).replace(/[<&]/g, "")}</div>`;
      }
      const angaben = e.daten.map(([a, v]) => `${a}="${String(v).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;")}"`).join(" ");
      const ruhig = e.daten.some(([a]) => a === "data-a") ? "data-a" : "data-aktion"; // Tipp auf den Inhalt löst außen nichts aus
      const kasten = `<div class="pebs-ein" data-pebs-ein="${nr}" ${ruhig}="nichts">${html}${PebsKlappen.fuss(angaben)}</div>`;
      const zeile = el.closest("tr");
      if (zeile) zeile.insertAdjacentHTML("afterend", `<tr class="pebs-ein-zeile"><td colspan="${zeile.children.length}">${kasten}</td></tr>`);
      else (el.hasAttribute("data-pebs-kopf") ? el : el.closest(this.orte) || el).insertAdjacentHTML("afterend", kasten);
      this.marken(w.querySelector(`.pebs-ein[data-pebs-ein="${nr}"]`));
    }
  }

  marken(ort) {
    if (!this.aktionen || !ort) return;
    for (const el of ort.querySelectorAll("[data-aktion], [data-a]")) {
      if (el.classList.contains("pebs-klapp-fuss") || el.hasAttribute("data-pebs-kopf") || el.hasAttribute("data-pebs-auf") || !this.aktionen(el)) continue;
      el.setAttribute("data-pebs-auf", "zu");
      el.setAttribute("aria-expanded", "false");
    }
  }
}
PebsEinblenden.alle = new WeakMap();
// ------------------------------------------------------------------ Ende „An Ort und Stelle aufklappen“

// ------------------------------------------------------------------ Fragezeichen und Zahnrad (gleich in allen peBs-Karten)
// Über der Karte steht rechts außen eine schmale Zeile mit zwei Zeichen: Fragezeichen = Erklärungen (grün umrandet),
// Zahnrad = Einstellungen (blau umrandet). Nur die Zeichen öffnen (nicht die Zeile, kein Pfeil nach unten); der Bereich
// geht direkt darunter auf und schiebt die Karte nach unten. Oben und unten hat er je eine Zeile in der Rahmenfarbe mit
// Pfeil nach oben, die auf ganzer Breite schließt. Die Erklärungen sind nach Abschnitten gegliedert (Balken über die
// ganze Breite): „Zu den Einstellungen“ (nur solange sie offen sind), „Zum Reiter …“ (nur der gerade offene), „Allgemein“.
// Muster: peBs FRITZ!Box-Infos 1.14.0 (Wünsche des Nutzers vom 30.12.2026); Stand des Bausteins: 30.12.2026.
//
// Einbinden (Karten, die alles neu zeichnen – shadowRoot.innerHTML = …):
//   direkt nach dem Zeichnen, vor dem Anbinden der Klicks:
//     PebsLeiste.zeichnen(this, { hilfe: () => [[titel, html], …], einst: () => html, geaendert: bool, neu: () => this._render() });
//   hilfe  – Abschnitte der Erklärungen; leere fallen weg. Fehlt hilfe, gibt es kein Fragezeichen.
//   einst  – eigene Einstellungen der Karte als HTML (wird in den blauen Bereich gesetzt). Fehlt einst, zeigt die Karte
//            das Zahnrad nur, wenn „peBs Menü-Zahlen“ Schalter für sie hat (es fragt dann pebsEinstellungenPlatz() ab).
//   einstHilfe – Erklärung zu den Einstellungen (HTML), steht bei offenen Einstellungen als erster Abschnitt.
//   geaendert – oranger Punkt am Zahnrad (nicht gespeicherte Änderungen).
//   schonen – true: Erklärungen und Einstellungen nur bei Änderung neu setzen, die Einstellungen nie, während darin
//            getippt wird (für Karten, die nur Teile neu zeichnen und ihre Klicks an der Wurzel abfangen).
//   neu    – zeichnet die Karte neu, wenn ein Bereich auf- oder zugeht. Fehlt neu (Karten, die ihr Gerüst nur einmal bauen),
//            zeichnet nur der Baustein seine Zeile und Bereiche neu.
//   In der Karte außerdem: pebsEinstellungenPlatz() { return PebsLeiste.platz(this); }
// Der Baustein hält seine Zeile und die beiden Bereiche in einem eigenen Knoten und setzt ihn nach jedem Zeichnen wieder
// an den Anfang – so überleben die Schalter von „peBs Menü-Zahlen“ das Neuzeichnen. Offen/zu merkt er sich selbst:
// PebsLeiste.offen(karte, "einst" | "hilfe") und PebsLeiste.oeffnen(karte, name, auf = true, zeichnen = true).
class PebsLeiste {
  static stand(karte) {
    return (karte._pl ||= { hilfe: false, einst: false, mz: 0, knoten: null, opt: {}, gebunden: false });
  }

  static offen(karte, name) { return !!PebsLeiste.stand(karte)[name === "hilfe" ? "hilfe" : "einst"]; }

  static oeffnen(karte, name, auf = true, zeichnen = true) {
    const p = PebsLeiste.stand(karte), n = name === "hilfe" ? "hilfe" : "einst";
    if (p[n] === !!auf) return;
    p[n] = !!auf;
    if (!zeichnen) return;
    if (typeof p.opt.neu === "function") p.opt.neu(); else PebsLeiste.zeichnen(karte, p.opt); // ohne „neu“ zeichnet nur der Baustein neu
  }

  // Für „peBs Menü-Zahlen“ (ab 2.14.0): Platz für seine Schalter, solange die Einstellungen offen sind
  static platz(karte) {
    const p = PebsLeiste.stand(karte), neu = !PebsLeiste.mzDa(p);
    p.mz = Date.now();
    if (neu && p.knoten) PebsLeiste.leiste(karte); // jetzt ist bekannt, dass es Schalter gibt: Zahnrad zeigen
    return p.einst && p.knoten ? p.knoten.querySelector("#pl-mz") : null;
  }

  static mzDa(p) { return Date.now() - p.mz < 20000; }

  static esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  static bauen(karte) {
    const p = PebsLeiste.stand(karte);
    if (p.knoten) return p.knoten;
    const k = p.knoten = document.createElement("div");
    k.id = "pl";
    const zu = (name, icon, text) => `<div id="pl-${name}" class="pl pl-${name}" hidden><button type="button" class="pl-zu" data-pl="${name}-zu" title="${text} schließen"><ha-icon icon="${icon}"></ha-icon><span>${text}</span><i class="pl-version"></i><b>▴</b></button><div id="pl-${name}-inhalt" class="pl-inhalt"></div>${name === "einst" ? `<div id="pl-mz" class="pl-inhalt pl-mz"></div>` : ""}<button type="button" class="pl-zu unten" data-pl="${name}-zu" data-unten="1" title="${text} schließen"><b>▴</b>${text} schließen</button></div>`;
    k.innerHTML = `<style>${PebsLeiste.stil()}</style><div id="pl-leiste"></div>${zu("hilfe", "mdi:help-circle-outline", "Erklärungen")}${zu("einst", "mdi:cog-outline", "Einstellungen")}`;
    return k;
  }

  static binden(karte) {
    const p = PebsLeiste.stand(karte), w = karte.shadowRoot;
    if (p.gebunden || !w || typeof w.addEventListener !== "function") return;
    p.gebunden = true;
    w.addEventListener("click", (ev) => {
      const el = (ev.composedPath?.() || []).find((x) => x?.dataset?.pl);
      if (!el || !p.knoten?.contains(el)) return;
      ev.stopPropagation();
      const a = el.dataset.pl;
      if (a === "hilfe") PebsLeiste.oeffnen(karte, "hilfe", !p.hilfe);
      else if (a === "einst") PebsLeiste.oeffnen(karte, "einst", !p.einst);
      else if (a === "hilfe-zu" || a === "einst-zu") {
        PebsLeiste.oeffnen(karte, a.startsWith("hilfe") ? "hilfe" : "einst", false);
        // unten geschlossen: die Zeile mit den Zeichen wieder ins Bild holen (nur so weit wie nötig)
        if (el.dataset.unten) {
          const z = p.knoten.querySelector("#pl-leiste");
          if (typeof PebsPosition !== "undefined" && PebsPosition.zeigen) PebsPosition.zeigen(z);
        }
      }
    }, true);
  }

  static leiste(karte) {
    const p = PebsLeiste.stand(karte), o = p.opt, ziel = p.knoten.querySelector("#pl-leiste");
    const mitHilfe = typeof o.hilfe === "function", mitEinst = typeof o.einst === "function" || PebsLeiste.mzDa(p);
    if (!mitEinst && p.einst) p.einst = false;
    const html = !mitHilfe && !mitEinst ? "" : `<div class="pl-leiste">${mitHilfe ? `<button type="button" class="pl-knopf pl-k-hilfe${p.hilfe ? " an" : ""}" data-pl="hilfe" aria-expanded="${p.hilfe}" aria-label="Erklärungen" title="Erklärungen zu dem, was gerade offen ist"><ha-icon icon="mdi:help-circle-outline"></ha-icon></button>` : ""}${mitEinst ? `<button type="button" class="pl-knopf pl-k-einst${p.einst ? " an" : ""}" data-pl="einst" aria-expanded="${p.einst}" aria-label="Einstellungen" title="Einstellungen${o.geaendert ? " – nicht gespeicherte Änderungen" : ""}"><ha-icon icon="mdi:cog-outline"></ha-icon>${o.geaendert ? `<span class="pl-punkt">•</span>` : ""}</button>` : ""}</div>`;
    if (p.leisteHtml !== html) { ziel.innerHTML = html; p.leisteHtml = html; }
  }

  static zeichnen(karte, opt = {}) {
    const w = karte.shadowRoot;
    if (!w || typeof document === "undefined" || typeof w.insertBefore !== "function") return; // Tests ohne echtes DOM: ohne Zeile
    const p = PebsLeiste.stand(karte);
    p.opt = opt;
    const k = PebsLeiste.bauen(karte);
    PebsLeiste.binden(karte);
    if (w.firstChild !== k) w.insertBefore(k, w.firstChild);
    // Versionsnummer der Karte rechts in der Kopfzeile beider Bereiche (opt.version), statt unten in den Erklärungen
    k.querySelectorAll(".pl-version").forEach((v) => { const nr = opt.version || karte.pebsVersion; const s = nr ? `Version ${nr}` : ""; if (v.textContent !== s) v.textContent = s; });
    PebsLeiste.leiste(karte);
    const teil = (titel, html) => (html ? `<div class="pl-teil"><div class="pl-titel">${titel}</div>${html}</div>` : "");
    const hilfe = k.querySelector("#pl-hilfe"), einst = k.querySelector("#pl-einst");
    // zuerst die Einstellungen: Ihre Erklärung („Zu den Einstellungen“) kann dabei erst entstehen
    einst.hidden = !p.einst;
    const eigen = p.einst && typeof opt.einst === "function" ? opt.einst() || "" : "";
    const ziel = k.querySelector("#pl-einst-inhalt");
    // schonen: Bereich nur bei Änderung neu setzen und nie, während darin getippt wird (Karten, die nur Teile neu zeichnen)
    const aktiv = w.activeElement, tippt = opt.schonen && aktiv && ziel.contains(aktiv) && /^(INPUT|TEXTAREA|SELECT)$/.test(aktiv.tagName);
    if (!(opt.schonen && (tippt || p.einstHtml === eigen))) { ziel.innerHTML = eigen; p.einstHtml = eigen; }
    ziel.hidden = !eigen;
    const hilfeAuf = p.hilfe && typeof opt.hilfe === "function";
    hilfe.hidden = !hilfeAuf;
    const hilfeHtml = hilfeAuf
      ? (p.einst && opt.einstHilfe ? teil("Zu den Einstellungen", typeof opt.einstHilfe === "function" ? opt.einstHilfe() : opt.einstHilfe) : "")
        + (opt.hilfe() || []).filter(Boolean).map(([t, h]) => teil(t, h)).join("")
      : "";
    // schonen: Aufgeklapptes bleibt offen, solange sich der Text nicht ändert
    if (!(opt.schonen && p.hilfeHtml === hilfeHtml)) { k.querySelector("#pl-hilfe-inhalt").innerHTML = hilfeHtml; p.hilfeHtml = hilfeHtml; }
  }

  static stil() {
    const grund = "var(--card-background-color, var(--ha-card-background, #fff))";
    return `
      #pl { display: block; color: var(--primary-text-color); font-size: 14px; }
      .pl-leiste { display: flex; justify-content: flex-end; align-items: center; gap: 2px; min-height: 32px; padding: 0 8px; }
      .pl-knopf { position: relative; flex: none; display: flex; align-items: center; justify-content: center; width: 40px; height: 32px; padding: 0; border: 0; border-radius: 8px; background: none; color: var(--secondary-text-color); cursor: pointer; --mdc-icon-size: 20px; }
      .pl-knopf:hover, .pl-knopf:focus-visible { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 10%, transparent); outline: none; }
      .pl-knopf.pl-k-einst.an { color: #1976d2; } .pl-knopf.pl-k-hilfe.an { color: var(--success-color, #43a047); }
      .pl-punkt { position: absolute; top: -2px; right: 4px; font-size: 20px; line-height: 1; color: var(--accent-color, #ff9800); }
      .pl { --pl-farbe: #1976d2; --pl-grund: color-mix(in srgb, var(--primary-text-color) 7%, ${grund}); --pl-kopf: color-mix(in srgb, var(--primary-text-color) 28%, ${grund});
        margin: 0 8px 8px; border: 2px solid var(--pl-farbe); border-radius: 12px; overflow: hidden; background: var(--pl-grund); color: var(--primary-text-color); }
      .pl[hidden], .pl-inhalt[hidden] { display: none; }
      .pl-hilfe { --pl-farbe: var(--success-color, #43a047); --pl-grund: color-mix(in srgb, var(--success-color, #43a047) 9%, ${grund}); --pl-kopf: color-mix(in srgb, var(--success-color, #43a047) 46%, ${grund}); }
      .pl-zu { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 26px; margin: 0; padding: 2px 12px; border: 0; border-radius: 0; background: var(--pl-farbe); font: inherit; font-size: 13px; font-weight: 600; color: #fff; cursor: pointer; text-align: left; --mdc-icon-size: 16px; }
      .pl-zu span { flex: 1; min-width: 0; } .pl-zu .pl-version { flex: none; font-style: normal; font-weight: 400; font-size: 12px; opacity: .9; } .pl-zu b { flex: none; font-size: 13px; padding: 0 6px; }
      .pl-zu.unten { justify-content: center; font-weight: 500; } .pl-zu.unten b { padding: 0 6px 0 0; }
      .pl-inhalt { padding: 6px 12px 8px; } .pl-mz:empty { display: none; } .pl-inhalt:not([hidden]) + .pl-mz { border-top: 1px solid var(--divider-color); }
      .pl-titel { margin: 10px -12px 4px; padding: 6px 12px; background: var(--pl-kopf); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--primary-text-color); }
      .pl-hilfe .pl-inhalt { padding-top: 0; } .pl-hilfe .pl-teil:first-child > .pl-titel { margin-top: 0; }
      .pl-einst #pl-einst-inhalt h3, .pl-einst #pl-einst-inhalt h4 { margin: 14px -12px 8px; padding: 6px 12px; background: var(--pl-kopf); font-size: 13.5px; font-weight: 700; display: flex; align-items: center; gap: 6px; }
      .pl-einst #pl-einst-inhalt > :first-child > h4:first-child, .pl-einst #pl-einst-inhalt > h4:first-child { margin-top: -6px; }
      /* Einstellungen, die die Karte bisher als eigenen Kasten (.einst) in sich zeigte: ohne dessen Rahmen */
      #pl .pl-einst .einst { border: 0; border-radius: 0; padding: 0; margin: 0; background: none; }
      /* Einstellungen, die die Karte bisher als Fenster (.dialog) zeigte: hier ohne Kasten, Schatten und feste Breite */
      #pl .pl-einst .dialog { position: static; width: auto; max-width: none; max-height: none; margin: 0; padding: 0; border: 0; border-radius: 0; box-shadow: none; background: none; overflow: visible; transform: none; animation: none; }
      /* … oder als Kasten in der Kopfzeile (.panel.settings mit eigener Überschrift .p-title) */
      #pl .pl-einst .panel { max-width: none; margin: 0; padding: 0; border: 0; border-radius: 0; box-shadow: none; background: none; }
      #pl .pl-einst .panel > .p-title:first-child { display: none; }
      /* Erklärungen als Zeilen – gleich, wie die Karte ihre zugeklappten Erklärungen baut (details.pebs-hilfe, .hilfe, .erkl …) */
      #pl .pl-hilfe details { margin: 0; padding: 0; border: 0; border-radius: 0; background: none; box-shadow: none; }
      #pl .pl-hilfe details + details { border-top: 1px solid color-mix(in srgb, var(--pl-farbe) 18%, transparent); }
      #pl .pl-hilfe details > summary { display: flex; align-items: center; gap: 6px; margin: 0; padding: 8px 0; font-size: 14px; font-weight: 400; color: var(--primary-text-color); cursor: pointer; list-style: none; }
      #pl .pl-hilfe details > summary::-webkit-details-marker { display: none; }
      #pl .pl-hilfe details > summary ha-icon { --mdc-icon-size: 18px; flex: none; color: var(--secondary-text-color); transform: none; }
      #pl .pl-hilfe details > summary .pebs-hilfe-pfeil, #pl .pl-hilfe details > summary .pfeil, #pl .pl-hilfe details > summary ha-icon[icon^="mdi:chevron"] { display: none; }
      #pl .pl-hilfe details > :not(summary) { font-size: 13.5px; line-height: 1.45; color: var(--primary-text-color); }
      #pl .pl-hilfe details ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
      #pl .pl-hilfe details p { margin: 6px 0 0; }
      /* Aufklappbare Zeilen hinterlegt: zugeklappt grau, aufgeklappt oben und unten in der Farbe des Bereichs (hellgrün bzw. hellblau) */
      .pl { --pl-zeile: color-mix(in srgb, var(--primary-text-color) 9%, var(--pl-grund)); --pl-zeile-offen: color-mix(in srgb, var(--pl-farbe) 26%, var(--pl-grund)); }
      #pl .pl details > summary { background-color: var(--pl-zeile); }
      #pl .pl details[open] > summary, #pl .pl details[open]::after { background-color: var(--pl-zeile-offen); }
      #pl .pl details[open]::after { border-top: 0; color: var(--primary-text-color); }
      #pl .pl-hilfe details > summary { margin: 0 -12px; padding: 4px 42px 4px 12px; min-height: 0; }
      #pl .pl-hilfe details > summary::after { right: 12px; }
      #pl .pl-hilfe details[open]::after { margin: 10px -12px 0; padding: 2px 42px 2px 12px; background-position: right 12px center; }
      #pl .pl-einst details[open]::after { padding-top: 2px; padding-bottom: 2px; }
      /* Keine feinen Trennlinien zwischen den Abschnitten der Einstellungen: Die Überschriften-Balken trennen schon */
      #pl .pl-einst #pl-einst-inhalt section { border-top: 0; border-bottom: 0; margin: 0; padding: 0; }
      /* Kein Leerraum vor den Überschriften-Balken: oben direkt unter der Kopfzeile, dazwischen nur 6 px Luft zum Inhalt davor */
      #pl .pl-einst .pl-inhalt { padding-top: 0; }
      #pl .pl-einst #pl-einst-inhalt h3, #pl .pl-einst #pl-einst-inhalt h4 { margin-top: 6px; }
      #pl .pl-einst #pl-einst-inhalt > :first-child > h3:first-child, #pl .pl-einst #pl-einst-inhalt > :first-child > h4:first-child, #pl .pl-einst #pl-einst-inhalt > h3:first-child, #pl .pl-einst #pl-einst-inhalt > h4:first-child { margin-top: 0; }
      #pl .pl-einst #pl-einst-inhalt section > :last-child { margin-bottom: 0; }
      #pl .pl-einst #pl-einst-inhalt hr { display: none; }
      #pl .pl-hilfe details > :not(summary) { margin-top: 8px; }
      @media print { #pl { display: none; } }
    `;
  }
}
// ------------------------------------------------------------------ Ende „Fragezeichen und Zahnrad“

// ─── Auswahl als helles Feld mit Liste (gemeinsamer Baustein „PebsAuswahl“, Fassung 2 vom 1.1.2027) ───────────────────────────
// Wunsch des Nutzers (1.1.2027): Auswahlfelder sollen überall aussehen wie „Gerätekategorie“ in peBs Geräteverwaltung –
// helles Feld mit dem jetzigen Wert und Pfeil, antippen klappt darunter die Liste auf (ab 9 Einträgen mit Suchfeld).
// Gleich in allen peBs-Karten; Änderungen in allen Karten mitziehen.
// Einbinden: PebsAuswahl.anbinden(shadowRoot, "select.st-wahl") – das <select> bleibt im HTML der Karte (und in den
// Tests) unverändert; der Baustein blendet es aus, setzt beim Antippen einer Zeile seinen Wert und löst „change“ aus,
// die Karte merkt also nichts. Nach dem Neuzeichnen der Karte wird eine offene Liste wieder geöffnet.
// Fassung 2: (a) auch für <input list="…"> (Feld mit Vorschlägen): die Vorschläge stehen als Liste da, ein neuer Text
// wird über das Suchfeld angelegt („… neu anlegen“), der Baustein setzt den Wert und löst „input“ und „change“ aus
// (data-pebs-aw-neu="aus": nur Vorhandenes). (b) <select data-pebs-aw-neu>: Neues über das Suchfeld – der Baustein hängt
// eine <option> mit dem Text an und wählt sie; der Wert des Attributs nennt eine Option, die dann nicht gezeigt wird
// (z. B. „Neuer Grund …“). (c) Felder ohne st-wahl füllen die Zeile (pebs-aw-feld); data-pebs-aw-schmal: nur so breit
// wie der Text.
class PebsAuswahl {
  static anbinden(wurzel, auswahl = "select[data-pebs-auswahl]") {
    if (!wurzel || typeof wurzel.querySelectorAll !== "function" || typeof document === "undefined") return null;
    if (!wurzel.__pebsAuswahl) wurzel.__pebsAuswahl = new PebsAuswahl(wurzel, auswahl);
    return wurzel.__pebsAuswahl;
  }

  constructor(wurzel, auswahl) {
    this.wurzel = wurzel;
    this.auswahl = auswahl;
    this.offen = null; // { key, text, rollen }
    this.geplant = false;
    const an = (art, f) => { if (typeof wurzel.addEventListener === "function") wurzel.addEventListener(art, f, true); };
    an("click", (e) => this.klick(e));
    an("input", (e) => this.tippen(e));
    an("keydown", (e) => this.taste(e));
    if (typeof MutationObserver === "function") new MutationObserver(() => this.planen()).observe(wurzel, { childList: true, subtree: true });
    this.planen();
  }

  planen() {
    if (this.geplant) return;
    this.geplant = true;
    Promise.resolve().then(() => { this.geplant = false; try { this.pruefen(); } catch (e) { /* die Karte bleibt bedienbar */ } });
  }

  stil() {
    const w = this.wurzel;
    if (w.querySelector && w.querySelector("style[data-pebs-auswahl]")) return;
    const s = document.createElement("style");
    s.setAttribute("data-pebs-auswahl", "");
    s.textContent = PebsAuswahl.CSS;
    w.appendChild(s);
  }

  schluessel(sel, nr) {
    const teile = [...sel.attributes].filter((a) => a.name.startsWith("data-") && !["data-vorher", "data-spaeter", "data-pebs-aw", "data-pebs-x"].includes(a.name)).map((a) => `${a.name}=${a.value}`);
    return `${teile.join("|") || sel.name || sel.className.replace(/\s*pebs-aw-quelle/, "").replace(/\bst-(?!wahl)\S+/g, "").trim()}#${nr}`;
  }

  istFeld(sel) { return sel.tagName === "INPUT"; }

  // Einträge der Quelle: [{ gruppe }] und [{ wert, text, an, aus }]
  eintraege(sel) {
    if (this.istFeld(sel)) {
      const id = sel.getAttribute("list");
      const dl = id ? [...this.wurzel.querySelectorAll("datalist")].find((d) => d.id === id) : null;
      const werte = dl ? [...dl.querySelectorAll("option")].map((o) => o.value).filter(Boolean) : [];
      if (sel.value && !werte.some((w) => w.toLowerCase() === sel.value.toLowerCase())) werte.push(sel.value);
      const leer = sel.value && !sel.required ? [{ wert: "", text: (sel.getAttribute("placeholder") || "").trim() || "– kein Eintrag –", an: false }] : [];
      return [...leer, ...[...new Set(werte)].map((w) => ({ wert: w, text: w, an: w === sel.value }))];
    }
    const weg = sel.hasAttribute("data-pebs-aw-neu") ? sel.getAttribute("data-pebs-aw-neu") : null;
    const aus = [];
    const eine = (o) => { if (!o.hidden && !(weg && o.value === weg)) aus.push({ wert: o.value, text: o.textContent, an: o.selected, aus: o.disabled }); };
    for (const kind of sel.children) {
      if (kind.tagName === "OPTGROUP") { aus.push({ gruppe: kind.label }); [...kind.children].forEach(eine); } else if (kind.tagName === "OPTION") eine(kind);
    }
    return aus;
  }

  neuErlaubt(sel) { return this.istFeld(sel) ? sel.getAttribute("data-pebs-aw-neu") !== "aus" && !sel.readOnly : sel.hasAttribute("data-pebs-aw-neu"); }

  text(sel) {
    if (this.istFeld(sel)) return sel.value;
    const o = sel.options && sel.options[sel.selectedIndex];
    return o ? o.textContent : "";
  }

  pruefen() {
    const w = this.wurzel;
    const alle = [...w.querySelectorAll(this.auswahl)];
    if (!alle.length) { this.offen = null; return; }
    this.stil();
    const zahl = new Map();
    for (const sel of alle) {
      const roh = this.schluessel(sel, 0);
      const nr = zahl.get(roh) || 0;
      zahl.set(roh, nr + 1);
      const key = this.schluessel(sel, nr);
      let k = sel.nextElementSibling;
      if (!k || !k.classList || !k.classList.contains("pebs-aw-knopf")) {
        k = document.createElement("button");
        k.type = "button";
        k.innerHTML = `<span></span><ha-icon icon="mdi:chevron-down"></ha-icon>`;
        sel.classList.add("pebs-aw-quelle");
        sel.after(k);
      }
      const feld = !sel.classList.contains("st-wahl");
      const klassen = `pebs-aw-knopf ${feld ? (sel.hasAttribute("data-pebs-aw-schmal") ? "pebs-aw-schmal" : "pebs-aw-feld") : ""} ${[...sel.classList].filter((c) => /^st-/.test(c) && c !== "st-wahl").join(" ")}`.replace(/\s+/g, " ").trim();
      if (k.className !== klassen) k.className = klassen;
      if (k.dataset.pebsAw !== key) k.dataset.pebsAw = key;
      if (sel.dataset.pebsAw !== key) sel.dataset.pebsAw = key;
      const t = this.text(sel);
      const zeigen = t || (this.istFeld(sel) ? (sel.getAttribute("placeholder") || "").trim() || "Auswählen …" : "");
      if (k.firstElementChild.textContent !== zeigen) k.firstElementChild.textContent = zeigen;
      if (k.firstElementChild.classList.contains("pebs-aw-leer") !== !t) k.firstElementChild.classList.toggle("pebs-aw-leer", !t);
      const titel = sel.getAttribute("aria-label") || sel.title || "Auswahl";
      if (k.title !== (sel.title || "")) k.title = sel.title || "";
      if (k.getAttribute("aria-label") !== `${titel}: ${t}`) k.setAttribute("aria-label", `${titel}: ${t}`);
      if (k.disabled !== !!sel.disabled) k.disabled = !!sel.disabled;
      const auf = !!this.offen && this.offen.key === key;
      if (k.getAttribute("aria-expanded") !== String(auf)) {
        k.setAttribute("aria-expanded", String(auf));
        k.lastElementChild.setAttribute("icon", `mdi:chevron-${auf ? "up" : "down"}`);
      }
      const box = k.nextElementSibling && k.nextElementSibling.classList && k.nextElementSibling.classList.contains("pebs-aw-box") ? k.nextElementSibling : null;
      if (auf && !box) this.kasten(sel, k);
      if (!auf && box) box.remove();
    }
    if (this.offen && !alle.some((s) => s.dataset.pebsAw === this.offen.key)) this.offen = null;
  }

  zeilen(sel, text) {
    const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
    const klein = String(text || "").trim().toLowerCase();
    const alle = this.eintraege(sel);
    let html = "";
    let kopf = "";
    for (const o of alle) {
      if (o.gruppe !== undefined) { kopf = `<div class="pebs-aw-gruppe">${esc(o.gruppe)}</div>`; continue; }
      if (klein && !o.text.toLowerCase().includes(klein)) continue;
      html += `${kopf}<button type="button" class="pebs-aw-zeile${o.an ? " an" : ""}" data-wert="${esc(o.wert)}"${o.aus ? " disabled" : ""}>${esc(o.text)}</button>`;
      kopf = "";
    }
    const neu = String(text || "").trim().replace(/\s+/g, " ");
    if (neu && this.neuErlaubt(sel) && !alle.some((o) => o.gruppe === undefined && o.wert !== "" && o.text.trim().toLowerCase() === klein)) html += `<button type="button" class="pebs-aw-zeile pebs-aw-neu" data-wert="${esc(neu)}" data-neu="1">„${esc(neu)}“ neu anlegen</button>`;
    if (!html && this.istFeld(sel) && !klein) return `<div class="pebs-aw-gruppe">noch nichts vorhanden – oben eintippen</div>`;
    return html || `<div class="pebs-aw-gruppe">nichts gefunden</div>`;
  }

  kasten(sel, k) {
    const o = this.offen;
    const box = document.createElement("div");
    box.className = "pebs-aw-box";
    box.dataset.pebsAwBox = o.key;
    const neu = this.neuErlaubt(sel);
    const viele = neu || this.eintraege(sel).length > 8;
    box.innerHTML = `${viele ? `<input type="search" class="pebs-aw-suche" maxlength="${Number(sel.getAttribute("maxlength")) || 80}" placeholder="${neu ? "Suchen oder neu …" : "Suchen …"}" aria-label="${neu ? "In der Liste suchen oder neu eingeben" : "In der Liste suchen"}" autocomplete="off">` : ""}<div class="pebs-aw-liste"></div>`;
    const liste = box.lastElementChild;
    if (viele) box.firstElementChild.value = o.text || "";
    liste.innerHTML = this.zeilen(sel, o.text);
    k.after(box);
    if (o.rollen) liste.scrollTop = o.rollen;
    liste.addEventListener("scroll", () => { if (this.offen) this.offen.rollen = liste.scrollTop; }, { passive: true });
    if (o.fokus && viele) { try { box.firstElementChild.focus({ preventScroll: true }); } catch (e) { /* ohne Fokus weiter */ } }
  }

  quelle(el) {
    const key = el && el.dataset && (el.dataset.pebsAw || (el.closest(".pebs-aw-box") || {}).dataset?.pebsAwBox);
    return key ? [...this.wurzel.querySelectorAll(this.auswahl)].find((s) => s.dataset.pebsAw === key) : null;
  }

  ziel(e) {
    const weg = typeof e.composedPath === "function" ? e.composedPath() : [e.target];
    for (const el of weg) {
      if (el === this.wurzel) break;
      if (el && el.classList && (el.classList.contains("pebs-aw-knopf") || el.classList.contains("pebs-aw-zeile") || el.classList.contains("pebs-aw-box"))) return el;
    }
    return null;
  }

  klick(e) {
    const el = this.ziel(e);
    if (!el) return;
    e.stopPropagation();
    if (el.classList.contains("pebs-aw-box")) return; // Suchfeld und Zwischenraum: nichts weiter
    e.preventDefault();
    if (el.classList.contains("pebs-aw-knopf")) {
      if (el.disabled) return;
      const key = el.dataset.pebsAw;
      this.offen = this.offen && this.offen.key === key ? null : { key, text: "", rollen: 0 };
      this.pruefen();
      const box = this.offen && el.nextElementSibling;
      if (box && typeof PebsPosition !== "undefined" && typeof PebsPosition.zeigen === "function") { try { PebsPosition.zeigen(box, { ganz: true }); } catch (x) { /* bleibt, wo es ist */ } }
      return;
    }
    const sel = this.quelle(el);
    if (!sel || el.disabled) return;
    this.waehlen(sel, el.dataset.wert);
  }

  waehlen(sel, wert) {
    const anders = sel.value !== wert;
    this.offen = null;
    if (!this.istFeld(sel) && ![...sel.options].some((o) => o.value === wert)) { // neu angelegt
      const o = document.createElement("option");
      o.value = wert;
      o.textContent = wert;
      o.setAttribute("data-pebs-aw-eigen", ""); // die Karte erkennt daran: eben neu angelegt
      sel.appendChild(o);
    }
    sel.value = wert;
    this.pruefen();
    if (anders && this.istFeld(sel)) sel.dispatchEvent(new Event("input", { bubbles: true }));
    if (anders) sel.dispatchEvent(new Event("change", { bubbles: true }));
    this.planen();
  }

  tippen(e) {
    const feld = e.target && e.target.classList && e.target.classList.contains("pebs-aw-suche") ? e.target : (typeof e.composedPath === "function" ? e.composedPath()[0] : null);
    if (!feld || !feld.classList || !feld.classList.contains("pebs-aw-suche") || !this.offen) return;
    e.stopPropagation();
    const sel = this.quelle(feld);
    if (!sel) return;
    this.offen.text = feld.value;
    this.offen.fokus = true;
    this.offen.rollen = 0;
    feld.nextElementSibling.innerHTML = this.zeilen(sel, feld.value);
  }

  taste(e) {
    const feld = typeof e.composedPath === "function" ? e.composedPath()[0] : e.target;
    if (!feld || !feld.classList || !feld.classList.contains("pebs-aw-suche") || !this.offen) return;
    if (e.key === "Escape") { e.stopPropagation(); this.offen = null; this.pruefen(); return; }
    if (e.key !== "Enter") return;
    e.preventDefault();
    e.stopPropagation();
    const z = feld.nextElementSibling.querySelectorAll("button.pebs-aw-zeile:not([disabled])");
    const sel = this.quelle(feld);
    if (z.length === 1 && sel) this.waehlen(sel, z[0].dataset.wert);
  }
}
PebsAuswahl.CSS = `
  select.pebs-aw-quelle, input.pebs-aw-quelle { display:none !important; }
  button.pebs-aw-knopf.pebs-aw-feld { display:flex; width:100%; justify-content:space-between; min-height:36px; font-size:inherit; }
  button.pebs-aw-knopf.pebs-aw-schmal { font-size:inherit; min-height:36px; }
  button.pebs-aw-knopf > span.pebs-aw-leer { color:var(--secondary-text-color, #727272); }
  button.pebs-aw-zeile.pebs-aw-neu { color:var(--primary-color, #257de0); font-weight:600; }
  button.pebs-aw-knopf { display:inline-flex; align-items:center; gap:6px; max-width:100%; min-height:30px; box-sizing:border-box; margin:0; font:inherit; font-size:.86rem; line-height:1.2; font-weight:400; text-align:left; padding:5px 8px 5px 10px; border-radius:10px; border:1px solid var(--divider-color, rgba(127,127,127,.35)); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); cursor:pointer; }
  button.pebs-aw-knopf > span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  button.pebs-aw-knopf ha-icon { --mdc-icon-size:18px; flex:none; color:var(--secondary-text-color, #727272); }
  button.pebs-aw-knopf[disabled] { opacity:.55; cursor:default; }
  button.pebs-aw-knopf:focus-visible, button.pebs-aw-zeile:focus-visible { outline:2px solid var(--primary-color, #257de0); outline-offset:1px; }
  button.pebs-aw-knopf.st-zu_pruefen > span { color: color-mix(in srgb, var(--warning-color, #ffa600) 70%, var(--primary-text-color, #212121)); font-weight:600; }
  button.pebs-aw-knopf.st-zu_klaeren > span { color: color-mix(in srgb, #e65100 75%, var(--primary-text-color, #212121)); font-weight:600; }
  button.pebs-aw-knopf.st-wartet > span, button.pebs-aw-knopf.st-spaeter > span { color: var(--primary-color, #257de0); font-weight:600; }
  button.pebs-aw-knopf.st-erledigt > span { color: var(--success-color, #43a047); }
  .pebs-aw-box { flex:1 1 100%; width:100%; box-sizing:border-box; border:1px solid var(--divider-color, rgba(127,127,127,.35)); border-radius:12px; padding:8px 10px; margin:6px 0; background:var(--secondary-background-color, rgba(127,127,127,.04)); color:var(--primary-text-color, #212121); font-size:.86rem; font-weight:400; font-style:normal; text-align:left; white-space:normal; cursor:default; }
  input.pebs-aw-suche { display:block; width:100%; box-sizing:border-box; font:inherit; font-size:.88rem; padding:7px 9px; margin:0 0 6px; border-radius:10px; border:1px solid var(--divider-color, rgba(127,127,127,.35)); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
  .pebs-aw-liste { max-height:min(70vh, 560px); overflow-y:auto; overscroll-behavior:contain; }
  button.pebs-aw-zeile { display:block; width:100%; box-sizing:border-box; margin:0; text-align:left; font:inherit; color:inherit; background:none; border:0; border-top:1px solid var(--divider-color, rgba(127,127,127,.35)); border-radius:0; padding:9px 8px; cursor:pointer; overflow-wrap:anywhere; }
  button.pebs-aw-zeile:first-child, .pebs-aw-gruppe + button.pebs-aw-zeile { border-top:0; }
  button.pebs-aw-zeile.an { background:rgba(37,125,224,.12); }
  button.pebs-aw-zeile:hover { background:rgba(127,127,127,.12); }
  button.pebs-aw-zeile[disabled] { opacity:.5; cursor:default; }
  .pebs-aw-gruppe { font-size:.72rem; letter-spacing:.04em; text-transform:uppercase; color:var(--secondary-text-color, #727272); padding:8px 8px 3px; }
`;

// ------------------------------------------------------------------ „Für dich“ (gleich in allen peBs-Karten)
// Kasten unter jedem Abschnitt, der nur etwas auflistet: Was heißt das für mich? Drei Arten: „nichts“ = nichts zu tun
// (grün), „kann“ = freiwillig (blau), „frage“ = wartet auf eine Antwort (orange, immer mit dem Weg dorthin). Davor steht
// im Abschnitt ein Satz, was die Liste zeigt und woher sie kommt.
// Einbinden: PebsFuerDich.anbinden(shadowRoot); im HTML: PebsFuerDich.html("nichts", "Nichts zu tun. …") – der Text ist
// fertiges HTML, Namen aus Daten vorher mit esc() sichern.
class PebsFuerDich {
  static html(art, text) {
    const a = PebsFuerDich.ARTEN[art] ? art : "nichts";
    return `<div class="pebs-fd ${a}"><ha-icon icon="${PebsFuerDich.ARTEN[a]}"></ha-icon><div><b>Für dich:</b> ${text}</div></div>`;
  }

  static anbinden(wurzel) {
    if (!wurzel || PebsFuerDich.gebunden.has(wurzel)) return;
    PebsFuerDich.gebunden.add(wurzel);
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsFuerDich.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      // ältere Browser oder Tests ohne echtes DOM: der Text steht da, nur ohne Farbe
    }
  }

  static stil() {
    return `
      .pebs-fd { display: flex; gap: 7px; align-items: flex-start; margin: 8px 0; padding: 6px 9px; border-radius: 8px; font-size: 13px; line-height: 1.45; color: var(--primary-text-color); background: rgba(67, 160, 71, .12); }
      .pebs-fd > ha-icon { --mdc-icon-size: 17px; flex: none; margin-top: 1px; color: #43a047; }
      .pebs-fd > div { min-width: 0; overflow-wrap: anywhere; }
      .pebs-fd.kann { background: rgba(30, 136, 229, .12); }
      .pebs-fd.kann > ha-icon { color: #1e88e5; }
      .pebs-fd.frage { background: rgba(251, 140, 0, .15); }
      .pebs-fd.frage > ha-icon { color: #fb8c00; }
    `;
  }
}
PebsFuerDich.ARTEN = { nichts: "mdi:check-circle-outline", kann: "mdi:pencil-outline", frage: "mdi:help-circle-outline" };
PebsFuerDich.gebunden = new WeakSet();
// ------------------------------------------------------------------ Ende „Für dich“

// ------------------------------------------------------------------ Reiterleiste halten (gleich in allen peBs-Karten damit)
// Passt die Reiterleiste nicht ganz ins Bild, rollt sie waagerecht. Zeichnet die Karte alles neu, ist die Leiste ein neues
// Element und stünde wieder am Anfang – der gerade angetippte Reiter wäre nicht mehr zu sehen. Der Baustein merkt sich, wie
// weit sie gerollt ist, und setzt das vor dem nächsten Bild wieder ein. Nach einem Wechsel des Reiters (auch durch einen
// Sprung) rollt er nur so weit, dass der gewählte ganz zu sehen ist.
// Einbinden: PebsReiter.anbinden(this.shadowRoot) direkt nach attachShadow; mehrfaches Anbinden schadet nicht.
const PebsReiter = {
  gebunden: new WeakSet(),

  anbinden(wurzel, auswahl = ".tabs") {
    if (!wurzel || PebsReiter.gebunden.has(wurzel) || typeof MutationObserver === "undefined" || typeof wurzel.addEventListener !== "function") return;
    PebsReiter.gebunden.add(wurzel);
    let leiste = null; // die Leiste, die gerade im Bild ist
    let links = 0; // wie weit sie gerollt ist
    let reiter = ""; // der gewählte Reiter
    let bild = 0;
    const halten = (nochmal = true) => {
      const l = wurzel.querySelector(auswahl);
      if (!l) return;
      const an = l.querySelector('.an, .aktiv, [aria-selected="true"]');
      const name = an ? an.dataset.tab || an.dataset.wert || an.dataset.aktion || an.textContent : "";
      if (l === leiste && name === reiter) return;
      if (!l.clientWidth) { // ha-card zeigt ihren Inhalt erst im nächsten Schritt
        if (nochmal && !bild) bild = requestAnimationFrame(() => { bild = 0; halten(false); });
        return;
      }
      if (l !== leiste) { leiste = l; l.scrollLeft = links; }
      if (name !== reiter) {
        reiter = name;
        const r = l.getBoundingClientRect(), a = an?.getBoundingClientRect();
        if (a && a.left < r.left + 12) l.scrollLeft -= r.left + 12 - a.left;
        else if (a && a.right > r.right - 12) l.scrollLeft += a.right - r.right + 12;
      }
      links = l.scrollLeft;
    };
    try {
      wurzel.addEventListener("scroll", (ev) => { if (ev.target === leiste) links = leiste.scrollLeft; }, { passive: true, capture: true });
      new MutationObserver(() => halten()).observe(wurzel, { childList: true, subtree: true });
    } catch (_e) { /* Tests ohne echtes DOM: ohne Halt */ }
  },
};
// ------------------------------------------------------------------ Ende „Reiterleiste halten“

// ------------------------------------------------------------------ ✕ zum Leeren (gleich in allen peBs-Karten)
// Jedes Eingabe- und Suchfeld (Text, Zahl, Suche, E-Mail, Telefon, Passwort, mehrzeilig) zeigt rechts ein ✕, sobald etwas
// drinsteht: in Suchfeldern immer, in den anderen Feldern, solange man darin schreibt (am Rechner auch beim Darüberfahren).
// Ein Tipp aufs ✕ leert das Feld und meldet das der Karte wie getippt: „input“ sofort, „change“ beim Verlassen des Felds –
// oder sofort, wenn das Feld nicht ausgewählt war. Ein Suchfeld, das nicht ausgewählt war, wird dabei nicht ausgewählt
// (am Handy geht keine Tastatur auf). Strg+Z direkt danach holt den Text zurück. Am Aufbau der Karte ändert sich nichts:
// Das ✕ ist ein Hintergrundbild im Feld, ein Tipp in seinen Bereich wird abgefangen. Ohne ✕ bleiben Datum und Uhrzeit,
// schreibgeschützte Felder und Felder mit data-pebs-x="aus" (z. B. mit eigenem Knopf zum Leeren).
// Einbinden: PebsLeeren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsLeeren {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let l = PebsLeeren.gebunden.get(wurzel);
    if (!l) {
      l = new PebsLeeren(wurzel);
      PebsLeeren.gebunden.set(wurzel, l);
    }
    return l;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.treffer = null;
    this.ueber = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsLeeren.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      return; // ältere Browser oder Tests ohne echtes DOM: ohne ✕
    }
    if (typeof wurzel.addEventListener !== "function") return;
    this.markieren(wurzel);
    if (typeof MutationObserver !== "undefined") {
      new MutationObserver((liste) => {
        for (const m of liste) for (const n of m.addedNodes) if (n.nodeType === 1) this.markieren(n);
      }).observe(wurzel, { childList: true, subtree: true });
    }
    const an = (art, f) => wurzel.addEventListener(art, f, true);
    an("pointerdown", (e) => this.runter(e));
    an("mousedown", (e) => {
      // Ohne frisches pointerdown hier prüfen: Am Handy schluckt der Griff zum Vergrößern niedriger Textfelder (unten rechts,
      // für Finger größer) die Berührung, nur mousedown und click kommen an (seit 28.12.2026).
      const t = this.treffer;
      if (!t || t.el !== e.target || Date.now() - t.zeit > 2500) this.runter(e);
      if (this.treffer && this.treffer.el === e.target) e.preventDefault(); // Fokus und Einfügemarke bleiben, wo sie sind
    });
    an("click", (e) => this.klick(e));
    an("pointerover", (e) => {
      if (e.pointerType === "mouse") this.breite(e.target);
    });
    an("pointermove", (e) => this.zeiger(e));
    an("pointerout", (e) => {
      if (e.target === this.ueber) this.zeiger(null);
    });
    an("focusin", (e) => this.breite(e.target));
    an("focusout", (e) => this.verlassen(e.target));
    an("input", (e) => {
      if (e.isTrusted && e.target) delete e.target._pebsLeerAlt; // danach selbst getippt: Strg+Z wie gewohnt
      if (e.target && e.target.localName === "textarea") this.breite(e.target); // Rollbalken kann dazukommen
    });
    an("change", (e) => {
      if (e.target) delete e.target._pebsLeerOffen;
    });
    an("keydown", (e) => this.taste(e));
  }

  static feld(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.localName === "textarea") return true;
    return el.localName === "input" && PebsLeeren.TYPEN.includes(el.type);
  }

  static suche(el) {
    if (el.type === "search" || el.getAttribute("role") === "searchbox") return true;
    const d = el.dataset ? Object.values(el.dataset) : [];
    const text = [el.name, el.getAttribute("class"), el.getAttribute("aria-label"), el.getAttribute("placeholder"), ...d].join(" ");
    return /such|search|filter/i.test(text);
  }

  // Felder kennzeichnen; ohne Platzhalter bekommen sie einen leeren, damit :placeholder-shown „leer“ anzeigt
  markieren(knoten) {
    const liste = PebsLeeren.feld(knoten) ? [knoten] : knoten.querySelectorAll ? knoten.querySelectorAll("input, textarea") : [];
    for (const el of liste) {
      if (!PebsLeeren.feld(el) || el.hasAttribute("data-pebs-x")) continue;
      const suche = PebsLeeren.suche(el);
      el.setAttribute("data-pebs-x", suche ? "suche" : "");
      if (!(el.getAttribute("placeholder") || "").trim()) el.setAttribute("placeholder", " ");
      if (suche && el.isConnected) this.breite(el);
    }
  }

  aktiv(el) {
    const a = el && el.getAttribute("data-pebs-x");
    return a !== null && a !== undefined && a !== "aus";
  }

  // Schmale Felder bekommen ein kleineres ✕; in mehrzeiligen Feldern rückt es links neben den Rollbalken
  breite(el) {
    if (!PebsLeeren.feld(el) || !this.aktiv(el)) return;
    if (el.localName === "textarea") {
      const st = getComputedStyle(el);
      const rb = el.offsetWidth - el.clientWidth - (parseFloat(st.borderLeftWidth) || 0) - (parseFloat(st.borderRightWidth) || 0);
      const neu = rb > 0 ? `${rb}px` : "";
      if (el.style.getPropertyValue("--pebs-x-rb") !== neu) {
        if (neu) el.style.setProperty("--pebs-x-rb", neu);
        else el.style.removeProperty("--pebs-x-rb");
      }
      return;
    }
    const w = el.offsetWidth;
    if (w) el.toggleAttribute("data-pebs-x-eng", w < 110);
  }

  leer(el) {
    try {
      return el.matches(":placeholder-shown");
    } catch (e) {
      return !el.value;
    }
  }

  // Ist das ✕ gerade zu sehen?
  sichtbar(el, e) {
    if (!this.aktiv(el) || el.readOnly || el.disabled || this.leer(el)) return false;
    if (el.getAttribute("data-pebs-x") === "suche" || this.wurzel.activeElement === el) return true;
    if (!e || e.pointerType !== "mouse") return false;
    try {
      return matchMedia("(any-hover: hover)").matches;
    } catch (x) {
      return true;
    }
  }

  // Liegt der Zeiger auf dem ✕? Rechts im Feld, bei mehrzeiligen Feldern oben rechts
  imX(el, e) {
    const r = el.getBoundingClientRect();
    if (!r.width) return false;
    const st = getComputedStyle(el);
    const rechts = el.localName === "textarea" // mehrzeilig: links vom Rollbalken
      ? r.left + (parseFloat(st.borderLeftWidth) || 0) + el.clientWidth
      : r.right - (parseFloat(st.borderRightWidth) || 0);
    const breite = el.hasAttribute("data-pebs-x-eng") ? 26 : 34;
    if (e.clientX < rechts - breite || e.clientX > rechts + 1) return false;
    if (el.localName === "textarea") return e.clientY <= r.top + (parseFloat(st.borderTopWidth) || 0) + 34;
    return true;
  }

  runter(e) {
    this.treffer = null;
    const el = e.target;
    if (e.button || !PebsLeeren.feld(el) || !this.sichtbar(el, e) || !this.imX(el, e)) return;
    this.treffer = { el, fokus: this.wurzel.activeElement === el, zeit: Date.now() };
  }

  klick(e) {
    const t = this.treffer;
    this.treffer = null;
    if (!t || t.el !== e.target || e.button || Date.now() - t.zeit > 2500 || !this.imX(t.el, e)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    this.leeren(t.el, t.fokus);
  }

  leeren(el, fokus) {
    el._pebsLeerAlt = el.value;
    el.value = "";
    this.melden(el, fokus);
    if (fokus && !el.isConnected) this.wiederfinden(el); // die Karte hat das Feld neu gezeichnet: dort weiterschreiben
  }

  // input sofort; change beim Verlassen des Felds wie beim Tippen – oder sofort, wenn es nicht ausgewählt ist
  melden(el, fokus) {
    let ereignis;
    try {
      ereignis = new InputEvent("input", { bubbles: true, composed: true, inputType: "deleteContentBackward" });
    } catch (x) {
      ereignis = new Event("input", { bubbles: true, composed: true });
    }
    el.dispatchEvent(ereignis);
    if (fokus && el.isConnected && this.wurzel.activeElement === el) el._pebsLeerOffen = true;
    else el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  verlassen(el) {
    if (!el || !el._pebsLeerOffen) return;
    delete el._pebsLeerOffen;
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  wiederfinden(alt) {
    const merkmal = (el) => [el.localName, el.type, el.name, el.getAttribute("class"),
      ...[...el.attributes].filter((a) => a.name.startsWith("data-") && !a.name.startsWith("data-pebs-x")).map((a) => `${a.name}=${a.value}`)].join("|");
    const m = merkmal(alt);
    const gleich = [...this.wurzel.querySelectorAll("input, textarea")].filter((el) => merkmal(el) === m);
    if (gleich.length === 1) {
      try {
        gleich[0].focus({ preventScroll: true });
      } catch (x) {
        /* nichts */
      }
    }
  }

  // Strg+Z gleich nach dem Leeren holt den Text zurück
  taste(e) {
    const el = e.target;
    if (!el || el._pebsLeerAlt === undefined || el.value !== "") return;
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || String(e.key).toLowerCase() !== "z") return;
    e.preventDefault();
    const alt = el._pebsLeerAlt;
    delete el._pebsLeerAlt;
    el.value = alt;
    const offen = el._pebsLeerOffen;
    delete el._pebsLeerOffen;
    el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    if (!offen) el.dispatchEvent(new Event("change", { bubbles: true })); // war das Leeren schon gemeldet, auch das Zurückholen
  }

  // Maus über dem ✕: Hand als Zeiger, ✕ dunkler
  zeiger(e) {
    const el = e && e.pointerType === "mouse" && PebsLeeren.feld(e.target) && this.sichtbar(e.target, e) && this.imX(e.target, e)
      ? e.target : null;
    if (el === this.ueber) return;
    if (this.ueber) this.ueber.removeAttribute("data-pebs-x-ueber");
    this.ueber = el;
    if (el) el.setAttribute("data-pebs-x-ueber", "");
  }

  static stil() {
    const bild = (deckung) => `url("data:image/svg+xml,${encodeURIComponent(
      `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><circle cx='12' cy='12' r='10' fill='#7a7a7a' fill-opacity='${deckung}'/>`
      + "<path d='M8.2 8.2l7.6 7.6M15.8 8.2l-7.6 7.6' stroke='#fff' stroke-width='2.2' stroke-linecap='round'/></svg>")}")`;
    const v = '[data-pebs-x]:not([data-pebs-x="aus"]):not(:placeholder-shown):read-write';
    const zu = (z) => [`${v}:is(:focus, [data-pebs-x="suche"])${z}`];
    const ueber = (z) => [`${v}:hover${z}`];
    const regel = (sel, inhalt) => `${sel.join(", ")} { ${inhalt} }`;
    const an = `padding-right:30px !important; background-image:${bild(0.6)} !important; background-repeat:no-repeat !important;
      background-size:18px 18px !important; background-position:right 7px center !important; background-origin:padding-box !important;`;
    const eng = "padding-right:24px !important; background-size:15px 15px !important; background-position:right 5px center !important;";
    const oben = "background-position:right calc(7px + var(--pebs-x-rb, 0px)) top 7px !important;";
    const ohneDreher = "-webkit-appearance:none; appearance:none; margin:0;";
    return `
      ${regel(zu(""), an)}
      ${regel(zu("[data-pebs-x-eng]"), eng)}
      ${regel(zu("").map((s) => `textarea${s}`), oben)}
      ${regel(zu("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
      @media (any-hover: hover) {
        ${regel(ueber(""), an)}
        ${regel(ueber("[data-pebs-x-eng]"), eng)}
        ${regel(ueber("").map((s) => `textarea${s}`), oben)}
        ${regel(ueber("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
        ${v}[data-pebs-x-ueber] { cursor:pointer !important; background-image:${bild(0.9)} !important; }
      }
      textarea[data-pebs-x]:not([data-pebs-x="aus"]):read-write { padding-right:30px !important; }
      input[type="search"][data-pebs-x]:not([data-pebs-x="aus"])::-webkit-search-cancel-button { -webkit-appearance:none; appearance:none; display:none; }
    `;
  }
}
PebsLeeren.TYPEN = ["text", "search", "number", "email", "url", "tel", "password"];
PebsLeeren.gebunden = new WeakMap();
// ------------------------------------------------------------------ Ende „✕ zum Leeren“

// ------------------------------------------------------------------ Markieren und kopieren (gleich in allen peBs-Karten)
// Home Assistant sperrt im Dashboard das Markieren (hui-root: user-select:none). Der Baustein macht Texte und Zahlen der
// Karte wieder markierbar (am Handy lange drücken, am Rechner ziehen oder doppelklicken); Knöpfe, Reiter und Schalter
// bleiben ausgenommen. Solange etwas markiert oder ein Zettel offen ist, hält halten() das Neuzeichnen an und holt es
// danach nach. Der Klick am Ende einer Markierung löst nichts aus. In Diagrammen öffnet ein Tipp auf einen Teil mit
// data-tip (HTML) oder SVG-<title> einen Zettel mit den Werten: Er bleibt stehen, bis woanders getippt wird, lässt sich
// markieren und kopiert mit „Kopieren“ alles. zeigen(html|{text}, ereignis, element[, behaelter]) öffnet ihn auch für eigene Tooltips.
// Optionen: nurIn = nur diese Teile markierbar, tips = eigene Tooltips der Karte (bei offenem Zettel ausgeblendet),
// aktionen = weitere Teile, die selbst etwas tun (dort kein Zettel), titel = auch der Hinweistext (title) von HTML-Teilen.
class PebsMarkieren {
  constructor(wurzel, optionen = {}) {
    this.wurzel = wurzel;
    this.opt = optionen;
    this.wartet = new Map(); // aufgeschobenes Neuzeichnen, je Aufruf nur das letzte
    this.zettelEl = null;
    this.tippsBlatt = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsMarkieren.stil(optionen));
      const neu = [blatt];
      if (optionen.tips) {
        this.tippsBlatt = new CSSStyleSheet();
        this.tippsBlatt.replaceSync(`${optionen.tips} { visibility:hidden !important; }`);
        this.tippsBlatt.disabled = true;
        neu.push(this.tippsBlatt);
      }
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), ...neu];
    } catch (e) {
      /* ältere Browser: ohne eigenen Stil */
    }
    if (!wurzel || typeof wurzel.addEventListener !== "function") return; // ohne echtes DOM (Tests)
    wurzel.addEventListener("pointerdown", (e) => this._runter(e), true);
    wurzel.addEventListener("click", (e) => this._klickVorher(e), true);
    wurzel.addEventListener("click", (e) => this._klickNachher(e));
    PebsMarkieren.global();
  }

  static stil(o) {
    return `${o.nurIn || ":host"} { -webkit-user-select:text; user-select:text; -webkit-touch-callout:default; }
    ${PebsMarkieren.NICHT_MARKIERBAR} { -webkit-user-select:none; user-select:none; }
    input, textarea, [contenteditable]:not([contenteditable="false"]) { -webkit-user-select:text; user-select:text; }
    .pebs-mk-zettel { position:absolute; z-index:30; box-sizing:border-box; min-width:130px; max-width:min(300px, calc(100% - 8px));
      padding:8px 10px 6px; border-radius:10px; border:1px solid var(--divider-color, #ddd); text-align:left; white-space:normal;
      background:var(--card-background-color, var(--ha-card-background, #fff)); color:var(--primary-text-color, #212121);
      box-shadow:0 4px 14px rgba(0,0,0,.22); font-size:.82rem; line-height:1.4; font-weight:normal; letter-spacing:normal;
      -webkit-user-select:text; user-select:text; pointer-events:auto; cursor:auto; }
    .pebs-mk-inhalt { overflow-wrap:anywhere; }
    .pebs-mk-inhalt.pebs-mk-text { white-space:pre-line; }
    .pebs-mk-leiste { display:flex; justify-content:flex-end; gap:6px; margin-top:6px; }
    .pebs-mk-zettel button { all:unset; display:inline-flex; align-items:center; box-sizing:border-box; padding:3px 10px; min-height:26px;
      border-radius:13px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.78rem; line-height:1.2;
      color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
    .pebs-mk-zettel button:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
    .pebs-mk-zettel button.pebs-mk-zu { color:var(--secondary-text-color, #727272); }`;
  }

  // Markierter Text in dieser Karte?
  markiert() {
    let s = null;
    try {
      s = this.wurzel.getSelection ? this.wurzel.getSelection() : document.getSelection();
    } catch (e) {
      s = null;
    }
    if (!s || s.isCollapsed || !s.rangeCount || !String(s).trim()) return false;
    const drin = (n) => !!n && (n === this.wurzel.host || this.wurzel.contains(n));
    if (drin(s.anchorNode) || drin(s.focusNode)) return true;
    try {
      const r = s.getComposedRanges ? s.getComposedRanges({ shadowRoots: [this.wurzel] })[0] : null;
      return !!r && (drin(r.startContainer) || drin(r.endContainer));
    } catch (e) {
      return false;
    }
  }

  belegt() {
    if (this.zettelEl && !this.zettelEl.isConnected) this.zettelZu(false);
    return !!this.zettelEl || this.markiert();
  }

  // Am Anfang des Neuzeichnens: if (this._mk.halten(() => this._render())) return; – später kommt jeder Aufruf einmal dran
  halten(weiter) {
    if (!this.belegt()) return false;
    const k = String(weiter);
    this.wartet.delete(k);
    this.wartet.set(k, weiter);
    PebsMarkieren.wartende.add(this);
    return true;
  }

  nachholen() {
    if (PebsMarkieren.unten || this.belegt()) return;
    PebsMarkieren.wartende.delete(this);
    const alle = [...this.wartet.values()];
    this.wartet.clear();
    alle.forEach((f) => {
      try {
        f();
      } catch (e) {
        console.error(e);
      }
    });
  }

  // Knopf antippen beendet die Markierung, damit er wirkt; in Text tippen erledigt der Browser selbst
  _runter(e) {
    if (e.button || !this.markiert()) return;
    let weg = !!this.opt.nurIn;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) {
        weg = true;
        break;
      }
      const st = getComputedStyle(el);
      const us = st.userSelect || st.webkitUserSelect;
      if (us && us !== "auto") {
        weg = us === "none";
        break;
      }
    }
    if (weg) {
      try {
        document.getSelection().removeAllRanges();
      } catch (e2) {
        /* nichts */
      }
    }
  }

  // Ende einer Markierung (ziehen, doppelt oder dreifach klicken): nicht auf- und zuklappen oder auswählen
  _klickVorher(e) {
    if (e.button || !this.markiert()) return;
    let zusammenfassung = false;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) return;
      if (el.localName === "summary") zusammenfassung = true;
    }
    e.stopImmediatePropagation();
    e.stopPropagation();
    if (zusammenfassung) e.preventDefault();
  }

  _klickNachher(e) {
    if (e.button || this.markiert()) return;
    let quelle = null;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.classList.contains("pebs-mk-zettel") || el.matches(PebsMarkieren.AKTION)) return;
      if (this.opt.aktionen && el.matches(this.opt.aktionen)) return;
      if (!quelle) quelle = PebsMarkieren.quelle(el, this.opt.titel);
    }
    if (!quelle) return;
    // erst nach den Klick-Handlern der Karte: zeichnet sie dabei neu, war es eine Aktion – dann kein Zettel
    const pfad = e.composedPath();
    const ort = { clientX: e.clientX, clientY: e.clientY, composedPath: () => pfad };
    setTimeout(() => {
      if (quelle.el.isConnected && !this.markiert()) {
        this.zeigen(quelle.html != null ? quelle.html : { text: quelle.text }, ort, quelle.el);
      }
    }, 0);
  }

  static quelle(el, mitTitel) {
    const tip = el.getAttribute("data-tip");
    if (tip && tip.trim()) return { el, html: tip };
    if (typeof SVGElement !== "undefined" && el instanceof SVGElement) {
      const t = [...el.children].find((k) => k.localName === "title");
      const text = t ? t.textContent.trim() : "";
      if (text) return { el, text };
    }
    const titel = mitTitel ? (el.getAttribute("title") || "").trim() : "";
    return titel ? { el, text: titel } : null;
  }

  // Zettel mit den Werten (html: Text mit HTML der Karte, sonst { text }); behaelter: wohin (auch die Wurzel selbst)
  zeigen(inhaltWert, ereignis, el, behaelter) {
    this.zettelZu(false);
    const pfad = ereignis && ereignis.composedPath ? ereignis.composedPath() : [];
    // Kind ohne eigenes Schatten-DOM (dort würde der Zettel nicht gezeigt), sonst die Wurzel selbst
    const ohne = (x) => x && x.nodeType === 1 && !x.shadowRoot && !/^(style|link|script|template)$/.test(x.localName);
    behaelter = behaelter
      || pfad.find((x) => x && x.localName === "ha-card" && this.wurzel.contains(x))
      || (el && el.closest && el.closest("ha-card"))
      || this.wurzel.querySelector("ha-card")
      || [...this.wurzel.children].find(ohne)
      || this.wurzel;
    const mass = behaelter.host || behaelter; // an der Wurzel selbst: an der Karte messen
    const z = document.createElement("div");
    z.className = "pebs-mk-zettel";
    z.setAttribute("role", "dialog");
    z.setAttribute("aria-label", "Werte");
    z.innerHTML = '<div class="pebs-mk-inhalt"></div><div class="pebs-mk-leiste">'
      + '<button type="button" class="pebs-mk-kopieren">Kopieren</button>'
      + '<button type="button" class="pebs-mk-zu" title="Schließen" aria-label="Schließen">✕</button></div>';
    const inhalt = z.firstElementChild;
    if (typeof inhaltWert === "string") inhalt.innerHTML = inhaltWert;
    else {
      inhalt.textContent = (inhaltWert && inhaltWert.text) || "";
      inhalt.classList.add("pebs-mk-text");
    }
    z.querySelector(".pebs-mk-kopieren").addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const k = ev.currentTarget;
      const ok = await PebsMarkieren.kopieren(inhalt.innerText.trim());
      k.textContent = ok ? "✓ Kopiert" : "✗ Nicht kopiert";
      clearTimeout(k._uhr);
      k._uhr = setTimeout(() => { k.textContent = "Kopieren"; }, 1800);
    });
    z.querySelector(".pebs-mk-zu").addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.zettelZu();
    });
    if (getComputedStyle(mass).position === "static") mass.style.position = "relative";
    behaelter.appendChild(z);
    this.zettelEl = z;
    PebsMarkieren.offen.add(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = false;
    this._legen(z, mass, ereignis, el);
  }

  _legen(z, b, e, el) {
    const er = el && el.getBoundingClientRect ? el.getBoundingClientRect() : b.getBoundingClientRect();
    const x = e && e.clientX ? e.clientX : er.left + er.width / 2;
    const y = e && e.clientY ? e.clientY : er.top + er.height / 2;
    const br = b.getBoundingClientRect();
    const ox = br.left + b.clientLeft;
    const oy = br.top + b.clientTop;
    const zb = z.offsetWidth;
    const zh = z.offsetHeight;
    const bb = b.clientWidth;
    const bh = b.clientHeight;
    const links = Math.max(4, Math.min(x - ox - zb / 2, bb - zb - 4));
    let oben = y - oy + 16;
    if (oben + zh > bh - 4 && y - oy - zh - 16 >= 4) oben = y - oy - zh - 16;
    const st = getComputedStyle(b);
    const schneidet = st.overflowX !== "visible" || st.overflowY !== "visible";
    if (schneidet && (oben + zh > bh - 2 || oben < 2 || zb > bb - 8)) {
      // Karte zu klein und schneidet ab: über allem am Bildschirm festmachen
      z.style.position = "fixed";
      const fl = Math.max(4, Math.min(x - zb / 2, window.innerWidth - zb - 4));
      const fo = y + 16 + zh > window.innerHeight - 4 ? Math.max(4, y - zh - 16) : y + 16;
      z.style.left = `${fl}px`;
      z.style.top = `${fo}px`;
      const ist = z.getBoundingClientRect(); // ein Vorfahr mit transform verschiebt „fixed“ – ausgleichen
      z.style.left = `${2 * fl - ist.left}px`;
      z.style.top = `${2 * fo - ist.top}px`;
      return;
    }
    z.style.left = `${links}px`;
    z.style.top = `${oben}px`;
  }

  zettelZu(nachholen = true) {
    if (this.zettelEl) this.zettelEl.remove();
    this.zettelEl = null;
    PebsMarkieren.offen.delete(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = true;
    if (nachholen) PebsMarkieren.spaeter();
  }

  static async kopieren(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {
      /* weiter mit dem alten Weg */
    }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(feld);
    feld.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    feld.remove();
    return ok;
  }

  static spaeter(ms = 150) {
    clearTimeout(PebsMarkieren.uhr);
    PebsMarkieren.uhr = setTimeout(() => [...PebsMarkieren.wartende].forEach((m) => m.nachholen()), ms);
  }

  static global() {
    if (PebsMarkieren.bereit || typeof document === "undefined" || typeof document.addEventListener !== "function") return;
    PebsMarkieren.bereit = true;
    document.addEventListener("selectionchange", () => PebsMarkieren.spaeter());
    window.addEventListener("pointerdown", (e) => {
      PebsMarkieren.unten = true;
      const pfad = e.composedPath();
      [...PebsMarkieren.offen].forEach((m) => {
        if (!pfad.includes(m.zettelEl)) m.zettelZu();
      });
      // Tipp außerhalb einer wartenden Karte beendet deren Markierung – wo nichts markierbar ist, hebt der Browser
      // sie sonst nicht auf und die Karte bliebe angehalten
      if (!e.button) {
        [...PebsMarkieren.wartende].forEach((m) => {
          if (!pfad.includes(m.wurzel.host) && m.markiert()) {
            try {
              document.getSelection().removeAllRanges();
            } catch (e2) {
              /* nichts */
            }
          }
        });
      }
    }, true);
    const hoch = () => {
      PebsMarkieren.unten = false;
      PebsMarkieren.spaeter(300);
    };
    window.addEventListener("pointerup", hoch, true);
    window.addEventListener("pointercancel", hoch, true);
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") [...PebsMarkieren.offen].forEach((m) => m.zettelZu());
    }, true);
  }
}
PebsMarkieren.wartende = new Set();
PebsMarkieren.offen = new Set();
PebsMarkieren.unten = false;
PebsMarkieren.LEER = { halten: () => false, zeigen() {}, zettelZu() {}, markiert: () => false };
PebsMarkieren.STEUERUNG = "button, a[href], input, select, textarea, label, option, [role=tab], [role=link], [role=menuitem], "
  + "[role=option], [role=checkbox], [role=switch], [role=slider], [contenteditable]:not([contenteditable=false]), ha-icon-button, "
  + "ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-select, ha-textfield, ha-slider, ha-formfield";
PebsMarkieren.AKTION = `${PebsMarkieren.STEUERUNG}, summary, [role=button], [data-aktion], [data-action], [data-a], [data-tab], [data-pick], [onclick]`;
PebsMarkieren.NICHT_MARKIERBAR = "button, label, select, option, [role=tab], [role=switch], [role=checkbox], [draggable=true], "
  + "ha-icon, ha-svg-icon, ha-state-icon, ha-icon-button, ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-slider, ha-select";
// ------------------------------------------------------------------ Ende „Markieren und kopieren“

// ------------------------------------------------------------------ Weitergeben (gleich in allen peBs-Karten)
// Unter Einschätzungen – Befunden, Hinweisen, Empfehlungen, Auswertungen und Antworten von Claude – stehen drei Knöpfe:
// „Kopieren“ legt Titel und Text in die Zwischenablage (auch ohne HTTPS). „Teilen“ schickt sie an eine App: in der
// Android-App von Home Assistant über die Android-Auswahl „Teilen mit …“ (ein intent:-Link, den die App an Android
// weiterreicht), im Browser mit HTTPS über die Teilen-Funktion des Systems, sonst wird kopiert. „Als Aufgabe“ öffnet das
// Formular „Neue Aufgabe“ von peBs Familienaufgaben vorausgefüllt über der Seite (ohne Familienaufgaben fehlt der Knopf).
// Angelegte Aufgaben merkt sich peBs Familienaufgaben (ab 1.13.0, Feld „verweis“ = Schlüssel des Eintrags): In der
// Leiste steht dann auf jedem Gerät „Als Aufgabe angelegt: …“ mit Link (bei älteren Fassungen nur auf diesem Gerät).
// Karte: PebsWeitergeben.knoepfe(this, { id, titel, text, quelle, tags, aufgabe, notiz, kopieren, betreff, frist,
// geplant }) gibt die Leiste als HTML zurück – id = fester Schlüssel des Eintrags (sonst der Titel), quelle = Name der
// Integration, aufgabe = Titel der Aufgabe (sonst titel), notiz = Notiz der Aufgabe (sonst Titel, Text und Herkunft),
// kopieren = nur dieser Text beim Kopieren, frist bzw. geplant = Frist bzw. Termin der Aufgabe (JJJJ-MM-TT; das
// Formular übernimmt sie ab peBs Familienaufgaben 1.13.0). Die Klicks fängt der Baustein selbst an this.shadowRoot ab, in der Erfassungsphase – so klappt ein
// umgebender Klick-Bereich nichts auf oder zu. PebsWeitergeben.text(...teile) setzt Zeilen ohne leere Teile zusammen.
class PebsWeitergeben {
  static knoepfe(karte, e, opt = {}) {
    if (!karte || !e || !(e.titel || e.text)) return "";
    const k = PebsWeitergeben.schluessel(e);
    PebsWeitergeben.ablegen(karte, k, e);
    PebsWeitergeben.binden(karte);
    const esc = PebsWeitergeben.esc;
    const knopf = (art, icon, text, hinweis) => `<button type="button" class="pebs-wg-knopf" data-pebs-wg="${art}" data-pebs-wg-k="${k}" title="${esc(hinweis)}"><ha-icon icon="${icon}"></ha-icon><span>${text}</span></button>`;
    return `<div class="pebs-wg${opt.klasse ? ` ${esc(opt.klasse)}` : ""}" data-pebs-wg-leiste="${k}">`
      + knopf("kopieren", "mdi:content-copy", "Kopieren", "Text in die Zwischenablage kopieren")
      + knopf("teilen", "mdi:share-variant", "Teilen", "An eine App senden, z. B. WhatsApp oder E-Mail")
      + (PebsWeitergeben.aufgabenDa(karte) ? knopf("aufgabe", "mdi:clipboard-plus-outline", "Als Aufgabe", "Als Aufgabe in peBs Familienaufgaben anlegen – das Formular öffnet sich vorausgefüllt") : "")
      + PebsWeitergeben.angelegtHtml(k) + "</div>";
  }

  // Zeilen zusammensetzen: leere Teile fallen weg, Listen werden aufgelöst
  static text(...teile) {
    return teile.flat(3).map((t) => (t === null || t === undefined || t === false ? "" : String(t).trim())).filter(Boolean).join("\n");
  }

  static schluessel(e) {
    const s = `${e.quelle || ""}|${e.id || e.titel || e.text || ""}`;
    let h = 0x811c9dc5;
    for (let i = 0; i < s.length; i += 1) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return `w${h.toString(36)}`;
  }

  static ablegen(karte, k, e) {
    if (!karte.__pebsWg) karte.__pebsWg = new Map();
    const m = karte.__pebsWg;
    m.delete(k);
    m.set(k, e);
    if (m.size > 600) [...m.keys()].slice(0, 300).forEach((alt) => m.delete(alt));
  }

  static binden(karte) {
    const w = karte.shadowRoot;
    if (!w || typeof w.addEventListener !== "function") return;
    if (!w.__pebsWgBlatt) {
      try {
        w.__pebsWgBlatt = new CSSStyleSheet();
        w.__pebsWgBlatt.replaceSync(PebsWeitergeben.STIL);
      } catch (x) {
        w.__pebsWgBlatt = "ohne"; // ältere Browser: ohne eigenen Stil
      }
    }
    // Setzt eine Karte ihre Stile später neu, den eigenen wieder dazunehmen
    if (w.__pebsWgBlatt !== "ohne" && Array.isArray(w.adoptedStyleSheets) && !w.adoptedStyleSheets.includes(w.__pebsWgBlatt)) {
      try {
        w.adoptedStyleSheets = [...w.adoptedStyleSheets, w.__pebsWgBlatt];
      } catch (x) {
        /* ohne eigenen Stil */
      }
    }
    if (!PebsWeitergeben.karten) PebsWeitergeben.karten = new Set();
    PebsWeitergeben.karten.add(karte);
    PebsWeitergeben.verweiseLaden(karte);
    if (w.__pebsWgAn) return;
    w.__pebsWgAn = true;
    w.addEventListener("click", (ev) => {
      const el = ev.target && ev.target.closest ? ev.target.closest("[data-pebs-wg]") : null;
      if (!el) return;
      ev.preventDefault();
      ev.stopPropagation();
      PebsWeitergeben.klick(karte, el);
    }, true);
  }

  static async klick(karte, el) {
    const art = el.dataset.pebsWg;
    if (art === "oeffnen") {
      PebsWeitergeben.navigieren(el.getAttribute("href"));
      return;
    }
    if (el.disabled) return;
    const k = el.dataset.pebsWgK;
    const e = karte.__pebsWg && karte.__pebsWg.get(k);
    if (!e) return;
    if (art === "kopieren") {
      const ok = await PebsWeitergeben.kopieren(PebsWeitergeben.kopierText(e));
      PebsWeitergeben.meldung(karte, el, ok ? "Kopiert" : "Kopieren ging nicht", ok);
    } else if (art === "teilen") {
      await PebsWeitergeben.teilen(karte, el, e);
    } else if (art === "aufgabe") {
      await PebsWeitergeben.alsAufgabe(karte, el, e, k);
    }
  }

  static kopierText(e) {
    if (e.kopieren !== undefined && e.kopieren !== null) return String(e.kopieren);
    return [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean).join("\n\n");
  }

  static teilText(e) {
    const teile = [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean);
    if (e.quelle) teile.push(`– aus ${e.quelle} (Home Assistant)`);
    return teile.join("\n\n");
  }

  static kuerzen(t, n) {
    const x = String(t || "").trim();
    return x.length <= n ? x : `${x.slice(0, n - 1).trimEnd()}…`;
  }

  // Zwischenablage – ohne HTTPS (lokale Adresse, VPN) gibt es navigator.clipboard nicht, dann über ein Textfeld
  static async kopieren(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (x) {
      /* weiter mit dem alten Weg */
    }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(feld);
    feld.select();
    try {
      feld.setSelectionRange(0, text.length);
    } catch (x) {
      /* nicht überall nötig */
    }
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (x) {
      ok = false;
    }
    feld.remove();
    return ok;
  }

  // Android-App von Home Assistant (WebView mit der Schnittstelle „externalApp“)
  static androidApp() {
    const ua = (typeof navigator !== "undefined" && navigator.userAgent) || "";
    return !!window.externalApp || (/Android/i.test(ua) && /Home ?Assistant\//i.test(ua));
  }

  // Die WebView der Android-App kennt navigator.share nicht – dort öffnet ein intent:-Link die Auswahl „Teilen mit …“
  static async teilen(karte, el, e) {
    const titel = e.betreff || e.titel || "";
    const text = PebsWeitergeben.teilText(e);
    if (PebsWeitergeben.androidApp()) {
      const k = encodeURIComponent;
      window.location.href = `intent:#Intent;action=android.intent.action.SEND;type=text/plain;S.android.intent.extra.SUBJECT=${k(titel)};S.android.intent.extra.TEXT=${k(text)};end`;
      return;
    }
    if (navigator.share) {
      try {
        await navigator.share({ title: titel, text });
        return;
      } catch (err) {
        if (err && err.name === "AbortError") return; // Auswahl geschlossen
      }
    }
    const ok = await PebsWeitergeben.kopieren(text);
    PebsWeitergeben.meldung(karte, el, ok ? "Kopiert – in der App einfügen" : "Teilen geht hier nicht", ok);
  }

  static aufgabenDa(karte) {
    const h = karte && karte._hass;
    return !!((h && h.services && h.services.familienaufgaben)
      || (typeof customElements !== "undefined" && customElements.get(PebsWeitergeben.FA_KARTE)));
  }

  // Sprunglink zur Aufgabe auf der Seite mit der Karte von peBs Familienaufgaben (Option „Link“ der Integration)
  static faLink(hass, id) {
    const st = (hass && hass.states) || {};
    let s = st["sensor.familienaufgaben"];
    if (!s) {
      const n = Object.keys(st).find((x) => x.startsWith("sensor.familienaufgaben") && "in_planung" in ((st[x] && st[x].attributes) || {}));
      s = n ? st[n] : null;
    }
    const basis = (s && s.attributes && s.attributes.link) || "/familienaufgaben";
    return `${basis}${basis.includes("?") ? "&" : "?"}aufgabe=${encodeURIComponent(id)}`;
  }

  // Formular von peBs Familienaufgaben vorausgefüllt über dieser Seite (ab Familienaufgaben 1.10.0); ältere Fassungen
  // legen nach Rückfrage direkt an. Abbrechen, Schließen oder die Zurück-Taste legen nichts an.
  static async alsAufgabe(karte, el, e, k) {
    const hass = karte._hass;
    const vorlage = {
      titel: PebsWeitergeben.kuerzen(String(e.aufgabe || e.titel || e.text || "").replace(/\s+/g, " "), 120),
      notiz: PebsWeitergeben.kuerzen(e.notiz || PebsWeitergeben.teilText(e), 5000),
      tags: Array.isArray(e.tags) ? e.tags : e.tags ? [e.tags] : [],
      quelle: e.quelle || "",
      verweis: k,
    };
    const tag = (x) => (/^\d{4}-\d{2}-\d{2}$/.test(String(x || "")) ? String(x) : "");
    if (tag(e.frist)) vorlage.frist = tag(e.frist);
    if (tag(e.geplant)) vorlage.geplant = tag(e.geplant);
    const K = typeof customElements !== "undefined" ? customElements.get(PebsWeitergeben.FA_KARTE) : null;
    let r = null;
    el.disabled = true;
    try {
      if (K && typeof K.neueAufgabe === "function") {
        r = await K.neueAufgabe(hass, vorlage); // null = abgebrochen
      } else if (hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.speichern) {
        // eslint-disable-next-line no-alert
        if (!confirm(`Aufgabe „${vorlage.titel}“ in peBs Familienaufgaben anlegen?`)) return;
        const aufgabe = { titel: vorlage.titel, notiz: vorlage.notiz, tags: vorlage.tags };
        if (vorlage.frist) aufgabe.frist = vorlage.frist;
        if (vorlage.geplant) aufgabe.geplant = vorlage.geplant;
        aufgabe.verweis = k;
        const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "speichern", service_data: { aufgabe }, return_response: true });
        const a = (w && w.response) || {};
        if (!a.ok || !a.aufgabe) throw new Error(a.fehler || "Speichern ging nicht.");
        r = { id: a.aufgabe.id, titel: a.aufgabe.titel };
        PebsWeitergeben.meldung(karte, el, "Aufgabe angelegt", true);
      } else {
        PebsWeitergeben.meldung(karte, el, "peBs Familienaufgaben fehlt", false);
      }
    } catch (err) {
      PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
    } finally {
      el.disabled = false;
    }
    if (r && r.id) {
      const mitVerweis = !!(hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.verweise);
      PebsWeitergeben.merken(k, { id: r.id, titel: r.titel || vorlage.titel, link: r.link || PebsWeitergeben.faLink(hass, r.id), verweis: mitVerweis });
      PebsWeitergeben.angelegtZeigen(karte, k);
      PebsWeitergeben.verweiseLaden(karte, true);
    }
  }

  // Angelegte Aufgaben aus peBs Familienaufgaben (ab 1.13.0): Verweis → { id, titel, status, link } – für alle Karten
  // der Seite zusammen, höchstens einmal je Minute (sofort = nach dem Anlegen); ohne den Dienst bleibt es beim Gerät
  static async verweiseLaden(karte, sofort = false) {
    const hass = karte && karte._hass;
    if (!hass || !hass.services || !hass.services.familienaufgaben || !hass.services.familienaufgaben.verweise) return;
    const s = PebsWeitergeben.server || (PebsWeitergeben.server = { zeit: 0, laeuft: null, liste: null });
    if (s.laeuft) {
      if (!sofort) return;
      await s.laeuft;
    }
    if (!sofort && Date.now() - s.zeit < 60000) return;
    const start = Date.now();
    s.zeit = start;
    s.laeuft = (async () => {
      try {
        const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "verweise", service_data: {}, return_response: true });
        const v = w && w.response && w.response.verweise;
        if (v && typeof v === "object") {
          s.liste = v;
          s.stand = start;
        }
      } catch (x) {
        /* ohne Liste: nur, was dieses Gerät sich gemerkt hat */
      }
    })();
    await s.laeuft;
    s.laeuft = null;
    for (const k of [...PebsWeitergeben.karten || []]) {
      if (!k.isConnected) PebsWeitergeben.karten.delete(k);
      else if (k.shadowRoot && typeof k.shadowRoot.querySelectorAll === "function") {
        k.shadowRoot.querySelectorAll("[data-pebs-wg-leiste]").forEach((l) => PebsWeitergeben.angelegtZeigen(k, l.dataset.pebsWgLeiste));
      }
    }
  }

  // Aufgabe zu einem Eintrag: aus peBs Familienaufgaben (jedes Gerät), sonst was sich dieses Gerät gemerkt hat
  static angelegt(k) {
    const liste = PebsWeitergeben.server && PebsWeitergeben.server.liste;
    const a = liste && liste[k];
    if (a && a.id) return { id: a.id, titel: a.titel, link: a.link, erledigt: a.status === "erledigt" };
    const g = PebsWeitergeben.gemerkt()[k] || null;
    // mit Verweis angelegt, laut der Liste (geholt nach dem Anlegen) aber nicht mehr da: inzwischen gelöscht
    if (g && g.verweis && liste && (PebsWeitergeben.server.stand || 0) > (g.zeit || 0)) return null;
    return g;
  }

  // Angelegte Aufgaben je Eintrag – nur auf diesem Gerät (Browser bzw. App)
  static gemerkt() {
    if (!PebsWeitergeben.liste) {
      let d = {};
      try {
        d = JSON.parse(window.localStorage.getItem(PebsWeitergeben.SPEICHER) || "{}") || {};
      } catch (x) {
        d = {};
      }
      PebsWeitergeben.liste = d && typeof d === "object" ? d : {};
    }
    return PebsWeitergeben.liste;
  }

  static merken(k, a) {
    PebsWeitergeben.liste = null; // andere Karten haben vielleicht inzwischen etwas gemerkt
    const d = PebsWeitergeben.gemerkt();
    d[k] = { ...a, zeit: Date.now() };
    const alle = Object.entries(d);
    if (alle.length > 300) alle.sort((x, y) => (x[1].zeit || 0) - (y[1].zeit || 0)).slice(0, alle.length - 300).forEach(([n]) => delete d[n]);
    try {
      window.localStorage.setItem(PebsWeitergeben.SPEICHER, JSON.stringify(d));
    } catch (x) {
      /* ohne Speicher nur bis zum Neuladen */
    }
  }

  static angelegtHtml(k) {
    const a = PebsWeitergeben.angelegt(k);
    if (!a || !a.link) return "";
    const esc = PebsWeitergeben.esc;
    return `<span class="pebs-wg-angelegt"><ha-icon icon="mdi:clipboard-check-outline"></ha-icon><span>Als Aufgabe angelegt: <a href="${esc(a.link)}" data-pebs-wg="oeffnen" title="In peBs Familienaufgaben öffnen">${esc(a.titel || "öffnen")}</a>${a.erledigt ? " · erledigt" : ""}</span></span>`;
  }

  static angelegtZeigen(karte, k) {
    const w = karte.shadowRoot;
    if (!w || typeof w.querySelectorAll !== "function") return;
    w.querySelectorAll(`[data-pebs-wg-leiste="${k}"]`).forEach((l) => {
      const alt = l.querySelector(".pebs-wg-angelegt");
      if (alt) alt.remove();
      l.insertAdjacentHTML("beforeend", PebsWeitergeben.angelegtHtml(k));
    });
  }

  // Kurze Rückmeldung am Knopf (ist er inzwischen neu gezeichnet, am neuen)
  static meldung(karte, el, text, ok = true) {
    const w = karte.shadowRoot;
    if (el && !el.isConnected && w && typeof w.querySelector === "function") {
      el = w.querySelector(`[data-pebs-wg="${el.dataset.pebsWg}"][data-pebs-wg-k="${el.dataset.pebsWgK}"]`) || el;
    }
    if (!el || !el.isConnected) return;
    if (el.__pebsWgVorher === undefined) el.__pebsWgVorher = el.innerHTML;
    el.innerHTML = `<ha-icon icon="${ok ? "mdi:check" : "mdi:alert-circle-outline"}"></ha-icon><span>${PebsWeitergeben.esc(text)}</span>`;
    el.classList.toggle("pebs-wg-ok", !!ok);
    el.classList.toggle("pebs-wg-fehler", !ok);
    clearTimeout(el.__pebsWgUhr);
    el.__pebsWgUhr = setTimeout(() => {
      el.innerHTML = el.__pebsWgVorher;
      el.__pebsWgVorher = undefined;
      el.classList.remove("pebs-wg-ok", "pebs-wg-fehler");
    }, 2500);
  }

  static navigieren(pfad) {
    if (!pfad) return;
    if (/^https?:/i.test(pfad)) {
      window.open(pfad, "_blank", "noopener");
      return;
    }
    window.history.pushState(null, "", pfad);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  static esc(s) {
    return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
}
PebsWeitergeben.FA_KARTE = "familienaufgaben-karte";
PebsWeitergeben.SPEICHER = "pebs-weitergeben-aufgaben";
PebsWeitergeben.liste = null;
PebsWeitergeben.server = null; // angelegte Aufgaben laut peBs Familienaufgaben (für alle Karten der Seite)
PebsWeitergeben.karten = null; // Karten mit Leisten – nach dem Laden der Liste die Hinweise auffrischen
PebsWeitergeben.STIL = `.pebs-wg { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin:8px 0 2px; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf { all:unset; box-sizing:border-box; display:inline-flex; align-items:center; gap:5px; min-height:30px;
    padding:4px 12px; margin:0; border-radius:16px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.85rem; line-height:1.2;
    white-space:nowrap; color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:0; color:inherit; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:hover { background:rgba(var(--rgb-primary-color, 3, 169, 244), .08); }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf[disabled] { opacity:.55; cursor:progress; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-ok { color:var(--success-color, #43a047); border-color:currentColor; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-fehler { color:var(--error-color, #db4437); border-color:currentColor; white-space:normal; }
  .pebs-wg .pebs-wg-angelegt { flex-basis:100%; display:flex; align-items:center; gap:6px; font-size:.82rem; color:var(--secondary-text-color, #727272); }
  .pebs-wg .pebs-wg-angelegt ha-icon { --mdc-icon-size:16px; width:16px; height:16px; display:inline-flex; flex:none; margin:0; color:var(--success-color, #43a047); }
  .pebs-wg .pebs-wg-angelegt a { color:var(--primary-color, #03a9f4); cursor:pointer; text-decoration:none; }
  @media print { .pebs-wg { display:none !important; } }`;
// ------------------------------------------------------------------ Ende „Weitergeben“

// ------------------------------------------------------------------ Verbund (gleich in allen peBs-Karten)
// peBs-Verbund: Unter jedem Eintrag (Meldung, Hinweis, Aufgabe, Frage …) steht eingeklappt eine Kurzzeile „Dazu in
// anderen Integrationen: …“ – was die Zentrale im peBs Assistenten (Dienst zusammenhang, ab Assistent 1.69.0) zu
// diesem Eintrag in den anderen peBs-Integrationen findet: dieselbe Sache dort (mit Stand), Buchungen, Bestellungen,
// Dokumente, Mails, Claude-Fragen und Aufgaben. Antippen klappt alles auf, „Öffnen“ springt zum Eintrag. Wurde
// dieselbe Sache woanders erledigt, steht darunter „Erledigt in … am …“. Ohne die Zentrale fehlt die Zeile; findet
// sie nichts, auch.
// Karte: PebsVerbund.html(karte, { herkunft, id, schluessel, bezuege }) gibt die Zeile als HTML zurück – herkunft =
// Domain der Integration, id = Kennung des Eintrags dort, schluessel = Schlüssel aus „Weitergeben“
// (PebsWeitergeben.schluessel, daran hängen Claude-Fragen und Aufgaben), bezuege = Liste „art:wert“ (buchung:…,
// vertrag:…, bestellnr:…, vertragsnr:…, paperless:…, mail:…; Beschreibung in docs/verbund.md im Repo
// peBs-ha-assistent). Die Kurzzeilen aller gezeigten Einträge holt der Baustein gesammelt mit einem Aufruf kurz nach
// dem Zeichnen (gemerkt PebsVerbund.MERKEN_MS), das Aufgeklappte beim Antippen. Er zeichnet nur seine eigene Zeile
// neu – die Karte muss dafür nichts tun. Klicks fängt er an this.shadowRoot ab (Erfassungsphase).
// Buchungen an Ort und Stelle (ab 02.01.2027, statt Sprung in die Kontoauszüge): PebsVerbund.buchungen(karte, id, filter,
// text) gibt eine Zeile „Buchungen: <text>“ zurück, die beim Antippen die Buchungen aus peBs Kontoauszüge darunter zeigt –
// filter wie im Dienst „buchungen“ (suche, ids, vertraege …). Fehlt peBs Kontoauszüge, fehlt die Zeile.
class PebsVerbund {
  static html(karte, e) {
    if (!karte || !e || !e.herkunft || !e.id || !PebsVerbund.da(karte)) return "";
    const k = PebsVerbund.schluessel(e);
    PebsVerbund.eintraege.set(k, {
      herkunft: String(e.herkunft), id: String(e.id), schluessel: e.schluessel ? String(e.schluessel) : "",
      bezuege: (Array.isArray(e.bezuege) ? e.bezuege : []).map(String).slice(0, 80),
    });
    PebsVerbund.binden(karte);
    PebsVerbund.planen(karte, k);
    return `<div class="pebs-vb" data-pebs-vb="${k}">${PebsVerbund.zeile(k)}</div>`;
  }

  static da(karte) {
    const s = karte && karte._hass && karte._hass.services;
    return !!(s && s.pebs_assistent && s.pebs_assistent.zusammenhang);
  }

  static schluessel(e) {
    const s = `${e.herkunft}|${e.id}`;
    let h = 0x811c9dc5;
    for (let i = 0; i < s.length; i += 1) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return `v${h.toString(36)}`;
  }

  // Kurzzeile (zugeklappt) bzw. alles (aufgeklappt)
  static zeile(k) {
    const esc = PebsVerbund.esc;
    const r = PebsVerbund.cache.get(k);
    if (!r || !r.daten) return "";
    const d = r.daten;
    const erledigt = d.erledigt && d.erledigt.text
      ? `<div class="pebs-vb-erledigt"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>${esc(d.erledigt.text)}</span></div>` : "";
    if (!d.anzahl) return erledigt;
    const auf = PebsVerbund.offen.has(k);
    const kopf = `<div class="pebs-vb-kopf" data-pebs-vb-auf="${k}"${PebsKlappen.kopf(auf, true)} role="button" tabindex="0" title="${auf ? "Zuklappen" : "Alles zeigen, was die anderen peBs-Integrationen dazu wissen"}">`
      + `<ha-icon icon="mdi:link-variant"></ha-icon><span><b>Dazu in anderen Integrationen:</b> ${esc(d.kurz || `${d.anzahl} Treffer`)}</span></div>`;
    return kopf + erledigt + (auf ? `<div class="pebs-vb-inhalt">${PebsVerbund.voll(k)}</div>${PebsKlappen.fuss(`data-pebs-vb-auf="${k}"`)}` : "");
  }

  // Zeile „Buchungen“, die sich an Ort und Stelle öffnet
  static buchungen(karte, id, filter, text = "") {
    if (!karte?._hass?.services?.pebs_kontoauszuege?.buchungen || !filter) return "";
    const k = `b${PebsVerbund.schluessel({ herkunft: "buchungen", id: `${id}|${JSON.stringify(filter)}` })}`;
    const alt = PebsVerbund.listen.get(k) || {};
    PebsVerbund.listen.set(k, { ...alt, filter, text, zeigen: alt.zeigen || 25 });
    PebsVerbund.binden(karte);
    return `<div class="pebs-vb pebs-vb-b" data-pebs-vb="${k}">${PebsVerbund.buchZeile(k)}</div>`;
  }

  static buchZeile(k) {
    const esc = PebsVerbund.esc;
    const e = PebsVerbund.listen.get(k);
    if (!e) return "";
    const auf = PebsVerbund.offen.has(k);
    const kopf = `<div class="pebs-vb-kopf" data-pebs-vb-auf="${k}"${PebsKlappen.kopf(auf, true)} role="button" tabindex="0" aria-expanded="${auf}"><ha-icon icon="mdi:bank-outline"></ha-icon><span><b>Buchungen:</b> ${esc(e.text || "aus den Kontoauszügen")}</span></div>`;
    if (!auf) return kopf;
    const r = e.r;
    const eur = (v) => `${Number(v || 0).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;
    const tag = (s) => String(s || "").slice(0, 10).split("-").reverse().join(".");
    const liste = (r && r.buchungen) || [];
    const innen = e.fehler ? `<div class="pebs-vb-klein">${esc(e.fehler)}</div>` : !r ? `<div class="pebs-vb-klein">Buchungen werden geladen …</div>`
      : liste.map((b) => {
        const fund = b.zweck_fund || {};
        return `<div class="pebs-vb-buchung"><div class="pebs-vb-btitel"><b>${esc(b.name_eigen || b.gegenpartei || "Buchung")}</b><b class="${b.betrag < 0 ? "minus" : "plus"}">${eur(b.betrag)}</b></div>`
          + `<div class="pebs-vb-klein">${tag(b.datum)} · ${esc(b.konto || "")} · ${esc(b.kategorie || "")}${b.umbuchung ? " · Umbuchung, zählt nicht mit" : ""}</div>`
          + `<div>${b.betrag > 0 ? "Absender" : "Empfänger"}: <b>${esc(b.empfaenger || b.gegenpartei || "nicht angegeben")}</b></div>`
          + (fund.text ? `<div class="pebs-vb-zweck">${esc(fund.text)}</div>` : "")
          + (b.zweck ? `<div class="${fund.text ? "pebs-vb-klein" : "pebs-vb-zweck"}">${esc(b.zweck)}</div>` : fund.text ? "" : `<div class="minus">Kein Verwendungszweck angegeben</div>`)
          + (b.notiz ? `<div class="pebs-vb-klein">Notiz: ${esc(b.notiz)}</div>` : "") + "</div>";
      }).join("") || `<div class="pebs-vb-klein">Keine passende Buchung in den Kontoauszügen gefunden.</div>`;
    const rest = r ? r.anzahl - liste.length : 0;
    return `${kopf}<div class="pebs-vb-inhalt">${innen}${rest > 0 ? `<div><button type="button" class="pebs-vb-mehr" data-pebs-vb-mehr="${k}" data-pebs-weiter>Weitere ${Math.min(50, rest)} von ${rest} zeigen</button></div>` : ""}</div>${PebsKlappen.fuss(`data-pebs-vb-auf="${k}"`)}`;
  }

  static async buchLaden(karte, k) {
    const e = PebsVerbund.listen.get(k);
    if (!e || !karte?._hass) return;
    try {
      const w = await karte._hass.callWS({ type: "call_service", domain: "pebs_kontoauszuege", service: "buchungen", service_data: { sortierung: "datum_ab", ...e.filter, pro_seite: e.zeigen }, return_response: true });
      PebsVerbund.listen.set(k, { ...PebsVerbund.listen.get(k), r: (w && w.response) || { buchungen: [], anzahl: 0 }, fehler: "" });
    } catch (x) {
      PebsVerbund.listen.set(k, { ...PebsVerbund.listen.get(k), fehler: `Buchungen nicht geladen: ${x.message || x}` });
    }
    PebsVerbund.zeichnen(k);
  }

  // Treffer aus den Kontoauszügen: statt „Öffnen“ die Buchung bzw. die Zahlungen des Vertrags gleich dort
  static buchTreffer(t) {
    const q = new URLSearchParams(String(t.link?.pfad || "").split("?")[1] || "");
    const suche = q.get("pebs_suche"), vertrag = q.get("pebs_vertrag");
    const karte = PebsVerbund.karteZuletzt || [...PebsVerbund.karten][0];
    if ((!suche && !vertrag) || !/kontoausz/i.test(t.domain || "") && !vertrag) return "";
    return PebsVerbund.buchungen(karte, `treffer:${suche || vertrag}`, suche ? { suche } : { vertraege: [vertrag] }, suche ? "diese Buchung ganz" : "alle Zahlungen dieses Vertrags");
  }

  static voll(k) {
    const esc = PebsVerbund.esc;
    const r = PebsVerbund.cache.get(k);
    const v = r && r.voll;
    if (!v) return `<div class="pebs-vb-klein">${r && r.vollFehler ? esc(r.vollFehler) : "Wird geladen …"}</div>`;
    const gruppen = v.gruppen || [];
    if (!gruppen.length) return `<div class="pebs-vb-klein">Nichts mehr gefunden.</div>`;
    return gruppen.map((g) => `<div class="pebs-vb-gruppe"><div class="pebs-vb-gname">${g.icon ? `<ha-icon icon="${esc(g.icon)}"></ha-icon>` : ""}${esc(g.name || g.domain || "")}</div>`
      + (g.treffer || []).map((t) => {
        const stand = t.status_text ? `<span class="pebs-vb-stand${t.status && t.status !== "offen" ? " zu" : ""}">${esc(t.status_text)}</span>` : "";
        const buch = PebsVerbund.buchTreffer({ ...t, domain: g.domain || t.domain || "" });
        const link = !buch && t.link && t.link.pfad ? `<a href="#" data-pebs-vb-link="${esc(t.link.pfad)}" title="Dort öffnen">Öffnen</a>` : "";
        return `<div class="pebs-vb-treffer"><div class="pebs-vb-titel">${esc(t.titel || "")}${stand}${link}</div>${t.text ? `<div class="pebs-vb-text">${esc(t.text)}</div>` : ""}${buch}</div>`;
      }).join("") + "</div>").join("");
  }

  // Kurzzeilen gesammelt holen: alle Einträge der Karte ohne frische Antwort mit einem Aufruf
  static planen(karte, k) {
    const r = PebsVerbund.cache.get(k);
    if (r && (r.laedt || Date.now() - r.zeit < PebsVerbund.MERKEN_MS)) return;
    PebsVerbund.wartend.add(k);
    PebsVerbund.karteZuletzt = karte;
    clearTimeout(PebsVerbund.uhr);
    PebsVerbund.uhr = setTimeout(() => PebsVerbund.laden(), 80);
  }

  static async laden() {
    const karte = PebsVerbund.karteZuletzt;
    const hass = karte && karte._hass;
    const keys = [...PebsVerbund.wartend].slice(0, 120);
    PebsVerbund.wartend.clear();
    if (!hass || typeof hass.callWS !== "function" || !keys.length) return;
    const liste = keys.map((k) => ({ ref: k, ...PebsVerbund.eintraege.get(k) })).filter((e) => e.herkunft);
    keys.forEach((k) => PebsVerbund.cache.set(k, { ...(PebsVerbund.cache.get(k) || {}), laedt: true, zeit: Date.now() }));
    let antwort = null;
    try {
      const w = await hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "zusammenhang", service_data: { eintraege: liste }, return_response: true });
      antwort = (w && w.response && w.response.eintraege) || {};
    } catch (x) {
      antwort = {};
    }
    keys.forEach((k) => {
      const alt = PebsVerbund.cache.get(k) || {};
      PebsVerbund.cache.set(k, { ...alt, laedt: false, zeit: Date.now(), daten: antwort[k] || { anzahl: 0 }, voll: alt.voll && antwort[k] ? alt.voll : null });
      PebsVerbund.zeichnen(k);
    });
  }

  static async vollLaden(karte, k) {
    const hass = karte && karte._hass;
    const e = PebsVerbund.eintraege.get(k);
    if (!hass || !e) return;
    try {
      const w = await hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "zusammenhang", service_data: { eintraege: [{ ref: k, ...e }], voll: true }, return_response: true });
      const d = w && w.response && w.response.eintraege && w.response.eintraege[k];
      const alt = PebsVerbund.cache.get(k) || {};
      PebsVerbund.cache.set(k, { ...alt, daten: d || alt.daten, voll: d || { gruppen: [] }, vollFehler: "", zeit: Date.now() });
    } catch (x) {
      const alt = PebsVerbund.cache.get(k) || {};
      PebsVerbund.cache.set(k, { ...alt, vollFehler: `Nicht geladen: ${x.message || x}` });
    }
    PebsVerbund.zeichnen(k);
  }

  // nur die eigene Zeile neu zeichnen – in allen Karten, die sie zeigen
  static zeichnen(k) {
    for (const karte of PebsVerbund.karten) {
      const w = karte.shadowRoot;
      if (!w || typeof w.querySelectorAll !== "function") continue;
      w.querySelectorAll(`[data-pebs-vb="${k}"]`).forEach((el) => { el.innerHTML = PebsVerbund.listen.has(k) ? PebsVerbund.buchZeile(k) : PebsVerbund.zeile(k); });
    }
  }

  static binden(karte) {
    PebsVerbund.karten.add(karte);
    const w = karte.shadowRoot;
    if (!w || typeof w.addEventListener !== "function") return;
    if (!w.__pebsVbBlatt) {
      try {
        w.__pebsVbBlatt = new CSSStyleSheet();
        w.__pebsVbBlatt.replaceSync(PebsVerbund.STIL);
      } catch (x) {
        w.__pebsVbBlatt = "ohne";
      }
    }
    if (w.__pebsVbBlatt !== "ohne" && Array.isArray(w.adoptedStyleSheets) && !w.adoptedStyleSheets.includes(w.__pebsVbBlatt)) {
      try {
        w.adoptedStyleSheets = [...w.adoptedStyleSheets, w.__pebsVbBlatt];
      } catch (x) {
        /* ohne eigenen Stil */
      }
    }
    if (w.__pebsVbAn) return;
    w.__pebsVbAn = true;
    const handeln = (ev) => {
      const t = ev.target && ev.target.closest ? ev.target : null;
      if (!t) return;
      const link = t.closest("[data-pebs-vb-link]");
      const mehr = t.closest("[data-pebs-vb-mehr]");
      const auf = link || mehr ? null : t.closest("[data-pebs-vb-auf]");
      if (!link && !auf && !mehr) return;
      if (ev.type === "keydown" && ev.key !== "Enter" && ev.key !== " ") return;
      ev.preventDefault();
      ev.stopPropagation();
      if (link) {
        PebsVerbund.navigieren(link.dataset.pebsVbLink);
        return;
      }
      if (mehr) {
        const e = PebsVerbund.listen.get(mehr.dataset.pebsVbMehr);
        if (e) e.zeigen += 50;
        PebsVerbund.buchLaden(karte, mehr.dataset.pebsVbMehr);
        return;
      }
      const k = auf.dataset.pebsVbAuf;
      if (PebsVerbund.offen.has(k)) PebsVerbund.offen.delete(k);
      else {
        PebsVerbund.offen.add(k);
        const r = PebsVerbund.cache.get(k);
        if (PebsVerbund.listen.has(k)) PebsVerbund.buchLaden(karte, k);
        else if (!r || !r.voll) PebsVerbund.vollLaden(karte, k);
      }
      PebsVerbund.zeichnen(k);
    };
    w.addEventListener("click", handeln, true);
    w.addEventListener("keydown", handeln, true);
  }

  static navigieren(pfad) {
    if (!pfad) return;
    window.history.pushState(null, "", pfad);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  // nach einer eigenen Antwort (Erledigt, Ignorieren …): Kurzzeilen neu holen
  static vergessen() {
    PebsVerbund.cache.clear();
  }

  static esc(s) {
    return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
}
PebsVerbund.MERKEN_MS = 120000;
PebsVerbund.eintraege = new Map(); // Schlüssel → { herkunft, id, schluessel, bezuege }
PebsVerbund.cache = new Map(); // Schlüssel → { zeit, laedt, daten, voll, vollFehler }
PebsVerbund.listen = new Map(); // Buchungen an Ort und Stelle: Schlüssel → { filter, text, zeigen, r, fehler }
PebsVerbund.offen = new Set();
PebsVerbund.wartend = new Set();
PebsVerbund.karten = new Set();
PebsVerbund.karteZuletzt = null;
PebsVerbund.uhr = null;
PebsVerbund.STIL = `.pebs-vb { margin:6px 0 0; font-size:.85rem; line-height:1.35; }
  .pebs-vb:empty { display:none; }
  .pebs-vb .pebs-vb-kopf { min-height:34px; box-sizing:border-box; }
  .pebs-vb .pebs-vb-buchung { padding:5px 0; border-bottom:1px solid var(--divider-color, #ddd); overflow-wrap:anywhere; color:var(--primary-text-color, #212121); }
  .pebs-vb .pebs-vb-btitel { display:flex; justify-content:space-between; gap:10px; }
  .pebs-vb .pebs-vb-btitel .minus, .pebs-vb .minus { color:var(--error-color, #db4437); } .pebs-vb .plus { color:var(--success-color, #43a047); }
  .pebs-vb .pebs-vb-zweck { color:var(--info-color, #039be5); font-weight:500; }
  .pebs-vb .pebs-vb-mehr { font:inherit; font-size:.8rem; border:1px solid var(--divider-color, #ddd); border-radius:14px; padding:4px 10px; cursor:pointer;
    background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
  .pebs-vb .pebs-vb-kopf { display:flex; align-items:center; gap:6px; padding:5px 8px; border-radius:8px; cursor:pointer;
    border:1px dashed var(--divider-color, #ddd); color:var(--secondary-text-color, #727272); -webkit-user-select:none; user-select:none; }
  .pebs-vb .pebs-vb-kopf:hover { background:rgba(var(--rgb-primary-color, 3, 169, 244), .06); }
  .pebs-vb .pebs-vb-kopf:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
  .pebs-vb .pebs-vb-kopf b { color:var(--primary-text-color, #212121); font-weight:600; }
  .pebs-vb .pebs-vb-kopf > span { flex:1; min-width:0; overflow-wrap:anywhere; }
  .pebs-vb ha-icon { --mdc-icon-size:16px; width:16px; height:16px; display:inline-flex; flex:none; margin:1px 0 0; }
  .pebs-vb .pebs-vb-kopf > ha-icon:first-child { color:var(--primary-color, #03a9f4); }
  .pebs-vb .pebs-vb-erledigt { display:flex; align-items:center; gap:6px; margin:4px 2px 0; color:var(--success-color, #43a047); font-size:.82rem; }
  .pebs-vb .pebs-vb-inhalt { margin:4px 0 0 10px; padding-left:10px; border-left:2px solid var(--divider-color, #ddd); display:flex; flex-direction:column; gap:8px; }
  .pebs-vb .pebs-vb-gname { display:flex; align-items:center; gap:5px; font-weight:600; font-size:.8rem; color:var(--secondary-text-color, #727272);
    text-transform:none; margin-bottom:2px; }
  .pebs-vb .pebs-vb-treffer { padding:3px 0; }
  .pebs-vb .pebs-vb-titel { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px; color:var(--primary-text-color, #212121); overflow-wrap:anywhere; }
  .pebs-vb .pebs-vb-titel a { color:var(--primary-color, #03a9f4); text-decoration:none; font-size:.8rem; cursor:pointer; }
  .pebs-vb .pebs-vb-text { font-size:.8rem; color:var(--secondary-text-color, #727272); white-space:pre-line; overflow-wrap:anywhere; }
  .pebs-vb .pebs-vb-stand { font-size:.72rem; padding:0 6px; border-radius:8px; border:1px solid var(--warning-color, #ffa600); color:var(--warning-color, #ffa600); }
  .pebs-vb .pebs-vb-stand.zu { border-color:var(--success-color, #43a047); color:var(--success-color, #43a047); }
  .pebs-vb .pebs-vb-klein { font-size:.8rem; color:var(--secondary-text-color, #727272); }
  @media print { .pebs-vb { display:none !important; } }`;
// ------------------------------------------------------------------ Ende „Verbund“

class PebsVersicherungenKarte extends HTMLElement {
  // Rückmeldung beim Speichern (Knopf blinkt, dann ✓ oder ✗)
  get _sp() {
    if (!this.__sp) this.__sp = new PebsSpeichern(this.shadowRoot);
    return this.__sp;
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    PebsPosition.anbinden(this.shadowRoot);
    this._mk = new PebsMarkieren(this.shadowRoot, { tips: ".tooltip" });
    PebsLeeren.anbinden(this.shadowRoot); // ✕ zum Leeren in allen Eingabe- und Suchfeldern
    PebsReiter.anbinden(this.shadowRoot); // Reiterleiste bleibt beim Neuzeichnen, wo sie ist
    PebsFuerDich.anbinden(this.shadowRoot); // Kasten „Für dich“ unter Abschnitten, die nur etwas auflisten
    PebsAuswahl.anbinden(this.shadowRoot, 'select.st-wahl, select[name="sparte"]'); // helles Feld mit Liste
    PebsAz.anbinden(this.shadowRoot); // Auswahllisten von A bis Z
    PebsKlappen.anbinden(this.shadowRoot); // Doppelpfeil und Zeile „Zuklappen“ an allem Aufklappbaren
    PebsEinblenden.fuer(this).aktionen = (el) => /^(zu-vertrag|zu-befund|zu-eintrag|alle-befunde|reiter-hier)$/.test(el.dataset.aktion || "");
    PebsEinblenden.fuer(this).orte = ".knoepfe, li, .klein, .befund.kurz, .dok-grund, .frist-zeile, tr, p";
    PebsAktualisieren.anbinden(this.shadowRoot); // animierte Aktualisieren-Knöpfe
    this._tab = "uebersicht";
    this._offen = new Set();
    this._filter = { status: "laufend", person: "", kategorie: "" };
    this._d = null;
    this._fehler = null;
    this._breite = 600;
    this._links = {};
    // Rückfragen: angefangene Texte und Zeitpunkte je Bezug, aufgeklappte Formulare, neue Antworten
    this._entwurf = {};
    this._frageAuf = new Set();
    this._antwortAuf = new Set(); // „Ort|Rückfrage“, unter denen das Feld „Antworten“ offen ist
    this._neuGezeigt = new Set();
    this._zuLesen = new Set();
    this._gelesenGesendet = new Set();
    this._rfZ = { tab: {}, key: {} }; // orange Zahlen (Fragen an Claude), je Darstellung neu
    // Originalwortlaut der Tarife: geladene Texte („Vertrag:Nr“) und aufgeklappte Abschnitte
    this._tarifTexte = {};
    this._tarifAuf = new Set();
    this._zielBefund = null;
    this._zielEintrag = null;
  }

  static getStubConfig() { return {}; }

  setConfig(config) {
    this._config = config || {};
    if (this._config.tab) this._tab = this._config.tab;
  }

  getCardSize() { return 14; }

  connectedCallback() {
    // ab 1.25.0 (peBs-Verbund): Link aus einer anderen peBs-Karte – Befund bzw. Vertrag aufgeklappt zeigen
    if (!this._ortHoerer) this._ortHoerer = () => setTimeout(() => this._sprungLesen(), 0);
    window.addEventListener("location-changed", this._ortHoerer);
    window.addEventListener("popstate", this._ortHoerer);
    this._sprungLesen();
    if (!this._beobachter) {
      this._beobachter = new ResizeObserver((e) => {
        const b = Math.floor(e[0].contentRect.width);
        if (b > 0 && Math.abs(b - this._breite) > 24) {
          this._breite = b;
          clearTimeout(this._rz);
          this._rz = setTimeout(() => this._render(), 150);
        }
      });
      this._beobachter.observe(this);
    }
  }

  disconnectedCallback() {
    if (this._beobachter) { this._beobachter.disconnect(); this._beobachter = null; }
    if (this._ortHoerer) {
      window.removeEventListener("location-changed", this._ortHoerer);
      window.removeEventListener("popstate", this._ortHoerer);
    }
  }

  _sprungLesen() {
    const q = new URLSearchParams(location.search);
    const befund = q.get("pebs_befund");
    const vertrag = q.get("pebs_vertrag");
    const k = befund || vertrag ? location.pathname + location.search : "";
    if (!k || k === this._sprungZuletzt) return;
    this._sprungZuletzt = k;
    this._sprung = befund ? { art: "befund", id: befund } : { art: "vertrag", id: vertrag };
    this._sprungAusfuehren();
  }

  _sprungAusfuehren() {
    const sp = this._sprung;
    if (!sp || !this._d || !this.shadowRoot) return;
    this._sprung = null;
    if (sp.art === "befund") return this._zuBefund(sp.id);
    this._tab = "vertraege";
    if (this._filter) this._filter.status = "alle";
    this._offen.add(sp.id);
    this._render();
    const ziel = this.shadowRoot.querySelector(`[data-vertrag="${CSS.escape(sp.id)}"]`);
    if (ziel) requestAnimationFrame(() => PebsPosition.zeigen(ziel, { oben: true }));
  }

  // Aktualisieren-Knopf: holt die Integration gerade Daten (auch nach Zeitplan oder von einem anderen Gerät aus), dreht er sich
  _akLaeuft(an) {
    const wert = an ? "laeuft" : "";
    this.shadowRoot?.querySelectorAll?.('[data-aktion="aktualisieren"][data-pebs-ak]').forEach((k) => {
      if (k.getAttribute("data-pebs-ak") !== wert) k.setAttribute("data-pebs-ak", wert);
    });
  }

  set hass(hass) {
    const erst = !this._hass;
    this._hass = hass;
    this._akLaeuft(hass.states[STATUS_SENSOR]?.state === "holt");
    const attr = hass.states[STATUS_SENSOR]?.attributes || {};
    const stand = [attr.letzter_lauf, attr.rueckfragen_stand].filter(Boolean).join("|");
    const dunkel = !!hass.themes?.darkMode;
    if (dunkel !== this._dunkel) { this._dunkel = dunkel; if (this._d) this._render(); }
    if (erst || (stand && stand !== this._stand)) {
      this._stand = stand;
      this._laden();
    }
  }

  get _farben() { return this._dunkel ? FARBEN.dunkel : FARBEN.hell; }
  _katFarbe(k) { const i = KAT_REIHE.indexOf(k); return this._farben[i >= 0 ? i : 7]; }
  _katName(k) { return (this._d?.kategorien || {})[k] || k; }
  _person(p) { return (this._d?.personen || []).find((x) => x.id === p)?.name || String(p).split(".").pop(); }

  async _laden() {
    if (!this._hass || this._laedt) return;
    this._laedt = true;
    try {
      const r = await this._hass.callWS({ type: "call_service", domain: DOMAIN, service: "daten", service_data: {}, return_response: true });
      const neu = r.response || r;
      if (neu?.stand !== this._d?.stand) this._tarifTexte = {};  // neue Auswertung: Tarife können sich verschoben haben
      this._d = neu;
      this._fehler = null;
      await this._linksSignieren();
    } catch (err) {
      this._fehler = err?.message || String(err);
    }
    this._laedt = false;
    if (this._tipptGerade()) { this._spaeter = true; return; }
    this._render();
    if (this._sprung) this._sprungAusfuehren();  // ab 1.25.0: Link wartete auf die Daten
  }

  // Während man tippt, nicht neu zeichnen (Fokus und Eingabe gingen verloren) – das holt das Verlassen des Felds nach
  _tipptGerade() {
    const el = this.shadowRoot?.activeElement;
    return !!el && (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && !["checkbox", "radio", "button", "submit"].includes(el.type)));
  }

  // Dateien aus Synology Drive: signierte Links auf die Ansicht der Integration (nur für Administratoren)
  async _linksSignieren(nur) {
    if (!this._hass?.user?.is_admin || !this._d) return;
    const schluessel = nur ? [nur] : [...new Set([...(this._d.dokumente || []), ...(this._d.vertraege || []).flatMap((v) => v.dokumente || [])]
      .map((dk) => dk.schluessel).filter((k) => String(k || "").startsWith("drive:")))];
    const jetzt = Date.now();
    await Promise.all(schluessel.filter((k) => nur || !this._links[k] || jetzt - this._links[k].zeit > (LINK_GUELTIG_S - 900) * 1000).map(async (k) => {
      try {
        const r = await this._hass.callWS({ type: "auth/sign_path", path: `/api/${DOMAIN}/datei/${b64url(k)}/${sicherName(k)}`, expires: LINK_GUELTIG_S });
        this._links[k] = { pfad: r.path, zeit: Date.now() };
      } catch (err) { /* ohne Link bleibt der Titel ohne Verknüpfung */ }
    }));
  }

  /* ab 1.42: Datei aus Synology Drive in der gemeinsamen Ansicht (ansehen, zoomen, drucken) – was sie zeigen kann;
     alles andere öffnet wie bisher (_dateiOeffnen) */
  _ansehenDatei(dk) {
    const k = String(dk.schluessel || "");
    return /\.(pdf|png|jpe?g|gif|webp|txt)$/i.test(k) ? pebsAnsehen({ pfad: `/api/${DOMAIN}/datei/${b64url(k)}/${sicherName(k)}`, titel: dk.titel }) : "";
  }

  _dateiTitel(dk) {
    if (dk.url) return `<a href="${esc(dk.url)}" target="_blank" rel="noopener"${pebsPaperless(dk.url, dk.titel)}>${esc(dk.titel)}</a>`;
    const link = this._links[dk.schluessel];
    return link ? `<a href="${esc(link.pfad)}" target="_blank" rel="noopener" data-aktion="datei" data-dok="${esc(dk.schluessel)}" data-titel="${esc(dk.titel)}"${this._ansehenDatei(dk)}>${esc(dk.titel)}</a>` : esc(dk.titel);
  }

  // Ordner in Synology Drive – mit Link ebenfalls zum Öffnen der Datei
  _dateiPfad(dk) {
    const ordner = this._ordner(dk.schluessel);
    if (!ordner) return "";
    const inhalt = `<ha-icon icon="mdi:folder-outline"></ha-icon><span>Synology Drive: ${esc(ordner)}</span>`;
    const link = this._links[dk.schluessel];
    return link
      ? `<a class="pfad" href="${esc(link.pfad)}" target="_blank" rel="noopener" data-aktion="datei" data-dok="${esc(dk.schluessel)}" data-titel="${esc(dk.titel)}"${this._ansehenDatei(dk)} title="Datei öffnen">${inhalt}<ha-icon class="oeffnen" icon="mdi:open-in-new"></ha-icon></a>`
      : `<div class="pfad">${inhalt}</div>`;
  }

  // Android-App von Home Assistant (WebView mit der Schnittstelle „externalApp“)
  _androidApp() {
    const ua = navigator.userAgent || "";
    return !!window.externalApp || (/Android/i.test(ua) && /Home ?Assistant\//i.test(ua));
  }

  // Datei aus Synology Drive öffnen. Im Browser genügt der Link (neuer Tab). In der Android-App öffnet ein Link mit
  // neuem Fenster je nach App-Version gar nichts – dort die Seite selbst auf die Datei leiten: Die App reicht die
  // Adresse an den Browser weiter oder lädt die Datei herunter; Home Assistant bleibt offen.
  async _dateiOeffnen(el, ev) {
    const k = el.dataset.dok;
    const app = this._androidApp();
    let link = this._links[k];
    const frisch = link && Date.now() - link.zeit < (LINK_GUELTIG_S - 600) * 1000;
    if (frisch && !app) return; // normaler Link
    ev?.preventDefault();
    if (!frisch) {
      await this._linksSignieren(k);
      link = this._links[k];
    }
    if (!link) {
      this._meldung("Die Datei lässt sich gerade nicht öffnen – bitte die Seite neu laden und noch einmal versuchen.");
      return;
    }
    const url = new URL(link.pfad, window.location.href).href;
    if (app) {
      this._meldung(`„${el.dataset.titel || "Datei"}“ wird geöffnet – je nach Gerät im Browser oder als Download (Benachrichtigung).`);
      window.location.assign(url);
      return;
    }
    if (!window.open(url, "_blank")) window.location.assign(url);
  }

  // Nach einem Update läuft im Browser bzw. in der App die alte Karte weiter, bis die Seite neu geladen wird
  _versionHinweis() {
    const server = this._d?.version;
    if (!server || server === VERSION) return "";
    if (versionVergleich(server, VERSION) > 0) {
      return `<div class="version-hinweis"><ha-icon icon="mdi:update"></ha-icon><span>Die Integration läuft schon mit Version ${esc(server)}, diese Ansicht ist noch Version ${VERSION}. Bitte einmal neu laden, damit beides zusammenpasst.</span><button class="knopf" data-aktion="neu-laden">Neu laden</button></div>`;
    }
    return `<div class="version-hinweis"><ha-icon icon="mdi:restart"></ha-icon><span>Diese Ansicht ist schon Version ${VERSION}, die Integration läuft noch mit ${esc(server)} – Home Assistant neu starten, damit das Update aktiv wird.</span></div>`;
  }

  async _dienst(service, daten, neuLaden = true) {
    try {
      await this._hass.callWS({ type: "call_service", domain: DOMAIN, service, service_data: daten, return_response: true });
      if (neuLaden) await this._laden();
      return true;
    } catch (err) {
      this._letzterFehler = `Fehler: ${err?.message || err}`;
      this._meldung(this._letzterFehler);
      return false;
    }
  }

  // Kurze Meldung oben in der Karte (bleibt 6 s, auch wenn die Karte zwischendurch neu gezeichnet wird)
  // mit aktion = { aktion, text } ein Knopf darin (z. B. „Rückgängig“, ab 1.30.0) – dann bleibt sie 15 s
  _meldung(text, aktion = null) {
    const dauer = aktion ? 15000 : 6000;
    this._meldungText = text;
    this._meldungAktion = aktion;
    this._meldungBis = Date.now() + dauer;
    const m = this.shadowRoot.querySelector(".meldung");
    if (m) {
      m.innerHTML = this._meldungInhalt();
      m.hidden = false;
      m.querySelector("[data-aktion]")?.addEventListener("click", (ev) => { ev.stopPropagation(); this._aktion(ev.currentTarget, ev); });
    }
    clearTimeout(this._mt);
    this._mt = setTimeout(() => {
      this._meldungText = "";
      this._meldungAktion = null;
      const el = this.shadowRoot.querySelector(".meldung");
      if (el) el.hidden = true;
    }, dauer);
  }

  _meldungInhalt() {
    const a = this._meldungAktion;
    return `${esc(this._meldungText)}${a ? ` <button class="link meldung-knopf" data-aktion="${esc(a.aktion)}"><ha-icon icon="mdi:undo-variant"></ha-icon>${esc(a.text)}</button>` : ""}`;
  }

  _meldungHtml() {
    const aktiv = this._meldungText && Date.now() < (this._meldungBis || 0);
    return `<div class="meldung" ${aktiv ? "" : "hidden"}>${aktiv ? this._meldungInhalt() : ""}</div>`;
  }

  // ------------------------------------------------------------------ Rahmen

  _render() {
    if (this._mk.halten(() => this._render())) return;
    const d = this._d;
    const status = this._hass?.states[STATUS_SENSOR];
    let inhalt;
    if (this._fehler) inhalt = `<div class="leer">Daten konnten nicht geladen werden: ${esc(this._fehler)}</div>`;
    else if (!d) inhalt = `<div class="leer">Lade Daten …</div>`;
    else if (!(d.vertraege || []).length) inhalt = `<div class="leer">Noch keine Verträge gefunden. Läuft die Integration gerade an, kommen die Dokumente in ein paar Minuten (Status: ${esc(status?.state || "–")}).</div>`;
    this._rfZ = d && d.rueckfragen ? this._rfZaehlen() : { tab: {}, key: {} };
    if (inhalt === undefined) inhalt = this[`_tab_${this._tab}`]?.() ?? "";
    this._spaeter = false;
    const offen = d ? this._offeneDokumente() : 0;
    const fsaOffen = d ? this._fsaBefunde().filter((b) => b.offen && b.schwere !== "info").length : 0;
    const tabs = TABS.map(([k, t, i]) => `<button class="tab ${k === this._tab ? "an" : ""}" data-tab="${k}"><ha-icon icon="${i}"></ha-icon><span>${t}</span>${this._cz(this._rfZ.tab[k])}${k === "dokumente" && offen ? `<span class="zaehler" title="${offen} offen">${offen}</span>` : ""}</button>`).join("");
    const zustand = status?.state || "–";
    this.shadowRoot.innerHTML = `
      <style>${this._css()}</style>
      <ha-card>
        <div class="kopf">
          <div><div class="titel">Versicherungen &amp; Verträge</div>
            <div class="unter">${pebsStand(d?.stand)} · ${esc(zustand)}${(status?.attributes?.meldungen || []).length ? ` · <span class="warn">${esc(status.attributes.meldungen[0])}</span>` : ""}</div></div>
          <div class="knoepfe">
            <button class="knopf flach" data-aktion="drucken" title="Übersicht drucken"><ha-icon icon="mdi:printer-outline"></ha-icon></button>
            <button class="knopf" data-aktion="aktualisieren" data-pebs-ak${zustand === "holt" ? '="laeuft"' : ""} title="Dokumente neu holen und prüfen"><ha-icon icon="mdi:refresh"></ha-icon><span>Aktualisieren</span></button>
          </div>
        </div>
        <nav class="tabs">${tabs}</nav>
        ${this._versionHinweis()}
        ${this._meldungHtml()}
        <div class="inhalt">${inhalt}</div>
        <div class="tooltip" hidden></div>
        <div class="fuss">Sachliche Übersicht mit Quellen – keine Versicherungs-, Anlage- oder Steuerberatung · v${VERSION}</div>
      </ha-card>`;
    this._plZeichnen();
    PebsEinblenden.fuer(this).zeichnen(); // Aufgeklapptes an Ort und Stelle, vor dem Anbinden der Klicks
    this._verdrahten();
  }

  /* Zeile mit Fragezeichen und Zahnrad über der Karte (Baustein PebsLeiste, ab 1.34.0): Die Erklärungen stehen nur noch
     hinter dem Fragezeichen – zuerst die zum offenen Tab, dann die allgemeinen. Eigene Einstellungen hat die Karte
     nicht; das Zahnrad erscheint, wenn „peBs Menü-Zahlen“ Schalter für sie hat. */
  _plZeichnen() {
    const da = this._d && !this._fehler;
    const name = (TABS.find((t) => t[0] === this._tab) || [])[1] || "";
    PebsLeiste.zeichnen(this, {
      hilfe: da ? () => [[`Zum Reiter „${name}“`, this._hilfeTab(this._tab)], ["Allgemein", this._hilfeAllgemein()]] : undefined,
      neu: () => this._render(),
    });
  }

  pebsEinstellungenPlatz() { return PebsLeiste.platz(this); }

  get pebsVersion() { return VERSION; } // steht rechts in der Kopfzeile des grünen und des blauen Bereichs

  /* Merkt, welche zugeklappten Bereiche offen sind (Erklärungen: data-hilfe, sonstige: data-auf) – beim Neuzeichnen
     bleiben sie, wie sie waren. Der Klick merkt den neuen Zustand sofort (falls gleich neu gezeichnet wird), „toggle“
     gleicht danach ab. */
  _merkerEinrichten() {
    if (this._hilfeOffen) return;
    this._hilfeOffen = new Set();
    this._aufOffen = new Set();
    this._aufGesetzt = new Set();  // von Hand auf- oder zugeklappt – dann gilt das statt der Vorgabe
    const merken = (el, offen) => {
      const satz = el?.dataset?.hilfe ? this._hilfeOffen : el?.dataset?.auf ? this._aufOffen : null;
      if (!satz) return;
      const k = el.dataset.hilfe || el.dataset.auf;
      if (el.dataset.auf) this._aufGesetzt.add(k);
      if (offen) satz.add(k); else satz.delete(k);
    };
    const wurzel = this.shadowRoot || this;
    wurzel.addEventListener("click", (ev) => {
      const s = ev.target.closest?.("summary");
      if (s && s.parentElement?.tagName === "DETAILS") merken(s.parentElement, !s.parentElement.open);
    }, true);
    wurzel.addEventListener("toggle", (ev) => merken(ev.target, ev.target?.open), true);
  }

  /* Attribute für einen zugeklappten Bereich, dessen Zustand erhalten bleibt; „standard“ = offen, bis man ihn zuklappt */
  _auf(key, standard = false) {
    this._merkerEinrichten();
    const offen = this._aufGesetzt.has(key) ? this._aufOffen.has(key) : standard;
    return `data-auf="${esc(key)}"${offen ? " open" : ""}`;
  }

  /* Zugeklappte Erklärung; ob offen oder zu, bleibt beim Neuzeichnen erhalten. Leere Punkte (false, "") fallen weg. */
  _hilfe(key, titel, punkte, nachsatz = "") {
    this._merkerEinrichten();
    return `<details class="pebs-hilfe" data-hilfe="${key}"${this._hilfeOffen.has(key) ? " open" : ""}><summary><ha-icon icon="mdi:help-circle-outline"></ha-icon><span>${titel}</span></summary><div class="pebs-hilfe-text"><ul>${punkte.filter(Boolean).map((p) => `<li>${p}</li>`).join("")}</ul>${nachsatz ? `<p>${nachsatz}</p>` : ""}</div></details>`;
  }

  _hilfeAllgemein() {
    return this._hilfe("allgemein", "Wichtig zu wissen", [
      "<b>Kasten „Für dich“ (neu in 1.46):</b> Unter Abschnitten, die nur etwas auflisten, steht jetzt, was das für dich heißt. <b>Grün</b>: nichts zu tun. <b>Blau</b>: freiwillig, wenn du magst. <b>Orange</b>: Hier wartet eine Antwort von dir – mit dem Weg dorthin.",
      "<b>Claudes Vorschläge im Persönlichen Assistenten (neu in 1.36):</b> Schlägt Claude in einer Antwort auf deine Rückfrage etwas vor, übernimmst du das jetzt im peBs Assistenten unter „Zu entscheiden“: Gehört der Vorschlag zu einem offenen Befund, steht er dort als zusätzliche Antwort an diesem Befund („Claudes Vorschlag: …“); alle anderen stehen unter „Versicherungen & Verträge: Vorschläge von Claude“ mit „Übernehmen“ und „Nicht übernehmen“. Hier steht unter Claudes Antwort statt „Übernehmen“ der Knopf <b>Im Berater entscheiden</b>, der direkt dorthin springt. Gleichnamige Verträge stehen an einem Befund im Berater nur noch einmal.",
      "<b>Entscheiden im Persönlichen Assistenten (neu in 1.35):</b> Befunde beantwortest du nicht mehr hier, sondern im peBs Assistenten unter „Zu tun“ › „Zu entscheiden“ („Versicherungen & Verträge: Prüfung“ und „… Dokumente“). Im Reiter „Prüfung“ steht je Befund nur noch eine Zeile mit <b>Im Berater entscheiden</b> – der Tipp springt direkt zu genau diesem Eintrag; dort stehen Text, Tipp und die Antworten (Erledigt, Nichts zu tun, Anders beantworten … mit zu prüfen, zu klären, wartet auf Antwort, später, nein – mache ich nicht, ignoriert und Notiz; bei fehlender Zahlung auch „Läuft noch“ und „Ist beendet“). <b>Am Vertrag</b> (Reiter „Verträge“) bleiben die Markierungen „Wichtig“/„Prüfen“ und „keine Zahlung …“ als Anzeige stehen: Antippen springt zum Befund im Berater, und sobald er dort beantwortet ist, verschwinden sie auch am Vertrag. <b>Dokumente</b>, die eine Entscheidung brauchen, haben im Reiter „Dokumente“ statt der Auswahl den Knopf „Im Berater entscheiden“ (Vertrag wählen oder ignorieren); fragt schon ein Befund dasselbe, springt der Knopf zu ihm – jedes Thema steht im Berater nur einmal. <b>Hier bleiben:</b> eine Zuordnung nachträglich ändern, Verträge bearbeiten, Rückfragen an Claude. Ohne den Assistenten (oder mit einer Fassung vor 1.114) bleibt alles wie bisher in dieser Karte.",
      "<b>Sprung in den Berater – und genau dorthin zurück (neu mit peBs Assistent 1.126):</b> „Im Berater entscheiden“ und „Im Berater ansehen“ landen genau beim betroffenen Eintrag – auch wenn er dort schon zurückgestellt oder erledigt ist. Er ist umrandet und steht oben im Bild. Ebenso die Markierungen am Vertrag. „Zurück zu Versicherungen &amp; Verträge“ und die Zurück-Geste führen in denselben Reiter an dieselbe Stelle – mit allem, was dort aufgeklappt, gefiltert oder gesucht war. Ist der Eintrag im Berater inzwischen erledigt oder zurückgestellt, geht es hier beim nächsten weiter. Gemerkt wird das nur auf diesem Gerät.",
      "<b>Fragezeichen und Zahnrad (neu in 1.34):</b> Alle Erklärungen stehen jetzt hinter dem <b>Fragezeichen</b> rechts über der Karte – zuerst die zum gerade offenen Reiter, darunter die allgemeinen. In den Reitern selbst stehen keine Erklärungen mehr. Das <b>Zahnrad</b> daneben öffnet die Schalter „Im Menü mitzählen“; eigene Einstellungen hat diese Karte nicht – Quellen stehen weiter unter Einstellungen → Geräte & Dienste, „Einstellungen und Daten“ der Freistellungsaufträge bleibt in deren Reiter. Beide Bereiche schließt du oben oder unten an der farbigen Zeile.",
      "<b>Auf- und Zuklappen (neu in 1.34):</b> Jede aufklappbare Zeile zeigt rechts einen Doppelpfeil und reagiert auf ganzer Breite. Ist sie offen, steht an ihrem Ende die Zeile „Zuklappen“. Neu in 1.44: Vertrag, Befund, Frist und „Freistellungsaufträge zeigen“ öffnen sich gleich dort, wo du tippst – ohne Sprung in einen anderen Reiter.",
      "<b>Fragen an Claude als orange Zahl (neu in 1.32):</b> Jede Rückfrage, die du hier abschickst, bekommt eine orange Zahl mit Sprechblase – vom Absenden, bis du die Antwort gesehen hast (geplant, wartet, läuft oder beantwortet und noch nicht gelesen). Sie steht an dem, wozu du gefragt hast (Befund, Vertrag, Dokument, Frist, Steuer-Aufgabe, Anlageform oder Kasten „Rückfragen an Claude“ eines Tabs), am Bereich darüber und am Tab – jede Frage zählt nur in dem Tab, in dem du sie gestellt hast. Fragen zu einem Eintrag, den es nicht mehr gibt, zählen im Kasten „Rückfragen an Claude“ in der Prüfung. Im Menü zählen sie unter „Fragen an Claude“ (peBs Menü-Zahlen); schaltest du den Unterpunkt dort aus, werden die Zahlen grau. Die grüne Zahl „neue Antworten“ am Tab Prüfung gibt es dafür nicht mehr – ungelesene Antworten stecken in der orangen Zahl.",
      "<b>Befunde abhaken wie „Zu tun“ (neu in 1.30):</b> Befunde hakst du ab wie Aufgaben im peBs Assistenten: Kreis vor dem Titel oder Auswahl darunter – offen, zu prüfen, zu klären, wartet auf Antwort, später … (bis zu einem Tag), erledigt, nichts zu tun (früher „Ist so gewollt“), nein – mache ich nicht, ignoriert – mit „Rückgängig“. Zurückgestellte und erledigte stehen zugeklappt unter den offenen. Genauer im Tab „Prüfung“ unter „So funktioniert's“.",
      "<b>Im peBs Assistenten korrigieren</b> (neu in 1.28): Dort steht unter jedem Dokument „Verarbeitet und weitergeleitet an“. „Keine Versicherung“ nimmt ein Dokument heraus, „Anderer Vertrag“ ordnet es dem richtigen zu. Rückgängig geht an derselben Stelle.",
      "<b>Nach einem Neustart (neu in 1.26.2):</b> Neu eingelesen wird erst, wenn Home Assistant fertig gestartet ist – ein paar Minuten danach ist alles aktuell. So hält das Einlesen den Start nicht auf.",
      "<b>Verbindung getrennt (neu in 1.32.1):</b> Bricht die Verbindung zur NAS oder zu Paperless ab, wird es gleich noch zweimal versucht. Klappt es auch dann nicht, holt die Integration zehn Minuten später von selbst alles noch einmal, höchstens dreimal.",
      "<b>Sachliche Übersicht mit Quellen</b> – keine Versicherungs-, Anlage- oder Steuerberatung. Richtwerte und Steuerwerte stehen mit Stand und Quelle unter „Wissen“.",
      "Die Verträge entstehen von selbst aus den Dokumenten in Paperless-ngx und Synology Drive – Policen, Nachträge, Beitragsrechnungen, Übersichten wie „My AXA“ –, dazu Krypto aus der Coinbase-Integration und den Kaufbestätigungen per Mail. Gleiche Vertragsnummer heißt gleicher Vertrag; eigene Angaben gehen immer vor.",
      "Abbuchungen aus Kontoauszügen und dem Finanzguru-Export werden über die Vertragsnummer den Verträgen zugeordnet – so zeigt sich auch, ob ein alter Vertrag noch bezahlt wird.",
      "<b>Doppelte Verträge:</b> Laufen für dieselbe Sache zwei Verträge (etwa zwei Kfz-Verträge für ein Auto), sieht die Karte in den Kontoauszügen nach, ob der ältere noch abgebucht wird. Kommt für ihn zu einem Termin, den die Auszüge abdecken, keine Abbuchung mehr, während der neue bezahlt wird, gilt er als beendet und der neue als sein Nachfolger – damit ist der Befund „doppelt“ erledigt. Werden beide abgebucht oder reichen die Auszüge nicht, steht das im Befund. Eigene Angaben gehen immer vor.",
      "<b>Zahlungen prüfen (neu in 1.23):</b> Bei jedem Vertrag sieht die Karte in den Kontoauszügen nach, wann er zuletzt bezahlt wurde, welche Termine seitdem fällig gewesen wären und ob die Auszüge sie überhaupt abdecken – und schätzt selbst ein, was daraus folgt: läuft, Zahlung fehlt, vermutlich beendet, keine Zahlung gefunden oder trotz Ende noch bezahlt. Mitgezählt wird, was dafür oder dagegen spricht: Der Nachfolger wird jetzt bezahlt (neue Nummer), Ablauf oder Kündigung, die Übersicht des Versicherers nennt ihn nicht mehr – oder ein neueres Dokument nennt ihn noch. In klaren Fällen gilt der Vertrag als „beendet“ und zählt nicht mehr zu den Beiträgen (Nachfolger bezahlt, Ablauf, Kündigung, fehlt in der Übersicht oder über 90 Tage über das bezahlte Ende hinaus); sonst steht er auf „unklar“. In der Prüfung bestätigst du das mit „Ist beendet“ oder widersprichst mit „Läuft noch“. Eigene Angaben gehen immer vor. Keine Abbuchung erwartet die Karte bei Betriebsrente, gesetzlicher Rente, Verträgen über den Arbeitgeber und Einmalbeiträgen.",
      "<b>Zuordnen der Zahlungen (neu in 1.23):</b> Nennt eine Buchung zwei Nummern – „neue Nummer (bisher: alte Nummer)“ –, zählt sie beim neuen Vertrag; bei Vorgänger und Nachfolger beim neueren. Steht gar keine Nummer in der Buchung, zählt sie beim Vertrag, dessen Versicherer im Empfänger steht und dessen Beitrag genau passt – aber nur, wenn das auf genau einen Vertrag zutrifft (aufgeklappt mit „über Versicherer und Betrag“ gekennzeichnet). Rückfragen an Claude bekommen die Zahlungen mit; Claude prüft bei jedem Vertrag, seit wann keine Zahlung mehr kam.",
      "<b>Dazu in anderen Integrationen (neu in 1.25):</b> Unter jedem Befund und in jedem aufgeklappten Vertrag steht zugeklappt „Dazu in anderen Integrationen: …“, wenn die Zentrale im peBs Assistenten (ab 1.69) in deinen anderen peBs-Integrationen etwas dazu findet – über die Vertragsnummer und die Paperless-Dokumente des Vertrags: Abbuchungen und Hinweise in peBs Kontoauszüge, Dokumente und Mails im Assistenten, Claude-Fragen und Aufgaben. Antippen zeigt alles, „Öffnen“ springt hin. Beantwortest du einen Befund mit „Ist so gewollt“ oder „Habe ich geändert“, gilt das über die Zentrale auch dort, wo dieselbe Sache steht – etwa „Teurer: …“ in peBs Kontoauszüge zur selben Beitragserhöhung (gleiche Vertragsnummer); umgekehrt steht hier dann „Erledigt in … am …“. „Antwort zurücksetzen“ öffnet es wieder, auch dort.",
      "<b>Bezahlt, aber kein Vertrag (neu in 1.24):</b> Abbuchungen an Versicherer, Bausparkassen oder Vorsorge, die zu keinem Vertrag passen, fasst die Karte je Nummer im Verwendungszweck zusammen (ohne Nummer: gleicher Empfänger und Betrag, ab drei Zahlungen). Wird so eine Reihe noch bezahlt, steht in der Prüfung „Bezahlt, aber kein Vertrag: …“ – mit Zahlungen, Rhythmus, Summe im Jahr, Verwendungszweck und, wenn erkennbar, der Art (z. B. Rentenversicherung). „Dokument hochladen“ springt in peBs Assistent; sobald der Versicherungsschein gelesen ist, erscheint der Vertrag, und der Hinweis verschwindet. „Nicht aufnehmen“, wenn die Zahlung zu keinem Vertrag für diese Übersicht gehört. Umbuchungen zwischen eigenen Konten und Käufe bei Krypto-Börsen zählen nicht.",
      "Die Integration liest nur – Paperless, Drive und Mails schreibgeschützt – und speichert keine Zugangsdaten. „Aktualisieren“ holt die Dokumente neu und prüft alles.",
      "<b>Dateien aus Synology Drive öffnen:</b> Im Tab Dokumente und beim aufgeklappten Vertrag den Namen der Datei oder die Ordnerzeile „Synology Drive: …“ (mit Pfeil) antippen. PDFs, Bilder und Textdateien öffnen gleich hier groß – mit zwei Fingern zoomen, „Drucken“, zurück mit dem Kreuz oder der Zurück-Taste (neu in 1.42, braucht den peBs Assistenten ab 1.122). Ohne ihn öffnet sich die Datei wie früher in einem neuen Tab bzw. in der Android-App im Browser des Handys oder als Download. Die Datei kommt über Home Assistant – nur für Administratoren und nur Dateien, die die Integration selbst gelesen hat. Läuft nach einem Update noch die alte Ansicht, steht oben ein Hinweis mit „Neu laden“.",
      "<b>Große Dateien (neu in 1.46.2):</b> Aus Synology Drive werden Dateien bis 150 MB gelesen. Vorher fehlten Scans über 15 MB, ohne dass es irgendwo stand. Noch größere stehen jetzt bei den Meldungen.",
      "<b>Ordner in Synology Drive (neu in 1.21):</b> Welche Ordner gelesen werden, sagt peBs Ordnerstruktur – Versicherungen, Finanzen, Steuern, Verträge und Rente aus ihrer angelegten Struktur, in allen Bereichen (z. B. „Meine Dateien“ und ein gemeinsamer Ordner). Hat ein Bereich noch keine Struktur (etwa ein gemeinsamer Ordner vor dem Aufräumen), nennt peBs Ordnerstruktur dort die vorhandenen Ordner, die zu diesen Themen passen; Ordner mit unklarem Inhalt bleiben außen vor. Benennst oder verschiebst du dort einen Ordner der Struktur, liest diese Integration von selbst den neuen. Eigene Ordner aus den Einstellungen kommen dazu; ohne peBs Ordnerstruktur sucht sie wie bisher selbst nach passenden Namen. Unter „Dokumente“ steht bei jedem Ordner, woher er kommt – und welche eingetragenen Ordner es nicht mehr gibt.",
      "Rückfragen an Claude beantwortet die geplante Claude-Aufgabe des peBs Assistenten, nur lesend. Fragen kannst du zu einem Befund, einem Vertrag, einem Dokument (Claude liest es dafür), einem Eintrag unter „Wissen“, einer Frist, einer Aufgabe für die Steuererklärung, zu den Freistellungsaufträgen, allen Dokumenten, dem Wissen, allen Fristen, der Steuererklärung oder allgemein. Vorschläge aus der Antwort übernimmst du mit einem Tipp.",
      "<b>Claude hakt mit ab (neu in 1.31):</b> Fragst du Claude zu einem Befund, der noch nicht abgeschlossen ist, und schreibst, dass er für dich in Ordnung ist („passt so“, „ist ok“) oder dass du es schon geändert hast, hakt Claude den Befund selbst ab – „nichts zu tun“ bzw. „erledigt“. Unter der Antwort steht „Von Claude abgehakt: …“ mit „Rückgängig“ (dann steht der Befund wieder wie davor); am Befund steht deine Antwort als Notiz. Befunde zur Zahlung und „Bezahlt, aber kein Vertrag“ hakt Claude nicht ab, Verträge ändert Claude nie – das bleiben Vorschläge zum Übernehmen.",
      "<b>Claude antworten (neu in 1.26):</b> Unter der letzten Antwort von Claude zu einem Befund, Vertrag, Dokument oder Thema steht <b>Antworten</b>. Das Feld öffnet sich genau dort – auch oben im Kasten „Rückfragen an Claude“ –, ohne irgendwo anders hinzuspringen. Deine Antwort geht als neue Rückfrage zum selben Thema, und Claude sieht dabei die Frage und seine Antwort davor.",
      "<b>Weitergeben:</b> Unter jeder Einschätzung – jedem Befund, jedem Prüfpunkt und jeder Möglichkeit bei den Freistellungsaufträgen, jeder Steuer-Aufgabe, den Eckdaten eines aufgeklappten Vertrags, der Krypto-Steuerlage, jedem Dokument (Titel, Datum, Verträge, Link), jedem Eintrag unter „Wissen“ (Text mit Quelle) und jeder Frist (als Aufgabe gleich mit ihrem Datum) – und unter jeder Antwort von Claude stehen <b>Kopieren</b>, <b>Teilen</b> (an eine App, z. B. WhatsApp oder E-Mail) und <b>Als Aufgabe</b> (in peBs Familienaufgaben). Einzelheiten unter „So funktioniert's“ im Tab Prüfung.",
      "<b>Versicherte Personen:</b> Aufgeklappt steht über den Tarifen, wer versichert ist – mit Geburtsdatum und Alter, den eigenen Tarifen (bei Kranken- und Pflegezusatz aus dem Nachtrag der jeweiligen Person) und wer Versicherungsnehmer ist, dazu das Dokument mit Datum. Erkannt wird „Versicherte Person: …“ in Police, Nachtrag oder Beitragsrechnung; Personen aus Home Assistant werden über den Vornamen verknüpft (mit ihrem Bild). Stimmt etwas nicht, unter „Angaben korrigieren“ die Personen ändern.",
      "<b>Tarife:</b> Jeder Vertrag nennt seine Tarife – in der Liste unter dem Namen, aufgeklappt mit allem, was versichert ist (Gefahren, Bausteine ✓/✗, Leistungen, Selbstbeteiligung). „Originalbeschreibung“ zeigt den Wortlaut aus dem Dokument: Abschnitt aus Police oder Nachtrag, beigefügte Leistungsübersicht, bei Kfz das Kapitel der AKB (meist aus dem Antrag). Der Text wird dafür aus Paperless bzw. Drive geholt und nicht gespeichert.",
      "<b>Springen:</b> In der Übersicht einen der wichtigsten offenen Befunde antippen – die Karte öffnet die Prüfung und zeigt ihn ganz oben unter der Kopfleiste.",
      "<b>Freistellungsaufträge</b> haben einen eigenen Tab: je Ehepaar bzw. Kind der Sparer-Pauschbetrag, die Aufträge je Bank, Zinsen, Dividenden und einbehaltene Kapitalertragsteuer aus dem Finanzguru-Export (ohne Export aus peBs Kontoauszüge) – mit Prüfung, Vorschlag zur Verteilung und dem Weg, zu viel gezahlte Steuer zurückzuholen. Die Zahl am Tab zählt, was zu tun ist.",
      "<b>Freistellungsaufträge aufklappen:</b> In jeder Kachel (Ehepaar, Kinder) lässt sich aufklappen, wie sich die Summe der Aufträge auf die Banken verteilt, woraus sich Erträge, Steuer und Erwartung zusammensetzen (je Bank und Konto, mit den Buchungen des Jahres) und unter „So verteilen“ Schritt für Schritt, welche Bank welchen Auftrag bekommt, wer unterschreibt und was sich an Steuer aus früheren Jahren zurückholen lässt. „So verteilen“ ist aufgeklappt, sobald etwas zu tun ist; was du auf- oder zuklappst, bleibt so.",
      "<b>Speichern:</b> Der gedrückte Knopf (Speichern, Anlegen, Notiz speichern) blinkt „Wird gespeichert …“ und zeigt danach „✓ Gespeichert“ – klappt es nicht, steht dort rot „✗ Nicht gespeichert“ mit dem Grund darunter. Klappt das Eingabefeld nach dem Speichern zu, steht der Stand an seiner Überschrift.",
      "<b>Markieren und kopieren:</b> Texte und Zahlen lange antippen (Handy, Tablet) oder mit der Maus ziehen bzw. doppelt klicken – dann wie gewohnt kopieren. Solange etwas markiert ist, aktualisiert sich die Karte nicht, damit die Markierung bleibt; danach holt sie es nach. In Diagrammen zeigt ein Tipp auf einen Balken, Punkt oder ein Stück die Werte in einem Zettel: Er bleibt stehen, bis du daneben tippst, lässt sich markieren und hat „Kopieren“ für alles.",
      "<b>Auswahl als helles Feld mit Liste (neu in 1.38):</b> Die Art (Sparte) beim Anlegen eines Vertrags ist jetzt wie der Zustand ein helles Feld mit dem jetzigen Wert und einem Pfeil – wie „Gerätekategorie“ in der Geräteverwaltung. Antippen klappt direkt darunter die Liste auf, der jetzige Wert ist blau hinterlegt; bei langen Listen grenzt oben ein Suchfeld ein (die Tastatur geht erst auf, wenn du hineintippst). Eine Zeile antippen übernimmt den Wert, noch einmal aufs Feld tippen klappt ohne Änderung zu.",
      "<b>Auswahllisten von A bis Z (neu in 1.33):</b> Auswahllisten mit Namen – zum Beispiel Personen, Kategorien, Konten oder Gruppen – sind alphabetisch sortiert, ebenso die Vorschläge, die beim Tippen in einem Feld erscheinen. Umlaute stehen bei ihrem Grundbuchstaben (Ä bei A), Groß- und Kleinschreibung spielt keine Rolle. Einträge wie „alle“, „automatisch“ oder „bitte wählen“ bleiben oben, ein Eintrag zum Neuanlegen bleibt unten. Listen mit eigener Reihenfolge – Zeiträume, Jahre, Sortierung, Zustand, Einheiten – bleiben, wie sie sind.",
      "<b>Lernt aus deinen Antworten (neu in 1.40):</b> Jede Antwort mit „stimmt nicht“, mit Notiz oder mit eigenem Text wird gemerkt. Kommt dieselbe Sache wieder, steht an jedem Befund im blauen Kasten, was du damals geantwortet hast. Hast du dieselbe Sache zweimal mit „stimmt nicht“ beantwortet, steht sie danach nur noch als Info da; Wichtiges bleibt immer wichtig. Auch Claude bekommt deine letzten Antworten mit und soll Gleiches nicht noch einmal vorschlagen. Gespeichert bleiben die letzten 300 Antworten; nimmst du eine zurück, ist sie auch hier weg.<br><b>Unklare Antworten:</b> Versteht die Karte eine eigene Antwort nicht, steht der Eintrag auf „zu klären“, und der Persönliche Assistent fragt unter „Zu entscheiden“ einmal, was sie bedeutet. Das gilt danach in allen peBs-Karten.",
      "<b>„Stimmt nicht“ und eigene Antworten (neu in 1.39):</b> In der Auswahl „Zustand“ gibt es unter „abschließen“ jetzt <b>stimmt nicht</b> – für Hinweise, die falsch sind. Der Hinweis ist damit abgeschlossen, ohne dass etwas zu tun war; schreib in die Notiz, was wirklich war. Über das Suchfeld der Liste („Suchen oder neu …“) kannst du auch eine <b>eigene Antwort</b> eintippen, z. B. „ist längst bezahlt“: Die Integration liest daraus den passenden Zustand (erledigt, stimmt nicht, später …); erkennt sie nichts, steht der Hinweis auf „zu klären“ und zeigt deinen Text. Eigene Antworten stehen danach unter „eigene Antworten“ in der Liste, solange ein Hinweis sie trägt. Im Persönlichen Assistenten steht dafür unter „Anders beantworten …“ der Zustand „stimmt nicht“ und das Feld „Eigene Antwort“. Gespeichert bleibt eine Antwort so lange wie der Hinweis selbst.",
      "<b>Zustand als helles Feld mit Liste (neu in 1.37):</b> Der Zustand eines Eintrags ist kein Auswahlfeld des Geräts mehr, sondern ein helles Feld mit dem jetzigen Zustand und einem Pfeil – so wie „Gerätekategorie“ in der Geräteverwaltung und „Stand“ in der Hausanalyse. Antippen klappt direkt darunter die Liste auf: der jetzige Zustand ist blau hinterlegt, oben grenzt ein Suchfeld die Liste ein (die Tastatur geht erst auf, wenn du hineintippst). Eine Zeile antippen speichert sofort wie bisher; noch einmal aufs Feld tippen klappt die Liste ohne Änderung zu.",
      "<b>Keine Zeile geht still verloren (neu in 1.45):</b> Ist im Finanzguru-Export ein Buchungstag oder Betrag nicht lesbar, steht beim Export orange dabei, wie viele Zeilen deshalb hier nicht mitgerechnet sind – bisher fielen sie wortlos weg. Was in der Zeile steht, fragt peBs Kontoauszüge im Persönlichen Assistenten unter „Zu entscheiden“.",
      "<b>Volle Breite:</b> Die Karte nutzt immer die ganze Breite des Fensters – am Handy, am Tablet und am Rechner.",
      "<b>✕ zum Leeren:</b> Steht in einem Such- oder Eingabefeld etwas, zeigt es rechts ein ✕ – in Suchfeldern immer, in den anderen Feldern, während du darin schreibst (am Rechner auch beim Darüberfahren). Ein Tipp darauf leert das Feld; ein Suchfeld leert sich, ohne dass die Tastatur aufgeht. Strg+Z holt den Text gleich danach zurück. Datum und Uhrzeit haben kein ✕.",
      "<b>Groß ansehen und drucken (neu in 1.42):</b> Dokumente zu einem Vertrag (aus Paperless und aus Synology Drive) öffnen beim Antippen gleich hier groß statt in einem neuen Fenster; „In Paperless“ steht in der Ansicht. Dort gibt es Plus und Minus, zwei Finger zum Zoomen und „Drucken“: Das schickt es direkt an den Drucker zu Hause (Schwarzweiß voreingestellt; Farbe, Seiten und Exemplare wählst du vorher), gespeichert wird nichts. Das Kreuz oder die Zurück-Taste schließt die Ansicht, du bist wieder an derselben Stelle. Braucht den peBs Assistenten (ab 1.122). <b>Neu in 1.43:</b> Auch das Drucker-Symbol oben zeigt die Übersicht so – als Seiten, die direkt auf deinem Drucker herauskommen, auch aus der App am Handy. Das braucht den peBs Assistenten ab 1.124.",
      "<b>Zuletzt aktualisiert (neu in 1.29):</b> Beim ⟳ steht immer mit Datum und Uhrzeit, wann die Daten zuletzt geholt wurden. Drückst du darauf, dreht es sich, bis es fertig ist – danach steht dort die neue Zeit.",
      "<b>Aktualisieren:</b> Drückst du oben „Aktualisieren“, dreht sich das ⟳ und ein Lichtstreifen läuft über den Knopf („Wird aktualisiert …“), bis alle Dokumente neu geholt und geprüft sind. Danach steht dort kurz „Aktualisiert“ mit ✓ (grün) – klappt es nicht, „Nicht aktualisiert“ (rot) mit dem Grund darunter. Holt die Integration gerade von selbst Dokumente (Zeitplan), dreht sich der Knopf ebenfalls.",
      "<b>Ansicht bleibt stehen (neu in 1.22):</b> Was du antippst, bleibt an seiner Stelle auf dem Bildschirm – auch wenn die Karte neu zeichnet oder kurz lädt. Verschwindet es (etwa weil es erledigt ist), rückt das Nächste an seinen Platz. Aufgeklapptes rollt nur so weit ins Bild, dass sein Anfang zu sehen ist – nie mehr von selbst ganz nach oben. Sobald du selbst rollst, hält die Karte nichts mehr fest. <b>Neu in 1.46.1:</b> Passt die Leiste mit den Reitern nicht ganz ins Bild, bleibt auch sie, wo du sie hingeschoben hast – vorher sprang sie beim Antippen an den Anfang zurück.",
    ]);
  }

  _hilfeTab(tab) {
    const titel = "So funktioniert's";
    const texte = {
      uebersicht: [
        "Kacheln für die Beiträge im Jahr (davon Versicherungen), das Sparpotenzial, offene Befunde, das Vorsorge- und Sparvermögen und die nächste Frist.",
        "Darunter die Beiträge je Kategorie und die wichtigsten offenen Befunde.",
        "Einen Befund antippen: Die Karte springt in den Tab Prüfung, der Befund steht bündig oben unter der Kopfleiste und ist kurz farbig umrandet.",
        "Das Drucker-Symbol oben zeigt die Übersicht als Seiten und druckt sie direkt auf deinem Drucker (neu in 1.43) – auch aus der App am Handy.",
      ],
      vertraege: [
        "Filter nach Status (laufend, alle …), Person und Kategorie.",
        "Aufgeklappt ganz oben die <b>versicherten Personen</b>: Name (mit Bild, wenn die Person in Home Assistant eines hat), Geburtsdatum und Alter, ihre Tarife und „Versicherungsnehmer“ – darunter, aus welchem Dokument es stammt. Ist der Versicherungsnehmer nicht unter den versicherten Personen, steht er gestrichelt umrandet darunter. Bei Haus-, Haftpflicht- und Kfz-Verträgen heißt der Abschnitt „Personen“ (Versicherungsnehmer und zugeordnete Personen). Wer nicht als versicherte Person im Dokument steht, ist mit „aus den Dokumenten zugeordnet“ bzw. „aus deinen Angaben“ gekennzeichnet; ändern lässt sich das unter „Angaben korrigieren“ → Personen.",
        "Unter jedem Namen stehen die <b>Tarife</b>. Aufgeklappt unter den Personen je Tarif: was versichert ist (Satz aus dem Dokument), „Versichert gegen“ (Gefahren), Umfang und Bausteine (✓ versichert, ✗ nicht versichert), Leistungsgrenzen, Selbstbeteiligung und der Beitrag des Teils.",
        "<b>Originalbeschreibung</b> antippen: der vollständige Wortlaut aus dem Dokument mit Quelle und Datum (antippen öffnet das Dokument) – bei Sachversicherungen Abschnitt und Leistungsübersicht, bei Kfz der gewählte Schutz und das AKB-Kapitel, bei Kranken die Tarifzeile und Kurzerläuterung. Nennt nur die Übersicht des Versicherers einen Teil (z. B. Schutzbrief), fehlt der Text, bis die Police in Paperless oder Drive liegt.",
        "In der Leistungsübersicht steht je Zeile die Leistung mit ihrer Grenze rechts (z. B. „bis 10.000 EUR“) oder ✓ für versichert. Bei Kfz nennt der Versicherungsschein nur Leistung und Selbstbeteiligung – die AKB liegen ihm nicht bei; enthält ein Dokument die AKB in lesbarer (einspaltiger) Form, kommt das passende Kapitel dazu.",
        "Einen Vertrag antippen: Beitrag und Zahlweise, <b>Preisverlauf</b> mit allen Änderungen (auch angekündigten), Vorgänger und Nachfolger, Personen, Werte, Fristen, Dokumente und Zahlungen – dazu eine Rückfrage an Claude zu diesem Vertrag. Antworten dort lassen sich ebenso kopieren, teilen und als Aufgabe anlegen (siehe Tab Prüfung).",
        "<b>Zahlungen</b> (aufgeklappt, neu in 1.23): oben die Einschätzung mit farbigem Strich – grün „Läuft“, orange „Zahlung fehlt“, „Vermutlich beendet“ oder „Noch bezahlt“, grau „Keine Zahlung gefunden“ –, dazu zuletzt bezahlt am … (Betrag, Zahlweise), bezahlt bis …, welcher Termin ohne Zahlung blieb, bis wann die Kontoauszüge reichen und was für oder gegen ein Ende spricht; darunter die letzten sechs Abbuchungen. Stimmt mit den Zahlungen etwas nicht, steht das auch in der Liste orange unter dem Namen (z. B. „seit 01.07.2026 keine Zahlung“). Direkt nach einem Neustart von Home Assistant fehlt die Einschätzung ein paar Minuten, bis der Finanzguru-Export wieder gelesen ist – so lange ändert sich an Status und Befunden nichts.",
        "Unter den Eckdaten eines aufgeklappten Vertrags: <b>Kopieren</b>, <b>Teilen</b> und <b>Als Aufgabe</b> – mit Versicherer, Nummer, Beitrag, Einschätzung (Notwendigkeit), Beginn, Kündigungs- und Sonderkündigungsfrist, künftigem Beitrag, Kontoauszug, Zahlungen und den Befunden des Vertrags. Die Befunde darunter haben eigene Knöpfe.",
        "Eigene Angaben trägst du im Vertrag ein; leere Felder bedeuten „aus den Dokumenten“. Ganz unten legst du einen Vertrag oder ein Konto ohne Dokument an.",
      ],
      pruefung: [
        "<b>Entscheiden im Persönlichen Assistenten (neu in 1.35):</b> Befunde beantwortest du nicht mehr hier, sondern im peBs Assistenten unter „Zu tun“ › „Zu entscheiden“ („Versicherungen & Verträge: Prüfung“ und „… Dokumente“). Im Reiter „Prüfung“ steht je Befund nur noch eine Zeile mit <b>Im Berater entscheiden</b> – der Tipp springt direkt zu genau diesem Eintrag; dort stehen Text, Tipp und die Antworten (Erledigt, Nichts zu tun, Anders beantworten … mit zu prüfen, zu klären, wartet auf Antwort, später, nein – mache ich nicht, ignoriert und Notiz; bei fehlender Zahlung auch „Läuft noch“ und „Ist beendet“). <b>Am Vertrag</b> (Reiter „Verträge“) bleiben die Markierungen „Wichtig“/„Prüfen“ und „keine Zahlung …“ als Anzeige stehen: Antippen springt zum Befund im Berater, und sobald er dort beantwortet ist, verschwinden sie auch am Vertrag. <b>Dokumente</b>, die eine Entscheidung brauchen, haben im Reiter „Dokumente“ statt der Auswahl den Knopf „Im Berater entscheiden“ (Vertrag wählen oder ignorieren); fragt schon ein Befund dasselbe, springt der Knopf zu ihm – jedes Thema steht im Berater nur einmal. <b>Hier bleiben:</b> eine Zuordnung nachträglich ändern, Verträge bearbeiten, Rückfragen an Claude. Ohne den Assistenten (oder mit einer Fassung vor 1.114) bleibt alles wie bisher in dieser Karte.",
        "<b>Bereiche und Zahlen (neu in 1.27):</b> Jeder Bereich hat eine eigene Hintergrundfarbe und einen farbigen Rand links – rot „Wichtig“, orange „Prüfen“, grau „Hinweise“, hellblau die Rückfragen an Claude. Die orange Zahl neben der Überschrift sagt, wie viele Befunde dort offen sind. Oben steht die Aufteilung („… offen = Wichtig + Prüfen + Hinweise“): zusammen genau die Zahl am Reiter „Prüfung“ und oben am Tab, und sie zählt links bei „Finanzen“ mit. Antippen springt zum Bereich. Beantwortete Befunde zählen nicht mehr mit.",
        "Aus der Übersicht kommst du per Tipp auf einen Befund direkt hierher – er steht dann ganz oben und ist kurz umrandet.",
        "Befunde nach Wichtig, Prüfen und Hinweise – etwa doppelte Verträge, verzichtbare Bausteine, Beitrag über Richtwerten, Preissprünge, Sonderkündigungsrecht, fehlender Schutz –, jeweils mit Quelle und geschätzter Ersparnis.",
        "<b>Doppelte Verträge:</b> Beim Befund „doppelt“ steht, was die Kontoauszüge sagen – beide werden abgebucht, nur noch der ältere, oder der ältere seit dem neuen nicht mehr (dann gilt er als beendet, der neue als Nachfolger, und der Befund ist erledigt). Reichen die Auszüge für eine Aussage nicht, steht bis wann sie reichen. Eine eigene Angabe zum Status geht immer vor.",
        "<b>Beitragserhöhungen (genauer seit 1.27.1):</b> Die Frist für das Sonderkündigungsrecht steht nur bei der Erhöhung, zu der die Mitteilung gehört. Bei älteren Erhöhungen steht dort die nächste ordentliche Kündigung. Der Vergleich mit der Inflation nennt das Jahr, für das der Wert gilt – für das laufende Jahr gibt es noch keinen Jahreswert, dann zählt das letzte.",
        "<b>Abhaken wie „Zu tun“ (neu in 1.30):</b> Vor jedem Befund steht ein Kreis – antippen hakt ihn als erledigt ab, noch einmal antippen öffnet ihn wieder. Darunter die Auswahl wie im peBs Assistenten: <i>offen</i>, <i>zu prüfen</i>, <i>zu klären</i>, <i>wartet auf Antwort</i> und <i>später …</i> (morgen, in 3 Tagen, 1 Woche, 2 Wochen, 1 Monat oder ein eigener Tag), zum Abschließen <i>erledigt</i>, <i>nichts zu tun</i>, <i>nein – mache ich nicht</i> und <i>ignoriert</i>. Nach jeder Änderung steht oben <b>Rückgängig</b>. Was früher „Ist so gewollt“ war, heißt jetzt „nichts zu tun“, „Habe ich geändert“ heißt „erledigt“ – frühere Antworten gelten weiter. Beim Befund zur Zahlung bleiben „Läuft noch“ (= nichts zu tun) und „Ist beendet“, bei „Bezahlt, aber kein Vertrag“ „Dokument hochladen“ und „Nicht aufnehmen“. Zurückgestellte und abgeschlossene Befunde stehen zugeklappt unter den offenen und zählen nicht mit; erledigte ältere stehen im Verlauf.",
        "<b>Dazu in anderen Integrationen (neu in 1.25):</b> Die zugeklappte Zeile unter einem Befund zeigt, was deine anderen peBs-Integrationen zu seinen Verträgen wissen (Abbuchungen, Hinweise, Dokumente, Claude-Fragen, Aufgaben). Eine Antwort hier gilt über die Zentrale im peBs Assistenten auch dort, wo dieselbe Sache steht – und umgekehrt („Erledigt in … am …“).",
        "<b>Befunde zur Zahlung (neu in 1.23):</b> „vermutlich abgelaufen – letzte Zahlung am …“, „umgestellt – weiter bezahlt wird …“, „Zahlung fehlt seit …“ (bei Haus-, Haftpflicht-, Fahrzeug- und Existenzschutz als Wichtig, weil ohne Beitrag der Schutz entfallen kann), „keine Zahlung in den Kontoauszügen“ oder „als beendet geführt, aber noch bezahlt“. Dort stehen statt „Ist so gewollt“ die Knöpfe <b>Läuft noch</b> – der Vertrag zählt weiter wie laufend, bis wieder eine Zahlung kommt und danach erneut eine ausbleibt – und <b>Ist beendet</b>: trägt beim Vertrag den Status „beendet“ ein, mit dem Tag, bis zu dem er bezahlt ist, als Ende (unter „Angaben korrigieren“ änderbar). Notiz und Rückfrage an Claude gehen wie bei jedem Befund.",
        "<b>Bezahlt, aber kein Vertrag (neu in 1.24):</b> Zahlungen an Versicherer, Bausparkassen oder Vorsorge, die noch laufen, aber zu keinem bekannten Vertrag gehören – je Nummer im Verwendungszweck ein Befund (zwei und mehr Zahlungen: Mittel, bisher eine: Info). <b>Dokument hochladen</b> springt in peBs Assistent: oben steht, wofür hochgeladen wird, das Dokument geht direkt an Versicherungen & Verträge, „Zurück zu Versicherungen & Verträge“ bringt dich hierher zurück. Ist der Vertrag danach bekannt, verschwindet der Befund von selbst. <b>Nicht aufnehmen</b> blendet ihn als beantwortet aus – etwa für eine Mitgliedschaft, die keine Versicherung ist.",
        "Rückfrage an Claude: allgemein oben, zu einem Befund direkt beim Befund, zu einem Dokument im Tab Dokumente, zu Anlageformen im Tab Wissen, zu einer Frist im Tab Fristen, zu einer Aufgabe für die Steuererklärung im Tab Steuern. Oben stehen alle Rückfragen mit ihrem Bezug – den Bezug antippen springt dorthin. Neue Antworten zählt der Tab. Unter der letzten Antwort steht <b>Antworten</b> (neu in 1.26): Das Feld öffnet sich direkt darunter, und Claude sieht beim Antworten seine Antwort davor.",
        "Befunde zu Freistellungsaufträgen (Kapitalertragsteuer einbehalten, Aufträge über dem Pauschbetrag, fast aufgebraucht …) stehen auch im Tab Freistellungsaufträge – dort mit den Zahlen je Bank, dem Vorschlag und dem, was sich zurückholen lässt. Beantwortet ist beantwortet, egal wo.",
        "<b>Kopieren</b> (unter jeder Antwort) legt nur die Antwort in die Zwischenablage – auch ohne HTTPS, also über die lokale Adresse oder das VPN.",
        "<b>Teilen</b> schickt Frage, Antwort und Quellen mit Betreff „Rückfrage an Claude: …“ an eine App (WhatsApp, E-Mail, Notizen …). In der Android-App von Home Assistant erscheint die Auswahl „Teilen mit …“ – dort <b>„Nur einmal“</b> wählen, sonst geht es künftig ohne Auswahl immer an dieselbe App. Im Browser mit HTTPS kommt die Teilen-Funktion des Systems, ohne HTTPS wird kopiert.",
        "<b>Als Aufgabe</b> öffnet das Formular „Neue Aufgabe“ von peBs Familienaufgaben hier über der Karte, ohne die Seite zu wechseln. Vorausgefüllt: Titel = Befund (bei einem Vertrag: Vertrag und Frage), Notiz = Befundtext, Tipp, Verträge, Frage, komplette Antwort, Vorschläge und Quellen, Tag #Versicherungen. Den Rest ergänzen (Kategorie, für wen, Termin, Erinnerung) und speichern; „Öffnen“ im Hinweis springt zur Aufgabe. Abbrechen, Schließen oder die Zurück-Taste legen nichts an.",
        "Nach dem Speichern steht unter der Antwort „Als Aufgabe angelegt: …“ – antippen öffnet die Aufgabe in peBs Familienaufgaben (Familien-Termine, Aufgaben), aufgeklappt und kurz hervorgehoben.",
        "<b>Unter jedem Befund</b> stehen dieselben drei Knöpfe (unter der Auswahl des Zustands): <b>Kopieren</b> nimmt Titel, Ersparnis bzw. Frist, Text, Tipp, Vertrag, Quellen und deine Antwort; <b>Teilen</b> schickt das mit Betreff „Wichtig: …“, „Prüfen: …“ bzw. „Hinweis: …“ und dem Zusatz „– aus peBs Versicherungen &amp; Verträge“; <b>Als Aufgabe</b> füllt Titel = Befund und Notiz = alles davon, Tag #Versicherungen.",
        "„Als Aufgabe angelegt: …“ steht bei Befunden und allen anderen Einschätzungen <b>auf jedem Gerät</b>: Die Aufgabe merkt sich in peBs Familienaufgaben (ab 1.13.0), aus welchem Eintrag sie kommt. Ist sie erledigt, steht „erledigt“ dahinter; wird sie gelöscht, verschwindet der Hinweis (spätestens nach einer Minute). Aufgaben, die vorher angelegt wurden, zeigt nur das Gerät, mit dem sie angelegt wurden.",
      ],
      diagramme: [
        "Beiträge je Jahr und Kategorie, Abbuchungen der nächsten 12 Monate, Beiträge je Person, Preisentwicklung gegen den Verbraucherpreisindex, Sparpotenzial als Wasserfall, Beiträge nach Notwendigkeit, Vermögen und Krypto-Kaufposten, Fristen und der Langzeitverlauf.",
        "Antippen oder darüberfahren zeigt die Werte; zu jedem Diagramm gibt es die Tabelle.",
      ],
      fristen: [
        "Kündigungsfristen zur Hauptfälligkeit, Sonderkündigungen, neue Beiträge, Abläufe, Steuertermine und steuerfrei werdende Krypto-Posten.",
        "Dazu Termine zu Freistellungsaufträgen: Aufträge vor Jahresende fürs neue Jahr prüfen, nachträglicher Auftrag fürs Vorjahr bis 31. Januar, letzte Frist für die Steuererklärung eines Kindes zum Erstatten, Auftrag vor der Auszahlung einer Versicherung.",
        "„zum Vertrag“ öffnet den Vertrag. Alle Fristen stehen auch im Kalender der Integration.",
        "<b>Frage an Claude</b> unter jeder Frist: Claude bekommt dazu den Vertrag mit Dokumenten, Abbuchungen und Befunden – bei Steuer-, Freistellungs- und Krypto-Fristen die Zahlen dazu. Oben im Tab steht die Frage zu allen Fristen zusammen. Die Antwort erscheint bei der Frist (in der Prüfung führt der Bezug hierher) und lässt sich kopieren, teilen oder als Aufgabe anlegen.",
        "Unter jeder Frist: <b>Kopieren</b>, <b>Teilen</b> und <b>Als Aufgabe</b> – mit Datum, Art, Erklärung und Vertrag. Als Aufgabe wird das Datum zur Frist der Aufgabe (bis dahin erledigen); bei neuem Beitrag, Ablauf und steuerfreiem Krypto-Posten zum Termin. Ist es schon vorbei, bleibt es leer. „Als Aufgabe angelegt: …“ steht danach auf jedem Gerät.",
      ],
      steuern: [
        "Was gehört wo in die Steuererklärung – Vorsorgeaufwand, Anlage KAP und SO, Altverträge, Betriebsrente, Wohnungsbauprämie –, wann und warum, dazu die Abgabefristen.",
        "Freistellungsaufträge haben einen eigenen Tab – hier steht nur die Kurzfassung.",
        "Unter jeder Aufgabe für die Steuererklärung: <b>Kopieren</b>, <b>Teilen</b> (z. B. an den Steuerberater) und <b>Als Aufgabe</b> – mit Wo, Wann, Warum, Betrag, Positionen und Quelle, Tags #Versicherungen und #Steuern – und <b>Frage an Claude</b>: Claude bekommt die Aufgabe mit Betrag und Positionen, die übrigen Aufgaben und die Verträge dazu; die Antwort steht darunter (und in der Prüfung). Über den Aufgaben eine Frage zu allem für die Steuererklärung zusammen.",
      ],
      freistellung: [
        "<b>Töpfe:</b> Ein Ehepaar hat zusammen 2.000 € Sparer-Pauschbetrag, jedes Kind eigene 1.000 €. Wer zu wem gehört, erkennt die Karte an den Kontonamen („Giro Max Erika“, „Sparbuch Lena“) – unten unter „Personen zuordnen“ lässt sich das ändern.",
        "<b>Zahlen:</b> Zinsen, Dividenden und die einbehaltene Kapitalertragsteuer kommen aus dem Finanzguru-Export (bzw. peBs Kontoauszüge), je Konto, Bank und Jahr. Eigene Angaben – Aufträge, Erträge laut Jahressteuerbescheinigung – gehen vor.",
        "<b>Passt noch alles?</b> Rot = Steuer einbehalten, obwohl der Pauschbetrag reicht; orange = prüfen (z. B. Auftrag noch nicht eingetragen); grün = passt. Befunde lassen sich wie in der Prüfung beantworten oder an Claude weitergeben; weitere Hinweise und was passt, stehen zugeklappt darunter.",
        "<b>Kacheln aufklappen:</b> „… – so verteilt“ zeigt jeden eingetragenen Auftrag mit Bank, Betrag und Datum, dazu Banken ohne Auftrag und was noch frei ist. „Erträge und Steuer je Bank“ zerlegt die Zahlen der Kachel nach Bank und Konto (bei Bausparverträgen ohne Kontodaten: Guthaben und Zins aus dem Vertrag), mit Vorjahr und den Buchungen des Jahres. „So verteilen“ nennt die Schritte in der Reihenfolge, in der sie zu tun sind: erst nachsehen, wo vermutlich ein Auftrag liegt, der hier fehlt, dann neu erteilen oder erhöhen (rot = es wird Steuer einbehalten oder die nächste Zinsgutschrift steht an), dann senken – und was passt. Darunter, wer unterschreibt, die Summe danach und „Steuer zurückholen“ für frühere Jahre (mit Frist; bei Kindern über eine eigene Steuererklärung). Ist etwas zu tun, steht „So verteilen“ gleich offen.",
        "<b>Vorschlag:</b> je Bank die erwarteten Erträge plus 25 % Puffer, auf 50 € aufgerundet. Bestehende Aufträge bleiben, solange der Pauschbetrag reicht – gesenkt wird nur, was sonst darüber ginge (zuerst Aufträge ohne Erträge). Bei Bausparverträgen mit unbekannten Zinsen bleibt der Auftrag. Der Rest kommt als Reserve zu der Bank, bei der ohnehin ein Auftrag geändert wird; fehlt irgendwo noch der Betrag eines bestehenden Auftrags, wird der Rest erst danach verteilt, damit die Summe nicht über den Pauschbetrag geht. Was frei bleibt, darf frei bleiben. „Übernehmen“ erst, wenn die Aufträge bei den Banken so erteilt sind – Banken zum Nachsehen trägst du selbst mit dem echten Betrag ein.",
        "Dazu künftige Erträge aus Verträgen (z. B. Auszahlung einer Unfallversicherung mit Beitragsrückgewähr), Alternativen (Kinder, NV-Bescheinigung, Steuer zurückholen …) und alle Regeln mit Quelle und Stand.",
        "<b>Eintragen:</b> Bei jeder Bank „Auftrag eintragen“ bzw. „Auftrag ändern“ (den Betrag zeigt das Online-Banking bzw. die App der Bank, meist unter „Service“ oder „Steuern“ → „Freistellungsauftrag“; die Jahressteuerbescheinigung nennt nur den genutzten Teil), unter dem Namen ein Auftrag für eine weitere Bank. Ganz unten: Personen zuordnen, Kapitalerträge von Hand (gehen vor den Buchungen) und die Konten mit Kapitalerträgen.",
        "<b>Rückfrage an Claude</b> zu den Freistellungsaufträgen ganz unten – Claude bekommt dafür die Zahlen dieses Tabs; die Antwort erscheint hier und lässt sich kopieren, teilen oder als Aufgabe anlegen.",
        "Unter jedem Befund, jedem Prüfpunkt (auch unter „Weitere Hinweise“ und „Was passt“) und jeder Möglichkeit unter „Alternativen und Möglichkeiten“ stehen ebenfalls <b>Kopieren</b>, <b>Teilen</b> und <b>Als Aufgabe</b> (Tags #Versicherungen und #Steuern).",
      ],
      vermoegen: [
        "Rückkaufswerte, Guthaben und Bausparen mit ihrer Entwicklung.",
        "Krypto: jede Kaufrate einzeln mit Haltefrist (steuerfrei nach einem Jahr), Wert, Gewinn oder Verlust und Gebühren; Verkäufe nach FIFO mit Freigrenze, dazu Belohnungen.",
        "Die Steuerlage „Verkauf heute“ unter den Krypto-Kacheln lässt sich <b>kopieren</b>, <b>teilen</b> oder <b>als Aufgabe</b> anlegen.",
      ],
      dokumente: [
        "<b>Entscheiden im Persönlichen Assistenten (neu in 1.35):</b> Befunde beantwortest du nicht mehr hier, sondern im peBs Assistenten unter „Zu tun“ › „Zu entscheiden“ („Versicherungen & Verträge: Prüfung“ und „… Dokumente“). Im Reiter „Prüfung“ steht je Befund nur noch eine Zeile mit <b>Im Berater entscheiden</b> – der Tipp springt direkt zu genau diesem Eintrag; dort stehen Text, Tipp und die Antworten (Erledigt, Nichts zu tun, Anders beantworten … mit zu prüfen, zu klären, wartet auf Antwort, später, nein – mache ich nicht, ignoriert und Notiz; bei fehlender Zahlung auch „Läuft noch“ und „Ist beendet“). <b>Am Vertrag</b> (Reiter „Verträge“) bleiben die Markierungen „Wichtig“/„Prüfen“ und „keine Zahlung …“ als Anzeige stehen: Antippen springt zum Befund im Berater, und sobald er dort beantwortet ist, verschwinden sie auch am Vertrag. <b>Dokumente</b>, die eine Entscheidung brauchen, haben im Reiter „Dokumente“ statt der Auswahl den Knopf „Im Berater entscheiden“ (Vertrag wählen oder ignorieren); fragt schon ein Befund dasselbe, springt der Knopf zu ihm – jedes Thema steht im Berater nur einmal. <b>Hier bleiben:</b> eine Zuordnung nachträglich ändern, Verträge bearbeiten, Rückfragen an Claude. Ohne den Assistenten (oder mit einer Fassung vor 1.114) bleibt alles wie bisher in dieser Karte.",
        "Jedes gelesene Dokument mit Zeichen: grüner Haken = zugeordnet, nichts offen; rotes Ausrufezeichen = Entscheidung nötig, mit Grund. Offene stehen oben, ihre Zahl rot am Tab.",
        "Von Hand einem Vertrag zuordnen oder ignorieren – „übernehmen“ erscheint, sobald du die Auswahl änderst. Übersichten lassen sich nur ignorieren.",
        "Ein Dokument, in dem keine Vertragsdaten zu lesen sind, gehört zu dem Vertrag, dessen Nummer im Titel bzw. Dateinamen steht (z. B. „Police 4711000 001.pdf“) – das passiert von selbst.",
        "<b>Dateien aus Synology Drive öffnen:</b> Den Namen oder die Ordnerzeile „Synology Drive: …“ (mit Pfeil) antippen. PDFs, Bilder und Textdateien öffnen gleich hier groß, mit Zoom und „Drucken“ (neu in 1.42). Ohne den peBs Assistenten (ab 1.122) öffnet sich die Datei wie früher in einem neuen Tab; in der Android-App zeigt sie dann der Browser des Handys oder sie wird heruntergeladen (siehe Benachrichtigungen), Home Assistant bleibt offen. Nur für Administratoren und nur für Dateien, die die Integration selbst gelesen hat; der Link gilt 6 Stunden und wird von selbst erneuert.",
        "Passiert beim Antippen nichts, läuft meist noch die alte Ansicht – dann oben „Neu laden“ antippen (bzw. „Cache leeren“ in der Seitenleiste). Drucken geht ab 1.43 auch in der App – dafür braucht es den peBs Assistenten ab 1.124.",
        "Welche Ordner in Synology Drive gelesen werden, sagt peBs Ordnerstruktur (siehe „Wichtig zu wissen“) – auch in einem gemeinsamen Ordner, der dort noch keine Struktur hat. Bei den Quellen steht je Ordner, woher er kommt.",
        "<b>Frage an Claude</b> unter einem Dokument: Claude bekommt den Text des Dokuments und die zugeordneten Verträge (bei einer Übersicht nur kurz) und antwortet beim Dokument – z. B. was drinsteht, ob etwas zu tun ist und bis wann. Oben „Frage an Claude zu den Dokumenten“ für alle zusammen (Titel, Datum, Art, Zuordnung). Alle Rückfragen stehen auch in der Prüfung.",
        "<b>Kopieren</b> und <b>Teilen</b> (weiterleiten an eine App, z. B. WhatsApp oder E-Mail) geben Titel, Datum, Art, Versicherer, Verträge und den Link zu Paperless bzw. den Ordner in Synology Drive weiter – die Datei selbst nicht: dafür das Dokument öffnen und dort teilen. <b>Als Aufgabe</b> legt in peBs Familienaufgaben eine Aufgabe „Dokument: …“ mit diesen Angaben an.",
        "Antworten von Claude zu einem Dokument haben dieselben Knöpfe – Kopieren, Teilen, Als Aufgabe (siehe Tab Prüfung).",
      ],
      wissen: [
        "Alle Richtwerte, Steuerwerte und Erklärungen, auf die sich Prüfung und Steuern stützen – mit Quelle und Stand.",
        "<b>Frage an Claude</b> unter einer Anlageform: Claude bekommt den Eintrag mit Quelle und die Übersicht eurer Verträge; oben „Frage an Claude zum Wissen“ für alles zusammen. Die Antwort ist sachlich mit Quellen – keine Anlageberatung – und steht beim Eintrag bzw. oben, außerdem in der Prüfung.",
        "<b>Kopieren</b>, <b>Teilen</b> (weiterleiten an eine App) und <b>Als Aufgabe</b> gibt es für jeden Eintrag (Text, Risiko, Verfügbarkeit, Quelle und Stand) und für jede Antwort von Claude.",
      ],
    };
    return texte[tab] ? this._hilfe(`tab:${tab}`, titel, texte[tab]) : "";
  }

  _verdrahten() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => { this._tab = b.dataset.tab; PebsEinblenden.fuer(this).leeren(); this._render(); }));
    root.querySelectorAll("[data-aktion]").forEach((b) => b.addEventListener("click", (ev) => this._aktion(b, ev)));
    root.querySelectorAll("select.st-wahl[data-hinweis]").forEach((el) => el.addEventListener("change", () => this._hStatusWahl(el)));
    root.querySelector('input[name="h-spaeter-datum"]')?.addEventListener("change", (ev) => { if (this._hSpaeter) this._hSpaeter.tag = ev.target.value; });
    root.querySelectorAll("[data-filter]").forEach((s) => s.addEventListener("change", () => { this._filter[s.dataset.filter] = s.value; this._render(); }));
    // Dokumente: „übernehmen“ nur, solange die Auswahl vom gespeicherten Stand abweicht
    root.querySelectorAll("select[data-dok]").forEach((s) => s.addEventListener("change", () => {
      const knopf = s.parentElement.querySelector('[data-aktion="zuordnen"]');
      if (knopf) knopf.hidden = s.value === (s.dataset.gespeichert || "");
    }));
    root.querySelectorAll("form[data-form]").forEach((f) => f.addEventListener("submit", (ev) => { ev.preventDefault(); this._formular(f, ev.submitter); }));
    // Freistellungsaufträge: Person dem Ehepaar zuordnen bzw. eigener Pauschbetrag – sofort speichern
    root.querySelectorAll("select[data-rolle]").forEach((sel) => sel.addEventListener("change", async () => {
      sel.disabled = true;
      if (await this._dienst("freistellung_rolle", { person: sel.dataset.rolle, rolle: sel.value })) this._meldung("Gespeichert.");
    }));
    // Rückfragen: Entwurf, Zeitpunkt und aufgeklappte Formulare über das Neuzeichnen hinweg behalten
    root.querySelectorAll("textarea[data-frage]").forEach((el) => el.addEventListener("input", () => { (this._entwurf[el.dataset.frage] ||= {}).text = el.value; }));
    root.querySelectorAll("select[data-wann]").forEach((el) => el.addEventListener("change", () => { (this._entwurf[el.dataset.wann] ||= {}).wann = el.value; }));
    root.querySelectorAll("details[data-frage-auf]").forEach((el) => {
      el.addEventListener("toggle", () => { if (el.open) this._frageAuf.add(el.dataset.frageAuf); else this._frageAuf.delete(el.dataset.frageAuf); });
      el.querySelector("summary")?.addEventListener("click", () => setTimeout(() => { if (el.open) el.querySelector("textarea")?.focus(); }, 60));
    });
    root.querySelectorAll("details[data-tarif-text]").forEach((el) => el.addEventListener("toggle", () => {
      const k = el.dataset.tarifText;
      if (el.open) { this._tarifAuf.add(k); this._tarifTextLaden(k); } else this._tarifAuf.delete(k);
    }));
    root.querySelectorAll("textarea, input").forEach((el) => el.addEventListener("blur", () => {
      if (this._spaeter) setTimeout(() => { if (this._spaeter && !this._tipptGerade()) this._render(); }, 200);
    }));
    this._gelesenMelden();
    // Tooltip für Diagramme (Treffer größer als die Marke)
    const tip = root.querySelector(".tooltip");
    root.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("mousemove", (ev) => {
        const karte = root.querySelector("ha-card").getBoundingClientRect();
        tip.innerHTML = el.dataset.tip;
        tip.hidden = false;
        const x = ev.clientX - karte.left + 14;
        tip.style.left = `${Math.min(x, karte.width - 230)}px`;
        tip.style.top = `${ev.clientY - karte.top + 14}px`;
      });
      el.addEventListener("mouseleave", () => { tip.hidden = true; });
    });
  }

  async _aktion(el, ev) {
    const a = el.dataset.aktion;
    if (a && a.startsWith("h-")) return this._hAktion(a, el);
    if (a === "aktualisieren") {
      // Animierter Knopf: ⟳ dreht sich, bis alle Dokumente neu geholt und geprüft sind, danach ✓ bzw. Grund
      return PebsAktualisieren.anbinden(this.shadowRoot).aktualisieren(el, async () => (await this._dienst("aktualisieren", {})) || this._letzterFehler || false);
    }
    if (a === "drucken") return this._drucken();
    if (a === "datei") return this._dateiOeffnen(el, ev);
    if (a === "neu-laden") { window.location.reload(); return undefined; }
    if (a === "aufklappen") {
      const id = el.dataset.id;
      if (this._offen.has(id)) this._offen.delete(id); else this._offen.add(id);
      return this._render();
    }
    if (a === "berater") { ev?.stopPropagation?.(); return this._zumBerater(el.dataset.gruppe, el.dataset.id); } // ab 1.35.0
    // ab 1.44.0: Vertrag, Befund und Eintrag öffnen sich an Ort und Stelle statt im anderen Reiter
    if (a === "zu-vertrag") {
      const vid = el.dataset.id;
      return PebsEinblenden.fuer(this).umschalten(el, () => {
        const v = (this._d.vertraege || []).find((x) => x.id === vid);
        return v ? this._vertragZeile(v, true) : `<div class="leer klein">Der Vertrag steht nicht mehr in der Übersicht.</div>`;
      });
    }
    // ab 1.44.0: Inhalt eines anderen Reiters gleich hier zeigen statt dorthin zu springen
    if (a === "reiter-hier") return PebsEinblenden.fuer(this).umschalten(el, () => this[`_tab_${el.dataset.reiter}`]?.() ?? "");
    if (a === "alle-befunde") return PebsEinblenden.fuer(this).umschalten(el, () => (this._d.pruefung?.befunde || []).filter((b) => b.offen).map((b) => this._befund(b)).join(""));
    if (a === "zu-gruppe") {
      const ziel = this.shadowRoot.querySelector(`[data-gruppe="${el.dataset.id}"]`);
      if (ziel) this._scrollZu(ziel);
      return undefined;
    }
    if (a === "zu-befund") {
      const bid = el.dataset.befund;
      return PebsEinblenden.fuer(this).umschalten(el, () => { const b = (this._d.pruefung?.befunde || []).find((x) => x.id === bid); return b ? this._befund(b) : `<div class="leer klein">Der Befund ist nicht mehr da.</div>`; });
    }
    if (a === "zu-fsa-inhaber") {
      const ziel = [...this.shadowRoot.querySelectorAll("[data-fsa-inhaber]")].find((x) => x.dataset.fsaInhaber === el.dataset.id);
      if (ziel) this._scrollZu(ziel);
      return undefined;
    }
    if (a === "antwort") {
      const notiz = el.dataset.antwort === "notiz" ? this.shadowRoot.querySelector(`textarea[data-notiz="${el.dataset.befund}"]`)?.value || "" : undefined;
      const daten = { befund_id: el.dataset.befund, antwort: el.dataset.antwort };
      if (notiz !== undefined) daten.notiz = notiz;
      // „Notiz speichern“ zeigt am Knopf, ob es geklappt hat
      if (notiz !== undefined) {
        return this._sp.speichern(el, async () => {
          this._letzterFehler = "";
          return (await this._dienst("befund_beantworten", daten)) || this._letzterFehler || false;
        });
      }
      return this._dienst("befund_beantworten", daten);
    }
    if (a === "ohne-hochladen") {
      // Zahlungen ohne Vertrag: zum Hochladen in peBs Assistent springen (Weitergabe an Versicherungen, mit „Zurück“)
      const nr = el.dataset.nummer ? ` Nr. …${el.dataset.nummer.slice(-4)}` : "";
      let ok = false;
      try {
        ok = window.pebsAssistent?.oeffnen ? await window.pebsAssistent.oeffnen(this._hass, {
          ansicht: "hochladen", ziel: "versicherungen",
          titel: `Vertrag ${el.dataset.anbieter || ""}${nr} hochladen`.replace(/\s+/g, " "),
          zurueck: location.pathname + location.search, zurueckText: "Zurück zu Versicherungen & Verträge",
          herkunft: "Versicherungen › Prüfung" }) : false;
      } catch (_) { ok = false; }
      if (!ok) this._meldung("peBs Assistent ist nicht erreichbar – den Versicherungsschein bitte in Paperless ablegen, er wird beim nächsten Abruf gelesen.");
      return;
    }
    if (a === "zahlung-beendet") {
      // fest als beendet eintragen (eigene Angabe), Ende = so weit ist er bezahlt
      const daten = { vertrag_id: el.dataset.id, status: "beendet" };
      if (el.dataset.ende) daten.ende = el.dataset.ende;
      return this._sp.speichern(el, async () => {
        this._letzterFehler = "";
        return (await this._dienst("vertrag_speichern", daten)) || this._letzterFehler || false;
      });
    }
    if (a === "zuordnen") {
      const sel = this.shadowRoot.querySelector(`select[data-dok="${CSS.escape(el.dataset.dok)}"]`);
      el.disabled = true;
      if (await this._dienst("dokument_zuordnen", { dokument: el.dataset.dok, vertrag_id: sel?.value || "" })) this._meldung("Übernommen.");
      return true;
    }
    if (a === "antrag-zuordnen") {
      // Dokumente eines nur aus Angebot/Antrag bekannten Vertrags dem vermuteten Vertrag zuordnen
      const v = (this._d?.vertraege || []).find((x) => x.id === el.dataset.id);
      const doks = (v?.dokumente || []).map((d) => d.schluessel);
      for (const [i, dok] of doks.entries()) {
        if (!(await this._dienst("dokument_zuordnen", { dokument: dok, vertrag_id: el.dataset.ziel }, i === doks.length - 1))) return false;
      }
      this._meldung("Zugeordnet.");
      return true;
    }
    if (a === "loeschen-vertrag") {
      if (!confirm("Vertrag entfernen bzw. ausblenden?")) return;
      return this._dienst("vertrag_loeschen", { vertrag_id: el.dataset.id });
    }
    if (a === "fsa-loeschen") {
      if (!confirm(`Auftrag bei ${el.dataset.bank} entfernen?`)) return undefined;
      return this._dienst("freistellung_speichern", { bank: el.dataset.bank, schluessel: el.dataset.schluessel, loeschen: true });
    }
    if (a === "fsa-vorschlag") return this._fsaVorschlag(el);
    if (a === "ertrag-loeschen") return this._dienst("ertrag_speichern", { bank: el.dataset.bank, jahr: Number(el.dataset.jahr), ...(el.dataset.fuer ? { fuer: el.dataset.fuer } : {}) });
    if (a === "kauf-loeschen") return this._dienst("krypto_kauf_speichern", { loeschen: el.dataset.ref });
    if (a === "fragen") return this._fragen(el);
    if (a === "antworten") {
      const id = el.dataset.auftrag;
      const platz = el.dataset.ort || "";
      const sk = `${platz}|${id}`;
      if (this._antwortAuf.has(sk)) this._antwortAuf.delete(sk); else this._antwortAuf.add(sk);
      this._render();
      const feld = this.shadowRoot.querySelector(`textarea[data-frage="${CSS.escape(`antwort:${platz}:${id}`)}"]`);
      if (feld && typeof feld.focus === "function") {
        feld.focus({ preventScroll: true });
        PebsPosition.zeigen((feld.closest && feld.closest(".antwort-form")) || feld, { ganz: true });
      }
      return undefined;
    }
    if (["antwort-kopieren", "antwort-teilen", "als-aufgabe"].includes(a)) {
      const x = this._auftraege().find((y) => y.id === el.dataset.auftrag);
      if (!x?.antwort) return undefined;
      if (a === "antwort-kopieren") return this._antwortKopieren(el, x);
      if (a === "antwort-teilen") return this._antwortTeilen(el, x);
      return this._alsAufgabe(el, x);
    }
    if (a === "zu-eintrag") {
      const { art, id: eid } = el.dataset;
      if (art === "befund") return PebsEinblenden.fuer(this).umschalten(el, () => { const b = (this._d.pruefung?.befunde || []).find((x) => x.id === eid); return b ? this._befund(b) : ""; });
      return PebsEinblenden.fuer(this).umschalten(el, () => this._einEintrag(art, eid));
    }
    if (a === "aufgabe-oeffnen") {
      ev?.preventDefault();
      navigieren(this._faLink(el.dataset.id));
      return undefined;
    }
    if (["auftrag-abbrechen", "auftrag-entfernen", "uebernehmen", "erledigt-zurueck"].includes(a)) {
      const aktion = { "auftrag-abbrechen": "abbrechen", "auftrag-entfernen": "entfernen", uebernehmen: "uebernehmen", "erledigt-zurueck": "erledigt_zurueck" }[a];
      const daten = { aktion, auftrag: el.dataset.auftrag };
      if (a === "uebernehmen") daten.vorschlag = Number(el.dataset.nr);
      el.disabled = true;
      if (await this._dienst("auftrag", daten)) this._meldung({ abbrechen: "Abgebrochen.", entfernen: "Entfernt.", uebernehmen: "Übernommen.", erledigt_zurueck: "Der Befund steht wieder wie davor." }[aktion]);
      return true;
    }
    return undefined;
  }

  // ------------------------------------------------------------------ Springen

  /* Befund aus der Übersicht: Tab Prüfung, Befund aufgeklappt, bündig unter der Kopfleiste und kurz hervorgehoben */
  _zuBefund(id) {
    this._tab = "pruefung";
    this._zielBefund = { id, bis: Date.now() + 2600 };
    this._render();
    const ziel = [...this.shadowRoot.querySelectorAll("[data-befund-id]")].find((x) => x.dataset.befundId === id);
    if (!ziel) return;
    for (let p = ziel.parentElement; p; p = p.parentElement) if (p.tagName === "DETAILS") p.open = true;
    this._scrollZu(ziel);
    setTimeout(() => this.shadowRoot.querySelectorAll(".befund.ziel").forEach((x) => x.classList.remove("ziel")), 2700);
  }

  // Ein Dokument, Wissen-Eintrag, eine Frist oder Steuer-Zeile an Ort und Stelle: aus dem Inhalt ihres Reiters herausgelöst
  _einEintrag(art, id) {
    const tab = { dokument: "dokumente", wissen: "wissen", frist: "fristen", steuer: "steuern" }[art];
    const leer = `<div class="leer klein">Nicht mehr in der Übersicht.</div>`;
    if (!tab || typeof this[`_tab_${tab}`] !== "function") return leer;
    const t = document.createElement("template");
    t.innerHTML = this[`_tab_${tab}`]();
    const el = [...t.content.querySelectorAll("[data-eintrag]")].find((x) => x.dataset.eintrag === `${art}:${id}`);
    return el ? el.outerHTML : leer;
  }

  /* Dokument, Wissen-Eintrag oder Frist (aus den Rückfragen in der Prüfung): Tab öffnen, bündig oben, kurz hervorgehoben */
  _zuEintrag(art, id) {
    this._tab = { dokument: "dokumente", wissen: "wissen", frist: "fristen", steuer: "steuern" }[art] || "pruefung";
    this._zielEintrag = { key: `${art}:${id}`, bis: Date.now() + 2600 };
    this._render();
    const ziel = [...this.shadowRoot.querySelectorAll("[data-eintrag]")].find((x) => x.dataset.eintrag === `${art}:${id}`);
    if (!ziel) return;
    this._scrollZu(ziel);
    setTimeout(() => this.shadowRoot.querySelectorAll("[data-eintrag].ziel").forEach((x) => x.classList.remove("ziel")), 2700);
  }

  _zielKlasse(art, id) {
    return this._zielEintrag?.key === `${art}:${id}` && Date.now() < this._zielEintrag.bis ? " ziel" : "";
  }

  _scrollZu(el) {
    PebsPosition.zeigen(el);
  }

  // ------------------------------------------------------------------ Rückfragen an Claude

  async _dienstAntwort(service, daten) {
    try {
      const r = await this._hass.callWS({ type: "call_service", domain: DOMAIN, service, service_data: daten, return_response: true });
      return r?.response || {};
    } catch (err) {
      this._meldung(`Fehler: ${err?.message || err}`);
      return null;
    }
  }

  _bezugKey(bezug) { return ["befund", "vertrag", "dokument", "wissen", "frist", "steuer", "thema"].includes(bezug.art) ? `${bezug.art}:${bezug.id}` : "allgemein"; }

  _auftraege() { return (this._d?.rueckfragen || {}).auftraege || []; }

  _auftraegeFuer(bezug) {
    const k = this._bezugKey(bezug);
    return this._auftraege().filter((x) => this._bezugKey(x.bezug || { art: "allgemein" }) === k);
  }

  _neueAntworten() { return this._auftraege().filter((x) => x.status === "beantwortet" && !x.gelesen).length; }

  /* Fragen an Claude als orange Zahl (ab 1.32.0; Regel für alle peBs-Karten): Eine Rückfrage zählt vom Absenden, bis
     ihre Antwort gesehen ist – geplant, fällig, läuft oder beantwortet und ungelesen (wie im peBs Assistenten). Jede
     zählt an genau einem Ort: dem Tab, in dem gefragt wurde, und dort an ihrem Eintrag (Befund, Vertrag, Dokument,
     Frist, Steuer-Aufgabe, Wissen, Kasten eines Themas). Gibt es den Eintrag nicht mehr, zählt sie im Kasten
     „Rückfragen an Claude“ in der Prüfung (Schlüssel „allgemein“). Die Zahl im Menü kommt aus dem Attribut
     claude_offen des Status-Sensors (peBs Menü-Zahlen). Stil wie .pebs-claude-zahl im Baustein „Weitergeben“ der
     anderen Karten – Menü-Zahlen färbt sie grau, wenn „Fragen an Claude“ nicht mitzählt. */
  _rfZaehlt(x) { return ["geplant", "faellig", "laeuft"].includes(x.status) || (x.status === "beantwortet" && !x.gelesen); }

  _rfZiel(x) {
    const b = x.bezug || { art: "allgemein" };
    const d = this._d || {};
    let tab = "";
    if (b.art === "befund") tab = (d.pruefung?.befunde || []).some((y) => y.id === b.id) ? "pruefung" : "";
    else if (b.art === "vertrag") tab = (d.vertraege || []).some((v) => v.id === b.id) ? "vertraege" : "";
    else if (RF_EINTRAG_TAB[b.art]) tab = this._eintrag(b.art, b.id) ? RF_EINTRAG_TAB[b.art] : "";
    else if (b.art === "thema") tab = (RF_THEMEN[b.id] || [])[1] || "";
    return tab ? { tab, key: this._bezugKey(b) } : { tab: "pruefung", key: "allgemein" };
  }

  // Je Darstellung einmal: Kennungen der zählenden Rückfragen je Tab und je Eintrag
  _rfZaehlen() {
    const z = { tab: {}, key: {} };
    for (const x of this._auftraege()) {
      if (!x.id || !this._rfZaehlt(x)) continue;
      const { tab, key } = this._rfZiel(x);
      (z.tab[tab] = z.tab[tab] || []).push(x.id);
      (z.key[key] = z.key[key] || []).push(x.id);
    }
    return z;
  }

  _czIds(...keys) { return keys.flatMap((k) => (this._rfZ?.key || {})[k] || []); }

  // Die orange Zahl; data-cz merkt die Kennungen, damit „gelesen“ sie ohne Neuzeichnen kleiner machen kann
  _cz(ids, titel = "") {
    const liste = [...new Set(ids || [])];
    if (!liste.length) return "";
    return `<span class="pebs-claude-zahl" data-cz="${esc(liste.join(" "))}"${titel ? ' data-cz-fest="1"' : ""} title="${esc(titel || this._czTitel(liste.length))}"><ha-icon icon="mdi:chat-question-outline"></ha-icon>${liste.length > 99 ? "99+" : liste.length}</span>`;
  }

  _czTitel(n) { return `${n === 1 ? "1 Frage" : `${n} Fragen`} an Claude – offen oder die Antwort noch nicht gesehen`; }

  _czAuffrischen() {
    const zaehlt = new Set(this._auftraege().filter((x) => this._rfZaehlt(x)).map((x) => x.id));
    for (const el of this.shadowRoot.querySelectorAll(".pebs-claude-zahl[data-cz]")) {
      const n = el.dataset.cz.split(" ").filter((id) => zaehlt.has(id)).length;
      if (!n) { el.remove(); continue; }
      if (el.lastChild) el.lastChild.nodeValue = n > 99 ? "99+" : String(n);
      if (!el.dataset.czFest) el.title = this._czTitel(n);
    }
    if (this._d?.rueckfragen) this._rfZ = this._rfZaehlen();
  }

  async _fragen(el) {
    const bezug = { art: el.dataset.art || "allgemein", id: el.dataset.id || "" };
    const auf = el.dataset.auf || ""; // Antwort auf eine Antwort von Claude: eigenes Feld direkt darunter
    const platz = el.dataset.ort || "";
    const k = auf ? `antwort:${platz}:${auf}` : this._bezugKey(bezug);
    const text = (this.shadowRoot.querySelector(`textarea[data-frage="${CSS.escape(k)}"]`)?.value || "").trim();
    const wahl = this.shadowRoot.querySelector(`select[data-wann="${CSS.escape(k)}"]`)?.value || "sofort";
    if (!text) { this._meldung("Bitte eine Frage oder einen Auftrag eingeben."); return; }
    const [wann, stunden] = wahl.split(":");
    const daten = { aktion: "neu", text, wann };
    if (stunden) daten.stunden = Number(stunden);
    if (bezug.art === "befund") daten.befund_id = bezug.id;
    if (bezug.art === "vertrag") daten.vertrag_id = bezug.id;
    if (bezug.art === "thema") daten.thema = bezug.id;
    if (bezug.art === "dokument") daten.dokument = bezug.id;
    if (bezug.art === "wissen") daten.wissen = bezug.id;
    if (bezug.art === "frist") daten.frist = bezug.id;
    if (bezug.art === "steuer") daten.steuer = bezug.id;
    el.disabled = true;
    const r = await this._dienstAntwort("auftrag", daten);
    el.disabled = false;
    if (!r) return;
    delete this._entwurf[k];
    this._frageAuf.delete(k);
    if (auf) this._antwortAuf.delete(`${platz}|${auf}`);
    this.shadowRoot.activeElement?.blur?.(); // sonst wartet das Neuzeichnen auf das Verlassen des Textfelds
    this._meldung(r.hinweis || "Gesendet.");
    await this._laden();
  }

  _wannOptionen() {
    const rf = this._d?.rueckfragen || {};
    const st = rf.assistent || {};
    const uhr = { mittag: "12:00", abend: "18:00", morgen: "07:00", ...(rf.uhrzeiten || {}) };
    const jetzt = new Date();
    const hm = `${String(jetzt.getHours()).padStart(2, "0")}:${String(jetzt.getMinutes()).padStart(2, "0")}`;
    const opt = [["sofort", st.aktiv ? "Sofort" : "Sofort (ohne Sofort-Start: beim nächsten Lauf)"]];
    for (const n of rf.stunden || [1, 2, 3, 6, 12]) opt.push([`stunden:${n}`, n === 1 ? "In 1 Stunde" : `In ${n} Stunden`]);
    if (hm < uhr.mittag) opt.push(["mittag", `Heute Mittag (${uhr.mittag})`]);
    if (hm < uhr.abend) opt.push(["abend", `Heute Abend (${uhr.abend})`]);
    opt.push(["morgen", `${hm < uhr.morgen ? "Heute" : "Morgen"} früh (${uhr.morgen})`]);
    opt.push(["lauf", `Mit dem nächsten Lauf${st.naechster_lauf ? ` (${zeitText(st.naechster_lauf)})` : ""}`]);
    return opt;
  }

  // Aufklappbares Formular: Frage oder Auftrag, Zeitpunkt, Senden
  _frageDetails(bezug, label = "Rückfrage an Claude") {
    if (!this._d?.rueckfragen) return "";
    const k = this._bezugKey(bezug);
    const entwurf = this._entwurf[k] || {};
    const opt = this._wannOptionen();
    const wahl = opt.some(([w]) => w === entwurf.wann) ? entwurf.wann : "sofort";
    return `<details class="rueckfrage" data-frage-auf="${esc(k)}" ${this._frageAuf.has(k) ? "open" : ""}><summary><ha-icon icon="mdi:chat-question-outline"></ha-icon> ${esc(label)}${RF_EINTRAG_TAB[bezug.art] ? this._cz(this._czIds(k)) : ""}</summary>
      <div class="frage-form"><textarea data-frage="${esc(k)}" rows="2" placeholder="${esc(RF_PLATZHALTER[`${bezug.art}:${bezug.id}`] || RF_PLATZHALTER[bezug.art] || RF_PLATZHALTER.allgemein)}">${esc(entwurf.text || "")}</textarea>
      <div class="frage-zeile"><select data-wann="${esc(k)}">${opt.map(([w, n]) => `<option value="${w}" ${w === wahl ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
      <button class="knopf" data-aktion="fragen" data-art="${esc(bezug.art)}" data-id="${esc(bezug.id || "")}"><ha-icon icon="mdi:send"></ha-icon><span>Senden</span></button></div></div></details>`;
  }

  _auftraegeHtml(bezug) {
    const liste = this._auftraegeFuer(bezug);
    return liste.length ? `<div class="auftraege">${liste.map((x) => this._auftragHtml(x)).join("")}</div>` : "";
  }

  _bezugText(bezug) {
    if (!bezug || bezug.art === "allgemein") return "Allgemeine Frage";
    if (bezug.art === "thema") {
      const [name, tab] = RF_THEMEN[bezug.id] || [bezug.id, "pruefung"];
      return `Zu <a data-aktion="reiter-hier" data-reiter="${tab}">${esc(bezug.titel || name)}</a>`;
    }
    if (bezug.art === "dokument" || bezug.art === "wissen" || bezug.art === "frist" || bezug.art === "steuer") {
      const e = this._eintrag(bezug.art, bezug.id);
      const was = { dokument: "Zum Dokument", wissen: "Zu", frist: "Zur Frist", steuer: "Zur Steuererklärung:" }[bezug.art];
      if (!e) return `${was} „${esc(bezug.titel || bezug.id)}“ (${{ dokument: "nicht mehr in der Liste", wissen: "nicht mehr im Tab Wissen", frist: "nicht mehr im Tab Fristen", steuer: "nicht mehr im Tab Steuern" }[bezug.art]})`;
      const titel = bezug.art === "frist" ? `${e.titel} (${datum(e.datum)})` : bezug.art === "steuer" ? e.was : e.titel;
      return `${was} <a data-aktion="zu-eintrag" data-art="${bezug.art}" data-id="${esc(bezug.id)}">${esc(titel)}</a>${bezug.art === "wissen" ? " (Wissen)" : ""}`;
    }
    if (bezug.art === "vertrag") {
      const da = (this._d.vertraege || []).some((v) => v.id === bezug.id);
      return da ? `Zum Vertrag <a data-aktion="zu-vertrag" data-id="${esc(bezug.id)}">${esc(this._vertragName(bezug.id))}</a>` : `Zum Vertrag „${esc(bezug.titel || bezug.id)}“ (nicht mehr in der Übersicht)`;
    }
    const da = (this._d.pruefung?.befunde || []).some((b) => b.id === bezug.id);
    return `Zum Befund „${esc(bezug.titel || bezug.id)}“${da ? "" : " (inzwischen erledigt)"}`;
  }

  _paperlessUrl(nr) {
    const doks = this._d.dokumente || [];
    const genau = doks.find((dk) => dk.schluessel === `paperless:${nr}`);
    if (genau?.url) return genau.url;
    const muster = doks.find((dk) => /\/documents\/\d+\/details\/?$/.test(dk.url || ""));
    return muster ? muster.url.replace(/\/documents\/\d+\/details\/?$/, `/documents/${Number(nr)}/details`) : "";
  }

  _quelleLink(q) {
    if (q.url) return `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(q.titel || q.url)}</a>`;
    if (q.dokument) {
      const dk = (this._d.dokumente || []).find((x) => x.schluessel === q.dokument) || { schluessel: q.dokument };
      return this._dateiTitel({ ...dk, titel: q.titel || dk.titel || q.dokument });
    }
    if (q.paperless_id) {
      const url = this._paperlessUrl(q.paperless_id);
      const titel = esc(q.titel || `Paperless #${q.paperless_id}`);
      return url ? `<a href="${esc(url)}" target="_blank" rel="noopener"${pebsPaperless(url, q.titel)}>${titel}</a>` : titel;
    }
    return esc(q.titel || "");
  }

  _auftragHtml(x, mitBezug = false) {
    const st = (this._d.rueckfragen || {}).assistent || {};
    const lauf = `beim nächsten geplanten Lauf${st.naechster_lauf ? ` (${zeitText(st.naechster_lauf)})` : ""}`;
    const stand = {
      geplant: `geplant für ${zeitText(x.faellig)}`,
      faellig: !st.da ? "wartet – der peBs Assistent ist nicht eingerichtet" : x.wann === "lauf" || !st.aktiv || (x.starts || 0) >= 2 ? `kommt ${lauf} dran` : "Claude wird gestartet …",
      laeuft: `Claude arbeitet daran (seit ${zeitText(x.gestartet)})`,
      beantwortet: `beantwortet ${zeitText(x.beantwortet)}`,
      abgebrochen: "abgebrochen",
      fehler: x.fehler || "nicht beantwortet",
    }[x.status] || x.status;
    const offen = ["geplant", "faellig", "laeuft"].includes(x.status);
    const neu = x.status === "beantwortet" && (!x.gelesen || this._neuGezeigt.has(x.id));
    if (x.status === "beantwortet" && !x.gelesen) this._zuLesen.add(x.id);
    let html = `<div class="auftrag ${neu ? "neu" : ""} ${x.status === "fehler" ? "fehler" : ""}">${mitBezug ? `<div class="klein bezug">${this._bezugText(x.bezug)}</div>` : ""}<div class="q"><ha-icon icon="mdi:account-question-outline"></ha-icon><div><div>${mehrzeilig(x.text)}</div><div class="klein">${esc(stand)}${neu ? ' · <b class="gruen">neu</b>' : ""}</div></div></div>`;
    if (x.antwort) {
      const quellen = (x.quellen || []).map((q) => this._quelleLink(q)).join(" · ");
      const vorschlaege = (x.vorschlaege || []).map((v, i) => `<div class="vorschlag"><ha-icon icon="mdi:lightbulb-on-outline"></ha-icon><div><div>${esc(v.text)}</div>${v.uebernommen ? `<div class="klein gruen">übernommen ${esc(zeitText(v.uebernommen))}</div>` : v.abgelehnt ? `<div class="klein">nicht übernommen ${esc(zeitText(v.abgelehnt))}</div>` : this._imBerater() ? this._vorschlagBerater(x, i) : `<button class="knopf" data-aktion="uebernehmen" data-auftrag="${esc(x.id)}" data-nr="${i}"><ha-icon icon="mdi:check"></ha-icon><span>Übernehmen</span></button>`}</div></div>`).join("");
      const aufgaben = (x.aufgaben || []).map((t) => `<div class="klein a-aufgabe"><ha-icon icon="mdi:clipboard-check-outline"></ha-icon><span>Als Aufgabe angelegt: <a href="${esc(this._faLink(t.id))}" data-aktion="aufgabe-oeffnen" data-id="${esc(t.id)}" title="In peBs Familienaufgaben öffnen">${esc(t.titel || "öffnen")}</a></span></div>`).join("");
      html += `<div class="a-antwort"><ha-icon icon="mdi:robot-outline"></ha-icon><div><div class="antwort-text">${mehrzeilig(x.antwort)}</div>${quellen ? `<div class="quellen">Quellen: ${quellen}</div>` : ""}${this._erledigtHtml(x)}${vorschlaege}${aufgaben}</div></div>`;
    }
    // dieselbe Rückfrage kann oben im Kasten und beim Vertrag, Dokument … stehen: das Feld nur dort, wo getippt wurde
    const platz = mitBezug ? "oben" : this._tab || "liste";
    const auf = this._antwortAuf.has(`${platz}|${x.id}`);
    const antworten = this._antwortenMoeglich(x)
      ? `<button class="knopf flach${auf ? " aktiv" : ""}" data-aktion="antworten" data-auftrag="${esc(x.id)}" data-ort="${esc(platz)}" title="Claude direkt hier antworten – Claude sieht dabei die Frage und seine Antwort davor"><ha-icon icon="mdi:reply-outline"></ha-icon><span>Antworten</span></button>`
      : "";
    const weitergeben = antworten + (x.antwort ? this._antwortKnoepfe(x) : "");
    html += `<div class="knoepfe klein">${weitergeben}<button class="knopf flach ${offen ? "" : "rot"}${weitergeben ? " rechts" : ""}" data-aktion="${offen ? "auftrag-abbrechen" : "auftrag-entfernen"}" data-auftrag="${esc(x.id)}">${offen ? "Abbrechen" : "Entfernen"}</button></div>${antworten && auf ? this._antwortFormHtml(x, platz) : ""}</div>`;
    return html;
  }

  // ab 1.31: Claude hat den Befund der Rückfrage abgehakt (Feld erledigt) – mit „Rückgängig“, solange es so steht
  _erledigtHtml(x) {
    const e = x.erledigt;
    if (!e) return "";
    if (!e.ok) return `<div class="klein a-aufgabe"><ha-icon icon="mdi:information-outline"></ha-icon><span>${esc(e.text || "Nicht abgehakt.")}</span></div>`;
    if (e.zurueck) return `<div class="klein a-aufgabe"><ha-icon icon="mdi:undo"></ha-icon><span>Abhaken zurückgenommen ${esc(zeitText(e.zurueck))} – ${esc(e.text)}</span></div>`;
    return `<div class="klein a-aufgabe"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>Von Claude abgehakt: ${esc(e.text)}</span><button class="knopf flach" data-aktion="erledigt-zurueck" data-auftrag="${esc(x.id)}" title="Den Befund wieder so stellen wie davor">Rückgängig</button></div>`;
  }

  // „Antworten“ nur unter der letzten Rückfrage zum selben Bezug, wenn sie beantwortet ist – kommt danach schon eine
  // neue, wartet man auf deren Antwort. Ohne Rückfragen (peBs Assistent fehlt) gibt es den Knopf nicht.
  _antwortenMoeglich(x) {
    if (!this._d?.rueckfragen || x.status !== "beantwortet" || !x.antwort) return false;
    const liste = this._auftraegeFuer(x.bezug || { art: "allgemein" });
    return liste.length > 0 && liste[liste.length - 1].id === x.id;
  }

  // Feld für die Antwort direkt unter der Antwort von Claude: geht als neue Rückfrage zum selben Bezug – Claude
  // bekommt dabei die letzten Fragen und Antworten dazu (früher) und sieht so, worauf du antwortest.
  _antwortFormHtml(x, platz) {
    const k = `antwort:${platz}:${x.id}`;
    const entwurf = this._entwurf[k] || {};
    const opt = this._wannOptionen();
    const wahl = opt.some(([w]) => w === entwurf.wann) ? entwurf.wann : "sofort";
    const b = x.bezug || { art: "allgemein", id: "" };
    return `<div class="frage-form antwort-form"><textarea data-frage="${esc(k)}" rows="2" placeholder="Deine Antwort – z. B. „Passt so, ist für mich in Ordnung“ oder eine Nachfrage">${esc(entwurf.text || "")}</textarea>
      <div class="frage-zeile"><select data-wann="${esc(k)}">${opt.map(([w, n]) => `<option value="${w}" ${w === wahl ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
      <button class="knopf" data-aktion="fragen" data-art="${esc(b.art || "allgemein")}" data-id="${esc(b.id || "")}" data-auf="${esc(x.id)}" data-ort="${esc(platz)}"><ha-icon icon="mdi:send"></ha-icon><span>Senden</span></button>
      <button class="knopf flach" data-aktion="antworten" data-auftrag="${esc(x.id)}" data-ort="${esc(platz)}">Abbrechen</button></div>
      <div class="klein">Geht als neue Rückfrage zum selben Thema; Claude sieht dabei die Frage und seine Antwort davor.</div></div>`;
  }

  // ------------------------------------------------------------------ Antwort kopieren, teilen, als Aufgabe

  _antwortKnoepfe(x) {
    const id = esc(x.id);
    const aufgabe = this._faDa() ? `<button class="knopf flach" data-aktion="als-aufgabe" data-auftrag="${id}" title="Als Aufgabe in peBs Familienaufgaben anlegen – das Formular öffnet sich vorausgefüllt"><ha-icon icon="mdi:clipboard-plus-outline"></ha-icon><span>Als Aufgabe</span></button>` : "";
    return `<button class="knopf flach" data-aktion="antwort-kopieren" data-auftrag="${id}" title="Antwort in die Zwischenablage kopieren"><ha-icon icon="mdi:content-copy"></ha-icon><span>Kopieren</span></button>`
      + `<button class="knopf flach" data-aktion="antwort-teilen" data-auftrag="${id}" title="Frage und Antwort an eine App senden"><ha-icon icon="mdi:share-variant"></ha-icon><span>Teilen</span></button>${aufgabe}`;
  }

  // Worum es geht: Befund, Vertrag oder allgemeine Frage
  _worum(x) {
    const bezug = x.bezug || { art: "allgemein" };
    if (bezug.art === "befund") {
      const b = (this._d.pruefung?.befunde || []).find((y) => y.id === bezug.id);
      return { art: "Befund", titel: b?.titel || bezug.titel || "Befund", befund: b };
    }
    if (bezug.art === "vertrag") {
      const v = (this._d.vertraege || []).find((y) => y.id === bezug.id);
      return { art: "Vertrag", titel: v?.name || bezug.titel || "Vertrag", vertrag: v };
    }
    if (bezug.art === "dokument") {
      const dk = this._eintrag("dokument", bezug.id);
      return { art: "Dokument", titel: dk?.titel || bezug.titel || "Dokument", dokument: dk };
    }
    if (bezug.art === "wissen") return { art: "Wissen", titel: this._eintrag("wissen", bezug.id)?.titel || bezug.titel || "Wissen" };
    if (bezug.art === "frist") {
      const f = this._eintrag("frist", bezug.id);
      return { art: "Frist", titel: f ? `${f.titel} (${datum(f.datum)})` : bezug.titel || "Frist", frist: f };
    }
    if (bezug.art === "steuer") return { art: "Steuern", titel: this._eintrag("steuer", bezug.id)?.was || bezug.titel || "Steuererklärung" };
    if (bezug.art === "thema") return { art: "Thema", titel: bezug.titel || (RF_THEMEN[bezug.id] || [bezug.id])[0] };
    return { art: "", titel: "Allgemeine Frage" };
  }

  _quellenText(x) {
    return (x.quellen || []).map((q) => {
      if (q.url) return q.titel && q.titel !== q.url ? `${q.titel}: ${q.url}` : q.url;
      if (q.dokument) return q.titel || (this._d.dokumente || []).find((dk) => dk.schluessel === q.dokument)?.titel || q.dokument;
      if (q.paperless_id) return `${q.titel || "Dokument"} (Paperless #${q.paperless_id})`;
      return q.titel || "";
    }).filter(Boolean);
  }

  // Frage und Antwort als Text – zum Teilen (kurz) bzw. als Notiz einer Aufgabe (mit Zusammenhang und Vorschlägen)
  _antwortText(x, notiz = false) {
    const w = this._worum(x);
    const z = [w.art ? `${w.art}: ${w.titel}` : w.titel];
    if (notiz && w.befund) {
      if (w.befund.text) z.push(kuerzen(w.befund.text, 900));
      if (w.befund.tipp) z.push(`Tipp: ${kuerzen(w.befund.tipp, 300)}`);
      const vertraege = (w.befund.vertraege || []).map((id) => this._vertragName(id)).filter(Boolean);
      if (vertraege.length) z.push(`Vertrag: ${vertraege.join(", ")}`);
    }
    if (notiz && w.dokument) z.push(...this._dokumentZeilen(w.dokument).slice(1));
    if (notiz && w.frist) z.push(...this._fristZeilen(w.frist).slice(1));
    z.push("", `Frage${notiz && x.erstellt ? ` (${datumUhr(x.erstellt)})` : ""}:`, x.text || "");
    z.push("", `Antwort von Claude${x.beantwortet ? ` (${datumUhr(x.beantwortet)})` : ""}:`, x.antwort || "");
    if (x.erledigt?.ok && !x.erledigt.zurueck) z.push("", `Von Claude abgehakt: ${x.erledigt.text}`);
    if (notiz) for (const v of x.vorschlaege || []) z.push("", `Vorschlag${v.uebernommen ? " (übernommen)" : ""}: ${v.text}`);
    const quellen = this._quellenText(x);
    if (quellen.length) z.push("", "Quellen:", ...quellen.map((q) => `• ${q}`));
    z.push("", `– aus ${HERKUNFT} (Home Assistant)`);
    let t = z.join("\n");
    if (notiz && t.length > FA_NOTIZ_MAX) t = `${t.slice(0, FA_NOTIZ_MAX - 1).trimEnd()}…`;
    return t;
  }

  // Kurze Rückmeldung direkt am Knopf (die Meldung oben in der Karte ist beim Weiterscrollen nicht zu sehen)
  _knopfMeldung(el, text, icon = "mdi:check") {
    // Wurde die Karte inzwischen neu gezeichnet, denselben Knopf im neuen Inhalt nehmen
    if (el && !el.isConnected) el = this.shadowRoot.querySelector(`[data-aktion="${el.dataset.aktion}"][data-auftrag="${CSS.escape(el.dataset.auftrag || "")}"]`);
    if (!el) { this._meldung(text); return; }
    if (el._vorher === undefined) el._vorher = el.innerHTML;
    el.innerHTML = `<ha-icon icon="${icon}"></ha-icon><span>${esc(text)}</span>`;
    el.classList.add("erledigt-knopf");
    clearTimeout(el._zeit);
    el._zeit = setTimeout(() => {
      el.innerHTML = el._vorher;
      el._vorher = undefined;
      el.classList.remove("erledigt-knopf");
    }, 2500);
  }

  // In die Zwischenablage – ohne HTTPS (z. B. http://homeassistant.local:8123) gibt es navigator.clipboard nicht,
  // dann über ein unsichtbares Textfeld
  async _kopieren(text) {
    try {
      if (navigator.clipboard?.writeText && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (err) { /* weiter mit dem Rückfall */ }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    (this.shadowRoot.querySelector("ha-card") || this.shadowRoot).appendChild(feld);
    feld.select();
    feld.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    feld.remove();
    return ok;
  }

  async _antwortKopieren(el, x) {
    const ok = await this._kopieren(x.antwort);
    this._knopfMeldung(el, ok ? "Kopiert" : "Kopieren ging nicht", ok ? "mdi:check" : "mdi:alert-circle-outline");
  }

  // Teilen: In der Android-App von Home Assistant kennt die WebView navigator.share nicht – dort öffnet ein
  // intent:-Link die Android-Auswahl („Teilen mit …“); die App reicht intent:-Links an Android weiter. Im Browser
  // (HTTPS) die Teilen-Funktion des Systems, sonst kopieren.
  async _antwortTeilen(el, x) {
    const titel = `Rückfrage an Claude: ${this._worum(x).titel}`;
    const text = this._antwortText(x);
    if (this._androidApp()) {
      const k = encodeURIComponent;
      window.location.href = `intent:#Intent;action=android.intent.action.SEND;type=text/plain;S.android.intent.extra.SUBJECT=${k(titel)};S.android.intent.extra.TEXT=${k(text)};end`;
      return;
    }
    if (navigator.share) {
      try {
        await navigator.share({ title: titel, text });
        return;
      } catch (err) {
        if (err?.name === "AbortError") return; // Auswahl geschlossen
      }
    }
    const ok = await this._kopieren(text);
    this._knopfMeldung(el, ok ? "Kopiert – in der App einfügen" : "Teilen geht hier nicht", ok ? "mdi:check" : "mdi:alert-circle-outline");
  }

  _faSensor() {
    const st = this._hass?.states || {};
    if (st[FA_SENSOR]) return st[FA_SENSOR];
    const id = Object.keys(st).find((e) => e.startsWith(FA_SENSOR) && "in_planung" in (st[e].attributes || {}));
    return id ? st[id] : null;
  }

  _faDa() { return !!(this._hass?.services?.familienaufgaben || customElements.get(FA_KARTE)); }

  // Sprunglink zur Aufgabe auf der Seite mit der Karte von peBs Familienaufgaben (Option „Link“ der Integration)
  _faLink(id) {
    const basis = this._faSensor()?.attributes?.link || "/familienaufgaben";
    return `${basis}${basis.includes("?") ? "&" : "?"}aufgabe=${encodeURIComponent(id)}`;
  }

  _aufgabeVorlage(x) {
    const w = this._worum(x);
    const frage = String(x.text || "").split("\n")[0];
    const titel = w.art === "Befund" ? w.titel : ["Vertrag", "Dokument", "Wissen", "Frist"].includes(w.art) ? `${w.titel}: ${frage}` : frage;
    return { titel: kuerzen(titel, 120), notiz: this._antwortText(x, true), tags: ["Versicherungen"], quelle: HERKUNFT, ...this._fristTermin(w.frist) };
  }

  // Als Aufgabe: Formular von peBs Familienaufgaben vorausgefüllt über dieser Seite (ab Familienaufgaben 1.10.0);
  // bei älteren Fassungen nach Rückfrage direkt anlegen. Die angelegte Aufgabe merkt sich die Rückfrage (Sprunglink).
  async _alsAufgabe(el, x) {
    const vorlage = this._aufgabeVorlage(x);
    const K = customElements.get(FA_KARTE);
    let r = null;
    el.disabled = true;
    try {
      if (K && typeof K.neueAufgabe === "function") {
        r = await K.neueAufgabe(this._hass, vorlage); // null = abgebrochen
      } else if (this._hass.services?.familienaufgaben?.speichern) {
        if (!confirm(`Aufgabe „${vorlage.titel}“ in peBs Familienaufgaben anlegen?\n\nNotiz: Frage, Antwort und Quellen.`)) return;
        const aufgabe = { titel: vorlage.titel, notiz: vorlage.notiz, tags: vorlage.tags };
        if (vorlage.frist) aufgabe.frist = vorlage.frist;
        if (vorlage.geplant) aufgabe.geplant = vorlage.geplant;
        const w = await this._hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "speichern", service_data: { aufgabe }, return_response: true });
        const antwort = w?.response || {};
        if (!antwort.ok || !antwort.aufgabe) throw new Error(antwort.fehler || "Speichern ging nicht.");
        r = { id: antwort.aufgabe.id, titel: antwort.aufgabe.titel };
        this._meldung("Aufgabe angelegt – der Link steht unter der Antwort.");
      } else {
        this._meldung("peBs Familienaufgaben ist nicht eingerichtet.");
      }
    } catch (err) {
      this._meldung(`Aufgabe anlegen: ${err?.message || err}`);
    } finally {
      el.disabled = false;
    }
    if (r?.id) await this._dienst("auftrag", { aktion: "aufgabe", auftrag: x.id, aufgabe_id: r.id, aufgabe_titel: r.titel || vorlage.titel });
  }

  // ------------------------------------------------------------------ Dokument oder Wissen-Eintrag: fragen und weitergeben

  _eintrag(art, id) {
    if (art === "dokument") return (this._d?.dokumente || []).find((x) => x.schluessel === id) || null;
    if (art === "wissen") return (this._d?.anlage_wissen || []).find((x) => x.id === id) || null;
    if (art === "frist") return (this._d?.diagramme?.fristen || []).find((x) => x.id === id) || null;
    if (art === "steuer") return (this._d?.steuern?.aufgaben || []).find((x) => x.was === id) || null;
    return null;
  }

  // Unter jedem Dokument, Wissen-Eintrag und jeder Frist – wie bei den Befunden: Kopieren, Teilen, Als Aufgabe
  // (Baustein „Weitergeben“), darunter die Antworten von Claude und „Frage an Claude“
  _eintragAktionen(art, id) {
    const e = this._eintrag(art, id);
    if (!e) return "";
    let wg;
    if (art === "dokument") {
      const titel = `Dokument: ${e.titel || id}`;
      wg = PebsWeitergeben.knoepfe(this, { id: `dokument:${id}`, titel, aufgabe: titel, text: this._dokumentZeilen(e).slice(1).join("\n"), quelle: HERKUNFT, tags: ["Versicherungen"] });
    } else if (art === "frist") {
      const z = this._fristZeilen(e);
      wg = PebsWeitergeben.knoepfe(this, { id: `frist:${id}`, titel: z[0], aufgabe: e.titel, text: z.slice(1).join("\n"), quelle: HERKUNFT, tags: ["Versicherungen", ...(["steuer", "krypto"].includes(e.art) ? ["Steuern"] : [])], ...this._fristTermin(e) });
    } else {
      const q = this._d?.quellen?.[e.q];
      const text = [`Risiko: ${e.risiko} · verfügbar: ${e.verfuegbar}`, e.text,
        [q ? `Quelle: ${q.name}${q.url ? ` – ${q.url}` : ""}` : "", this._d?.stand_wissen ? `Stand: ${this._d.stand_wissen}` : ""].filter(Boolean).join("\n")].filter(Boolean).join("\n\n");
      wg = PebsWeitergeben.knoepfe(this, { id: `wissen:${id}`, titel: e.titel, text, quelle: HERKUNFT, tags: ["Versicherungen"] });
    }
    const frage = this._frageDetails({ art, id }, "Frage an Claude");
    return `${wg}${this._auftraegeHtml({ art, id })}${frage ? `<div class="knoepfe klein eintrag-knoepfe">${frage}</div>` : ""}`;
  }

  // Eine Frist als Text: Titel, Datum mit Abstand, Art, Erklärung, Vertrag
  _fristZeilen(f) {
    const t = tageBis(f.datum);
    const wann = t < 0 ? "vorbei" : t === 0 ? "heute" : t === 1 ? "morgen" : `in ${t} Tagen`;
    const z = [`Frist ${datum(f.datum)}: ${f.titel}`, `${datum(f.datum)} (${wann}) · ${FRIST_ART[f.art] || f.art || "Frist"}${f.wichtig ? " · wichtig" : ""}`];
    if (f.text) z.push(f.text);
    if (f.vertrag && f.vertrag !== "krypto") z.push(`Vertrag: ${this._vertragName(f.vertrag)}`);
    return z;
  }

  // Als Aufgabe: Datum der Frist als Frist der Aufgabe bzw. als Termin – nur, wenn es noch nicht vorbei ist
  _fristTermin(f) {
    if (!f?.datum || tageBis(f.datum) < 0) return {};
    return FRIST_ALS_TERMIN.includes(f.art) ? { geplant: f.datum } : { frist: f.datum };
  }

  // Ein Dokument als Text: Titel, Datum, Art, Versicherer, Verträge, Ort (Paperless-Link bzw. Ordner in Synology Drive)
  _dokumentZeilen(dk) {
    const z = [`Dokument: ${dk.titel || dk.schluessel}`];
    const info = [dk.datum ? datum(dk.datum) : "", ART_TEXT[dk.art] || dk.art || "", dk.versicherer || ""].filter(Boolean).join(" · ");
    if (info) z.push(info);
    const vertraege = (dk.vertraege || []).map((id) => this._vertragName(id)).filter(Boolean);
    if (vertraege.length) z.push(`Vertrag: ${vertraege.join(", ")}`);
    if (dk.ignoriert) z.push("(ignoriert)");
    const ordner = this._ordner(dk.schluessel);
    if (ordner) z.push(`Synology Drive: ${ordner} / ${String(dk.schluessel).split("/").pop()}`);
    if (dk.url) z.push(`Paperless: ${dk.url}`);
    return z;
  }

  _rueckfrageStatus() {
    const rf = this._d.rueckfragen || {};
    const st = rf.assistent || {};
    const lauf = st.naechster_lauf ? ` (${zeitText(st.naechster_lauf)})` : "";
    let s;
    if (!st.da) s = '<span class="warn">Beantwortet werden Rückfragen von der geplanten Claude-Aufgabe des peBs Assistenten – der ist in Home Assistant nicht eingerichtet.</span>';
    else if (st.aktiv) s = `Claude beantwortet sie über die Aufgabe des peBs Assistenten – sofort oder zum gewählten Zeitpunkt. Nächster geplanter Lauf${lauf}.`;
    else s = `Ohne Sofort-Start (API-Token im peBs Assistenten) kommen Rückfragen beim nächsten geplanten Lauf dran${lauf}.`;
    const fehler = rf.sofort?.fehler || "";
    return s + (fehler ? ` <span class="warn">Letzter Start: ${esc(fehler)}</span>` : "");
  }

  // Kasten oben in der Prüfung: allgemeine Fragen, Fragen zu Verträgen und zu erledigten Befunden
  _rueckfragenKopf() {
    if (!this._d.rueckfragen) return "";
    const befunde = new Set((this._d.pruefung?.befunde || []).map((b) => b.id));
    const liste = this._auftraege().filter((x) => x.bezug?.art !== "befund" || !befunde.has(x.bezug.id)).slice().reverse();
    const grenze = Date.now() - 30 * 86400000;
    const aktuell = (x) => !["beantwortet", "abgebrochen", "fehler"].includes(x.status) || !x.gelesen || new Date(x.beantwortet || x.beendet || x.erstellt).getTime() > grenze;
    const neu = liste.filter(aktuell);
    const alt = liste.filter((x) => !aktuell(x));
    const zuBefunden = this._auftraege().filter((x) => x.bezug?.art === "befund" && befunde.has(x.bezug.id) && ["geplant", "faellig", "laeuft"].includes(x.status)).length;
    return `<div class="rf-kopf">
      <div class="rf-titel"><ha-icon icon="mdi:robot-outline"></ha-icon><b>Rückfragen an Claude</b>${this._cz(this._czIds("allgemein"), "Allgemeine Fragen an Claude (und Fragen zu Einträgen, die es nicht mehr gibt) – offen oder die Antwort noch nicht gesehen. Fragen zu Befunden zählen beim Befund, zu anderen Tabs dort.")}</div>
      <div class="klein">${this._rueckfrageStatus()} Zu einem Befund: unten beim Befund · zu einem Vertrag: im Vertrag unter „Verträge“ · zu einem Dokument: im Tab „Dokumente“ · zu Anlageformen: im Tab „Wissen“ · zu einer Frist: im Tab „Fristen“.${zuBefunden ? ` ${zuBefunden} Rückfrage(n) zu Befunden in Arbeit.` : ""}</div>
      ${neu.map((x) => this._auftragHtml(x, true)).join("")}
      ${alt.length ? `<details class="aeltere"><summary>Ältere Rückfragen (${alt.length})</summary>${alt.map((x) => this._auftragHtml(x, true)).join("")}</details>` : ""}
      <div class="knoepfe klein">${this._frageDetails({ art: "allgemein", id: "" }, "Allgemeine Frage an Claude")}</div></div>`;
  }

  // Sichtbare neue Antworten als gelesen melden – in der Karte bleiben sie bis zum Neuladen der Seite markiert
  _gelesenMelden() {
    const ids = [...this._zuLesen];
    this._zuLesen.clear();
    if (!ids.length || !this.isConnected || document.visibilityState === "hidden") return;
    for (const id of ids) {
      if (this._gelesenGesendet.has(id)) continue;
      this._gelesenGesendet.add(id);
      this._neuGezeigt.add(id);
      const x = this._auftraege().find((y) => y.id === id);
      if (x) x.gelesen = new Date().toISOString();
      this._hass.callWS({ type: "call_service", domain: DOMAIN, service: "auftrag", service_data: { aktion: "gelesen", auftrag: id }, return_response: true }).catch(() => {});
    }
    this._czAuffrischen();
  }

  // Speichern zeigt am Knopf „Wird gespeichert …“, dann „✓ Gespeichert“ oder „✗ Nicht gespeichert“ mit Grund
  async _formular(f, knopf) {
    return this._sp.speichern(knopf || f.querySelector('[type="submit"]'), () => this._formularSpeichern(f));
  }

  // Ergebnis: true = gespeichert, Text = nicht gespeichert (mit Grund), false = Fehler (steht in der Meldung)
  async _formularSpeichern(f) {
    const art = f.dataset.form;
    const w = (n) => f.querySelector(`[name="${n}"]`)?.value?.trim();
    const zahl = (n) => { const v = w(n); return v === undefined || v === "" ? undefined : Number(String(v).replace(",", ".")); };
    const fehlt = (text) => { this._meldung(text); return text; };
    const speichern = async (dienst, daten, text) => {
      this._letzterFehler = "";
      if (await this._dienst(dienst, daten)) { this._meldung(text); return true; }
      return this._letzterFehler || false;
    };
    if (art === "vertrag") {
      const daten = { vertrag_id: f.dataset.id };
      const personen = [...f.querySelectorAll('input[name="personen"]:checked')].map((x) => x.value);
      daten.personen = personen.length ? personen : "";
      for (const n of ["status", "zahlweise", "hauptfaelligkeit", "notiz", "name"]) daten[n] = w(n) ?? "";
      for (const n of ["beitrag", "kuendigung_monate"]) { const z = zahl(n); daten[n] = z === undefined ? "" : z; }
      daten.ausgeblendet = f.querySelector('input[name="ausgeblendet"]')?.checked ? true : "";
      return speichern("vertrag_speichern", daten, "Gespeichert.");
    }
    if (art === "anlegen") {
      const daten = { name: w("name"), sparten: [w("sparte") || "sonstige"] };
      for (const n of ["versicherer", "bank", "zahlweise", "notiz"]) if (w(n)) daten[n] = w(n);
      for (const n of ["beitrag", "guthaben", "zins"]) if (zahl(n) !== undefined) daten[n] = zahl(n);
      const personen = [...f.querySelectorAll('input[name="personen"]:checked')].map((x) => x.value);
      if (personen.length) daten.personen = personen;
      if (!daten.name) return fehlt("Bitte einen Namen angeben.");
      return speichern("vertrag_anlegen", daten, "Angelegt.");
    }
    if (art === "fsa") {
      if (!w("bank")) return fehlt("Bitte die Bank angeben.");
      const betrag = zahl("betrag");
      if (betrag === undefined || Number.isNaN(betrag)) return fehlt("Bitte den Betrag angeben (auch 0 ist möglich).");
      const daten = { bank: w("bank"), betrag, fuer: w("fuer") || "gemeinsam" };
      if (w("seit")) daten.seit = w("seit");
      if (w("schluessel")) daten.schluessel = w("schluessel");
      return speichern("freistellung_speichern", daten, "Freistellungsauftrag gespeichert.");
    }
    if (art === "ertrag") {
      if (!w("bank") || !zahl("jahr")) return fehlt("Bitte Bank und Jahr angeben.");
      const daten = { bank: w("bank"), jahr: zahl("jahr") };
      if (zahl("betrag") !== undefined) daten.betrag = zahl("betrag");
      if (zahl("steuer") !== undefined) daten.steuer = zahl("steuer");
      if (w("fuer") && w("fuer") !== "gemeinsam") daten.fuer = w("fuer");
      return speichern("ertrag_speichern", daten, "Gespeichert.");
    }
    if (art === "kauf") {
      const daten = { datum: w("datum"), menge: zahl("menge"), art: w("art") || "kauf", waehrung: w("waehrung") || "BTC" };
      for (const n of ["gesamt_eur", "gebuehr_eur", "wert_eur"]) if (zahl(n) !== undefined) daten[n] = zahl(n);
      if (!daten.datum || !daten.menge) return fehlt("Bitte Datum und Menge angeben.");
      return speichern("krypto_kauf_speichern", daten, "Gespeichert.");
    }
    return undefined;
  }

  // ------------------------------------------------------------------ Bausteine

  _kachel(titel, wert, unter = "", icon = "") {
    return `<div class="kachel">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}<div class="k-titel">${esc(titel)}</div><div class="k-wert">${wert}</div>${unter ? `<div class="k-unter">${unter}</div>` : ""}</div>`;
  }

  _schwere(s) {
    return `<span class="schwere" style="--f:${STATUS_FARBE[s] || STATUS_FARBE.info}"><ha-icon icon="${SCHWERE_ICON[s] || SCHWERE_ICON.info}"></ha-icon>${SCHWERE_TEXT[s] || s}</span>`;
  }

  _chipStatus(s) { return `<span class="chip st-${esc(s)}">${esc(STATUS_TEXT[s] || s)}</span>`; }

  _quellen(qs) {
    if (!qs || !qs.length) return "";
    return `<div class="quellen">Quellen: ${qs.map((q) => (q.url ? `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(q.name)}</a>` : esc(q.name))).join(" · ")}</div>`;
  }

  _vertragName(id) { return (this._d.vertraege || []).find((v) => v.id === id)?.name || id; }

  _legende(eintraege) {
    return `<div class="legende">${eintraege.map(([name, farbe, muster]) => `<span><i style="background:${farbe}${muster ? ";background-image:repeating-linear-gradient(45deg,transparent 0 3px,rgba(255,255,255,.55) 3px 5px)" : ""}"></i>${esc(name)}</span>`).join("")}</div>`;
  }

  _tabelle(kopf, zeilen) {
    return `<details class="tabelle"><summary>Tabelle</summary><table><thead><tr>${kopf.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>${zeilen.map((z) => `<tr>${z.map((x, i) => `<td class="${i ? "zahl" : ""}">${x}</td>`).join("")}</tr>`).join("")}</tbody></table></details>`;
  }

  // ------------------------------------------------------------------ Diagramme (SVG)

  get _w() { return Math.max(280, Math.min(this._breite - 32, 1100)); }

  _achse(max) {
    // runde Schritte: 3–5 Linien
    if (!max || max <= 0) return { max: 1, schritte: [0, 1] };
    const roh = max / 4;
    const p = 10 ** Math.floor(Math.log10(roh));
    const s = [1, 2, 2.5, 5, 10].map((x) => x * p).find((x) => x >= roh) || roh;
    const oben = Math.ceil(max / s) * s;
    const schritte = [];
    for (let v = 0; v <= oben + 1e-9; v += s) schritte.push(v);
    return { max: oben, schritte };
  }

  _saeulen({ labels, reihen, hoehe = 230, markiere = -1, kurz = (v) => eur0(v), tipZusatz = null }) {
    const W = this._w; const links = 56; const rechts = 8; const oben = 18; const unten = 26;
    const H = hoehe; const ih = H - oben - unten; const iw = W - links - rechts;
    const summen = labels.map((_, i) => reihen.reduce((a, r) => a + (r.werte[i] || 0), 0));
    const ax = this._achse(Math.max(...summen, 0));
    const band = iw / Math.max(labels.length, 1);
    const bw = Math.min(24, band * 0.6);
    const y = (v) => oben + ih - (v / ax.max) * ih;
    let s = `<svg class="diagramm" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img">`;
    for (const t of ax.schritte) s += `<line x1="${links}" x2="${W - rechts}" y1="${y(t)}" y2="${y(t)}" class="gitter"/><text x="${links - 6}" y="${y(t) + 4}" class="achse" text-anchor="end">${esc(kurz(t))}</text>`;
    s += `<line x1="${links}" x2="${W - rechts}" y1="${y(0)}" y2="${y(0)}" class="basis"/>`;
    labels.forEach((lab, i) => {
      const x = links + band * i + (band - bw) / 2;
      let basis = 0;
      const sichtbar = reihen.filter((r) => (r.werte[i] || 0) > 0);
      sichtbar.forEach((r, j) => {
        const v = r.werte[i] || 0;
        const y0 = y(basis); const y1 = y(basis + v);
        const h = Math.max(0, y0 - y1 - (j > 0 ? 2 : 0));
        const oberstes = j === sichtbar.length - 1;
        const muster = i === markiere ? ` fill-opacity="0.55"` : "";
        if (oberstes && h > 4) {
          const r4 = 4;
          s += `<path d="M${x},${y0 - (j > 0 ? 2 : 0)} V${y1 + r4} Q${x},${y1} ${x + r4},${y1} H${x + bw - r4} Q${x + bw},${y1} ${x + bw},${y1 + r4} V${y0 - (j > 0 ? 2 : 0)} Z" fill="${r.farbe}"${muster}/>`;
        } else if (h > 0) {
          s += `<rect x="${x}" y="${y1}" width="${bw}" height="${h}" fill="${r.farbe}"${muster}/>`;
        }
        basis += v;
      });
      const schritt = Math.ceil(labels.length / Math.max(1, Math.floor(iw / 46)));
      // Summen nur so dicht, dass sie nicht überlappen (sonst trägt der Tooltip/Tabelle den Wert)
      const labelSchritt = band < 46 ? Math.ceil(46 / band) : 1;
      if (summen[i] > 0 && i % labelSchritt === 0) s += `<text x="${x + bw / 2}" y="${y(summen[i]) - 5}" class="wert" text-anchor="middle">${esc(kurz(summen[i]))}</text>`;
      if (i % schritt === 0) s += `<text x="${x + bw / 2}" y="${H - 8}" class="achse" text-anchor="middle">${esc(lab)}${i === markiere ? "*" : ""}</text>`;
      const tip = `<b>${esc(lab)}${i === markiere ? " (Prognose)" : ""}</b><br>${sichtbar.slice().reverse().map((r) => `<i style="background:${r.farbe}"></i>${esc(r.name)}: ${eur(r.werte[i])}`).join("<br>")}<br><b>Summe: ${eur(summen[i])}</b>${tipZusatz ? tipZusatz(i) : ""}`;
      s += `<rect x="${links + band * i}" y="${oben}" width="${band}" height="${ih}" fill="transparent" data-tip="${esc(tip)}"/>`;
    });
    return s + "</svg>";
  }

  _balkenH(zeilen, { kurz = (v) => eur0(v), breiteName = 150 } = {}) {
    const W = this._w; const zh = 30; const H = zeilen.length * zh + 8;
    const links = Math.min(breiteName, W * 0.42); const rechts = 70;
    const max = Math.max(...zeilen.map((z) => z.wert), 1);
    const iw = W - links - rechts;
    let s = `<svg class="diagramm" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img">`;
    zeilen.forEach((z, i) => {
      const y = 4 + i * zh; const b = Math.max(2, (z.wert / max) * iw); const bh = 16;
      const name = z.name.length > 28 ? `${z.name.slice(0, 27)}…` : z.name;
      s += `<text x="${links - 8}" y="${y + bh / 2 + 5}" class="achse" text-anchor="end">${esc(name)}</text>`;
      s += `<path d="M${links},${y + 4} H${links + b - 4} Q${links + b},${y + 4} ${links + b},${y + 8} V${y + bh} Q${links + b},${y + bh + 4} ${links + b - 4},${y + bh + 4} H${links} Z" fill="${z.farbe}"/>`;
      if (z.zusatz) s += `<rect x="${links + b + 2}" y="${y + 4}" width="${Math.max(2, (z.zusatz / max) * iw)}" height="${bh}" fill="${z.farbe}" fill-opacity="0.35"/>`;
      s += `<text x="${links + b + (z.zusatz ? (z.zusatz / max) * iw + 6 : 6)}" y="${y + bh / 2 + 5}" class="wert">${esc(kurz(z.wert))}</text>`;
      s += `<rect x="0" y="${y}" width="${W}" height="${zh}" fill="transparent" data-tip="${esc(z.tip || `<b>${esc(z.name)}</b><br>${eur(z.wert)}`)}"/>`;
    });
    return s + "</svg>";
  }

  _linien({ reihen, referenz = null, hoehe = 240, einheit = "", minY = null }) {
    const W = this._w; const links = 44; const rechts = 12; const oben = 14; const unten = 26;
    const H = hoehe; const ih = H - oben - unten; const iw = W - links - rechts;
    const alle = reihen.flatMap((r) => r.punkte).concat(referenz ? referenz.punkte : []);
    if (!alle.length) return "";
    const t = (p) => new Date(p.datum).getTime();
    const t0 = Math.min(...alle.map(t)); const t1 = Math.max(...alle.map(t)) || t0 + 1;
    const werte = alle.map((p) => p.wert);
    const lo = minY ?? Math.min(...werte); const hi = Math.max(...werte);
    const schritt0 = this._achse(Math.max(hi - lo, 1)).schritte[1] || 1;
    const basis = minY ?? Math.floor(lo / schritt0) * schritt0;
    const ax = this._achse(Math.max(hi - basis, 1));
    const yv = (v) => oben + ih - ((v - basis) / (ax.max)) * ih;
    const xt = (ms) => links + ((ms - t0) / Math.max(t1 - t0, 1)) * iw;
    let s = `<svg class="diagramm" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img">`;
    for (const st of ax.schritte) s += `<line x1="${links}" x2="${W - rechts}" y1="${yv(basis + st)}" y2="${yv(basis + st)}" class="gitter"/><text x="${links - 6}" y="${yv(basis + st) + 4}" class="achse" text-anchor="end">${esc(fmtZahl(basis + st, 0))}${esc(einheit)}</text>`;
    const j0 = new Date(t0).getFullYear(); const j1 = new Date(t1).getFullYear();
    for (let j = j0; j <= j1 + 1; j += 1) {
      const ms = new Date(`${j}-01-01`).getTime();
      if (ms < t0 || ms > t1) continue;
      s += `<line x1="${xt(ms)}" x2="${xt(ms)}" y1="${oben}" y2="${oben + ih}" class="gitter"/><text x="${xt(ms)}" y="${H - 8}" class="achse" text-anchor="middle">${j}</text>`;
    }
    if (referenz && referenz.punkte.length > 1) {
      const pfad = referenz.punkte.map((p, i) => `${i ? "L" : "M"}${xt(t(p))},${yv(p.wert)}`).join(" ");
      s += `<path d="${pfad}" class="referenz"/>`;
    }
    reihen.forEach((r) => {
      if (r.punkte.length > 1) {
        const pfad = r.punkte.map((p, i) => `${i ? "L" : "M"}${xt(t(p))},${yv(p.wert)}`).join(" ");
        s += `<path d="${pfad}" fill="none" stroke="${r.farbe}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
      }
      r.punkte.forEach((p) => {
        s += `<circle cx="${xt(t(p))}" cy="${yv(p.wert)}" r="4" fill="${r.farbe}" class="ring"/>`;
        s += `<circle cx="${xt(t(p))}" cy="${yv(p.wert)}" r="12" fill="transparent" data-tip="${esc(`<b>${esc(r.name)}</b><br>${datum(p.datum)}: ${esc(p.text || fmtZahl(p.wert, 1) + einheit)}`)}"/>`;
      });
    });
    return s + "</svg>";
  }

  _zeitleiste(fristen) {
    const W = this._w; const H = 96; const links = 10; const rechts = 10; const iw = W - links - rechts;
    const heute = new Date(new Date().toISOString().slice(0, 10)).getTime();
    const ende = heute + 365 * 86400000;
    const x = (ms) => links + ((ms - heute) / (ende - heute)) * iw;
    const farbe = { kuendigung: this._farben[0], sonderkuendigung: STATUS_FARBE.hoch, ablauf: this._farben[6], beitrag: this._farben[1], steuer: this._farben[5], krypto: this._farben[3] };
    let s = `<svg class="diagramm" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img"><line x1="${links}" x2="${W - rechts}" y1="48" y2="48" class="basis"/>`;
    for (let m = 0; m <= 12; m += 1) {
      const d = new Date(heute); d.setMonth(d.getMonth() + m, 1);
      if (d.getTime() > ende) break;
      s += `<line x1="${x(d.getTime())}" x2="${x(d.getTime())}" y1="44" y2="52" class="basis"/>`;
      if (m % (W < 500 ? 3 : 2) === 0) s += `<text x="${x(d.getTime())}" y="70" class="achse" text-anchor="${m === 0 ? "start" : "middle"}">${d.toLocaleDateString("de-DE", { month: "short", year: "2-digit" })}</text>`;
    }
    const belegt = {};
    fristen.filter((f) => { const ms = new Date(f.datum).getTime(); return ms >= heute && ms <= ende; }).forEach((f) => {
      const ms = new Date(f.datum).getTime(); const px = Math.round(x(ms) / 8);
      belegt[px] = (belegt[px] || 0) + 1;
      const y = 48 - (belegt[px] - 1) * 10;
      s += `<circle cx="${x(ms)}" cy="${y}" r="${f.wichtig ? 6 : 4}" fill="${farbe[f.art] || this._farben[6]}" class="ring"/>`;
      s += `<circle cx="${x(ms)}" cy="${y}" r="12" fill="transparent" data-tip="${esc(`<b>${datum(f.datum)}</b><br>${esc(f.titel)}`)}"/>`;
    });
    s += `<text x="${links}" y="20" class="achse">heute</text></svg>`;
    return s + this._legende([["Kündigungsfrist", farbe.kuendigung], ["Sonderkündigung", farbe.sonderkuendigung], ["neuer Beitrag", farbe.beitrag], ["Ablauf", farbe.ablauf], ["Steuer", farbe.steuer], ["Krypto steuerfrei", farbe.krypto]]);
  }

  // ------------------------------------------------------------------ Tab: Übersicht

  _tab_uebersicht() {
    const d = this._d; const s = d.diagramme.summen; const pr = d.pruefung;
    const offen = (pr.befunde || []).filter((b) => b.offen);
    const frist = (d.diagramme.fristen || []).find((f) => f.wichtig && tageBis(f.datum) >= 0) || (d.diagramme.fristen || []).find((f) => tageBis(f.datum) >= 0);
    const kr = d.krypto;
    const kacheln = [
      this._kachel("Beiträge pro Jahr", eur0(s.jahresbeitraege), `${eur0(s.monatlich)} im Monat · ${s.anzahl_aktiv} laufende Verträge`, "mdi:shield-account"),
      this._kachel("davon Versicherungen", eur0(s.versicherungen), `Vorsorge &amp; Sparen: ${eur0(s.vorsorge_sparen)}`, "mdi:umbrella-outline"),
      this._kachel("Sparpotenzial", eur0(pr.sparpotenzial), "pro Jahr, geschätzt", "mdi:piggy-bank-outline"),
      this._kachel("Offene Befunde", `${offen.length}`, `${pr.anzahl.hoch} wichtig · ${pr.anzahl.mittel} prüfen · ${pr.anzahl.info} Hinweise`, "mdi:clipboard-alert-outline"),
      this._kachel("Vorsorge- & Sparvermögen", eur0(d.diagramme.vermoegen.summe), "Rückkaufswerte, Guthaben, Krypto", "mdi:bank-outline"),
      kr ? this._kachel(`${kr.waehrung} bei Coinbase`, eur0(kr.wert_eur), `${kr.gewinn_eur >= 0 ? "+" : ""}${eur0(kr.gewinn_eur)} (${fmtZahl(kr.gewinn_prozent ?? 0, 1)} %) auf ${eur0(kr.kosten_bestand_eur)}`, "mdi:bitcoin") : "",
      frist ? this._kachel("Nächste Frist", datum(frist.datum), esc(frist.titel), "mdi:calendar-alert") : "",
    ].join("");
    const anteile = KAT_REIHE.filter((k) => s.je_kategorie[k]).map((k) => [k, s.je_kategorie[k]]);
    const gesamt = anteile.reduce((a, [, v]) => a + v, 0) || 1;
    const W = this._w;
    let x = 0;
    let balken = `<svg class="diagramm" width="${W}" height="34" viewBox="0 0 ${W} 34">`;
    anteile.forEach(([k, v], i) => {
      const b = (v / gesamt) * W - (i < anteile.length - 1 ? 2 : 0);
      balken += `<rect x="${x}" y="4" width="${Math.max(b, 1)}" height="24" rx="4" fill="${this._katFarbe(k)}" data-tip="${esc(`<b>${esc(this._katName(k))}</b><br>${eur(v)} im Jahr (${fmtZahl((v / gesamt) * 100, 1)} %)`)}"/>`;
      x += b + 2;
    });
    balken += "</svg>";
    const legende = this._legende(anteile.map(([k, v]) => [`${this._katName(k)} ${eur0(v)} (${fmtZahl((v / gesamt) * 100, 0)} %)`, this._katFarbe(k)]));
    const top = offen.filter((b) => b.schwere !== "info").slice(0, 6).map((b) => this._befundKurz(b)).join("");
    return `<div class="kacheln">${kacheln}</div>
      <h3>Beiträge je Kategorie</h3>${balken}${legende}
      <h3>Wichtigste offene Befunde</h3>${top || '<div class="leer klein">Keine offenen Befunde mit Handlungsbedarf.</div>'}
      ${offen.length > 6 ? `<div class="knoepfe"><button class="knopf flach" data-aktion="alle-befunde">Alle ${offen.length} Befunde</button></div>` : ""}`;
  }

  _befundKurz(b) {
    return `<div class="befund kurz sprung" role="button" tabindex="0" data-aktion="zu-befund" data-befund="${esc(b.id)}"${PebsKlappen.kopf(false)} title="Ganz ansehen">${this._schwere(b.schwere)}<div class="b-text"><b>${esc(b.titel)}</b>${this._cz(this._czIds(`befund:${b.id}`))}${b.ersparnis ? ` <span class="spar">bis ${eur0(b.ersparnis)}/Jahr</span>` : ""}${b.frist ? ` <span class="frist">Frist ${datum(b.frist)}</span>` : ""}</div><ha-icon class="pfeil" icon="mdi:chevron-right"></ha-icon></div>`;
  }

  // ------------------------------------------------------------------ Tab: Verträge

  _tab_vertraege() {
    const d = this._d; const f = this._filter;
    const personen = d.personen || [];
    let liste = d.vertraege || [];
    if (f.status === "laufend") liste = liste.filter((v) => ["aktiv", "gekuendigt", "beitragsfrei", "unklar", "unbestaetigt"].includes(v.status));
    else if (f.status !== "alle") liste = liste.filter((v) => v.status === f.status);
    if (f.person) liste = liste.filter((v) => (v.personen || []).includes(f.person) || (f.person === "haushalt" && !(v.personen || []).length));
    if (f.kategorie) liste = liste.filter((v) => v.kategorie === f.kategorie);
    const filter = `<div class="filter">
      <select data-filter="status"><option value="laufend" ${f.status === "laufend" ? "selected" : ""}>laufend</option><option value="alle" ${f.status === "alle" ? "selected" : ""}>alle</option>${Object.entries(STATUS_TEXT).map(([k, t]) => `<option value="${k}" ${f.status === k ? "selected" : ""}>${t}</option>`).join("")}</select>
      <select data-pebs-az data-filter="person"><option value="">alle Personen</option>${personen.map((p) => `<option value="${esc(p.id)}" ${f.person === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}<option value="haushalt" ${f.person === "haushalt" ? "selected" : ""}>ohne Person</option></select>
      <select data-pebs-az data-filter="kategorie"><option value="">alle Kategorien</option>${KAT_REIHE.map((k) => `<option value="${k}" ${f.kategorie === k ? "selected" : ""}>${esc(this._katName(k))}</option>`).join("")}</select>
      <span class="anzahl">${liste.length} Verträge · ${eur0(liste.reduce((a, v) => a + (v.jahresbeitrag_laufend || 0), 0))}/Jahr</span></div>`;
    const zeilen = liste.map((v) => this._vertragZeile(v)).join("");
    const czDa = this._czIds(...liste.map((v) => `vertrag:${v.id}`));
    const czWeg = (this._rfZ.tab.vertraege || []).filter((id) => !czDa.includes(id)).length;
    const czHinweis = czWeg ? `<div class="klein cz-hinweis">${this._cz((this._rfZ.tab.vertraege || []).filter((id) => !czDa.includes(id)))} ${czWeg === 1 ? "Eine Frage an Claude gehört" : `${czWeg} Fragen an Claude gehören`} zu Verträgen, die der Filter ausblendet – mit „alle“ sind sie zu sehen.</div>` : "";
    return `${filter}${czHinweis}<div class="liste">${zeilen}</div>
      <details class="neu"><summary><ha-icon icon="mdi:plus"></ha-icon> Vertrag oder Konto ohne Dokument anlegen</summary>${this._anlegenForm()}</details>`;
  }

  _vertragZeile(v, immer = false) { // immer: an Ort und Stelle eingeblendet, ganz offen
    const offen = immer || this._offen.has(v.id);
    const befunde = (this._d.pruefung.befunde || []).filter((b) => b.offen && (b.vertraege || []).includes(v.id));
    const markiert = befunde.find((b) => b.schwere === "hoch") ? "hoch" : befunde.find((b) => b.schwere === "mittel") ? "mittel" : "";
    const personen = (v.personen_namen || []).join(", ");
    const kopf = `<div class="v-kopf"${immer ? "" : ` data-aktion="aufklappen" data-id="${esc(v.id)}"${PebsKlappen.kopf(offen)}`}>
      <i class="kat" style="background:${this._katFarbe(v.kategorie)}"></i>
      <div class="v-name"><b>${esc(v.name)}</b>${this._cz(this._czIds(`vertrag:${v.id}`))}<span class="v-unter">${esc(v.versicherer || "")}${v.vermittler ? ` (über ${esc(v.vermittler)})` : ""}${v.nummer ? ` · Nr. ${esc(v.nummer)}` : ""}${personen ? ` · ${esc(personen)}` : ""}</span>${this._tarifZeile(v)}${this._zahlungZeile(v)}</div>
      <div class="v-rechts">${markiert ? (this._imBerater() ? `<span class="zum-berater" role="button" tabindex="0" data-aktion="berater" data-gruppe="pruefung" data-id="${esc(befunde.find((b) => b.schwere === markiert).id)}" title="Im Persönlichen Assistenten entscheiden">${this._schwere(markiert)}</span>` : this._schwere(markiert)) : ""}${this._chipStatus(v.status)}<span class="v-betrag">${v.jahresbeitrag !== null && v.jahresbeitrag !== undefined ? `${eur(v.beitrag)} <small>${esc(v.zahlweise || "")}</small><br><small>${eur0(v.jahresbeitrag)}/Jahr</small>` : `<small>${v.hauptsparte === "drv" ? "über das Gehalt" : "Beitrag unbekannt"}</small>`}</span></div></div>`;
    return `<div class="vertrag ${offen ? "offen" : ""}" ${immer ? "" : `data-vertrag="${esc(v.id)}"`}>${kopf}${offen ? this._vertragDetail(v, befunde) : ""}${offen && !immer ? PebsKlappen.fuss(`data-aktion="aufklappen" data-id="${esc(v.id)}"`) : ""}</div>`;
  }

  // In der Liste: kurz, wenn mit den Zahlungen etwas nicht stimmt („seit 01.07.2026 keine Zahlung“)
  _zahlungZeile(v) {
    const z = v.zahlung || {};
    if (!ZAHLUNG_PROBLEM.includes(z.urteil) || z.laeuft_bestaetigt || !z.kurz) return "";
    if (this._imBerater()) { // ab 1.35.0: Anzeige mit Sprung – weg, sobald der Befund im Berater beantwortet ist
      const zb = (this._d.pruefung.befunde || []).find((b) => b.offen && b.regel === "zahlung" && (b.vertraege || []).includes(v.id));
      return zb ? `<span class="v-zahlung zum-berater" role="button" tabindex="0" data-aktion="berater" data-gruppe="pruefung" data-id="${esc(zb.id)}" title="Im Persönlichen Assistenten entscheiden"><ha-icon icon="mdi:bank-remove"></ha-icon>${esc(z.kurz)}</span>` : "";
    }
    return `<span class="v-zahlung"><ha-icon icon="mdi:bank-remove"></ha-icon>${esc(z.kurz)}</span>`;
  }

  // Aufgeklappt: Einschätzung (seit wann keine Zahlung mehr, was daraus folgt) und die letzten Abbuchungen
  _zahlungHtml(v) {
    const z = v.zahlung || {};
    const ab = v.abbuchungen || [];
    // direkt nach dem Neustart: Kontodaten noch nicht da – die Einschätzung kommt mit dem ersten Abruf
    const laedt = !z.text && this._d?.konto_laedt ? `<div class="z-urteil z-info">Die Kontoauszüge werden nach dem Neustart noch geladen – die Einschätzung folgt in ein paar Minuten.</div>` : "";
    if (!z.text && !ab.length && !laedt) return "";
    const marke = ZAHLUNG_MARKE[z.urteil];
    const urteil = z.text ? `<div class="z-urteil ${marke ? marke[1] : ""}">${marke ? `<b>${esc(marke[0])}:</b> ` : ""}${esc(z.text)}</div>` : laedt;
    const liste = ab.length ? `<div class="z-liste">${ab.slice(-6).reverse().map((a) => `${datum(a.datum)}: ${eur(a.betrag)}${a.wie === "betrag" ? " <small>(über Versicherer und Betrag)</small>" : ""}`).join("<br>")}<br><small>laut Konto${ab.length > 6 ? `, ${ab.length} insgesamt` : ""}</small></div>` : "";
    return urteil + liste;
  }

  _vertragDetail(v, befunde) {
    const zeile = (k, w) => (w === null || w === undefined || w === "" ? "" : `<tr><th>${esc(k)}</th><td>${w}</td></tr>`);
    const werte = v.werte || {};
    const wertText = {
      rueckkaufswert: "Rückkaufswert", rueckkaufswert_garantiert: "Rückkaufswert garantiert", ablauf_garantiert: "Ablaufleistung garantiert",
      ablauf_gesamt: "Ablaufleistung prognostiziert", ablauf_prognose_4: "Prognose bei 4 %", ablauf_prognose_6: "Prognose bei 6 %", todesfall: "Todesfallleistung",
      beitragssumme: "Summe gezahlter Beiträge", rente_garantiert: "garantierte Rente/Monat", kapital_garantiert: "garantiertes Kapital",
      bausparsumme: "Bausparsumme", guthaben: "Guthaben", guthabenzinsen: "Guthabenzinsen", darlehen: "Policendarlehen",
      auszahlung: "Auszahlung bei Kündigung",
      drv_anwartschaft: "Rente bisher (Monat)", drv_hochrechnung: "Rente hochgerechnet (Monat)", drv_erwerbsminderung: "Erwerbsminderungsrente (Monat)",
      wert: "Wert", investiert: "investiert", gewinn: "Gewinn/Verlust",
    };
    const werteZeilen = Object.entries(wertText).filter(([k]) => werte[k] !== undefined && werte[k] !== null).map(([k, t]) => zeile(t, eur(werte[k]))).join("");
    const bew = v.bewertung || {};
    const teile = v.teile ? Object.entries(v.teile).map(([k, t]) => `${esc(t.name || this._d.sparten?.[k] || k)}: ${eur(t.beitrag)} ${esc(t.zahlweise || "")}`).join("<br>") : "";
    const fakten = `<table class="fakten">
      ${zeile("Sparten", (v.sparten || []).map((s) => esc(this._d.sparten?.[s] || s)).join(", "))}
      ${zeile("Bewertung", bew.stufe ? `${esc(bew.text)}${(bew.teile || []).length > 1 ? `<br><small>${bew.teile.map((t) => `${esc(t.name)}: ${esc(t.text)}`).join(" · ")}</small>` : ""}` : "")}
      ${zeile("Aufteilung", teile)}
      ${zeile("Umfang", esc((v.umfang || []).join(" · ")))}
      ${zeile("Bausteine", esc((v.bausteine || []).join(" · ")))}
      ${zeile("Objekt", esc(v.objekt || ""))}
      ${zeile("Beginn", v.beginn ? datum(v.beginn) : "")}
      ${zeile("Ablauf", v.ablauf ? datum(v.ablauf) : "")}
      ${zeile("Hauptfälligkeit", v.hauptfaelligkeit ? `${esc(v.hauptfaelligkeit.slice(3))}.${esc(v.hauptfaelligkeit.slice(0, 2))}.${v.hauptfaelligkeit_abgeleitet ? " <small>(aus dem Beginn abgeleitet)</small>" : ""}` : "")}
      ${zeile("Kündigen bis", v.kuendigen_bis ? `${datum(v.kuendigen_bis)} <small>(${v.kuendigung_monate} Monat(e) vor ${datum(v.naechste_faelligkeit)}${v.mindestlaufzeit ? ", feste Laufzeit – vorher nur Sonderkündigung" : ""})</small>` : "")}
      ${zeile("Sonderkündigung", v.sonderkuendigung ? `${esc(v.sonderkuendigung.grund)}<br><small>Frist ab Zugang (ca. ${datum(v.sonderkuendigung.zugang_ca)}): bis ca. ${datum(v.sonderkuendigung.frist_bis)}</small>` : "")}
      ${zeile("Künftiger Beitrag", v.kuenftig ? `${eur(v.kuenftig.jahresbeitrag)}/Jahr ab ${datum(v.kuenftig.datum)}` : "")}
      ${zeile("Selbstbeteiligung", v.sb !== null && v.sb !== undefined ? eur0(v.sb) : "")}
      ${zeile("Wohnfläche", v.wohnflaeche ? `${v.wohnflaeche} m²` : "")}
      ${zeile("Versicherungssumme", v.summe ? eur0(v.summe) : "")}
      ${zeile("Fonds", (v.fonds || []).map((f) => `${esc(f.name)}: ${fmtZahl(f.anteile, 3)} Anteile × ${eur(f.kurs)} = ${eur(f.wert)}`).join("<br>"))}
      ${werteZeilen}
      ${zeile("Stand der Werte", werte.stand ? datum(werte.stand) : "")}
      ${zeile("Status", v.hinweis_status ? esc(v.hinweis_status) : "")}
      ${zeile("Zahlungen", this._zahlungHtml(v))}
      ${zeile("Kontoauszug", v.abbuchung_hinweis ? esc(v.abbuchung_hinweis) : "")}
      ${zeile("Vermutlich", v.vermutlich_zu ? `<a data-aktion="zu-vertrag" data-id="${esc(v.vermutlich_zu)}">${esc(this._vertragName(v.vermutlich_zu))}</a> <button class="knopf flach" data-aktion="antrag-zuordnen" data-id="${esc(v.id)}" data-ziel="${esc(v.vermutlich_zu)}">Dokumente dort zuordnen</button>` : "")}
      ${zeile("Notiz", esc(v.notiz || ""))}
      ${zeile("Vorgänger", v.vorgaenger ? `<a data-aktion="zu-vertrag" data-id="${esc(v.vorgaenger)}">${esc(this._vertragName(v.vorgaenger))}</a>` : "")}
      ${zeile("Nachfolger", v.nachfolger ? `<a data-aktion="zu-vertrag" data-id="${esc(v.nachfolger)}">${esc(this._vertragName(v.nachfolger))}</a>` : "")}
      ${zeile("ID", `<code>${esc(v.id)}</code>`)}
    </table>`;
    // Preisverlauf (mit Vorgängern)
    const kette = []; let x = v; let n = 0;
    while (x && n < 6) { kette.unshift(x); x = (this._d.vertraege || []).find((y) => y.id === x.vorgaenger); n += 1; }
    const punkte = kette.flatMap((k) => (k.verlauf || []).map((p) => ({ datum: p.datum, wert: p.jahresbeitrag, text: `${eur(p.jahresbeitrag)}/Jahr (${p.zahlweise || "–"})${k.id !== v.id ? " – Vorgänger" : ""}` })));
    if (v.kuenftig) punkte.push({ datum: v.kuenftig.datum, wert: v.kuenftig.jahresbeitrag, text: `${eur(v.kuenftig.jahresbeitrag)}/Jahr (angekündigt)` });
    const verlauf = punkte.length > 1 ? `<h4>Preisverlauf (Jahresbeitrag)</h4>${this._linien({ reihen: [{ name: v.name, farbe: this._katFarbe(v.kategorie), punkte }], hoehe: 180, einheit: " €", minY: 0 })}` : "";
    const aend = (v.aenderungen || []).map((a) => `<li>${datum(a.von)} → ${datum(a.bis)}: ${eur(a.alt)} → ${eur(a.neu)} <b class="${a.differenz > 0 ? "rauf" : "runter"}">${a.prozent > 0 ? "+" : ""}${fmtZahl(a.prozent, 1)} %</b>${a.zahlweise_alt !== a.zahlweise_neu ? ` <small>(${esc(a.zahlweise_alt || "–")} → ${esc(a.zahlweise_neu || "–")})</small>` : ""}</li>`).join("");
    const docs = (v.dokumente || []).slice().reverse().map((dk) => `<li>${datum(dk.datum)} · ${this._dateiTitel(dk)} <small>${esc(dk.art || "")}</small>${this._dateiPfad(dk)}</li>`).join("");
    const bef = befunde.map((b) => this._befund(b, true)).join("");
    // Weitergeben: Eckdaten und Einschätzung des Vertrags
    const wgText = [
      v.versicherer ? `Versicherer: ${v.versicherer}` : "",
      v.nummer ? `Nummer: ${v.nummer}` : "",
      (v.jahresbeitrag_laufend ?? v.jahresbeitrag) ? `Beitrag: ${eur(v.jahresbeitrag_laufend ?? v.jahresbeitrag)}/Jahr${v.zahlweise ? ` (${v.zahlweise})` : ""}` : "",
      bew.stufe ? `Einschätzung: ${bew.text}${(bew.teile || []).length > 1 ? ` (${bew.teile.map((t) => `${t.name}: ${t.text}`).join("; ")})` : ""}` : "",
      v.beginn ? `Beginn: ${datum(v.beginn)}` : "",
      v.kuendigen_bis ? `Kündigen bis: ${datum(v.kuendigen_bis)}` : "",
      v.sonderkuendigung ? `Sonderkündigung: ${v.sonderkuendigung.grund} – Frist bis ca. ${datum(v.sonderkuendigung.frist_bis)}` : "",
      v.kuenftig ? `Künftiger Beitrag: ${eur(v.kuenftig.jahresbeitrag)}/Jahr ab ${datum(v.kuenftig.datum)}` : "",
      v.hinweis_status ? `Status: ${v.hinweis_status}` : "",
      v.abbuchung_hinweis ? `Kontoauszug: ${v.abbuchung_hinweis}` : "",
      v.zahlung?.text ? `Zahlungen: ${v.zahlung.text}` : "",
      befunde.length ? `Befunde: ${befunde.map((b) => b.titel).join("; ")}` : "",
    ].filter(Boolean).join("\n");
    const wg = PebsWeitergeben.knoepfe(this, { id: `vertrag:${v.id}`, titel: `Vertrag: ${v.name}`, text: wgText, quelle: HERKUNFT, tags: ["Versicherungen"] })
      + PebsVerbund.html(this, { herkunft: DOMAIN, id: `vertrag:${v.id}`, schluessel: PebsWeitergeben.schluessel({ quelle: HERKUNFT, id: `vertrag:${v.id}` }), bezuege: this._vertragBezuege(v) });
    return `<div class="v-detail">${this._personenHtml(v)}${this._tarifeHtml(v)}${fakten}${wg}${verlauf}${aend ? `<h4>Beitragsänderungen</h4><ul class="klein">${aend}</ul>` : ""}
      ${bef ? `<h4>Befunde</h4>${bef}` : ""}${docs ? `<h4>Dokumente</h4><ul class="klein">${docs}</ul>` : ""}
      ${this._d.rueckfragen ? `<h4>Rückfragen an Claude</h4>${this._auftraegeHtml({ art: "vertrag", id: v.id })}<div class="knoepfe klein">${this._frageDetails({ art: "vertrag", id: v.id }, "Frage zu diesem Vertrag")}</div>` : ""}
      <details class="bearbeiten"><summary><ha-icon icon="mdi:pencil-outline"></ha-icon> Angaben korrigieren</summary>${this._vertragForm(v)}</details></div>`;
  }

  // ------------------------------------------------------------------ Versicherte Personen

  // Über den Tarifen: wer versichert ist (laut Dokument), dazu zugeordnete Personen und der Versicherungsnehmer
  _personenHtml(v) {
    const versicherung = ["versicherung", "vorsorge"].includes(v.art);
    const zeilen = (v.versicherte || []).map((p) => ({ ...p, versichert: true }));
    for (const id of v.personen || []) if (!zeilen.some((z) => z.person === id)) zeilen.push({ person: id, zugeordnet: true });
    const vn = v.versicherungsnehmer?.name ? v.versicherungsnehmer : null;
    if (vn) {
      const z = zeilen.find((x) => (vn.person && x.person === vn.person) || (x.name && nameNorm(x.name) === nameNorm(vn.name)));
      if (z) Object.assign(z, { vn: true, vnName: vn.name, geburt: z.geburt || vn.geburt });
      else zeilen.push({ ...vn, nurVn: true, vn: true });
    }
    const titel = versicherung && ((v.versicherte || []).length || v.personenbezogen) ? "Versicherte Personen" : "Personen";
    if (!zeilen.length) {
      if (!versicherung || !v.personenbezogen || v.status === "beendet") return "";
      return `<h4>${titel}</h4><div class="leer klein">In den Dokumenten steht keine versicherte Person – unter „Angaben korrigieren“ lässt sie sich zuordnen.</div>`;
    }
    const rolle = v.art === "sparen" ? "Vertragsinhaber" : "Versicherungsnehmer";
    const manuell = Array.isArray(v.eingabe?.personen);
    const laut = (q) => (q ? `laut ${esc(ART_TEXT[q.art] || "Dokument")}${q.datum ? ` vom ${datum(q.datum)}` : ""}` : "");
    const html = zeilen.map((p) => {
      const ha = p.person ? this._person(p.person) : "";
      const name = p.name || p.vnName || ha;
      const zusatz = ha && !nameNorm(name).split(" ").includes(nameNorm(ha)) ? ` <small>(${esc(ha)})</small>` : "";
      const jahre = alterAm(p.geburt) ?? p.alter;
      const daten = [p.geburt ? `geb. ${datum(p.geburt)}` : "", jahre !== null && jahre !== undefined ? `${jahre} Jahre` : ""].filter(Boolean).join(" · ");
      const chips = [
        p.vn ? `<span class="chip"><ha-icon icon="mdi:account-tie"></ha-icon>${rolle}</span>` : "",
        ...(p.tarife || []).map((t) => `<span class="chip"><ha-icon icon="mdi:file-document-outline"></ha-icon>${esc(t)}</span>`),
      ].join("");
      const herkunft = p.versichert ? laut(p.quelle)
        : p.nurVn ? laut(vn.quelle)
          : manuell ? "aus deinen Angaben" : p.vn ? "" : "aus den Dokumenten zugeordnet";
      return `<div class="vp${p.nurVn ? " nur-vn" : ""}">${this._personBild(p.person, p.nurVn)}<div class="vp-text">
        <div><b>${esc(name)}</b>${zusatz}${daten ? ` <span class="vp-daten">· ${daten}</span>` : ""}</div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}${herkunft ? `<div class="klein grau">${herkunft}</div>` : ""}</div></div>`;
    }).join("");
    return `<h4>${titel}</h4><div class="vp-liste">${html}</div>`;
  }

  // Bild der Person aus Home Assistant, sonst ein Symbol
  _personBild(id, vn) {
    const bild = id ? this._hass?.states?.[id]?.attributes?.entity_picture : null;
    if (bild) return `<img class="vp-bild" src="${esc(bild)}" alt="">`;
    return `<span class="vp-bild"><ha-icon icon="${vn ? "mdi:account-tie" : id ? "mdi:account" : "mdi:account-outline"}"></ha-icon></span>`;
  }

  // ------------------------------------------------------------------ Tarife

  _tarifZeile(v) {
    const namen = (v.tarife || []).map((t) => t.name).filter(Boolean);
    if (!namen.length) return "";
    return `<span class="v-tarife"><ha-icon icon="mdi:file-document-outline"></ha-icon><span>${esc(namen.slice(0, 4).join(" · "))}${namen.length > 4 ? ` · +${namen.length - 4}` : ""}</span></span>`;
  }

  _tarifeHtml(v) {
    const tarife = v.tarife || [];
    if (!tarife.length) {
      if (v.art !== "versicherung" || v.quelle === "manuell") return "";
      return `<h4>Tarife und versicherte Risiken</h4><div class="leer klein">In den Dokumenten steht kein Tarif. Liegt der Versicherungsschein in Paperless oder Synology Drive, erscheint er hier nach dem nächsten Aktualisieren.</div>`;
    }
    return `<h4>Tarife und versicherte Risiken</h4><div class="tarife">${tarife.map((t, i) => this._tarifHtml(v, t, i)).join("")}</div>`;
  }

  _tarifHtml(v, t, i) {
    const bt = t.beitrag_teil;
    const beitrag = bt ? `${eur(bt.beitrag)} <small>${esc(bt.zahlweise || "")}</small>`
      : (t.beitrag !== undefined && t.beitrag !== null ? `${eur(t.beitrag)} <small>laut Dokument${t.stand ? ` vom ${datum(t.stand)}` : ""}</small>` : "");
    const chip = (ja, text, icon) => `<span class="chip ${ja ? "ja" : "nein"}" title="${ja ? "versichert" : "nicht versichert"}"><ha-icon icon="${icon || (ja ? "mdi:check" : "mdi:close")}"></ha-icon>${esc(text)}</span>`;
    const gefahren = (t.gefahren || []).map((g) => chip(true, g, "mdi:shield-check-outline")).join("");
    const merk = t.merkmale || [];
    const bausteine = merk.filter(([n]) => /^Baustein\s/.test(n));
    const umfang = merk.filter(([n]) => !/^Baustein\s/.test(n));
    const zeile = (label, inhalt) => (inhalt ? `<div class="t-zeile"><span class="t-label">${label}</span><div class="chips">${inhalt}</div></div>` : "");
    const herkunft = t.nur_uebersicht ? `<small class="grau">laut Übersicht des Versicherers${t.stand ? ` vom ${datum(t.stand)}` : ""}</small>`
      : t.nur_angabe ? '<small class="grau">aus deinen Angaben</small>' : "";
    return `<div class="tarif">
      <div class="t-kopf"><b>${esc(t.name)}</b>${beitrag ? `<span class="t-beitrag">${beitrag}</span>` : ""}</div>${herkunft}
      ${t.versichert ? `<p class="t-was">${esc(t.versichert)}</p>` : ""}
      ${zeile("Versichert gegen", gefahren)}
      ${zeile("Umfang", umfang.map(([n, ja]) => chip(ja, n)).join(""))}
      ${zeile("Bausteine", bausteine.map(([n, ja]) => chip(ja, n.replace(/^Baustein\s+/, ""))).join(""))}
      ${(t.leistungen || []).length ? `<ul class="t-leistungen">${t.leistungen.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}
      ${t.sb ? `<div class="klein">Selbstbeteiligung: ${esc(t.sb)}</div>` : ""}
      ${t.laut_uebersicht ? `<div class="klein warn">Die Übersicht vom ${datum(t.laut_uebersicht.datum)} nennt „${esc(t.laut_uebersicht.text)}“ – das Dokument mit dem Tarif ist älter.</div>` : ""}
      ${t.nicht_in_uebersicht ? `<div class="klein warn">Nicht mehr in der Übersicht vom ${datum(t.nicht_in_uebersicht)} – vermutlich entfallen.</div>` : ""}
      ${this._tarifTextDetails(v, t, i)}</div>`;
  }

  _tarifTextDetails(v, t, i) {
    if (!t.quelle && !t.bedingungen) {
      const grund = t.nur_uebersicht || t.nur_angabe
        ? "Originalbeschreibung: erscheint, sobald die Police oder ein Nachtrag mit diesem Teil in Paperless oder Drive liegt."
        : "Originalbeschreibung: im Dokument steht kein eigener Abschnitt dazu.";
      return `<div class="klein grau t-ohne">${grund}</div>`;
    }
    const k = `${v.id}:${i}`;
    const q = t.quelle;
    const von = q ? ` – ${esc(ART_TEXT[q.art] || "Dokument")}${q.datum ? ` vom ${datum(q.datum)}` : ""}` : "";
    const bed = t.bedingungen ? `${q ? " + " : " – "}Bedingungen ${esc(t.bedingungen.kapitel)}` : "";
    return `<details class="t-text" data-tarif-text="${esc(k)}"${this._tarifAuf.has(k) ? " open" : ""}><summary><ha-icon icon="mdi:text-box-search-outline"></ha-icon> Originalbeschreibung${von}${bed}</summary><div class="t-inhalt">${this._tarifInhalt(k)}</div></details>`;
  }

  _tarifInhalt(k) {
    const e = this._tarifTexte[k];
    if (!e || e.status === "laedt") return '<div class="grau">Wird aus dem Dokument geladen …</div>';
    if (e.status === "fehler") return '<div class="warn">Konnte nicht geladen werden – später noch einmal aufklappen.</div>';
    const block = (b) => {
      if (b.t === "h") return `<h5>${esc(b.x)}</h5>`;
      if (b.t === "li") return `<div class="t-li">${esc(b.x)}</div>`;
      if (b.t === "ja") return `<div class="t-ja"><ha-icon icon="mdi:check"></ha-icon><span>${esc(b.x)}</span></div>`;
      if (b.t === "nein") return `<div class="t-nein"><ha-icon icon="mdi:close"></ha-icon><span>${esc(b.x)} <small>nicht versichert</small></span></div>`;
      if (b.t === "wert") return `<div class="t-wert"><span>${esc(b.x)}</span><span class="w">${esc(b.w)}</span></div>`;
      return `<p>${esc(b.x)}</p>`;
    };
    const teile = (e.teile || []).map((p) => {
      const dok = (this._d?.dokumente || []).find((d) => d.schluessel === p.dokument) || { schluessel: p.dokument, titel: p.dok_titel };
      return `<div class="t-teil"><div class="t-quelle">${esc(p.titel)} · ${this._dateiTitel({ ...dok, titel: dok.titel || p.dok_titel || p.dokument })}${p.dok_datum ? ` vom ${datum(p.dok_datum)}` : ""}${p.fremd ? " <small>(Dokument eines anderen Vertrags mit denselben Bedingungen)</small>" : ""}</div>${(p.bloecke || []).map(block).join("")}</div>`;
    }).join("");
    const fehler = (e.fehler || []).map((f) => `<div class="warn klein">${esc(f)}</div>`).join("");
    return teile || fehler ? teile + fehler : '<div class="grau">Im Dokument war der Abschnitt nicht (mehr) zu finden.</div>';
  }

  async _tarifTextLaden(k) {
    const e = this._tarifTexte[k];
    if (e && e.status !== "fehler") return;
    const trenner = k.lastIndexOf(":");
    this._tarifTexte[k] = { status: "laedt" };
    this._tarifInhaltZeigen(k);
    const r = await this._dienstAntwort("tarif_text", { vertrag_id: k.slice(0, trenner), tarif: Number(k.slice(trenner + 1)) });
    const t = r?.tarife?.[0];
    this._tarifTexte[k] = r ? { status: "da", teile: t?.teile || [], fehler: t?.fehler || [] } : { status: "fehler" };
    this._tarifInhaltZeigen(k);
  }

  // nur den aufgeklappten Bereich füllen – die Seite bleibt, wo sie ist
  _tarifInhaltZeigen(k) {
    const el = this.shadowRoot.querySelector(`details[data-tarif-text="${CSS.escape(k)}"] .t-inhalt`);
    if (el) el.innerHTML = this._tarifInhalt(k);
    el?.querySelectorAll("[data-aktion]").forEach((b) => b.addEventListener("click", (ev) => this._aktion(b, ev)));
  }

  _personenAuswahl(gewaehlt) {
    return `<div class="personen">${(this._d.personen || []).map((p) => `<label><input type="checkbox" name="personen" value="${esc(p.id)}" ${(gewaehlt || []).includes(p.id) ? "checked" : ""}>${esc(p.name)}</label>`).join("")}</div>`;
  }

  _vertragForm(v) {
    const e = v.eingabe || {};
    return `<form data-form="vertrag" data-id="${esc(v.id)}" class="formular">
      <label>Name<input name="name" value="${esc(e.name || "")}" placeholder="${esc(v.name)}"></label>
      <label>Personen</label>${this._personenAuswahl(v.personen)}
      <label>Status<select name="status"><option value="">aus Dokumenten (${esc(STATUS_TEXT[v.status] || v.status)})</option>${Object.entries(STATUS_TEXT).map(([k, t]) => `<option value="${k}" ${e.status === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label>Beitrag je Zahlung (€)<input name="beitrag" inputmode="decimal" value="${esc(e.beitrag ?? "")}" placeholder="${esc(v.beitrag ?? "")}"></label>
      <label>Zahlweise<select name="zahlweise"><option value="">aus Dokumenten (${esc(v.zahlweise || "–")})</option>${ZAHLWEISEN.map((z) => `<option ${e.zahlweise === z ? "selected" : ""}>${z}</option>`).join("")}</select></label>
      <label>Hauptfälligkeit (MM-TT)<input name="hauptfaelligkeit" value="${esc(e.hauptfaelligkeit || "")}" placeholder="${esc(v.hauptfaelligkeit || "z. B. 01-01")}"></label>
      <label>Kündigungsfrist (Monate)<input name="kuendigung_monate" inputmode="numeric" value="${esc(e.kuendigung_monate ?? "")}" placeholder="${esc(v.kuendigung_monate ?? 3)}"></label>
      <label>Notiz<textarea name="notiz" rows="2">${esc(e.notiz || v.notiz || "")}</textarea></label>
      <label class="zeile"><input type="checkbox" name="ausgeblendet" ${e.ausgeblendet ? "checked" : ""}> ausblenden (nicht anzeigen, nicht prüfen)</label>
      <div class="knoepfe"><button class="knopf" type="submit">Speichern</button>${v.quelle === "manuell" ? `<button class="knopf flach" type="button" data-aktion="loeschen-vertrag" data-id="${esc(v.id)}">Löschen</button>` : ""}</div>
      <small>Leere Felder = Angabe aus den Dokumenten. Eigene Angaben gehen immer vor.</small></form>`;
  }

  _anlegenForm(sparteVorgabe = "") {
    const sparten = Object.entries(this._d.sparten || {});
    return `<form data-form="anlegen" class="formular">
      <label>Name<input name="name" placeholder="z. B. Tagesgeld, Privathaftpflicht"></label>
      <label>Art<select data-pebs-az name="sparte">${sparten.map(([k, t]) => `<option value="${k}" ${k === sparteVorgabe ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
      <label>Versicherer/Anbieter<input name="versicherer"></label>
      <label>Bank (bei Konten)<input name="bank"></label>
      <label>Beitrag bzw. Sparrate (€)<input name="beitrag" inputmode="decimal"></label>
      <label>Zahlweise<select name="zahlweise"><option value=""></option>${ZAHLWEISEN.map((z) => `<option>${z}</option>`).join("")}</select></label>
      <label>Guthaben (€)<input name="guthaben" inputmode="decimal"></label>
      <label>Zins (% pro Jahr)<input name="zins" inputmode="decimal"></label>
      <label>Personen</label>${this._personenAuswahl([])}
      <label>Notiz<textarea name="notiz" rows="2"></textarea></label>
      <div class="knoepfe"><button class="knopf" type="submit">Anlegen</button></div></form>`;
  }

  // ------------------------------------------------------------------ Tab: Prüfung

  // ------------------------------------------------------------------ Befunde abhaken (ab 1.30.0) – wie „Zu tun“
  // im peBs Assistenten: Kreis vor dem Titel, darunter der Stand („wieder da“, „kommt … wieder“, „erledigt am …“,
  // „… in … am …“ aus einer anderen peBs-Integration) und die Auswahl mit allen Zuständen; „später …“ fragt nach dem
  // Tag. Bis 1.29 hießen die Antworten „Ist so gewollt“ (jetzt nichts zu tun) und „Habe ich geändert“ (jetzt erledigt).

  _hStand(h) {
    const s = h.antwort || {};
    return { s, st: s.status || "offen", zu: !!s.zu };
  }

  _hHaken(h) {
    const { s, st, zu } = this._hStand(h);
    const ohneTun = zu ? STATUS_OHNE_TUN[st] || "" : "";
    return `<button class="haken ${zu ? "an" : ""} ${ohneTun ? "ohne-tun" : ""}" data-aktion="h-haken" data-id="${esc(h.id)}" data-wert="${zu ? "offen" : "erledigt"}" data-vorher="${esc(st)}" data-spaeter="${esc(s.spaeter || "")}" title="${zu ? `wieder öffnen (${esc(STATUS_NAME[st] || st)})` : "erledigt"}"><ha-icon icon="${zu ? ohneTun || "mdi:checkbox-marked-circle" : "mdi:checkbox-blank-circle-outline"}"></ha-icon></button>`;
  }

  // Stand und Auswahl eines Hinweises
  // Stand und Auswahl eines Befunds
  _befundStand(b) {
    const { s, st, zu } = this._hStand(b);
    const vb = s.verbund;
    const marke = !zu ? "" : vb?.von_name ? `${STATUS_NAME[st] || st} in ${vb.von_name}${vb.zeit || s.zeit ? ` am ${datum(vb.zeit || s.zeit)}` : ""} – gilt auch hier` : `${STATUS_NAME[st] || st}${s.zeit ? ` am ${datum(s.zeit)}` : ""}${s.von === "claude" ? " · von Claude" : ""}`;
    return `<div class="chips h-chips">${[
      s.wieder ? `<span class="chip wieder"><ha-icon icon="mdi:alarm"></ha-icon>wieder da</span>` : "",
      st === "spaeter" ? `<span class="chip spaeter"><ha-icon icon="mdi:alarm-snooze"></ha-icon>kommt ${esc(tagText(s.spaeter))} wieder</span><button class="link klein-link" data-aktion="h-zurueckholen" data-id="${esc(b.id)}" data-spaeter="${esc(s.spaeter)}">jetzt zurückholen</button>` : "",
      marke ? `<span class="chip ${st === "erledigt" ? "gut" : ""}">${esc(marke)}</span>` : "",
      `<select class="st-wahl st-${esc(st)}" data-pebs-aw-neu data-hinweis="${esc(b.id)}" data-vorher="${esc(st)}" data-spaeter="${esc(s.spaeter || "")}" title="Zustand ändern" aria-label="Zustand von „${esc(b.titel || "")}“">${statusWahl(st, s.spaeter, s.eigen)}</select>`,
    ].join("")}</div>${s.notiz ? `<div class="antwort"><ha-icon icon="mdi:note-text-outline"></ha-icon> Notiz: ${esc(s.notiz)}</div>` : ""}`;
  }

  // Knöpfe, die mehr tun als den Zustand setzen – nur an Befunden, die noch nicht abgeschlossen sind: Bezahlt, aber kein
  // Vertrag („Dokument hochladen“, „Nicht aufnehmen“ = nichts zu tun) und Befunde zur Zahlung („Läuft noch“ = nichts zu
  // tun mit Notiz, „Ist beendet“ trägt den Status beim Vertrag ein)
  _befundAntwortKnoepfe(b) {
    const { s, st, zu } = this._hStand(b);
    if (zu) return "";
    const setzen = (text, notiz, titel) => `<button class="knopf flach" data-aktion="h-setzen" data-id="${esc(b.id)}" data-wert="hat_sich_erledigt" data-notiz="${esc(notiz)}" data-vorher="${esc(st)}" data-spaeter="${esc(s.spaeter || "")}" title="${esc(titel)}">${text}</button>`;
    if (b.regel === "ohne_vertrag") {
      const h = b.aktionen?.hochladen || {};
      return `<button class="knopf" data-aktion="ohne-hochladen" data-nummer="${esc(h.nummer || "")}" data-anbieter="${esc(h.anbieter || "")}" title="Versicherungsschein oder Beitragsrechnung in peBs Assistent hochladen"><ha-icon icon="mdi:file-upload-outline"></ha-icon> Dokument hochladen</button>`
        + setzen("Nicht aufnehmen", "Nicht aufnehmen", "Gehört zu keinem Vertrag für diese Übersicht – „nichts zu tun“");
    }
    const za = b.regel === "zahlung" && b.aktionen && b.aktionen.laeuft ? b.aktionen : null;
    if (za) {
      const ende = za.beendet?.ende || "";
      return setzen("Läuft noch", "Läuft noch", "Der Vertrag läuft weiter – z. B. von einem anderen Konto bezahlt („nichts zu tun“)")
        + `<button class="knopf flach" data-aktion="zahlung-beendet" data-id="${esc((b.vertraege || [])[0] || "")}" data-ende="${esc(ende)}" title="Status „beendet“${ende ? `, Ende ${datum(ende)}` : ""} beim Vertrag eintragen">Ist beendet${ende ? ` (zum ${datum(ende)})` : ""}</button>`;
    }
    return "";
  }

  // ab 1.35.0: Befunde und offene Dokumente werden im peBs Assistenten („Persönlicher Assistent“) unter „Zu
  // entscheiden“ beantwortet – hier bleibt je Eintrag eine Zeile mit Sprung direkt dorthin. Ohne Assistent (nicht
  // eingerichtet oder älter als 1.114) bleibt die bisherige Bedienung.
  _imBerater() {
    const pa = window.pebsAssistent;
    return !!(pa?.oeffnen && pa.da?.(this._hass) && this._hass?.services?.[DOMAIN]?.assistent_entscheiden);
  }

  async _zumBerater(gruppe, id) {
    const ok = await window.pebsAssistent?.oeffnen?.(this._hass, { ansicht: "entscheiden", ziel: DOMAIN, gruppe, eintrag: id,
      zurueck: location.pathname + location.search, zurueckText: "Zurück zu Versicherungen & Verträge", herkunft: HERKUNFT });
    if (!ok) this._meldung("Der peBs Assistent ist gerade nicht erreichbar.");
  }

  // ab 1.36.0: Claudes Vorschläge werden im Berater übernommen – am offenen Befund oder unter „Vorschläge von Claude“
  _vorschlagBerater(x, i) {
    const ziel = (this._d?.rueckfragen?.berater || {})[`${x.id}:${i}`];
    if (ziel === null) return `<div class="klein">Der Befund dazu ist schon beantwortet.</div>`;
    return this._beraterKnopf(ziel ? ziel.gruppe : "vorschlaege", ziel ? ziel.id : `${x.id}:${i}`);
  }

  _beraterKnopf(gruppe, id, offen = true, klasse = "") {
    return `<button class="knopf ${offen ? "" : "flach"} ${klasse}" data-aktion="berater" data-gruppe="${esc(gruppe)}" data-id="${esc(id)}"><ha-icon icon="mdi:account-tie-voice-outline"></ha-icon>${offen ? "Im Berater entscheiden" : "Im Berater ansehen"}</button>`;
  }

  // Kurze Kennung eines Dokuments für den Sprung (FNV-1a über UTF-8 – wie assistent.kennung im Python-Teil)
  _dokKennung(schluessel) {
    let h = 0x811c9dc5;
    for (const b of new TextEncoder().encode(String(schluessel || ""))) h = Math.imul(h ^ b, 0x01000193) >>> 0;
    return `d${h.toString(16).padStart(8, "0")}`;
  }

  _befund(b, kompakt = false) {
    const { st, zu } = this._hStand(b);
    if (this._imBerater()) { // ab 1.35.0: nur noch die Zeile – entschieden wird im Berater
      const sa = b.antwort || {};
      const stand = st === "spaeter" ? `kommt ${tagText(sa.spaeter)} wieder` : st !== "offen" ? STATUS_NAME[st] || st : "";
      const offenB = !zu && st !== "spaeter";
      const vs = (b.vertraege || []).map((id) => `<a data-aktion="zu-vertrag" data-id="${esc(id)}">${esc(this._vertragName(id))}</a>`).join(", ");
      const hoch = offenB && b.regel === "ohne_vertrag" ? `<button class="knopf flach" data-aktion="ohne-hochladen" data-nummer="${esc(b.aktionen?.hochladen?.nummer || "")}" data-anbieter="${esc(b.aktionen?.hochladen?.anbieter || "")}"><ha-icon icon="mdi:file-upload-outline"></ha-icon> Dokument hochladen</button>` : "";
      const zielB = this._zielBefund?.id === b.id && Date.now() < this._zielBefund.bis;
      return `<div class="befund im-berater ${zu ? "erledigt" : ""} ${st === "spaeter" ? "zurueck" : ""}${zielB ? " ziel" : ""}" data-befund-id="${esc(b.id)}" data-anker="befund:${esc(b.id)}">
      <div class="b-kopf">${this._schwere(b.schwere)}<b>${esc(b.titel)}</b>${this._cz(this._czIds(`befund:${b.id}`))}</div>
      ${stand ? `<div class="klein">${esc(stand)}</div>` : ""}${!kompakt && vs ? `<div class="klein">Vertrag: ${vs}</div>` : ""}${this._auftraegeHtml({ art: "befund", id: b.id })}
      ${kompakt ? "" : wissenHtml(b)}<div class="knoepfe klein">${this._beraterKnopf("pruefung", b.id, offenB)}${hoch}${this._frageDetails({ art: "befund", id: b.id })}</div></div>`;
    }
    const ohneTun = zu ? STATUS_OHNE_TUN[st] || "" : "";
    const a = b.antwort;
    const vertraege = (b.vertraege || []).map((id) => `<a data-aktion="zu-vertrag" data-id="${esc(id)}">${esc(this._vertragName(id))}</a>`).join(", ");
    const knoepfe = `${this._hSpaeter?.id === b.id ? this._hSpaeterHtml(b.id) : ""}<div class="knoepfe klein">
      ${this._befundAntwortKnoepfe(b)}
      <details class="notiz"><summary>Notiz</summary><textarea data-notiz="${esc(b.id)}" rows="2">${esc(a?.notiz || "")}</textarea><button class="knopf flach" data-aktion="antwort" data-befund="${esc(b.id)}" data-antwort="notiz">Notiz speichern</button></details>
      ${this._frageDetails({ art: "befund", id: b.id })}</div>`;
    const ziel = this._zielBefund?.id === b.id && Date.now() < this._zielBefund.bis;
    return `<div class="befund ${zu ? "erledigt" : ""} ${ohneTun ? "ohne-tun" : ""} ${st === "spaeter" ? "zurueck" : ""}${ziel ? " ziel" : ""}" data-befund-id="${esc(b.id)}" data-anker="befund:${esc(b.id)}">
      <div class="b-kopf">${this._hHaken(b)}${this._schwere(b.schwere)}<b>${esc(b.titel)}</b>${this._cz(this._czIds(`befund:${b.id}`))}</div>
      <div class="b-zahlen">${b.ersparnis ? `<span class="spar">Ersparnis bis ${eur0(b.ersparnis)}/Jahr${b.ersparnis_art === "geschaetzt" ? " (geschätzt)" : ""}</span>` : ""}${b.mehrkosten ? `<span class="rauf">+${eur0(b.mehrkosten)}/Jahr</span>` : ""}${b.erstattung ? `<span class="spar">Erstattung möglich: ${eur(b.erstattung)}</span>` : ""}${b.frist ? `<span class="frist">Frist ${datum(b.frist)}${tageBis(b.frist) >= 0 ? ` (in ${tageBis(b.frist)} Tagen)` : " (vorbei)"}</span>` : ""}${b.erstmals ? `<span class="seit">seit ${datum(b.erstmals)}</span>` : ""}</div>
      <p>${esc(b.text)}</p>${wissenHtml(b)}${b.tipp ? `<p class="tipp"><ha-icon icon="mdi:lightbulb-outline"></ha-icon> ${esc(b.tipp)}</p>` : ""}
      ${!kompakt && vertraege ? `<div class="klein">Vertrag: ${vertraege}</div>` : ""}${this._quellen(b.quellen)}${this._befundStand(b)}${this._befundWg(b)}${this._verbundBefund(b)}${this._auftraegeHtml({ art: "befund", id: b.id })}${knoepfe}</div>`;
  }

  // Zugeklappter Bereich als Balken – offen mit „… zuklappen“ auch am Ende (wie im peBs Assistenten); die Zahl ist
  // grau, sie zählt nicht mit
  _hBereichHtml(key, titel, liste, icon) {
    if (!liste.length) return "";
    this._hBereich = this._hBereich || new Set();
    const auf = this._hBereich.has(key);
    const oben = `<button class="aufklapp bereich" data-aktion="h-bereich" data-wert="${esc(key)}" data-anker="h-bereich:${esc(key)}"${PebsKlappen.kopf(auf, true)} aria-expanded="${auf}"><ha-icon icon="${icon}"></ha-icon><span class="ek-text">${titel} <span class="g-zahl grau">${liste.length}</span>${this._cz(this._czIds(...liste.map((h) => `befund:${h.id}`)))}</span></button>`;
    if (!auf) return oben;
    return `${oben}${liste.map((h) => this._befund(h)).join("")}${PebsKlappen.fuss(`data-aktion="h-bereich" data-wert="${esc(key)}"`, `„${titel}“ zuklappen`)}`;
  }

  /* Wann soll der Befund wiederkommen? Ein Tipp auf einen Tag stellt ihn zurück, ein eigener Tag mit „Übernehmen“. */
  _hSpaeterHtml(hid) {
    const knopf = ([text, tag]) => { const t = tag(); return `<button class="knopf flach" data-aktion="h-spaeter-setzen" data-id="${esc(hid)}" data-wert="${t}">${text} <small>${esc(tagText(t))}</small></button>`; };
    return `<div class="spaeter-form" data-anker="h-spaeter:${esc(hid)}">
      <div class="klein"><ha-icon icon="mdi:alarm-snooze"></ha-icon>Wann soll der Befund wiederkommen? Bis dahin steht er zugeklappt unter „Zurückgestellt“, ab dem Tag wieder oben – mit „wieder da“.</div>
      <div class="knoepfe klein">${SPAETER_WAHL.map(knopf).join("")}</div>
      <div class="sf-zeile"><input type="date" name="h-spaeter-datum" min="${tagPlus(1)}" max="${tagPlus(730)}" value="${esc(this._hSpaeter?.tag || "")}" aria-label="Eigener Tag">
        <button class="knopf flach" data-aktion="h-spaeter-datum" data-id="${esc(hid)}">Übernehmen</button>
        <button class="knopf flach" data-aktion="h-spaeter-abbrechen">Abbrechen</button></div>
    </div>`;
  }

  async _hAntwort(id, status, spaeter = "", zurueck = null, notiz = "") {
    let r;
    try {
      r = (await this._hass.callWS({ type: "call_service", domain: DOMAIN, service: "befund_beantworten", service_data: { befund_id: id, antwort: status, ...(spaeter ? { spaeter } : {}), ...(notiz ? { notiz } : {}) }, return_response: true }))?.response;
    } catch (err) {
      this._meldung(`Fehler: ${err?.message || err}`);
      return;
    }
    if (r?.ok === false) { this._meldung(r.fehler || "Nicht gespeichert."); return; }
    this._hSpaeter = null;
    PebsVerbund.vergessen(); // die Zentrale erledigt dasselbe in den anderen Integrationen
    await this._laden();
    const v = zurueck || r?.vorher || { status: "offen", spaeter: "" };
    this._hZurueck = { id, status: v.status === "spaeter" && v.spaeter ? "spaeter" : v.status || "offen", spaeter: v.status === "spaeter" ? v.spaeter || "" : "" };
    this._hZurueck.text = this._hZurueck.status === "spaeter" ? `Wieder zurückgestellt – kommt ${tagText(this._hZurueck.spaeter)} wieder.` : `Wieder „${STATUS_NAME[this._hZurueck.status] || this._hZurueck.status}“.`;
    this._meldung(r?.text || "Gespeichert.", { aktion: "h-zurueck", text: "Rückgängig" });
  }

  async _hStatusWahl(el) {
    const id = el.dataset.hinweis;
    const vorher = el.dataset.vorher || "offen";
    const wahl = el.selectedOptions && el.selectedOptions[0];
      const neu = wahl && wahl.hasAttribute("data-pebs-aw-eigen") ? `eigen:${el.value.trim()}` : el.value; // neu eingetippt = eigene Antwort
    el.blur();
    const zurueck = { status: vorher, spaeter: el.dataset.spaeter || "" };
    if (neu === "spaeter") { // erst den Tag wählen – ein Tipp darauf stellt zurück
      el.value = vorher;
      this._hSpaeter = { id, tag: "", vorher: zurueck };
      this._render();
      PebsPosition.zeigen(this.shadowRoot.querySelector(`[data-anker="h-spaeter:${CSS.escape(id)}"]`), { ganz: true });
      return;
    }
    if (neu === vorher) return;
    await this._hAntwort(id, neu, "", zurueck);
  }

  async _hAktion(a, el) {
    const id = el.dataset.id;
    if (a === "h-setzen") { await this._hAntwort(id, el.dataset.wert, "", { status: el.dataset.vorher || "offen", spaeter: el.dataset.spaeter || "" }, el.dataset.notiz || ""); return; }
    if (a === "h-haken") { await this._hAntwort(id, el.dataset.wert, "", { status: el.dataset.vorher || "offen", spaeter: el.dataset.spaeter || "" }); return; }
    if (a === "h-zurueckholen") { await this._hAntwort(id, "offen", "", { status: "spaeter", spaeter: el.dataset.spaeter || "" }); return; }
    if (a === "h-spaeter-setzen") { await this._hAntwort(id, "spaeter", el.dataset.wert, this._hSpaeter?.vorher); return; }
    if (a === "h-spaeter-datum") {
      const tag = this.shadowRoot.querySelector('input[name="h-spaeter-datum"]')?.value || this._hSpaeter?.tag || "";
      if (!tag || tag < tagPlus(1)) { this._meldung("Bitte einen Tag ab morgen wählen."); return; }
      await this._hAntwort(id, "spaeter", tag, this._hSpaeter?.vorher);
      return;
    }
    if (a === "h-spaeter-abbrechen") { this._hSpaeter = null; this._render(); return; }
    if (a === "h-zurueck") {
      const z = this._hZurueck;
      if (!z) return;
      this._hZurueck = null;
      try {
        const r = (await this._hass.callWS({ type: "call_service", domain: DOMAIN, service: "befund_beantworten", service_data: { befund_id: z.id, antwort: z.status, ...(z.status === "spaeter" ? { spaeter: z.spaeter } : {}) }, return_response: true }))?.response;
        PebsVerbund.vergessen();
        await this._laden();
        this._meldung(r?.ok === false ? r.fehler || "Nicht zurückgesetzt." : z.text);
      } catch (err) {
        this._meldung(`Fehler: ${err?.message || err}`);
      }
      return;
    }
    if (a === "h-bereich") {
      const k = el.dataset.wert;
      this._hBereich = this._hBereich || new Set();
      if (this._hBereich.has(k)) this._hBereich.delete(k); else this._hBereich.add(k);
      this._render();
      PebsPosition.zeigen(this.shadowRoot.querySelector(`[data-anker="h-bereich:${CSS.escape(k)}"]`));
    }
  }

  // ------------------------------------------------------------------ Weitergeben: Kopieren, Teilen, Als Aufgabe

  _quellenZeilen(qs) {
    const z = (qs || []).filter(Boolean).map((q) => (q.url ? `• ${q.name || q.titel || ""}: ${q.url}` : `• ${q.name || q.titel || ""}`));
    return z.length ? `Quellen:\n${z.join("\n")}` : "";
  }

  // peBs-Verbund (ab 1.25.0): „Dazu in anderen Integrationen“ – Bezüge (Vertragsnummer, Paperless-Dokumente der Verträge)
  // rechnet die Integration (Feld bezuege), der Schlüssel ist der aus „Weitergeben“
  _verbundBefund(b) {
    return PebsVerbund.html(this, { herkunft: DOMAIN, id: b.id, schluessel: PebsWeitergeben.schluessel({ quelle: HERKUNFT, id: `befund:${b.id}` }), bezuege: b.bezuege || [] });
  }

  _vertragBezuege(v) {
    const aus = [];
    for (const n of [v.nummer, ...(v.nummern || [])]) {
      const k = String(n || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
      if (k.length >= 5 && !aus.includes(`vertragsnr:${k}`)) aus.push(`vertragsnr:${k}`);
    }
    for (const d of v.dokumente || []) if (String(d.schluessel || "").startsWith("paperless:") && !aus.includes(d.schluessel)) aus.push(d.schluessel);
    return aus.slice(0, 40);
  }

  // Befund: Zahlen, Text, Tipp, Verträge, Quellen und deine Antwort
  _befundWg(b) {
    const zahlen = [
      b.ersparnis ? `Ersparnis bis ${eur0(b.ersparnis)}/Jahr${b.ersparnis_art === "geschaetzt" ? " (geschätzt)" : ""}` : "",
      b.mehrkosten ? `+${eur0(b.mehrkosten)}/Jahr` : "",
      b.erstattung ? `Erstattung möglich: ${eur(b.erstattung)}` : "",
      b.frist ? `Frist ${datum(b.frist)}` : "",
      b.erstmals ? `seit ${datum(b.erstmals)}` : "",
    ].filter(Boolean).join(" · ");
    const vertraege = (b.vertraege || []).map((id) => this._vertragName(id)).filter(Boolean);
    const a = b.antwort;
    const st = a?.status || "offen";
    const antwort = a && (st !== "offen" || a.notiz) ? `Deine Antwort: ${st === "spaeter" ? `später – ab ${datum(a.spaeter)}` : STATUS_NAME[st] || st}${a.zeit ? ` am ${datum(a.zeit)}` : ""}${a.notiz ? ` – ${a.notiz}` : ""}` : "";
    const text = [zahlen, b.text, b.wissen?.satz, b.tipp ? `Tipp: ${b.tipp}` : "", vertraege.length ? `Vertrag: ${vertraege.join(", ")}` : "", this._quellenZeilen(b.quellen), antwort]
      .filter(Boolean).join("\n\n");
    return PebsWeitergeben.knoepfe(this, { id: `befund:${b.id}`, titel: `${SCHWERE_TEXT[b.schwere] || "Hinweis"}: ${b.titel}`, aufgabe: b.titel, text, quelle: HERKUNFT, tags: ["Versicherungen"] });
  }

  _tab_pruefung() {
    const pr = this._d.pruefung;
    const gruppen = [["hoch", "Wichtig"], ["mittel", "Prüfen"], ["info", "Hinweise"]];
    const offen = (pr.befunde || []).filter((b) => b.offen);
    // ab 1.30.0: zurückgestellte und abgeschlossene zugeklappt darunter (wie „Zu tun“ im peBs Assistenten)
    const spaeter = (pr.befunde || []).filter((b) => !b.offen && b.antwort?.status === "spaeter");
    const erledigt = (pr.befunde || []).filter((b) => !b.offen && b.antwort?.status !== "spaeter");
    const teile = gruppen.map(([k, t]) => [k, t, offen.filter((b) => b.schwere === k)]).filter(([, , liste]) => liste.length);
    const marke = (k) => `<ha-icon icon="${SCHWERE_ICON[k]}"></ha-icon>`;
    // Aufteilung der Zahl am Reiter: 23 offen = 2 Wichtig + 10 Prüfen + 11 Hinweise; antippen springt zum Bereich
    const summe = teile.length ? `<div class="g-summe"><span class="g-gesamt"><span class="g-zahl">${offen.length}</span> offen =</span>${teile.map(([k, t, liste], i) =>
      `${i ? '<span class="g-plus">+</span>' : ""}<button class="g-chip" style="--f:${STATUS_FARBE[k]}" data-aktion="zu-gruppe" data-id="${k}" title="Zum Bereich „${t}“ springen">${marke(k)}<span>${t}</span><span class="g-zahl">${liste.length}</span></button>`).join("")}</div>` : "";
    let s = `<div class="hinweis">${esc(pr.hinweis)} Sparpotenzial gesamt: <b>${eur0(pr.sparpotenzial)}</b> pro Jahr (offene Befunde, je Vertrag höchstens dessen Beitrag).</div>${summe}${this._rueckfragenKopf()}`;
    for (const [k, t, liste] of teile) {
      s += `<section class="gruppe" style="--f:${STATUS_FARBE[k]}" data-gruppe="${k}"><h3>${marke(k)}<span>${t}</span><span class="g-zahl" title="${liste.length} offen">${liste.length}</span>${this._cz(this._czIds(...liste.map((b) => `befund:${b.id}`)))}</h3>${liste.map((b) => this._befund(b)).join("")}</section>`;
    }
    s += this._hBereichHtml("pr-spaeter", "Zurückgestellt", spaeter, "mdi:alarm-snooze") + this._hBereichHtml("pr-erledigt", "Erledigt", erledigt, "mdi:check-all");
    const verlauf = this._d.befund_verlauf || [];
    if (verlauf.length) s += `<details><summary>Erledigte Befunde (Verlauf)</summary><ul class="klein">${verlauf.map((h) => `<li>${datum(h.erstmals)} – ${datum(h.erledigt)}: ${esc(h.titel)}${h.ersparnis ? ` (${eur0(h.ersparnis)}/Jahr)` : ""}</li>`).join("")}</ul></details>`;
    return s;
  }

  // ------------------------------------------------------------------ Tab: Diagramme

  _tab_diagramme() {
    const d = this._d; const dg = d.diagramme; const teile = [];
    // 1. Beiträge je Jahr
    const jk = dg.jahreskosten;
    if (jk.jahre.length) {
      const kats = KAT_REIHE.filter((k) => jk.reihen[k]);
      const reihen = kats.map((k) => ({ key: k, name: this._katName(k), farbe: this._katFarbe(k), werte: jk.reihen[k] }));
      const markiere = jk.jahre.indexOf(jk.prognose_ab);
      teile.push(`<section><h3>Beiträge je Jahr</h3><div class="unter">Stichtag Jahresmitte, laufendes Jahr: heute${markiere >= 0 ? "; * = angekündigte Beiträge" : ""}. ${jk.geschaetzt.some((x) => x > 0) ? "Vor dem ersten Dokument eines Vertrags ist dessen erster bekannter Beitrag angenommen (geschätzt)." : ""}</div>
        ${this._saeulen({ labels: jk.jahre.map(String), reihen, markiere, tipZusatz: (i) => (jk.geschaetzt[i] ? `<br><small>davon geschätzt: ${eur(jk.geschaetzt[i])}</small>` : "") })}
        ${this._legende(reihen.map((r) => [r.name, r.farbe]))}
        ${this._tabelle(["Jahr", ...reihen.map((r) => r.name), "Summe", "geschätzt"], jk.jahre.map((j, i) => [j, ...reihen.map((r) => eur0(r.werte[i])), eur0(reihen.reduce((a, r) => a + r.werte[i], 0)), eur0(jk.geschaetzt[i])]))}</section>`);
    }
    // 2. Abbuchungen nächste 12 Monate
    const zk = dg.zahlkalender;
    if (zk.monate.length) {
      const kats = KAT_REIHE.filter((k) => zk.reihen[k]);
      const reihen = kats.map((k) => ({ name: this._katName(k), farbe: this._katFarbe(k), werte: zk.reihen[k] }));
      const labels = zk.monate.map((m) => new Date(`${m}-01`).toLocaleDateString("de-DE", { month: "short", year: "2-digit" }));
      teile.push(`<section><h3>Abbuchungen der nächsten 12 Monate</h3><div class="unter">Aus Zahlweise und Fälligkeit – ohne Gewähr für das genaue Abbuchungsdatum.</div>
        ${this._saeulen({ labels, reihen, tipZusatz: (i) => `<br><small>${(zk.posten[i] || []).map((p) => `${esc(p.name)}: ${eur(p.betrag)}`).join("<br>")}</small>` })}
        ${this._legende(reihen.map((r) => [r.name, r.farbe]))}
        ${this._tabelle(["Monat", "Betrag", "Posten"], zk.monate.map((m, i) => [labels[i], eur(reihen.reduce((a, r) => a + r.werte[i], 0)), (zk.posten[i] || []).map((p) => esc(p.name)).join(", ")]))}</section>`);
    }
    // 3. Je Person
    const jp = dg.summen.je_person || {};
    const zeilenP = Object.entries(jp).sort((a, b) => b[1] - a[1]).map(([p, v]) => ({ name: p === "haushalt" ? "Haushalt / Objekt" : this._person(p), wert: v, farbe: this._farben[0] }));
    if (zeilenP.length) teile.push(`<section><h3>Beiträge je Person</h3><div class="unter">Personenbezogene Verträge (z. B. Unfall, Zahn, Vorsorge) anteilig; Haus, Haftpflicht, Kfz beim Haushalt.</div>${this._balkenH(zeilenP)}</section>`);
    // 4. Preisentwicklung als Index
    const pi = dg.preisindex;
    if ((pi.reihen || []).length) {
      const reihen = pi.reihen.slice(0, 8).map((r, i) => ({ name: r.name, farbe: this._farben[i % 8], punkte: r.punkte.map((p) => ({ datum: p.datum, wert: p.index, text: `Index ${fmtZahl(p.index, 1)} = ${eur(p.betrag)}/Jahr` })) }));
      const vpi = (pi.vpi || []);
      const start = Math.min(...reihen.flatMap((r) => r.punkte.map((p) => new Date(p.datum).getTime())));
      const vpiAb = vpi.filter((p) => new Date(p.datum).getTime() >= start - 365 * 86400000);
      const basis = vpiAb.length ? vpiAb[0].index : 100;
      const referenz = { name: "Inflation (VPI)", punkte: vpiAb.map((p) => ({ datum: p.datum, wert: (p.index / basis) * 100 })) };
      teile.push(`<section><h3>Preisentwicklung (erster bekannter Beitrag = 100)</h3><div class="unter">Gestrichelt: Verbraucherpreisindex auf denselben Start bezogen. Vorgänger-Verträge sind einbezogen.</div>
        ${this._linien({ reihen, referenz, einheit: "" })}${this._legende([...reihen.map((r) => [r.name, r.farbe]), ["Inflation (VPI)", this._dunkel ? "#9c9c9c" : "#666666"]])}
        ${this._quellen([pi.vpi_quelle].filter(Boolean))}
        ${this._tabelle(["Vertrag", "Punkte"], reihen.map((r) => [esc(r.name), r.punkte.map((p) => `${datum(p.datum)}: ${fmtZahl(p.wert, 1)}`).join(" · ")]))}</section>`);
    }
    // 5. Sparpotenzial (Wasserfall)
    const sp = dg.sparpotenzial || [];
    if (sp.length) {
      let summe = 0;
      const W = this._w; const zh = 28; const links = Math.min(220, W * 0.45); const rechts = 70; const iw = W - links - rechts;
      const gesamt = sp.reduce((a, p) => a + p.ersparnis, 0);
      let svg = `<svg class="diagramm" width="${W}" height="${(sp.length + 1) * zh + 8}" viewBox="0 0 ${W} ${(sp.length + 1) * zh + 8}">`;
      sp.forEach((p, i) => {
        const y = 4 + i * zh; const x0 = links + (summe / gesamt) * iw; const b = Math.max(2, (p.ersparnis / gesamt) * iw);
        const name = p.titel.length > 34 ? `${p.titel.slice(0, 33)}…` : p.titel;
        svg += `<text x="${links - 8}" y="${y + 17}" class="achse" text-anchor="end">${esc(name)}</text><rect x="${x0}" y="${y + 4}" width="${b}" height="18" rx="4" fill="${this._katFarbe(p.kategorie)}"/><text x="${x0 + b + 6}" y="${y + 17}" class="wert">${eur0(p.ersparnis)}</text>`;
        svg += `<rect x="0" y="${y}" width="${W}" height="${zh}" fill="transparent" data-tip="${esc(`<b>${esc(p.titel)}</b><br>${eur(p.ersparnis)} pro Jahr${p.art === "geschaetzt" ? " (geschätzt)" : ""}`)}"/>`;
        summe += p.ersparnis;
      });
      const y = 4 + sp.length * zh;
      svg += `<text x="${links - 8}" y="${y + 17}" class="achse fett" text-anchor="end">Summe</text><rect x="${links}" y="${y + 4}" width="${iw}" height="18" rx="4" class="summe"/><text x="${links + iw + 6}" y="${y + 17}" class="wert fett">${eur0(gesamt)}</text></svg>`;
      teile.push(`<section><h3>Sparpotenzial nach Befund</h3><div class="unter">Summe der Einzelschätzungen; überschneiden sich Befunde eines Vertrags, zählt im Gesamtwert höchstens dessen Beitrag (${eur0(d.pruefung.sparpotenzial)}).</div>${this._fuerDichSparen(sp)}${svg}</section>`);
    }
    // 6. Bewertung
    const stufen = {};
    (d.vertraege || []).filter((v) => ["aktiv", "gekuendigt"].includes(v.status)).forEach((v) => {
      for (const t of (v.bewertung?.teile || [])) {
        const betrag = t.beitrag ?? ((v.bewertung.teile.length === 1) ? v.jahresbeitrag : 0);
        stufen[t.stufe] = (stufen[t.stufe] || 0) + (betrag || 0);
      }
    });
    const stufenReihe = [["existenziell", "unverzichtbar"], ["pflicht", "gesetzlich"], ["wichtig", "wichtig"], ["sinnvoll", "sinnvoll"], ["situativ", "je nach Lebenslage"], ["verzichtbar", "eher verzichtbar"]];
    const zeilenB = stufenReihe.filter(([k]) => stufen[k]).map(([k, t], i) => ({ name: t, wert: stufen[k], farbe: this._farben[i] }));
    if (zeilenB.length) teile.push(`<section><h3>Beiträge nach Notwendigkeit</h3><div class="unter">Einstufung nach Verbraucherzentrale/Stiftung Warentest – Bausteine einzeln, soweit die Aufteilung bekannt ist.</div>${PebsFuerDich.html("nichts", "Nichts zu tun. Das Diagramm zeigt nur, wofür dein Geld hingeht. „Eher verzichtbar“ heißt nicht, dass du kündigen musst – gibt es einen konkreten Vorschlag, steht er bei den Befunden.")}${this._balkenH(zeilenB)}</section>`);
    // 7. Langzeitverlauf (Monatsstände)
    const vl = Object.entries(d.verlauf || {});
    if (vl.length > 1) {
      const reihe = (feld, farbe, name) => ({ name, farbe, punkte: vl.map(([m, x]) => ({ datum: `${m}-15`, wert: x[feld] || 0, text: eur(x[feld]) })) });
      teile.push(`<section><h3>Verlauf: Beiträge pro Jahr</h3>${this._linien({ reihen: [reihe("jahresbeitraege", this._farben[0], "Beiträge pro Jahr")], einheit: " €", minY: 0, hoehe: 180 })}</section>`);
      teile.push(`<section><h3>Verlauf: Vorsorge- und Sparvermögen</h3>${this._linien({ reihen: [reihe("vermoegen", this._farben[5], "Vermögen")], einheit: " €", minY: 0, hoehe: 180 })}</section>`);
    } else {
      teile.push(`<section><h3>Langzeitverlauf</h3><div class="leer klein">Die Integration speichert jeden Monat den Stand – ab dem zweiten Monat erscheint hier der Verlauf von Beiträgen und Vermögen.</div></section>`);
    }
    // 8. Fristen
    teile.push(`<section><h3>Fristen der nächsten 12 Monate</h3>${this._zeitleiste(dg.fristen || [])}</section>`);
    return teile.join("");
  }

  // „Für dich“ unter „Sparpotenzial“: Jeder Balken ist ein Befund – offene führen direkt zur Antwort
  _fuerDichSparen(sp) {
    const offen = sp.filter((p) => (this._d?.pruefung?.befunde || []).some((b) => b.id === p.befund && b.offen));
    if (!offen.length) return PebsFuerDich.html("nichts", "Nichts zu tun. Zu allen Punkten hast du schon geantwortet.");
    const eine = offen.length === 1;
    return PebsFuerDich.html("frage", `${eine ? "Ein Vorschlag wartet" : `${offen.length} Vorschläge warten`} auf deine Antwort. Die Karte ändert an deinen Verträgen nichts; umstellen lässt du es beim Versicherer.${this._imBerater()
      ? offen.map((p) => `<div class="klein" style="margin-top:6px">${esc(p.titel)} – ${eur(p.ersparnis)} im Jahr</div>${this._beraterKnopf("pruefung", p.befund)}`).join("")
      : " Du findest sie im Reiter „Prüfung“."}`);
  }

  // ------------------------------------------------------------------ Tab: Fristen

  _tab_fristen() {
    const d = this._d;
    const f = d.diagramme.fristen || [];
    const zeilen = f.map((x) => {
      const t = tageBis(x.datum);
      const vertrag = x.vertrag && x.vertrag !== "krypto" ? `<a class="klein" data-aktion="zu-vertrag" data-id="${esc(x.vertrag)}">zum Vertrag</a>` : "";
      return `<div class="frist-zeile ${t < 0 ? "vorbei" : ""} ${x.wichtig ? "wichtig" : ""}${x.id ? this._zielKlasse("frist", x.id) : ""}"${x.id ? ` data-eintrag="frist:${esc(x.id)}"` : ""}><div class="f-datum">${datum(x.datum)}<small>${t < 0 ? "vorbei" : t === 0 ? "heute" : `in ${t} Tagen`}</small></div><div class="f-inhalt"><b>${esc(x.titel)}</b><div class="klein">${esc(x.text || "")}</div>${vertrag}${x.id ? this._eintragAktionen("frist", x.id) : ""}</div></div>`;
    }).join("");
    const rf = d.rueckfragen ? `<div class="rf-kopf"><div class="rf-titel"><ha-icon icon="mdi:robot-outline"></ha-icon><b>Rückfragen an Claude</b>${this._cz(this._czIds("thema:fristen"))}</div><div class="klein">Zu einer Frist: unter der Frist („Frage an Claude“) – Claude bekommt dazu den Vertrag mit Dokumenten und Abbuchungen bzw. die Zahlen zu Steuer und Krypto. Zu allen Fristen zusammen, z. B. was in den nächsten Monaten wichtig ist: hier.</div>${this._auftraegeHtml({ art: "thema", id: "fristen" })}<div class="knoepfe klein">${this._frageDetails({ art: "thema", id: "fristen" }, "Frage an Claude zu den Fristen")}</div></div>` : "";
    return `<div class="hinweis">Alle Termine stehen auch im Kalender <code>calendar.pebs_versicherungen_fristen</code>. Kündigungsfristen ohne bekannte Hauptfälligkeit sind aus dem Vertragsbeginn abgeleitet – im Vertrag „Angaben korrigieren“ lässt sich das Datum setzen.</div>${this._zeitleiste(f)}${rf}<div class="fristen">${zeilen}</div>`;
  }

  // ------------------------------------------------------------------ Tab: Steuern

  _tab_steuern() {
    const st = this._d.steuern; const fsa = st.freistellung || {}; const va = st.vorsorgeaufwand;
    const aufgaben = (st.aufgaben || []).map((a) => {
      const qs = [this._d.quellen?.[a.q]].filter(Boolean);
      const text = [`Wo: ${a.wo || "–"}`, `Wann: ${a.wann || "–"}`, `Warum: ${a.warum || "–"}`, a.betrag !== null && a.betrag !== undefined ? `Betrag: ${eur(a.betrag)}` : "",
        (a.positionen || []).length ? `Was genau:\n${a.positionen.map((p) => `• ${p}`).join("\n")}` : ""].filter(Boolean).join("\n");
      const wg = PebsWeitergeben.knoepfe(this, { id: `steuer:${a.was}`, titel: `Steuererklärung ${st.jahr || ""}: ${a.was}`.replace("  ", " "), aufgabe: a.was, text: [text, this._quellenZeilen(qs)].filter(Boolean).join("\n\n"), quelle: HERKUNFT, tags: ["Versicherungen", "Steuern"] });
      const frage = this._frageDetails({ art: "steuer", id: a.was }, "Frage an Claude");
      return `<div class="aufgabe${this._zielKlasse("steuer", a.was)}" data-eintrag="steuer:${esc(a.was)}"><b>${esc(a.was)}</b>
      <table class="fakten"><tr><th>Wo</th><td>${esc(a.wo)}</td></tr><tr><th>Wann</th><td>${esc(a.wann)}</td></tr><tr><th>Warum</th><td>${esc(a.warum)}</td></tr>${a.betrag !== null && a.betrag !== undefined ? `<tr><th>Betrag</th><td>${eur(a.betrag)}</td></tr>` : ""}${(a.positionen || []).length ? `<tr><th>Was genau</th><td>${a.positionen.map(esc).join("<br>")}</td></tr>` : ""}</table>
      ${this._quellen(qs)}${wg}${this._auftraegeHtml({ art: "steuer", id: a.was })}${frage ? `<div class="knoepfe klein eintrag-knoepfe">${frage}</div>` : ""}</div>`;
    }).join("");
    const vaZeilen = (va.positionen || []).map((p) => `<tr><td>${esc(p.name)}</td><td>${esc(p.abziehbar)}</td><td class="zahl">${p.betrag !== null && p.betrag !== undefined ? eur(p.betrag) : p.gesamt ? `<small>Anteil von ${eur(p.gesamt)}</small>` : "–"}</td><td><small>${esc(p.wo)}<br>${esc(p.warum)}</small></td></tr>`).join("");
    const fs = this._d.freistellung || {};
    const ampel = FSA_STATUS[fs.bewertung] || FSA_STATUS.ok;
    const kurz = (fs.inhaber || []).map((i) => `<li><b>${esc(i.name)}</b>: ${eur0(i.summe)} von ${eur0(i.grenze)} verteilt · ${esc(i.bewertung_text || "")}</li>`).join("");
    return `<div class="hinweis">${esc(st.hinweis)}</div>
      <h3>Freistellungsaufträge ${st.jahr}</h3>
      <div class="fsa-kurz"><span class="fsa-ampel" style="--f:${ampel.farbe}"><ha-icon icon="${ampel.icon}"></ha-icon>${esc(ampel.text)}</span>
        <ul class="klein">${kurz || `<li>${eur0(fsa.summe)} von ${eur0(fsa.grenze)} verteilt</li>`}</ul>
        <button class="knopf" data-aktion="reiter-hier" data-reiter="freistellung"><ha-icon icon="mdi:cash-check"></ha-icon><span>Freistellungsaufträge zeigen</span></button></div>
      <h3>Was gehört in die Steuererklärung – wo, wann, warum${this._cz(this._rfZ.tab.steuern)}</h3>${this._d.rueckfragen ? `<div class="rf-kopf"><div class="rf-titel"><ha-icon icon="mdi:robot-outline"></ha-icon><b>Rückfragen an Claude</b>${this._cz(this._czIds("thema:steuern"))}</div><div class="klein">Zu einer Aufgabe: darunter („Frage an Claude“) – Claude bekommt die Aufgabe mit Betrag und Positionen, die übrigen Aufgaben und die Verträge dazu. Zu allem für die Steuererklärung zusammen: hier.</div>${this._auftraegeHtml({ art: "thema", id: "steuern" })}<div class="knoepfe klein">${this._frageDetails({ art: "thema", id: "steuern" }, "Frage an Claude zur Steuererklärung")}</div></div>` : ""}${aufgaben}
      <h3>Versicherungsbeiträge: absetzbar?</h3><div class="unter">${esc(va.hinweis)}</div>
      <table class="liste-tab"><thead><tr><th>Vertrag</th><th>absetzbar</th><th>Betrag</th><th>Wo / warum</th></tr></thead><tbody>${vaZeilen}</tbody></table>
      <h3>Steuer-Fristen</h3><ul class="klein">${(st.fristen || []).map((f) => `<li>${datum(f.datum)} – ${esc(f.titel)}${tageBis(f.datum) < 0 ? " <small>(vorbei)</small>" : ""}</li>`).join("")}</ul>`;
  }

  // ------------------------------------------------------------------ Tab: Freistellungsaufträge

  _fsaBefunde() { return (this._d?.pruefung?.befunde || []).filter((b) => FSA_REGEL.test(b.regel || "")); }

  _fsaAmpel(status, text) {
    const a = FSA_STATUS[status] || FSA_STATUS.info;
    return `<span class="fsa-ampel" style="--f:${a.farbe}"><ha-icon icon="${a.icon}"></ha-icon>${esc(text || a.text)}</span>`;
  }

  _fsaFuer(i) { return i.id === "paar" || i.id === "haushalt" ? "gemeinsam" : i.id; }

  _jahreWerte(werte, jahre) {
    const teile = jahre.filter((j) => (werte || {})[j] > 0.004).map((j) => `${j}: ${eur(werte[j])}`);
    return teile.length ? teile.join(" · ") : "–";
  }

  _tab_freistellung() {
    const fs = this._d.freistellung;
    if (!fs) return '<div class="leer">Die Auswertung fehlt noch – bitte gleich noch einmal öffnen.</div>';
    const j = fs.jahr;
    const offen = (fs.pruefungen || []).filter((p) => ["handeln", "pruefen"].includes(p.status)).length;
    const q = fs.quelle || {};
    const quelle = q.art === "finanzguru" ? `Finanzguru-Export${q.datei ? ` ${esc(q.datei)}` : ""}` : q.art === "kontoauszuege" ? "peBs Kontoauszüge" : "";
    const kopf = `<div class="fsa-kopf">${this._fsaAmpel(fs.bewertung, fs.bewertung === "ok" ? "Alles passt" : `${offen} ${offen === 1 ? "Punkt" : "Punkte"} zu prüfen`)}
      <div class="klein">Sparer-Pauschbetrag ${j}: ${fs.veranlagung === "zusammen" ? "Ehepaar gemeinsam 2.000 €, Kinder je 1.000 €" : "je Person 1.000 €"}.${quelle ? ` Kapitalerträge aus ${quelle}${q.stand ? `, Stand ${datum(q.stand)}` : ""} (${q.posten || 0} Buchungen).` : q.laedt ? " Die Kontodaten werden gerade gelesen – die Zahlen kommen in ein paar Minuten." : " Noch keine Kontodaten."}</div></div>`;
    const kacheln = `<div class="fsa-toepfe">${(fs.inhaber || []).map((i) => this._fsaTopfKachel(i, j)).join("")}</div>`;
    return `${kopf}${kacheln}
      ${this._fsaPruefung(fs)}
      ${(fs.inhaber || []).map((i) => this._fsaInhaber(i, fs)).join("")}
      ${this._fsaDiagramme(fs)}
      ${this._fsaZukunft(fs)}
      ${this._fsaAlternativen(fs)}
      ${this._fsaWissen(fs)}
      ${this._fsaEinstellungen(fs)}
      ${this._d.rueckfragen ? `<h3>Rückfragen an Claude${this._cz(this._czIds("thema:freistellung"))}</h3>${this._auftraegeHtml({ art: "thema", id: "freistellung" })}<div class="knoepfe klein">${this._frageDetails({ art: "thema", id: "freistellung" }, "Frage an Claude zu Freistellungsaufträgen")}</div>` : ""}`;
  }

  _fsaTopfKachel(i, j) {
    const g = i.grenze || 1;
    const breite = (x) => `${Math.max(0, Math.min(100, (x / g) * 100))}%`;
    const brutto = (i.brutto || {})[j] || 0;
    const steuer = (i.steuer || {})[j] || 0;
    const k = `fsa:${i.id}`;
    return `<div class="fsa-topf">
      <div class="fsa-topf-kopf"><b>${esc(i.name)}</b>${this._fsaAmpel(i.bewertung, i.bewertung_text)}</div>
      <div class="klein">${i.art === "gemeinsam" ? "gemeinsamer Pauschbetrag" : "eigener Pauschbetrag"} ${eur0(i.grenze)}</div>
      <div class="fsa-balken" title="Aufträge"><i style="width:${breite(i.summe)};background:${this._farben[0]}"></i></div>
      <div class="fsa-zeile"><span>Aufträge</span><b>${eur0(i.summe)}</b></div>
      ${this._fsaKachelAuftraege(i, k)}
      <div class="fsa-balken" title="Erträge ${j}"><i style="width:${breite(brutto)};background:${this._farben[5]}"></i>${i.erwartet_jahr > brutto ? `<i class="erwartet" style="width:${breite(i.erwartet_jahr - brutto)};background:${this._farben[5]}"></i>` : ""}</div>
      <div class="fsa-zeile"><span>Erträge ${j}${i.erwartet_jahr > brutto + 0.005 ? ` <small>(erwartet ${eur(i.erwartet_jahr)})</small>` : ""}</span><b>${eur(brutto)}</b></div>
      <div class="fsa-zeile"><span>Steuer einbehalten ${j}</span><b class="${steuer > 0 ? "rot" : ""}">${eur(steuer)}</b></div>
      <div class="fsa-zeile"><span>erwartet (12 Monate)</span><b>${eur(i.erwartet)}</b></div>
      ${this._fsaKachelZahlen(i, j, k)}
      ${this._fsaKachelPlan(i, j, k)}
    </div>`;
  }

  /* Kachel aufgeklappt: wie sich die Summe der Aufträge auf die Banken verteilt – und wo keiner eingetragen ist */
  _fsaKachelAuftraege(i, k) {
    const banken = i.banken || [];
    const eingetragen = banken.flatMap((b) => (b.auftraege || []).map((a) => ({ a, b })));
    const ohne = banken.filter((b) => !b.auftrag && ["ohne_auftrag", "steuer_ohne_auftrag"].includes(b.status));
    const grund = { ohne_auftrag: "nichts eingetragen – Erträge kommen ohne Steuer an, vermutlich liegt dort einer", steuer_ohne_auftrag: "kein Auftrag – dort wird Steuer einbehalten" };
    const zeilen = eingetragen.map(({ a, b }) => `<tr><td>${esc(a.bank || b.bank_name)}${a.seit ? `<small>gültig seit ${datum(a.seit)}</small>` : ""}</td><td class="zahl">${eur0(a.betrag)}</td></tr>`).join("")
      + ohne.map((b) => `<tr class="gedaempft"><td>${esc(b.bank_name)}<small>${grund[b.status]}</small></td><td class="zahl">–</td></tr>`).join("");
    const titel = eingetragen.length ? `${eur0(i.summe)} – so verteilt (${eingetragen.length} ${eingetragen.length === 1 ? "Bank" : "Banken"})` : "Aufträge je Bank";
    return `<details class="fsa-auf" ${this._auf(`${k}:auftraege`)}><summary>${titel}</summary>
      ${zeilen ? `<div class="fsa-scroll"><table class="fsa-mini"><tbody>${zeilen}
        <tr class="fsa-summe"><td>Summe eingetragen</td><td class="zahl">${eur0(i.summe)}</td></tr>
        <tr><td>noch frei</td><td class="zahl ${i.frei < 0 ? "rot" : ""}">${eur0(i.frei)}</td></tr></tbody></table></div>` : '<div class="klein">Noch keine Aufträge eingetragen und keine Erträge bekannt.</div>'}
      <div class="klein gedaempft">Hier steht, was in der Karte eingetragen ist – die Banken melden ihre Aufträge nicht. Welche wirklich gelten, zeigt das Online-Banking jeder Bank (meist „Service“ oder „Steuern“ → „Freistellungsauftrag“); eine Gesamtliste gibt es nirgends.</div>
    </details>`;
  }

  /* Kachel aufgeklappt: Erträge, einbehaltene Steuer und Erwartung je Bank und Konto – die Summen ergeben die Zeilen
     der Kachel; darunter die Buchungen des Jahres */
  _fsaKachelZahlen(i, j, k) {
    const banken = (i.banken || []).filter((b) => Object.keys(b.brutto || {}).length || Object.keys(b.steuer || {}).length || b.erwartet || b.auftrag || (b.vertraege || []).length);
    if (!banken.length) return "";
    const w = (x) => (x > 0.004 ? eur(x) : "–");
    const zeilen = banken.map((b) => {
      const st = (b.steuer || {})[j] || 0;
      const konten = (b.konten || []).filter((kt) => (kt.brutto || {})[j] || (kt.steuer || {})[j] || (kt.brutto || {})[j - 1] || (kt.steuer || {})[j - 1]);
      const kz = konten.map((kt) => `<tr class="konto"><td>${esc(kt.konto)}${kt.leer ? " <small>(leer)</small>" : ""}</td><td class="zahl">${w((kt.brutto || {})[j] || 0)}</td><td class="zahl ${((kt.steuer || {})[j] || 0) > 0 ? "rot" : ""}">${w((kt.steuer || {})[j] || 0)}</td><td></td></tr>`).join("");
      const vz = konten.length ? "" : (b.vertraege || []).map((v) => `<tr class="konto"><td>${esc(v.name || "Vertrag")}<small>${v.erwartet !== null && v.erwartet !== undefined ? `etwa ${eur(v.erwartet)} Zinsen im Jahr` : v.guthaben !== null && v.guthaben !== undefined ? `Guthaben ${eur(v.guthaben)}, Zins nicht eingetragen` : "Guthaben und Zins nicht eingetragen"}</small></td><td></td><td></td><td></td></tr>`).join("");
      return `<tr class="bank"><td>${esc(b.bank_name)}</td><td class="zahl">${w((b.brutto || {})[j] || 0)}</td><td class="zahl ${st > 0 ? "rot" : ""}">${w(st)}</td><td class="zahl">${eur(b.erwartet)}</td></tr>${kz}${vz}`;
    }).join("");
    const art = { zins: "Zinsen", dividende: "Dividende", ausschuettung: "Ausschüttung", steuer: "Steuer", vorabpauschale: "Vorabpauschale", erstattung: "Erstattung" };
    const buchungen = (i.banken || []).flatMap((b) => (b.posten || []).filter((p) => String(p.datum).startsWith(String(j))))
      .sort((a, b) => String(b.datum).localeCompare(String(a.datum)))
      .map((p) => `<li>${datum(p.datum)} · ${esc(p.konto)} · ${esc(art[p.art] || p.art)}${p.brutto ? ` <b>${eur(p.brutto * (p.anteil ?? 1))}</b>` : ""}${p.steuer ? ` <span class="rot">Steuer ${eur(p.steuer * (p.anteil ?? 1))}</span>` : ""}</li>`).join("");
    const vj = `${j - 1}: Erträge ${eur((i.brutto || {})[j - 1] || 0)} · Steuer ${eur((i.steuer || {})[j - 1] || 0)}`;
    return `<details class="fsa-auf" ${this._auf(`${k}:zahlen`)}><summary>Erträge und Steuer je Bank</summary>
      <div class="fsa-scroll"><table class="fsa-mini"><thead><tr><th>Bank / Konto</th><th class="zahl">Erträge ${j}</th><th class="zahl">Steuer ${j}</th><th class="zahl">erwartet</th></tr></thead><tbody>${zeilen}
        <tr class="fsa-summe"><td>Summe</td><td class="zahl">${eur((i.brutto || {})[j] || 0)}</td><td class="zahl ${((i.steuer || {})[j] || 0) > 0 ? "rot" : ""}">${eur((i.steuer || {})[j] || 0)}</td><td class="zahl">${eur(i.erwartet)}</td></tr></tbody></table></div>
      <div class="klein gedaempft">Vorjahr ${vj}. „erwartet“ = nächste 12 Monate: die Erträge der letzten 12 Monate ohne Zinsen leerer Konten, bei Verträgen Guthaben × Zins.</div>
      ${buchungen ? `<details class="fsa-auf innen" ${this._auf(`${k}:buchungen`)}><summary>Buchungen ${j}</summary><ul class="fsa-buchungen">${buchungen}</ul></details>` : ""}
    </details>`;
  }

  /* Kachel: „So verteilen“ – Schritt für Schritt, welche Bank welchen Auftrag bekommt, dazu was sich an Steuer aus
     früheren Jahren zurückholen lässt. Aufgeklappt, sobald etwas zu tun ist (bis man es zuklappt). */
  _fsaKachelPlan(i, j, k) {
    const s = i.schritte || [];
    if (!s.length) return "";
    const tun = s.filter((x) => x.art !== "passt");
    const zurueck = (i.erstattung || []).filter((e) => e.jahr < j && e.betrag > 0);
    const zurueckSumme = zurueck.reduce((a, e) => a + e.betrag, 0);
    const zurueckHtml = zurueck.length ? `<div class="fsa-zurueck"><b>Steuer zurückholen: ${eur(zurueckSumme)}</b>${zurueckSumme < 5 ? " <small>– bei so kleinen Beträgen lohnt das kaum</small>" : ""}<ul class="klein">${zurueck.map((e) => `<li>${e.jahr}: ${eur(e.betrag)} – ${esc(e.wie)}${e.frist ? ` <b>bis ${datum(e.frist)}</b>` : ""}</li>`).join("")}</ul></div>` : "";
    const icon = { nachsehen: "mdi:magnify", neu: "mdi:file-sign", erhoehen: "mdi:arrow-up-bold-circle-outline", senken: "mdi:arrow-down-bold-circle-outline", pruefen: "mdi:help-circle-outline", passt: "mdi:check-circle-outline" };
    const ziel = (x) => (x.art === "nachsehen" ? "" : x.art === "passt" ? `<span class="fsa-ziel">${eur0(x.ziel)}</span>` : `<span class="fsa-ziel">${x.jetzt ? `${eur0(x.jetzt)} → ` : ""}${eur0(x.ziel)}</span>`);
    const liste = s.map((x) => `<li class="${x.art}${x.dringend ? " dringend" : ""}"><ha-icon icon="${icon[x.art] || "mdi:circle-small"}"></ha-icon><div><div class="fsa-schritt-kopf"><b>${esc(x.bank)}</b>${ziel(x)}</div><div>${esc(x.text)}</div></div></li>`).join("");
    const titel = (tun.length ? `So verteilen – ${tun.length} ${tun.length === 1 ? "Schritt" : "Schritte"}` : "So verteilen – passt alles") + (zurueck.length ? " · Steuer zurückholen" : "");
    return `<details class="fsa-auf fsa-plan" ${this._auf(`${k}:plan`, tun.length > 0)}><summary>${titel}</summary>
      <ol class="fsa-schritte">${liste}</ol>
      <div class="klein"><b>${esc(i.plan_text || "")}</b></div>
      <div class="klein">${esc(i.wer || "")} Alle Aufträge zusammen dürfen höchstens ${eur0(i.grenze)} sein; jeder Topf ist getrennt – zwischen Eltern und Kindern lässt sich nichts verschieben.</div>
      ${zurueckHtml}
      <a class="klein" data-aktion="zu-fsa-inhaber" data-id="${esc(i.id)}">Einzelheiten und Eintragen bei den Banken weiter unten</a>
    </details>`;
  }

  _fsaPruefung(fs) {
    const befunde = this._fsaBefunde();
    const offen = befunde.filter((b) => b.offen);
    const spaeter = befunde.filter((b) => !b.offen && b.antwort?.status === "spaeter");
    const beantwortet = befunde.filter((b) => !b.offen && b.antwort?.status !== "spaeter");
    const mitBefund = new Set(befunde.map((b) => b.id));
    const punkte = (fs.pruefungen || []).filter((p) => !p.befund || !mitBefund.has(p.befund));
    const zeile = (p) => `<div class="fsa-punkt ${p.status}"><ha-icon icon="${(FSA_STATUS[p.status] || FSA_STATUS.info).icon}" style="color:${(FSA_STATUS[p.status] || FSA_STATUS.info).farbe}"></ha-icon><div><b>${esc(p.titel)}</b><div>${esc(p.text)}</div>${p.tipp ? `<div class="tipp klein"><ha-icon icon="mdi:lightbulb-outline"></ha-icon> ${esc(p.tipp)}</div>` : ""}`
      + `${PebsWeitergeben.knoepfe(this, { id: `fsa:${p.id || p.titel}`, titel: `Freistellungsaufträge ${fs.jahr} – ${(FSA_STATUS[p.status] || FSA_STATUS.info).text}: ${p.titel}`, aufgabe: p.titel, text: [p.text, p.tipp ? `Tipp: ${p.tipp}` : ""].filter(Boolean).join("\n\n"), quelle: HERKUNFT, tags: ["Versicherungen", "Steuern"] })}</div></div>`;
    const wichtig = punkte.filter((p) => p.status === "handeln" || p.status === "pruefen");
    const hinweise = punkte.filter((p) => p.status === "info");
    const gut = punkte.filter((p) => p.status === "ok");
    const nichts = !offen.length && !wichtig.length;
    return `<h3>Passt noch alles?</h3>
      ${nichts ? '<div class="fsa-punkt ok"><ha-icon icon="mdi:check-circle-outline" style="color:#0aac23"></ha-icon><div><b>Nichts zu tun</b><div>Keine einbehaltene Steuer und keine offenen Punkte bei den Freistellungsaufträgen.</div></div></div>' : ""}
      ${offen.map((b) => this._befund(b)).join("")}
      ${wichtig.map(zeile).join("")}
      ${hinweise.length ? `<details class="fsa-gut"><summary>Weitere Hinweise (${hinweise.length})</summary>${hinweise.map(zeile).join("")}</details>` : ""}
      ${gut.length ? `<details class="fsa-gut"><summary>Was passt (${gut.length})</summary>${gut.map(zeile).join("")}</details>` : ""}
      ${this._hBereichHtml("fsa-spaeter", "Zurückgestellt", spaeter, "mdi:alarm-snooze")}${this._hBereichHtml("fsa-erledigt", "Erledigt", beantwortet, "mdi:check-all")}`;
  }

  _fsaInhaber(i, fs) {
    const j = fs.jahr;
    const jahre = [j - 1, j];
    const banken = (i.banken || []).map((b) => this._fsaBank(b, i, j, jahre)).join("");
    const vorschlag = (i.banken || []).filter((b) => b.vorschlag || b.auftrag);
    // Banken zum Nachsehen: dort liegt vermutlich ein Auftrag – den echten Betrag einträgt man selbst, nicht „übernehmen“
    const aenderung = vorschlag.some((b) => b.schritt !== "nachsehen" && Math.abs((b.vorschlag || 0) - (b.auftrag || 0)) >= 1);
    const vorschlagText = vorschlag.map((b) => `${esc(b.bank_name)} ${b.schritt === "nachsehen" ? `<small>nachsehen, mind.</small> ${eur0(b.vorschlag)}` : eur0(b.vorschlag)}${b.reserve ? " <small>(inkl. Reserve)</small>" : ""}`).join(" · ");
    const erstattung = (i.erstattung || []).map((e) => `<li>${e.jahr}: ${eur(e.betrag)} – ${esc(e.wie)}${e.frist && !String(e.wie).includes(datum(e.frist)) ? ` <small>(bis ${datum(e.frist)})</small>` : ""}</li>`).join("");
    const bankListe = [...new Set([...(fs.inhaber || []).flatMap((x) => (x.banken || []).map((b) => b.bank_name))])];
    return `<section class="fsa-inhaber" data-fsa-inhaber="${esc(i.id)}"><h3>${esc(i.name)} <small>${i.art === "gemeinsam" ? "gemeinsam" : "eigener Pauschbetrag"} · ${eur0(i.grenze)}</small> ${this._fsaAmpel(i.bewertung, i.bewertung_text)}</h3>
      ${banken || '<div class="leer klein">Keine Banken mit Erträgen oder Aufträgen bekannt.</div>'}
      ${vorschlag.length ? `<div class="fsa-vorschlag"><div><b>Vorschlag:</b> ${vorschlagText} = ${eur0(i.vorschlag_summe)}${i.ueber_grenze ? ' <span class="rot">– die erwarteten Erträge liegen über dem Pauschbetrag</span>' : ""}</div>
        <div class="klein">${esc(i.plan_text || "")}</div>
        <div class="klein">Je Bank die erwarteten Erträge plus 25 % Puffer (aufgerundet auf 50 €). Bestehende Aufträge bleiben, solange der Pauschbetrag reicht; ${i.reserve_bei ? "der Rest als Reserve zu der Bank, bei der ohnehin ein Auftrag geändert wird." : (i.nachsehen || []).length ? "der Rest wird erst verteilt, wenn der fehlende Auftrag eingetragen ist." : "was frei bleibt, darf frei bleiben."} Aufträge lassen sich jederzeit ändern.</div>
        ${aenderung ? `<button class="knopf flach" data-aktion="fsa-vorschlag" data-inhaber="${esc(i.id)}" title="Erst übernehmen, wenn die Aufträge bei den Banken so erteilt sind"><ha-icon icon="mdi:check-all"></ha-icon><span>Bei den Banken so erteilt – übernehmen</span></button>` : '<div class="klein gruen">Die eingetragenen Aufträge entsprechen dem Vorschlag.</div>'}</div>` : ""}
      ${erstattung ? `<div class="fsa-erstattung"><b>Steuer zurückholen</b><ul class="klein">${erstattung}</ul></div>` : ""}
      <details class="neu"><summary><ha-icon icon="mdi:plus"></ha-icon> Auftrag für ${esc(i.name)} eintragen</summary>
        <form data-form="fsa" class="formular reihe"><label>Bank<input name="bank" list="fsa-banken-${esc(i.id)}" placeholder="z. B. Musterbank"></label><label>Betrag (€)<input name="betrag" inputmode="decimal"></label><label>gültig seit<input name="seit" type="date"></label><input type="hidden" name="fuer" value="${esc(this._fsaFuer(i))}"><button class="knopf" type="submit">Eintragen</button></form>
        <datalist id="fsa-banken-${esc(i.id)}">${bankListe.map((b) => `<option value="${esc(b)}">`).join("")}</datalist>
        <div class="klein">Den Betrag zeigt das Online-Banking bzw. die App der Bank (meist unter „Service“ oder „Steuern“ → „Freistellungsauftrag“) oder das Bestätigungsschreiben der Bank. Die Jahressteuerbescheinigung nennt nur, wie viel davon genutzt wurde.</div></details>
    </section>`;
  }

  _fsaBank(b, i, j, jahre) {
    const st = FSA_STATUS[b.status === "ok" ? "ok" : b.status.startsWith("steuer_") ? (Math.max((b.steuer || {})[j] || 0, (b.steuer || {})[j - 1] || 0) >= 5 ? "handeln" : "pruefen") : b.status === "ohne_auftrag" || b.status === "fast_voll" ? "pruefen" : "info"];
    const a = (b.auftraege || [])[0];
    const konten = (b.konten || []).map((k) => `${esc(k.konto)}${k.leer ? " <small>(leer)</small>" : ""}`).join(" · ");
    const posten = (b.posten || []).map((p) => `<tr><td>${datum(p.datum)}</td><td>${esc(p.konto)}</td><td>${esc({ zins: "Zinsen", dividende: "Dividende", ausschuettung: "Ausschüttung", steuer: "Steuer", vorabpauschale: "Vorabpauschale", erstattung: "Erstattung" }[p.art] || p.art)}</td><td class="zahl">${p.brutto ? eur(p.brutto * (p.anteil ?? 1)) : ""}</td><td class="zahl">${p.steuer ? eur(p.steuer * (p.anteil ?? 1)) : ""}</td><td><small>${esc(p.text || "")}</small></td></tr>`).join("");
    const manuell = Object.entries(b.manuell || {}).map(([jahr, m]) => `<li>${jahr}: ${eur(m.betrag)}${m.steuer !== null && m.steuer !== undefined ? `, Steuer ${eur(m.steuer)}` : ""} <button class="knopf flach" data-aktion="ertrag-loeschen" data-bank="${esc(m.bank || b.bank_name)}" data-jahr="${jahr}" data-fuer="${esc(m.fuer || "")}">entfernen</button></li>`).join("");
    return `<div class="fsa-bank" style="--f:${st.farbe}">
      <div class="fsa-bank-kopf"><ha-icon icon="${st.icon}" style="color:${st.farbe}"></ha-icon><b>${esc(b.bank_name)}</b><span class="fsa-auftrag">${b.auftrag ? `Auftrag ${eur0(b.auftrag)}${b.seit ? ` <small>seit ${datum(b.seit)}</small>` : ""}` : "<small>kein Auftrag eingetragen</small>"}</span></div>
      <div class="fsa-zahlen klein"><span>Erträge: ${this._jahreWerte(b.brutto, jahre)}</span><span>Steuer einbehalten: <span class="${Object.values(b.steuer || {}).some((x) => x > 0) ? "rot" : ""}">${this._jahreWerte(b.steuer, jahre)}</span></span><span>erwartet: ${eur(b.erwartet)} <small>(${esc(b.erwartet_grund || "")})</small></span></div>
      <div class="fsa-text">${esc(b.text || "")}</div>
      <div class="fsa-aktion klein"><b>Vorschlag:</b> ${esc(b.aktion || "")}${b.reserve && !String(b.aktion || "").includes("Reserve") ? " <small>(inkl. Reserve)</small>" : ""}</div>
      ${konten ? `<div class="klein">Konten: ${konten}</div>` : ""}
      ${(b.vertraege || []).length ? `<div class="klein">Verträge: ${b.vertraege.map((v) => `<a data-aktion="zu-vertrag" data-id="${esc(v.vertrag)}">${esc(v.name || v.vertrag)}</a>`).join(", ")}</div>` : ""}
      ${manuell ? `<div class="klein">Von Hand eingetragen:<ul class="klein">${manuell}</ul></div>` : ""}
      <details class="bearbeiten"><summary><ha-icon icon="mdi:pencil-outline"></ha-icon> ${a ? "Auftrag ändern" : "Auftrag eintragen"}${posten ? " · Buchungen" : ""}</summary>
        <form data-form="fsa" class="formular reihe"><label>Bank<input name="bank" value="${esc(a?.bank || b.bank_name)}"></label><label>Betrag (€)<input name="betrag" inputmode="decimal" value="${a ? esc(a.betrag) : ""}" placeholder="${esc(b.vorschlag || "")}"></label><label>gültig seit<input name="seit" type="date" value="${esc(a?.seit || "")}"></label><input type="hidden" name="fuer" value="${esc(a?.fuer || this._fsaFuer(i))}"><input type="hidden" name="schluessel" value="${esc(a?.schluessel || "")}"><button class="knopf" type="submit">Speichern</button>${a ? `<button class="knopf flach rot" type="button" data-aktion="fsa-loeschen" data-bank="${esc(a.bank)}" data-schluessel="${esc(a.schluessel)}">Entfernen</button>` : ""}</form>
        ${posten ? `<table class="liste-tab"><thead><tr><th>Datum</th><th>Konto</th><th>Art</th><th>Ertrag</th><th>Steuer</th><th>Text</th></tr></thead><tbody>${posten}</tbody></table>` : ""}
      </details>
    </div>`;
  }

  async _fsaVorschlag(el) {
    const i = (this._d.freistellung?.inhaber || []).find((x) => x.id === el.dataset.inhaber);
    if (!i) return;
    const aenderungen = (i.banken || []).filter((b) => b.schritt !== "nachsehen" && (b.vorschlag || b.auftrag) && Math.abs((b.vorschlag || 0) - (b.auftrag || 0)) >= 1);
    if (!aenderungen.length) return;
    const liste = aenderungen.map((b) => `• ${b.bank_name}: ${eur0(b.vorschlag)}`).join("\n");
    if (!confirm(`Sind die Aufträge für ${i.name} bei den Banken so erteilt?\n\n${liste}\n\nDann trage ich sie hier so ein.`)) return;
    el.disabled = true;
    for (const [n, b] of aenderungen.entries()) {
      const a = (b.auftraege || [])[0];
      const daten = { bank: a?.bank || b.bank_name, betrag: b.vorschlag || 0, fuer: a?.fuer || this._fsaFuer(i) };
      if (a?.schluessel) daten.schluessel = a.schluessel;
      if (!(await this._dienst("freistellung_speichern", daten, n === aenderungen.length - 1))) return;
    }
    this._meldung("Übernommen.");
  }

  _fsaDiagramme(fs) {
    const inhaber = (fs.inhaber || []).filter((i) => Object.values(i.brutto || {}).some((x) => x > 0) || Object.values(i.steuer || {}).some((x) => x > 0));
    if (!inhaber.length) return "";
    const jahre = fs.jahre || [];
    const reihen = inhaber.map((i, n) => ({ name: i.name, farbe: this._farben[n % 8], werte: jahre.map((j) => (i.brutto || {})[j] || 0) }));
    const steuer = inhaber.map((i, n) => ({ name: i.name, farbe: this._farben[n % 8], werte: jahre.map((j) => (i.steuer || {})[j] || 0) }));
    const kurz = (v) => (v >= 100 ? eur0(v) : eur(v));
    const tip = (i) => `<br><small>${inhaber.map((x) => `${esc(x.name)}: Steuer ${eur((x.steuer || {})[jahre[i]] || 0)}`).join("<br>")}</small>`;
    const zeigeSteuer = steuer.some((r) => r.werte.some((x) => x > 0));
    return `<h3>Kapitalerträge je Jahr</h3><div class="unter">Zinsen, Dividenden und Ausschüttungen (brutto) laut Konto bzw. eigener Angabe – der Pauschbetrag liegt bei ${(fs.inhaber || []).map((i) => `${esc(i.name)} ${eur0(i.grenze)}`).join(", ")}.</div>
      ${this._saeulen({ labels: jahre.map(String), reihen, kurz, tipZusatz: tip, hoehe: 200 })}${this._legende(reihen.map((r) => [r.name, r.farbe]))}
      ${zeigeSteuer ? `<h4>Einbehaltene Steuer je Jahr</h4>${this._saeulen({ labels: jahre.map(String), reihen: steuer, kurz, hoehe: 160 })}` : ""}
      ${this._tabelle(["Jahr", ...inhaber.flatMap((i) => [`${i.name} Erträge`, `${i.name} Steuer`])], jahre.map((j) => [j, ...inhaber.flatMap((i) => [eur((i.brutto || {})[j] || 0), eur((i.steuer || {})[j] || 0)])]))}`;
  }

  _fsaZukunft(fs) {
    const z = fs.zukunft || [];
    if (!z.length) return "";
    const marke = (x) => (x.fsa === true ? '<span class="chip st-unklar">Auftrag nötig</span>' : x.fsa === "pruefen" ? '<span class="chip st-unklar">prüfen</span>' : '<span class="chip st-aktiv">kein Auftrag nötig</span>');
    return `<h3>Was künftig kommt</h3><div class="fristen">${z.map((x) => `<div class="frist-zeile"><div class="f-datum">${x.datum ? datum(x.datum) : "–"}${x.datum ? `<small>${tageBis(x.datum) >= 0 ? `in ${Math.round(tageBis(x.datum) / 30.4)} Monaten` : "vorbei"}</small>` : ""}</div><div><b>${esc(x.titel)}</b> ${marke(x)}<div class="klein">${esc(x.text || "")}</div>${x.tipp ? `<div class="klein">${esc(x.tipp)}</div>` : ""}${x.vertrag && x.vertrag !== "krypto" ? `<a class="klein" data-aktion="zu-vertrag" data-id="${esc(x.vertrag)}">zum Vertrag</a>` : x.vertrag === "krypto" ? '<a class="klein" data-aktion="reiter-hier" data-reiter="vermoegen">zu Vermögen &amp; Krypto</a>' : ""}</div></div>`).join("")}</div>`;
  }

  _fsaAlternativen(fs) {
    const alle = fs.alternativen || [];
    if (!alle.length) return "";
    const karte = (a) => {
      const qs = (a.q || []).map((k) => this._d.quellen?.[k]).filter(Boolean);
      const wg = PebsWeitergeben.knoepfe(this, { id: `fsa-alternative:${a.id || a.titel}`, titel: `Freistellungsaufträge – Möglichkeit: ${a.titel}`, aufgabe: a.titel, text: [a.betrifft ? "Betrifft euch." : "", a.warum, a.text, this._quellenZeilen(qs)].filter(Boolean).join("\n\n"), quelle: HERKUNFT, tags: ["Versicherungen", "Steuern"] });
      return `<div class="wissen ${a.betrifft ? "betrifft" : ""}"><b>${esc(a.titel)}</b>${a.betrifft ? ' <span class="chip st-aktiv">betrifft euch</span>' : ""}${a.warum ? `<div class="klein">${esc(a.warum)}</div>` : ""}<p>${esc(a.text)}</p>${this._quellen(qs)}${wg}</div>`;
    };
    const ja = alle.filter((a) => a.betrifft);
    const nein = alle.filter((a) => !a.betrifft);
    return `<h3>Alternativen und Möglichkeiten</h3><div class="unter">Sachlich, mit Quellen – keine Steuerberatung.</div>
      <div class="wissen-liste">${ja.map(karte).join("")}</div>
      ${nein.length ? `<details><summary>Weitere Möglichkeiten (${nein.length})</summary><div class="wissen-liste">${nein.map(karte).join("")}</div></details>` : ""}`;
  }

  _fsaWissen(fs) {
    const w = fs.wissen || [];
    if (!w.length) return "";
    return `<details class="fsa-wissen"><summary>Regeln und aktuelle Werte (Stand ${esc(String(fs.stand_wissen || "").replace(/^(\d{4})-(\d{2})$/, "$2/$1"))})</summary><div class="wissen-liste">${w.map((x) => `<div class="wissen"><b>${esc(x.titel)}</b><p>${esc(x.text)}</p>${this._quellen((x.q || []).map((k) => this._d.quellen?.[k]).filter(Boolean))}</div>`).join("")}</div></details>`;
  }

  _fsaEinstellungen(fs) {
    const rollen = { "": "automatisch", paar: "Ehepaar (gemeinsam)", eigen: "eigener Pauschbetrag", aus: "nicht berücksichtigen" };
    const eingabe = this._d.eingaben?.freistellung_rollen || {};
    const personen = (fs.personen || []).map((p) => {
      const gewaehlt = typeof eingabe[p.id] === "object" ? eingabe[p.id]?.rolle || "" : eingabe[p.id] || "";
      const jetzt = { paar: "Ehepaar", eigen: "eigener Pauschbetrag", aus: "nicht berücksichtigt" }[p.rolle] || p.rolle;
      return `<div class="fsa-person"><span><b>${esc(p.name || p.id)}</b><br><small>${esc(jetzt)}${p.auto && p.grund ? ` – ${esc(p.grund)}` : ""}</small></span><select data-pebs-az data-rolle="${esc(p.id)}">${Object.entries(rollen).map(([k, t]) => `<option value="${k}" ${k === gewaehlt ? "selected" : ""}>${esc(k ? t : `${t} (${jetzt})`)}</option>`).join("")}</select></div>`;
    }).join("");
    const inhaber = fs.inhaber || [];
    const banken = [...new Set(inhaber.flatMap((i) => (i.banken || []).map((b) => b.bank_name)))];
    const konten = (fs.konten || []).map((k) => [esc(k.konto), esc(k.bank), esc(k.inhaber || ""), eur(k.brutto_vorjahr), eur(k.brutto_jahr), eur(k.steuer_vorjahr), eur(k.steuer_jahr), k.kontostand !== null && k.kontostand !== undefined ? `${eur(k.kontostand)}${k.leer ? " (leer)" : ""}` : "–"]);
    return `<h3>Einstellungen und Daten</h3>
      <details><summary>Personen zuordnen (${(fs.personen || []).length})</summary><div class="klein">Ein Ehepaar teilt sich den Pauschbetrag, Kinder haben einen eigenen. Erkannt wird das an den Kontonamen; hier lässt es sich festlegen.</div><div class="fsa-personen">${personen || '<div class="leer klein">In der Integration sind keine Personen eingerichtet.</div>'}</div></details>
      <details><summary>Kapitalerträge von Hand eintragen (z. B. Jahressteuerbescheinigung)</summary>
        <form data-form="ertrag" class="formular reihe"><label>Für<select data-pebs-az name="fuer">${inhaber.map((i) => `<option value="${esc(this._fsaFuer(i))}">${esc(i.name)}</option>`).join("")}</select></label><label>Bank<input name="bank" list="fsa-banken-alle"></label><label>Jahr<input name="jahr" inputmode="numeric" value="${fs.jahr - 1}"></label><label>Erträge (€)<input name="betrag" inputmode="decimal"></label><label>Steuer einbehalten (€)<input name="steuer" inputmode="decimal"></label><button class="knopf" type="submit">Speichern</button></form>
        <datalist id="fsa-banken-alle">${banken.map((b) => `<option value="${esc(b)}">`).join("")}</datalist>
        <div class="klein">Gehen vor den Buchungen – für Banken, die Finanzguru nicht kennt, oder wenn die Jahressteuerbescheinigung anders rechnet.</div></details>
      ${konten.length ? `<details><summary>Konten mit Kapitalerträgen (${konten.length})</summary>${this._tabelleOffen(["Konto", "Bank", "Person", `Erträge ${fs.jahr - 1}`, `Erträge ${fs.jahr}`, `Steuer ${fs.jahr - 1}`, `Steuer ${fs.jahr}`, "Kontostand"], konten)}</details>` : ""}`;
  }

  _tabelleOffen(kopf, zeilen) {
    return `<table class="liste-tab"><thead><tr>${kopf.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>${zeilen.map((z) => `<tr>${z.map((x, i) => `<td class="${i > 2 ? "zahl" : ""}">${x}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  // ------------------------------------------------------------------ Tab: Vermögen & Krypto

  _tab_vermoegen() {
    const d = this._d; const vm = d.diagramme.vermoegen; const kr = d.krypto;
    const zeilen = (vm.posten || []).map((p, i) => ({ name: p.name, wert: p.netto, zusatz: p.darlehen || 0, farbe: this._katFarbe(p.kategorie || "vorsorge"), tip: `<b>${esc(p.name)}</b><br>${esc(p.art)}: ${eur(p.wert)}${p.darlehen ? `<br>abzüglich Policendarlehen ${eur(p.darlehen)}` : ""}<br>${p.stand ? `Stand ${datum(p.stand)}` : "aktuell"}`, i }));
    let s = `<h3>Vorsorge- und Sparvermögen: ${eur0(vm.summe)}</h3><div class="unter">Rückkaufswerte und Guthaben laut letztem Dokument (Stand in der Tabelle), Krypto zum aktuellen Kurs. Policendarlehen sind abgezogen (heller Teil).</div>
      ${zeilen.length ? this._balkenH(zeilen, { breiteName: 200 }) : '<div class="leer klein">Noch keine Werte gefunden.</div>'}
      ${this._tabelle(["Vertrag", "Art", "Wert", "Darlehen", "netto", "Stand"], (vm.posten || []).map((p) => [esc(p.name), esc(p.art), eur(p.wert), p.darlehen ? eur(p.darlehen) : "–", eur(p.netto), p.stand ? datum(p.stand) : "aktuell"]))}`;
    const verlaeufe = (vm.posten || []).filter((p) => (p.verlauf || []).length > 1);
    if (verlaeufe.length) s += `<h4>Entwicklung der Werte</h4>${this._linien({ reihen: verlaeufe.slice(0, 6).map((p, i) => ({ name: p.name, farbe: this._farben[i], punkte: p.verlauf.map(([dt, w]) => ({ datum: dt, wert: w, text: eur(w) })) })), einheit: " €", minY: 0, hoehe: 200 })}${this._legende(verlaeufe.slice(0, 6).map((p, i) => [p.name, this._farben[i]]))}`;
    if (kr) s += this._krypto(kr);
    return s;
  }

  _krypto(kr) {
    const W = this._w; const posten = (kr.posten || []).filter((p) => p.menge > 0);
    const lage = kr.steuer_verkauf_heute || {};
    let s = `<h3>${esc(kr.waehrung)} bei Coinbase</h3>
      <div class="kacheln">${this._kachel("Bestand", `${fmtZahl(kr.bestand, 8)} ${esc(kr.waehrung)}`, kr.kurs_eur ? `Kurs ${eur0(kr.kurs_eur)}` : "", "mdi:bitcoin")}
      ${this._kachel("Wert", eur(kr.wert_eur), `investiert ${eur(kr.kosten_bestand_eur)}`, "mdi:cash")}
      ${this._kachel("Gewinn/Verlust", `${kr.gewinn_eur >= 0 ? "+" : ""}${eur(kr.gewinn_eur)}`, `${fmtZahl(kr.gewinn_prozent ?? 0, 1)} %`, "mdi:chart-line")}
      ${this._kachel("Gebühren bisher", eur(kr.gebuehren_eur), `${fmtZahl(kr.gebuehren_prozent ?? 0, 2)} % der Käufe`, "mdi:cash-minus")}
      ${this._kachel("Steuerfrei verkaufbar", `${fmtZahl(kr.steuerfrei_menge, 8)} ${esc(kr.waehrung)}`, kr.naechste_steuerfrei ? `nächster Posten ab ${datum(kr.naechste_steuerfrei.datum)}` : "", "mdi:calendar-check")}</div>
      <div class="hinweis">${esc(lage.text || "")}${lage.text ? PebsWeitergeben.knoepfe(this, { id: `krypto:${kr.waehrung}`, titel: `${kr.waehrung}: Verkauf heute – steuerlich`, text: lage.text, quelle: HERKUNFT, tags: ["Versicherungen", "Steuern"] }) : ""}</div>`;
    if (posten.length) {
      const labels = posten.map((p) => datum(p.datum).slice(0, 6) + p.datum.slice(2, 4));
      // Kaufpreis und heutiger Wert nebeneinander (zwei schmale Säulen je Posten)
      const H = 220; const links = 56; const rechts = 8; const oben = 18; const unten = 26; const ih = H - oben - unten; const iw = W - links - rechts;
      const max = Math.max(...posten.map((p) => Math.max(p.kosten_rest_eur || 0, p.wert_eur || 0)), 1);
      const ax = this._achse(max); const band = iw / posten.length; const bw = Math.min(12, band * 0.32);
      const y = (v) => oben + ih - (v / ax.max) * ih;
      let svg = `<svg class="diagramm" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`;
      for (const t of ax.schritte) svg += `<line x1="${links}" x2="${W - rechts}" y1="${y(t)}" y2="${y(t)}" class="gitter"/><text x="${links - 6}" y="${y(t) + 4}" class="achse" text-anchor="end">${eur0(t)}</text>`;
      posten.forEach((p, i) => {
        const x = links + band * i + band / 2;
        const farbeWert = p.steuerfrei ? this._farben[5] : this._farben[1];
        svg += `<rect x="${x - bw - 1}" y="${y(p.kosten_rest_eur || 0)}" width="${bw}" height="${ih + oben - y(p.kosten_rest_eur || 0)}" rx="3" fill="${this._farben[0]}"/>`;
        svg += `<rect x="${x + 1}" y="${y(p.wert_eur || 0)}" width="${bw}" height="${ih + oben - y(p.wert_eur || 0)}" rx="3" fill="${farbeWert}"/>`;
        if (i % Math.ceil(posten.length / Math.max(1, Math.floor(iw / 52))) === 0) svg += `<text x="${x}" y="${H - 8}" class="achse" text-anchor="middle">${esc(labels[i])}</text>`;
        svg += `<rect x="${links + band * i}" y="${oben}" width="${band}" height="${ih}" fill="transparent" data-tip="${esc(`<b>Kauf ${datum(p.datum)}</b>${p.art !== "kauf" ? ` (${esc(p.art)})` : ""}<br>${fmtZahl(p.menge, 8)} ${esc(kr.waehrung)}<br>bezahlt: ${eur(p.kosten_rest_eur)}${p.gebuehr_eur ? ` (Gebühr ${eur(p.gebuehr_eur)})` : ""}<br>heute: ${eur(p.wert_eur)} (${p.gewinn_eur >= 0 ? "+" : ""}${eur(p.gewinn_eur)})<br>${p.steuerfrei ? "steuerfrei verkaufbar" : `steuerfrei ab ${datum(p.steuerfrei_ab)} (in ${p.tage_bis_steuerfrei} Tagen)`}`)}"/>`;
      });
      svg += `<line x1="${links}" x2="${W - rechts}" y1="${y(0)}" y2="${y(0)}" class="basis"/></svg>`;
      s += `<h4>Kaufposten: bezahlt und heutiger Wert</h4>${svg}${this._legende([["bezahlt", this._farben[0]], ["Wert, noch in der Haltefrist", this._farben[1]], ["Wert, steuerfrei", this._farben[5]]])}
        ${this._tabelle(["Kauf", "Menge", "bezahlt", "Gebühr", "heute", "steuerfrei ab", "Quelle", ""], posten.map((p) => [datum(p.datum), fmtZahl(p.menge, 8), eur(p.kosten_rest_eur), eur(p.gebuehr_eur), eur(p.wert_eur), p.steuerfrei ? "jetzt" : datum(p.steuerfrei_ab), esc(p.quelle || ""), p.quelle === "hand" ? `<button class="knopf flach" data-aktion="kauf-loeschen" data-ref="${esc(p.referenz)}">löschen</button>` : ""]))}`;
    }
    const ob = kr.ohne_bestaetigung || [];
    if (ob.length) s += `<div class="hinweis">Laut Konto ${ob.length === 1 ? "gibt es einen Kauf" : `gibt es ${ob.length} Käufe`} ohne Kaufbestätigung: ${ob.slice(-6).map((z) => `${datum(z.datum)} ${eur(z.betrag_eur)}${z.anbieter ? ` (${esc(z.anbieter)})` : ""}`).join(", ")}. Menge und Gebühr unten von Hand eintragen, damit Haltefrist und Steuer stimmen.</div>`;
    if (kr.sparplan?.quelle === "konto") s += `<div class="klein">Sparplan laut Konto: ${eur(kr.sparplan.betrag_eur)} monatlich${kr.sparplan.anbieter ? ` bei ${esc(kr.sparplan.anbieter)}` : ""}.</div>`;
    const gv = kr.gebuehren_vergleich;
    if (gv) s += `<h4>Gebühren im Vergleich (pro Jahr bei ${eur0(gv.jahresbetrag_eur)})</h4>${this._balkenH([{ name: `bisher (${fmtZahl(gv.satz_aktuell, 2)} %)`, wert: gv.kosten_aktuell_eur, farbe: this._farben[1] }, { name: `Orderbuch (${fmtZahl(gv.satz_vergleich, 2)} %)`, wert: gv.kosten_vergleich_eur, farbe: this._farben[0] }], { kurz: (v) => eur(v), breiteName: 170 })}<div class="klein">Unterschied: etwa ${eur(gv.ersparnis_eur)} im Jahr.</div>${this._quellen([this._d.quellen?.coinbase_adv, this._d.quellen?.krypto_kosten].filter(Boolean))}`;
    s += `<h4>Tipps: günstig und sicher kaufen, steuerlich richtig</h4><ul class="tipps">${(this._d.krypto_tipps || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul>${this._quellen([this._d.quellen?.krypto_steuer, this._d.quellen?.krypto_verlust].filter(Boolean))}`;
    s += `<details><summary>Krypto-Posten von Hand eintragen</summary><form data-form="kauf" class="formular reihe"><label>Datum<input name="datum" type="date"></label><label>Menge<input name="menge" inputmode="decimal"></label><label>Art<select name="art"><option value="kauf">Kauf</option><option value="verkauf">Verkauf</option><option value="reward">Belohnung</option><option value="staking">Staking</option></select></label><label>Gesamt (€)<input name="gesamt_eur" inputmode="decimal"></label><label>Gebühr (€)<input name="gebuehr_eur" inputmode="decimal"></label><label>Wert bei Belohnung (€)<input name="wert_eur" inputmode="decimal"></label><input type="hidden" name="waehrung" value="${esc(kr.waehrung || "BTC")}"><button class="knopf" type="submit">Speichern</button></form><div class="klein">Käufe mit Kaufbestätigung per Mail kommen automatisch dazu.</div></details>`;
    return s;
  }

  // ------------------------------------------------------------------ Tab: Dokumente

  // Ordner einer Datei aus Synology Drive („drive:/Ordner/Datei.pdf“)
  _ordner(schluessel) {
    const s = String(schluessel || "");
    if (!s.startsWith("drive:")) return "";
    return s.slice(6).split("/").slice(0, -1).filter(Boolean).join(" / ");
  }

  // Zustand eines Dokuments: ok (zugeordnet, nichts offen), offen (Entscheidung nötig), ignoriert
  // ab 1.35.0: stellt ein offener Befund dieselbe Frage, springt das Dokument zu ihm (jedes Thema nur einmal)
  _offenerBefund(id) {
    return (this._d?.pruefung?.befunde || []).some((b) => b.offen && b.id === id) ? id : "";
  }

  _dokStatus(dk) {
    if (dk.ignoriert) return { art: "ignoriert", grund: "ignoriert" };
    const vs = (dk.vertraege || []).map((id) => (this._d.vertraege || []).find((v) => v.id === id)).filter(Boolean);
    if (!vs.length) return { art: "offen", grund: "keinem Vertrag zugeordnet – Vertrag wählen oder ignorieren" };
    if (dk.art !== "uebersicht") {
      const angebot = vs.find((v) => v.status === "unbestaetigt");
      if (angebot) return { art: "offen", befund: this._offenerBefund(`daten_unbestaetigt:${angebot.id}`), grund: `„${angebot.name}“ ist nur aus einem Angebot oder Antrag bekannt – dem abgeschlossenen Vertrag zuordnen oder ignorieren` };
      const unklar = vs.find((v) => v.status === "unklar");
      if (unklar) return { art: "offen", befund: this._offenerBefund(`daten_status:${unklar.id}`), grund: `Vertrag unklar${unklar.hinweis_status ? `: ${unklar.hinweis_status}` : ""} – Status beim Vertrag klären` };
    }
    return { art: "ok", grund: "" };
  }

  _offeneDokumente() {
    return (this._d?.dokumente || []).filter((dk) => this._dokStatus(dk).art === "offen").length;
  }

  _tab_dokumente() {
    const d = this._d; const zuordnung = d.eingaben?.zuordnung || {};
    const vertraege = (d.vertraege || []).filter((v) => v.quelle !== "krypto");
    const option = (v, gewaehlt) => `<option value="${esc(v.id)}" ${v.id === gewaehlt ? "selected" : ""}>${esc(v.name)}${v.nummer ? ` (${esc(v.nummer)})` : ""}</option>`;
    const RANG = { offen: 0, ok: 1, ignoriert: 2 };
    const ICON = { offen: "mdi:alert-circle", ok: "mdi:check-circle", ignoriert: "mdi:eye-off-outline" };
    const TITEL = { offen: "Entscheidung nötig", ok: "zugeordnet, nichts offen", ignoriert: "ignoriert" };
    const doks = (d.dokumente || []).map((dk) => ({ dk, st: this._dokStatus(dk) }));
    // Offene zuerst, dann erledigte, ignorierte zuletzt – jeweils das neueste oben (Reihenfolge der Daten)
    const sortiert = doks.map((x, i) => ({ ...x, i })).sort((a, b) => RANG[a.st.art] - RANG[b.st.art] || a.i - b.i);
    const zeilen = sortiert.map(({ dk, st }) => {
      const namen = (dk.vertraege || []).map((id) => `<a data-aktion="zu-vertrag" data-id="${esc(id)}">${esc(this._vertragName(id))}</a>`).join(", ");
      const gewaehlt = zuordnung[dk.schluessel] || "";
      // Eine Übersicht nennt viele Verträge – einem einzelnen zugeordnet, landeten alle darin; nur ignorieren
      const auswahl = dk.art === "uebersicht" ? vertraege.filter((v) => v.id === gewaehlt) : vertraege;
      const nurVerknuepft = dk.verknuepft && namen ? ` <span class="nur-verknuepft">(${dk.verknuepft === "titel" ? "über die Nummer im Namen, " : ""}keine Daten gelesen)</span>` : "";
      return `<div class="dok ${st.art}${this._zielKlasse("dokument", dk.schluessel)}" data-eintrag="dokument:${esc(dk.schluessel)}"><ha-icon class="dok-icon ${st.art}" icon="${ICON[st.art]}" title="${TITEL[st.art]}"></ha-icon><div class="dok-text"><b>${this._dateiTitel(dk)}</b>
        ${this._dateiPfad(dk)}
        <div class="klein">${datum(dk.datum)} · ${esc(dk.art || "")} · ${esc(dk.versicherer || "")} · ${esc(dk.quelle || "")}${namen ? ` · ${namen}${nurVerknuepft}` : ""}${dk.ignoriert ? " · ignoriert" : ""}</div>
        ${st.art === "offen" ? `<div class="dok-grund">${esc(st.grund)}</div>` : ""}${this._eintragAktionen("dokument", dk.schluessel)}</div>
        ${st.art === "offen" && this._imBerater() ? `<div class="dok-zuordnen">${st.befund ? this._beraterKnopf("pruefung", st.befund) : this._beraterKnopf("dokumente", this._dokKennung(dk.schluessel))}</div>` : `<div class="dok-zuordnen"><select data-dok="${esc(dk.schluessel)}" data-gespeichert="${esc(gewaehlt)}"><option value="">automatisch</option><option value="ignorieren" ${gewaehlt === "ignorieren" ? "selected" : ""}>ignorieren</option>${auswahl.map((v) => option(v, gewaehlt)).join("")}</select><button class="knopf" data-aktion="zuordnen" data-dok="${esc(dk.schluessel)}" hidden>übernehmen</button></div>`}</div>`;
    }).join("");
    const anzahl = { offen: 0, ok: 0, ignoriert: 0 };
    doks.forEach(({ st }) => { anzahl[st.art] += 1; });
    const zusammenfassung = anzahl.offen
      ? `<div class="dok-stand offen"><ha-icon icon="mdi:alert-circle"></ha-icon><div><b>${anzahl.offen} ${anzahl.offen === 1 ? "Dokument braucht" : "Dokumente brauchen"} eine Entscheidung</b> – sie stehen oben. ${this._imBerater() ? "„Im Berater entscheiden“ springt direkt zum Eintrag im Persönlichen Assistenten." : "Vertrag wählen oder „ignorieren“, dann „übernehmen“."}<div class="klein">${anzahl.ok} zugeordnet · ${anzahl.ignoriert} ignoriert</div></div></div>`
      : `<div class="dok-stand ok"><ha-icon icon="mdi:check-circle"></ha-icon><div><b>Alle Dokumente zugeordnet</b> – nichts zu tun.<div class="klein">${anzahl.ok} zugeordnet · ${anzahl.ignoriert} ignoriert</div></div></div>`;
    const q = d.status?.quellen || {};
    const quellen = Object.entries(q).map(([k, v]) => `<li><b>${esc({ paperless: "Paperless", drive: "Synology Drive", mail: "Mails", finanzguru: "Finanzguru-Export" }[k] || k)}</b>: ${esc(v.zustand)}${v.datei ? ` (${esc(v.datei)})` : ""}${v.buchungen !== undefined ? ` · ${v.buchungen} Buchungen aus ${v.konten} Konten, Stand ${datum(v.stand)}` : ""}${v.nicht_lesbar ? ` · <span class="warn">${v.nicht_lesbar === 1 ? "1 Zeile" : `${v.nicht_lesbar} Zeilen`} im Export nicht lesbar und deshalb hier nicht mitgerechnet – peBs Kontoauszüge fragt dazu im Persönlichen Assistenten unter „Zu entscheiden“</span>` : ""}${v.name ? ` (${esc(v.name)})` : ""}${v.treffer !== undefined ? ` · ${v.treffer} Treffer` : ""}${v.relevant !== undefined ? ` · ${v.relevant} relevant` : ""}${v.dateien !== undefined ? ` · ${v.dateien} Dateien` : ""}${v.neu_gelesen !== undefined ? ` · ${v.neu_gelesen} neu gelesen` : ""}${(v.ordner || []).length ? ` · Ordner: ${v.ordner.map((o) => `${esc(o)}${(v.zentral || []).includes(o) ? " (peBs Ordnerstruktur)" : ""}`).join(", ")}${v.automatisch ? " (automatisch gefunden)" : ""}` : ""}${(v.fehlend || []).length ? ` · <span class="warn">fehlt: ${v.fehlend.map(esc).join(", ")}</span>` : ""}${v.text ? ` – ${esc(v.text)}` : ""}</li>`).join("");
    const ko = d.konto || {};
    const konto = ko.auszuege ? `<li><b>${ko.finanzguru ? "Kontoauszüge und Finanzguru-Export" : "Kontoauszüge"}</b>: ${ko.auszuege} (${datum(ko.von)} bis ${datum(ko.bis)}) · ${ko.zugeordnet || 0} von ${ko.abbuchungen || 0} Abbuchungen zu Versicherungen einem Vertrag zugeordnet${(ko.zeitraeume || []).length > 1 ? ` · Lücken zwischen ${ko.zeitraeume.length} Zeiträumen` : ""}</li>` : "";
    const rf = d.rueckfragen ? `<div class="rf-kopf"><div class="rf-titel"><ha-icon icon="mdi:robot-outline"></ha-icon><b>Rückfragen an Claude</b>${this._cz(this._czIds("thema:dokumente"))}</div><div class="klein">Zu einem Dokument: unter dem Dokument („Frage an Claude“) – Claude liest es dafür. Zu allen Dokumenten zusammen, z. B. was fehlt: hier.</div>${this._auftraegeHtml({ art: "thema", id: "dokumente" })}<div class="knoepfe klein">${this._frageDetails({ art: "thema", id: "dokumente" }, "Frage an Claude zu den Dokumenten")}</div></div>` : "";
    return `${zusammenfassung}${rf}<div class="dokumente">${zeilen}</div><div class="hinweis">Nur Dokumente zu Versicherungen, Vorsorge und Sparen werden ausgewertet und automatisch zugeordnet. Übersichten lassen sich nur ignorieren, nicht einem einzelnen Vertrag zuordnen.</div><ul class="klein">${quellen}${konto}</ul>`;
  }

  // ------------------------------------------------------------------ Tab: Wissen

  _tab_wissen() {
    const d = this._d;
    const karten = (d.anlage_wissen || []).map((w) => `<div class="wissen${w.id ? this._zielKlasse("wissen", w.id) : ""}"${w.id ? ` data-eintrag="wissen:${esc(w.id)}"` : ""}><b>${esc(w.titel)}</b><div class="klein">Risiko: ${esc(w.risiko)} · verfügbar: ${esc(w.verfuegbar)}</div><p>${esc(w.text)}</p>${this._quellen([d.quellen?.[w.q]].filter(Boolean))}${w.id ? this._eintragAktionen("wissen", w.id) : ""}</div>`).join("");
    const rf = d.rueckfragen ? `<div class="rf-kopf"><div class="rf-titel"><ha-icon icon="mdi:robot-outline"></ha-icon><b>Rückfragen an Claude</b>${this._cz(this._czIds("thema:wissen"))}</div><div class="klein">Zu einer Anlageform: unter dem Eintrag („Frage an Claude“). Allgemein zu Geldanlage und Vorsorge: hier – Claude bekommt dazu die Übersicht eurer Verträge. Sachliche Auskunft mit Quellen, keine Anlageberatung.</div>${this._auftraegeHtml({ art: "thema", id: "wissen" })}<div class="knoepfe klein">${this._frageDetails({ art: "thema", id: "wissen" }, "Frage an Claude zum Wissen")}</div></div>` : "";
    const quellen = Object.values(d.quellen || {}).filter(Boolean).map((q) => `<li>${q.url ? `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(q.name)}</a>` : esc(q.name)}</li>`).join("");
    return `<div class="hinweis">Sachliche Einordnung von Anlageformen – keine Empfehlung, welche Anlage zu euch passt. Das hängt von Zielen, Zeitraum und Risikobereitschaft ab; dafür ist eine unabhängige Beratung (z. B. Verbraucherzentrale, Honorarberater) der richtige Weg.</div>
      ${rf}<div class="wissen-liste">${karten}</div><h3>Alle Quellen (Stand ${esc(d.stand_wissen || "")})</h3><ul class="klein">${quellen}</ul>`;
  }

  // ------------------------------------------------------------------ Drucken

  _drucken() {
    const d = this._d; if (!d) return;
    const zeilen = (d.vertraege || []).filter((v) => !["beendet"].includes(v.status)).map((v) => `<tr><td>${esc(v.name)}</td><td>${esc(v.versicherer || "")}</td><td>${esc(v.nummer || "")}</td><td>${esc((v.personen_namen || []).join(", "))}</td><td>${esc(STATUS_TEXT[v.status] || v.status)}</td><td style="text-align:right">${v.jahresbeitrag !== null && v.jahresbeitrag !== undefined ? eur(v.jahresbeitrag) : "–"}</td><td>${v.kuendigen_bis ? datum(v.kuendigen_bis) : ""}</td></tr>`).join("");
    const titel = `Versicherungen und Verträge – Stand ${datum(d.stand)}`;
    const html = `<h1>${esc(titel)}</h1><table><thead><tr><th>Vertrag</th><th>Versicherer</th><th>Nummer</th><th>Personen</th><th>Status</th><th style="text-align:right">Beitrag/Jahr</th><th>kündigen bis</th></tr></thead><tbody>${zeilen}</tbody></table><p>Summe: ${eur(d.diagramme.summen.jahresbeitraege)} pro Jahr</p>`;
    if (pebsListe(this._hass, { titel, html, quer: true })) return;
    const w = window.open("", "_blank");
    if (!w) {
      this._meldung("Zum Drucken braucht es den peBs Assistenten ab 1.124 oder ein neues Fenster – das lässt diese Ansicht (z. B. die App) nicht zu. Bitte Home Assistant dafür im Browser öffnen.");
      return;
    }
    w.document.write(`<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>Versicherungen und Verträge</title><style>body{font:12px system-ui,sans-serif;margin:24px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:4px 6px;text-align:left;vertical-align:top}h1{font-size:18px}</style></head><body>${html}</body></html>`);
    w.document.close();
    w.focus();
    w.print();
  }

  // ------------------------------------------------------------------ Stil

  _css() {
    const dunkel = this._dunkel;
    return `
      :host { display: block; --ink: var(--primary-text-color, ${dunkel ? "#efefef" : "#191919"}); --ink2: var(--secondary-text-color, ${dunkel ? "#9c9c9c" : "#666666"});
        --gitter: ${dunkel ? "#303030" : "#e7e7e7"}; --basis: ${dunkel ? "#474747" : "#c2c2c2"}; --flaeche: var(--card-background-color, ${dunkel ? "#191919" : "#ffffff"});
        --rand: ${dunkel ? "rgba(255,255,255,.10)" : "rgba(11,11,11,.10)"}; --akzent: var(--primary-color, #257de0); }
      ha-card { padding: 12px 16px 8px; position: relative; color: var(--ink); }
      .kopf { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
      .titel { font-size: 20px; font-weight: 600; }
      .unter { color: var(--ink2); font-size: 12px; margin: 2px 0 8px; }
      .warn { color: ${STATUS_FARBE.hoch}; }
      .knoepfe { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
      .knopf { display: inline-flex; align-items: center; gap: 4px; border: 1px solid var(--akzent); background: var(--akzent); color: var(--text-primary-color, #fff); border-radius: 18px; padding: 5px 12px; font: inherit; font-size: 13px; cursor: pointer; }
      .knopf.flach { background: transparent; color: var(--akzent); border-color: var(--rand); }
      .knopf ha-icon { --mdc-icon-size: 18px; }
      .knopf.dreht ha-icon { animation: drehen 1s linear infinite; } @keyframes drehen { to { transform: rotate(360deg); } }
      .tabs { display: flex; gap: 4px; overflow-x: auto; padding: 4px 0 8px; border-bottom: 1px solid var(--rand); scrollbar-width: thin; }
      .tab { display: inline-flex; align-items: center; gap: 4px; border: 0; background: transparent; color: var(--ink2); padding: 6px 10px; border-radius: 16px; cursor: pointer; white-space: nowrap; font: inherit; font-size: 13px; }
      .tab.an { background: color-mix(in srgb, var(--akzent) 14%, transparent); color: var(--akzent); font-weight: 600; }
      .tab ha-icon { --mdc-icon-size: 18px; }
      .inhalt { padding-top: 8px; }
      .meldung { background: color-mix(in srgb, var(--akzent) 12%, var(--flaeche)); padding: 6px 10px; border-radius: 8px; margin-top: 8px; font-size: 13px; position: sticky; top: 8px; z-index: 3; }
      .link { border: 0; background: none; color: var(--akzent); cursor: pointer; padding: 0; font: inherit; font-size: inherit; text-align: left; }
      .meldung-knopf { font-size: 13px; font-weight: 600; margin-left: 6px; text-decoration: underline; text-underline-offset: 2px; vertical-align: baseline; }
      .meldung-knopf ha-icon { --mdc-icon-size: 15px; vertical-align: -2px; margin-right: 2px; }
      /* Befunde abhaken (ab 1.30.0) – wie „Zu tun“ im peBs Assistenten */
      .b-kopf > .haken { flex: none; border: 0; background: none; cursor: pointer; padding: 0; color: var(--ink2); line-height: 0; }
      .haken ha-icon { --mdc-icon-size: 22px; } .haken.an { color: ${STATUS_FARBE.gut}; } .haken.an.ohne-tun { color: var(--ink2); }
      .befund.erledigt:not(.ohne-tun) .b-kopf b { text-decoration: line-through; } .befund.ohne-tun .b-kopf b { font-style: italic; }
      .befund.zurueck { border-style: dashed; opacity: .8; }
      .h-chips { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin: 6px 0 2px; }
      .h-chips .chip { display: inline-flex; align-items: center; gap: 3px; } .h-chips .chip ha-icon { --mdc-icon-size: 13px; }
      .chip.gut { color: ${STATUS_FARBE.gut}; border-color: color-mix(in srgb, ${STATUS_FARBE.gut} 50%, transparent); }
      .chip.spaeter { color: var(--akzent); border-color: color-mix(in srgb, var(--akzent) 50%, transparent); }
      .chip.wieder { background: var(--akzent); color: var(--text-primary-color, #fff); border-color: var(--akzent); font-weight: 600; }
      .klein-link { font-size: 11px; text-decoration: underline; }
      .pebs-wissen { display: flex; gap: 6px; align-items: flex-start; margin: 6px 0; padding: 5px 8px; border-radius: 8px; font-size: 13px; line-height: 1.4; background: color-mix(in srgb, var(--info-color, #039be5) 10%, transparent); border: 1px solid color-mix(in srgb, var(--info-color, #039be5) 40%, transparent); }
      .pebs-wissen ha-icon { --mdc-icon-size: 18px; flex: none; color: var(--info-color, #039be5); }
      .st-wahl { border: 1px solid var(--rand); border-radius: 10px; background: transparent; color: var(--ink2); font: inherit; font-size: 11px; padding: 0 4px; height: 20px; cursor: pointer; }
      .st-wahl option, .st-wahl optgroup { color: initial; }
      .st-wahl.st-zu_pruefen { color: ${dunkel ? "#f5c542" : "#8a6100"}; border-color: color-mix(in srgb, #f2a600 60%, transparent); font-weight: 600; }
      .st-wahl.st-zu_klaeren { color: ${dunkel ? "#f2a66f" : "#a6501d"}; border-color: color-mix(in srgb, ${STATUS_FARBE.mittel} 60%, transparent); font-weight: 600; }
      .st-wahl.st-wartet, .st-wahl.st-spaeter { color: var(--akzent); border-color: color-mix(in srgb, var(--akzent) 60%, transparent); font-weight: 600; }
      .st-wahl.st-erledigt { color: ${STATUS_FARBE.gut}; }
      .st-wahl.st-hat_sich_erledigt, .st-wahl.st-abgelehnt, .st-wahl.st-ignoriert { color: var(--ink2); font-style: italic; }
      .spaeter-form { display: grid; gap: 6px; margin: 4px 0 8px; padding: 8px 10px; border: 1px solid color-mix(in srgb, var(--akzent) 45%, transparent); border-radius: 10px; }
      .spaeter-form > .klein ha-icon { --mdc-icon-size: 16px; margin-right: 4px; vertical-align: -3px; }
      .spaeter-form .knopf small { color: inherit; opacity: .85; font-weight: 400; margin-left: 2px; }
      .sf-zeile { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; } .sf-zeile input { width: auto; min-width: 150px; }
      .aufklapp { border: 0; font: inherit; cursor: pointer; display: flex; align-items: center; }
      .aufklapp.bereich { width: 100%; box-sizing: border-box; margin: 12px 0 6px; padding: 6px 10px; border-radius: 8px; gap: 8px; background: color-mix(in srgb, var(--ink) ${dunkel ? 10 : 6}%, transparent); color: var(--ink2); font-size: 13px; font-weight: 600; text-align: left; }
      .aufklapp.bereich ha-icon { --mdc-icon-size: 16px; color: var(--ink2); flex: none; }
      .aufklapp .ek-text { min-width: 0; display: inline-flex; align-items: center; gap: 6px; }
      .aufklapp.fuss-knopf { width: 100%; box-sizing: border-box; justify-content: flex-end; gap: 2px; margin: 8px 0 14px; padding: 6px 10px; border-radius: 8px; background: color-mix(in srgb, var(--ink) ${dunkel ? 10 : 6}%, transparent); color: var(--ink2); font-size: 12px; font-weight: 600; }
      .aufklapp.fuss-knopf ha-icon { --mdc-icon-size: 18px; color: var(--ink2); flex: none; }
      .g-zahl.grau { background: color-mix(in srgb, var(--ink2) 20%, transparent); color: var(--ink); }
      .fuss { color: var(--ink2); font-size: 11px; padding-top: 10px; text-align: center; }
      h3 { font-size: 15px; margin: 18px 0 6px; } h4 { font-size: 13px; margin: 14px 0 4px; }
      .leer { padding: 24px; text-align: center; color: var(--ink2); } .leer.klein { padding: 8px; font-size: 13px; }
      .klein, small { font-size: 12px; color: var(--ink2); }
      .kacheln { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
      .kachel { border: 1px solid var(--rand); border-radius: 12px; padding: 10px; position: relative; }
      .kachel ha-icon { position: absolute; right: 8px; top: 8px; color: var(--ink2); --mdc-icon-size: 18px; }
      .k-titel { font-size: 12px; color: var(--ink2); padding-right: 22px; } .k-wert { font-size: 20px; font-weight: 600; margin: 2px 0; } .k-unter { font-size: 11px; color: var(--ink2); }
      .diagramm { display: block; max-width: 100%; overflow: visible; }
      .diagramm text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
      .gitter { stroke: var(--gitter); stroke-width: 1; } .basis { stroke: var(--basis); stroke-width: 1; }
      .achse { fill: var(--ink2); font-size: 11px; font-variant-numeric: tabular-nums; } .wert { fill: var(--ink); font-size: 11px; font-variant-numeric: tabular-nums; }
      .fett { font-weight: 600; } .summe { fill: var(--ink2); opacity: .35; }
      .referenz { fill: none; stroke: var(--ink2); stroke-width: 2; stroke-dasharray: 5 4; }
      .ring { stroke: var(--flaeche); stroke-width: 2; }
      .legende { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; margin: 6px 0; color: var(--ink2); }
      .legende i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
      .tooltip { position: absolute; z-index: 5; max-width: 240px; background: var(--flaeche); color: var(--ink); border: 1px solid var(--rand); border-radius: 8px; padding: 6px 8px; font-size: 12px; box-shadow: 0 2px 8px rgba(0,0,0,.18); pointer-events: none; }
      .tooltip i, .pebs-mk-inhalt i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; }
      section { margin-bottom: 10px; }
      details.tabelle summary, details summary { cursor: pointer; color: var(--akzent); font-size: 12px; margin: 4px 0; }
      table { border-collapse: collapse; width: 100%; font-size: 12px; } th, td { text-align: left; padding: 3px 6px; border-bottom: 1px solid var(--rand); vertical-align: top; }
      td.zahl { text-align: right; font-variant-numeric: tabular-nums; }
      .fakten th { color: var(--ink2); font-weight: 400; width: 34%; }
      .schwere { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; font-weight: 600; color: var(--f); border: 1px solid var(--f); border-radius: 10px; padding: 0 6px 0 3px; white-space: nowrap; }
      .schwere ha-icon { --mdc-icon-size: 14px; }
      .chip { font-size: 11px; border-radius: 10px; padding: 0 6px; border: 1px solid var(--rand); color: var(--ink2); white-space: nowrap; }
      .st-aktiv { color: ${STATUS_FARBE.gut}; border-color: ${STATUS_FARBE.gut}; } .st-unklar, .st-unbestaetigt { color: ${STATUS_FARBE.mittel}; border-color: ${STATUS_FARBE.mittel}; }
      .befund { border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; margin: 6px 0; transition: box-shadow .4s; }
      .gruppe { background: color-mix(in srgb, var(--f) ${dunkel ? 16 : 11}%, var(--flaeche)); border: 1px solid color-mix(in srgb, var(--f) 40%, transparent); border-left: 6px solid var(--f); border-radius: 12px; padding: 10px 12px; margin: 22px 0; }
      .gruppe > h3 { display: flex; align-items: center; gap: 8px; font-size: 17px; margin: 0 0 8px; } .gruppe > h3 ha-icon { --mdc-icon-size: 22px; color: var(--f); flex: none; }
      .gruppe > .befund { background: var(--flaeche); margin: 8px 0 0; }
      .g-zahl { display: inline-flex; align-items: center; justify-content: center; box-sizing: border-box; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; font-size: 12px; font-weight: 600; line-height: 1; flex: none; background: var(--accent-color, #ff9800); color: var(--text-accent-color, #fff); }
      .g-summe { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; margin: 10px 0; font-size: 14px; } .g-gesamt { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; } .g-plus { color: var(--ink2); }
      .g-chip { display: inline-flex; align-items: center; gap: 6px; font: inherit; font-size: 13px; cursor: pointer; color: var(--ink); background: color-mix(in srgb, var(--f) ${dunkel ? 16 : 11}%, var(--flaeche)); border: 1px solid color-mix(in srgb, var(--f) 40%, transparent); border-radius: 18px; padding: 5px 10px; }
      .g-chip ha-icon { --mdc-icon-size: 18px; color: var(--f); }
      .befund.sprung { cursor: pointer; } .befund.sprung:hover { background: var(--secondary-background-color, rgba(0,0,0,.04)); }
      .befund.kurz .pfeil { margin-left: auto; flex: none; color: var(--secondary-text-color); --mdc-icon-size: 20px; }
      .befund.ziel, .dok.ziel, .wissen.ziel, .frist-zeile.ziel { box-shadow: 0 0 0 2px var(--akzent); } .dok.ziel, .frist-zeile.ziel { border-radius: 10px; }
      .eintrag-knoepfe { margin-top: 4px; } .wissen .auftraege, .dok .auftraege, .frist-zeile .auftraege { margin-top: 6px; }
      .f-inhalt { flex: 1; min-width: 0; }
      .v-tarife { display: flex; gap: 4px; align-items: flex-start; font-size: 12px; color: var(--secondary-text-color); margin-top: 2px; }
      .v-tarife ha-icon { --mdc-icon-size: 14px; flex: none; margin-top: 1px; }
      .v-zahlung { display: flex; gap: 4px; align-items: center; font-size: 12px; color: ${STATUS_FARBE.mittel}; margin-top: 2px; }
      .v-zahlung ha-icon { --mdc-icon-size: 14px; flex: none; }
      .z-urteil { padding-left: 8px; border-left: 3px solid var(--rand); margin-bottom: 4px; }
      .z-urteil.z-gut { border-left-color: ${STATUS_FARBE.gut}; } .z-urteil.z-warn { border-left-color: ${STATUS_FARBE.mittel}; } .z-urteil.z-info { border-left-color: ${STATUS_FARBE.info}; }
      .z-liste { color: var(--ink2); }
      .vp-liste { display: flex; flex-direction: column; gap: 6px; margin: 6px 0 12px; }
      .vp { display: flex; gap: 10px; align-items: flex-start; border: 1px solid var(--rand); border-radius: 10px; padding: 8px 10px; font-size: 13px; }
      .vp-bild { width: 32px; height: 32px; border-radius: 50%; flex: none; object-fit: cover; display: inline-flex; align-items: center; justify-content: center; background: color-mix(in srgb, var(--ink2) 12%, transparent); color: var(--ink2); }
      .vp-bild ha-icon { --mdc-icon-size: 20px; }
      .vp-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; } .vp-daten { color: var(--ink2); }
      .vp .chips { flex: none; } .vp.nur-vn { border-style: dashed; }
      .tarife { display: flex; flex-direction: column; gap: 8px; margin: 6px 0 12px; }
      .tarif { border: 1px solid var(--rand); border-radius: 10px; padding: 8px 10px; }
      .t-kopf { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; flex-wrap: wrap; }
      .t-beitrag { font-size: 13px; white-space: nowrap; } .grau { color: var(--secondary-text-color); }
      .t-was { margin: 4px 0; font-size: 13px; }
      .t-zeile { display: flex; gap: 6px; align-items: baseline; margin: 5px 0; flex-wrap: wrap; }
      .t-label { font-size: 12px; color: var(--secondary-text-color); min-width: 112px; }
      .chips { display: flex; flex-wrap: wrap; gap: 4px; flex: 1 1 200px; }
      .chip { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; padding: 2px 8px 2px 5px; border-radius: 12px; border: 1px solid var(--rand); }
      .chip ha-icon { --mdc-icon-size: 14px; }
      .chip.ja { background: rgba(10,172,35,.10); border-color: rgba(10,172,35,.35); }
      .chip.nein { color: var(--secondary-text-color); background: rgba(138,138,138,.08); }
      .t-leistungen { margin: 4px 0; padding-left: 18px; font-size: 13px; }
      .t-ohne { margin-top: 6px; }
      details.t-text > summary { margin: 8px 0 0; } details.t-text > summary ha-icon { --mdc-icon-size: 15px; vertical-align: -3px; }
      .t-inhalt { font-size: 13px; line-height: 1.45; max-height: 60vh; overflow: auto; padding: 2px 10px; border-left: 3px solid var(--rand); margin-top: 6px; }
      .t-inhalt h5 { margin: 10px 0 4px; font-size: 13px; } .t-inhalt p { margin: 4px 0; }
      .t-quelle { font-size: 12px; color: var(--secondary-text-color); margin: 10px 0 4px; }
      .t-li { margin: 2px 0 2px 14px; text-indent: -10px; } .t-li::before { content: "– "; }
      .t-ja, .t-nein { display: flex; gap: 4px; align-items: flex-start; margin: 2px 0; } .t-ja ha-icon, .t-nein ha-icon { --mdc-icon-size: 16px; flex: none; }
      .t-ja ha-icon { color: ${STATUS_FARBE.gut}; } .t-nein ha-icon { color: ${STATUS_FARBE.info}; }
      .t-wert { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin: 2px 0 2px 20px; }
      .t-wert .w { flex: none; max-width: 45%; text-align: right; font-weight: 500; }
      .befund.erledigt { opacity: .65; } .befund.kurz { display: flex; gap: 8px; align-items: center; padding: 6px 10px; }
      .b-kopf { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; } .befund p { margin: 6px 0; font-size: 13px; }
      .b-zahlen { display: flex; gap: 10px; flex-wrap: wrap; font-size: 12px; margin-top: 4px; }
      .spar { color: ${dunkel ? "#53c556" : "#006c10"}; font-weight: 600; } .rauf { color: ${STATUS_FARBE.hoch}; } .runter { color: ${dunkel ? "#53c556" : "#006c10"}; } .frist { color: var(--akzent); } .seit { color: var(--ink2); }
      .tipp { color: var(--ink); } .tipp ha-icon { --mdc-icon-size: 16px; color: var(--ink2); }
      .quellen { font-size: 11px; color: var(--ink2); margin: 4px 0; } .quellen a, a { color: var(--akzent); cursor: pointer; text-decoration: none; }
      .antwort { font-size: 12px; color: var(--ink2); margin: 4px 0; } .antwort ha-icon { --mdc-icon-size: 14px; }
      .knoepfe.klein .knopf { font-size: 12px; padding: 3px 9px; }
      details.notiz { display: inline-block; } details.notiz textarea { width: 100%; min-width: 220px; }
      .filter { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 8px; }
      select, input, textarea { font: inherit; font-size: 13px; padding: 4px 6px; border: 1px solid var(--rand); border-radius: 6px; background: var(--flaeche); color: var(--ink); box-sizing: border-box; }
      .anzahl { font-size: 12px; color: var(--ink2); margin-left: auto; }
      .vertrag { border: 1px solid var(--rand); border-radius: 12px; margin: 6px 0; }
      .v-kopf { display: flex; gap: 10px; align-items: center; padding: 8px 10px; cursor: pointer; }
      .kat { width: 6px; align-self: stretch; border-radius: 3px; flex: none; }
      .v-name { flex: 1; min-width: 0; } .v-name b { display: block; } .v-unter { font-size: 12px; color: var(--ink2); }
      .v-rechts { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; justify-content: flex-end; text-align: right; }
      .v-betrag { font-size: 13px; font-variant-numeric: tabular-nums; min-width: 90px; }
      .v-detail { padding: 0 10px 10px 26px; }
      ul.klein { padding-left: 18px; margin: 4px 0; } ul.tipps li { margin: 4px 0; font-size: 13px; }
      .formular { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 6px 10px; margin: 8px 0; font-size: 12px; }
      .formular label { display: flex; flex-direction: column; gap: 2px; color: var(--ink2); } .formular label.zeile { flex-direction: row; align-items: center; gap: 6px; }
      .formular .knoepfe, .formular small, .formular textarea { grid-column: 1 / -1; } .formular.reihe { align-items: end; }
      .personen { display: flex; flex-wrap: wrap; gap: 4px 12px; grid-column: 1 / -1; font-size: 13px; } .personen label { flex-direction: row; gap: 4px; align-items: center; color: var(--ink); }
      .hinweis { font-size: 12px; color: var(--ink2); background: color-mix(in srgb, var(--ink2) 8%, transparent); border-radius: 8px; padding: 6px 10px; margin: 6px 0; }
      .aufgabe, .wissen { border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; margin: 6px 0; }
      .wissen p { font-size: 13px; margin: 4px 0; }
      .liste-tab { margin: 6px 0; }
      .frist-zeile { display: flex; gap: 12px; padding: 8px 4px; border-bottom: 1px solid var(--rand); } .frist-zeile.vorbei { opacity: .55; }
      .frist-zeile.wichtig .f-datum { color: var(--akzent); font-weight: 600; }
      .f-datum { min-width: 86px; font-variant-numeric: tabular-nums; } .f-datum small { display: block; }
      .dok { display: flex; justify-content: space-between; gap: 8px; padding: 8px 4px; border-bottom: 1px solid var(--rand); flex-wrap: wrap; } .dok.ignoriert { opacity: .55; }
      .dok-zuordnen { display: flex; gap: 6px; align-items: center; } .dok-zuordnen select { max-width: 240px; }
      .nur-verknuepft { color: var(--secondary-text-color); font-style: italic; }
      .dok { align-items: flex-start; } .dok-text { flex: 1 1 260px; min-width: 0; }
      .dok-icon { --mdc-icon-size: 22px; flex: 0 0 22px; margin-top: 1px; }
      .dok-icon.ok { color: #0aac23; } .dok-icon.offen { color: #dc3c3d; } .dok-icon.ignoriert { color: var(--secondary-text-color); }
      .dok.offen { background: color-mix(in srgb, #dc3c3d 7%, transparent); border-radius: 8px; }
      .dok-grund { color: #dc3c3d; font-size: 13px; font-weight: 500; margin-top: 2px; }
      .pfad { display: flex; gap: 4px; align-items: flex-start; font-size: 12px; color: var(--secondary-text-color); margin-top: 2px; user-select: text; word-break: break-word; }
      .pfad ha-icon { --mdc-icon-size: 15px; flex: 0 0 15px; }
      a.pfad { color: var(--akzent); cursor: pointer; text-decoration: none; width: fit-content; } a.pfad .oeffnen { --mdc-icon-size: 14px; flex: 0 0 14px; }
      .version-hinweis { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; background: color-mix(in srgb, #f2a600 18%, transparent); border-radius: 8px; padding: 8px 10px; margin-top: 8px; font-size: 13px; }
      .version-hinweis span { flex: 1 1 220px; }
      .dok-stand { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 10px; margin: 4px 0 10px; }
      .dok-stand ha-icon { --mdc-icon-size: 26px; flex: 0 0 26px; }
      .dok-stand.offen { background: color-mix(in srgb, #dc3c3d 12%, transparent); } .dok-stand.offen ha-icon { color: #dc3c3d; }
      .dok-stand.ok { background: color-mix(in srgb, #0aac23 12%, transparent); } .dok-stand.ok ha-icon { color: #0aac23; }
      .tab .zaehler { background: #dc3c3d; color: #fff; border-radius: 10px; font-size: 11px; font-weight: 700; padding: 0 6px; margin-left: 4px; line-height: 18px; }
      .tab .zaehler.gruen { background: #0aac23; }
      .pebs-claude-zahl { display:inline-flex; align-items:center; justify-content:center; gap:2px; box-sizing:border-box;
        min-width:20px; height:20px; padding:0 6px 0 4px; margin-inline-start:6px; border-radius:10px; font-size:12px; font-weight:600; line-height:1;
        letter-spacing:0; vertical-align:middle; flex:none; white-space:nowrap; background:var(--accent-color, #ff9800); color:var(--text-accent-color, #fff); }
      .pebs-claude-zahl ha-icon { --mdc-icon-size:13px; width:13px; height:13px; display:inline-flex; flex:none; margin:0; color:inherit; }
      .cz-hinweis { display:flex; align-items:center; gap:6px; margin:4px 0 8px; }
      .cz-hinweis .pebs-claude-zahl { margin-inline-start:0; }
      .gruen { color: ${dunkel ? "#53c556" : "#006c10"}; } .rot { color: ${STATUS_FARBE.hoch}; } .knopf.flach.rot { color: ${STATUS_FARBE.hoch}; }
      .rf-kopf { border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; margin: 8px 0 4px; background: color-mix(in srgb, var(--akzent) 5%, transparent); }
      .rf-titel { display: flex; gap: 6px; align-items: center; font-size: 14px; margin-bottom: 2px; } .rf-titel ha-icon { --mdc-icon-size: 20px; color: var(--akzent); }
      .auftraege { margin: 6px 0; }
      .auftrag { border: 1px solid var(--rand); border-radius: 10px; padding: 6px 10px; margin: 6px 0; font-size: 13px; background: var(--flaeche); }
      .auftrag.neu { border-color: #0aac23; box-shadow: 0 0 0 1px #0aac23 inset; } .auftrag.fehler { border-color: ${STATUS_FARBE.mittel}; }
      .auftrag .bezug { margin-bottom: 4px; }
      .auftrag .q, .a-antwort, .vorschlag { display: flex; gap: 8px; align-items: flex-start; }
      .auftrag .q > div, .a-antwort > div, .vorschlag > div { min-width: 0; flex: 1; overflow-wrap: anywhere; }
      .auftrag ha-icon { --mdc-icon-size: 18px; color: var(--ink2); flex: none; margin-top: 1px; } .auftrag .knopf ha-icon { color: inherit; margin: 0; }
      .a-antwort { margin-top: 6px; padding-top: 6px; border-top: 1px dashed var(--rand); } .a-antwort > ha-icon { color: var(--akzent); }
      .antwort-text { line-height: 1.45; }
      .vorschlag { margin-top: 6px; background: color-mix(in srgb, var(--ink2) 8%, transparent); border-radius: 8px; padding: 6px 8px; } .vorschlag > ha-icon { color: #f18a59; } .vorschlag .knopf { margin-top: 4px; font-size: 12px; padding: 3px 9px; }
      .auftrag .knoepfe { margin-top: 4px; } .auftrag .knopf.rechts { margin-left: auto; }
      .auftrag .knopf.erledigt-knopf { color: ${dunkel ? "#53c556" : "#006c10"}; border-color: #0aac23; }
      .a-aufgabe { display: flex; gap: 4px; align-items: center; margin-top: 6px; } .auftrag .a-aufgabe ha-icon { --mdc-icon-size: 15px; color: var(--akzent); margin: 0; } .auftrag .a-aufgabe ha-icon, .auftrag .a-aufgabe .knopf { flex: none; } .auftrag .a-aufgabe > span { flex: 1; min-width: 0; } .auftrag .a-aufgabe .knopf { white-space: nowrap; }
      details.rueckfrage > summary { color: var(--akzent); font-size: 12px; } details.rueckfrage > summary ha-icon { --mdc-icon-size: 15px; vertical-align: -3px; }
      details.rueckfrage[open] { flex: 1 1 100%; }
      .frage-form { display: flex; flex-direction: column; gap: 6px; margin: 6px 0 2px; }
      .frage-form textarea { width: 100%; min-height: 48px; resize: vertical; }
      .antwort-form { margin: 4px 0 4px 22px; padding-left: 8px; border-left: 2px solid var(--akzent); } .antwort-form .klein { opacity: .8; }
      .frage-zeile { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; } .frage-zeile select { flex: 1 1 200px; min-width: 0; }
      details.aeltere > summary { margin: 6px 0; }
      [hidden] { display: none !important; }
      details.neu, details.bearbeiten { margin: 10px 0; }
      @media print { .tabs, .knoepfe, details.bearbeiten, form, details.pebs-hilfe, #pl { display: none; } }
      details.pebs-hilfe { border: 1px dashed var(--divider-color); border-radius: 10px; padding: 6px 10px; margin: 8px 0; }
      details.pebs-hilfe > summary { cursor: pointer; list-style: none; display: flex; gap: 6px; align-items: center; color: var(--akzent); font-size: 13px; font-weight: 500; margin: 0; }
      details.pebs-hilfe > summary::-webkit-details-marker { display: none; }
      details.pebs-hilfe > summary ha-icon { --mdc-icon-size: 18px; flex: none; }
      .pebs-hilfe-text { font-size: 13px; line-height: 1.45; padding-top: 6px; color: var(--primary-text-color); }
      .pebs-hilfe-text ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
      .pebs-hilfe-text p { margin: 6px 0 0; } .pebs-hilfe-text b { font-weight: 600; }
      .fsa-ampel { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; font-weight: 600; color: var(--f); border: 1px solid var(--f); border-radius: 12px; padding: 1px 8px 1px 4px; white-space: nowrap; vertical-align: middle; }
      .fsa-ampel ha-icon { --mdc-icon-size: 16px; }
      .fsa-kopf { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: 4px 0 10px; } .fsa-kopf .klein { flex: 1 1 260px; }
      .fsa-kurz { border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
      .fsa-toepfe { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 8px; align-items: start; }
      .fsa-topf { border: 1px solid var(--rand); border-radius: 12px; padding: 10px; display: flex; flex-direction: column; gap: 4px; }
      .fsa-topf-kopf { display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; } .fsa-topf-kopf b { font-size: 15px; }
      .fsa-balken { height: 8px; border-radius: 4px; background: color-mix(in srgb, var(--ink2) 15%, transparent); overflow: hidden; display: flex; margin-top: 4px; }
      .fsa-balken i { display: block; height: 100%; } .fsa-balken i.erwartet { opacity: .35; }
      .fsa-zeile { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ink2); } .fsa-zeile b { color: var(--ink); font-variant-numeric: tabular-nums; }
      .fsa-auf { border-top: 1px dashed var(--rand); margin-top: 2px; padding-top: 2px; font-size: 12px; }
      .fsa-auf > summary { margin: 3px 0; font-weight: 600; } .fsa-auf.innen { border-top: none; } .fsa-auf.innen > summary { font-weight: 500; }
      .fsa-scroll { overflow-x: auto; }
      .fsa-mini { width: 100%; border-collapse: collapse; font-size: 12px; margin: 4px 0; }
      .fsa-mini th, .fsa-mini td { padding: 3px 4px; border-bottom: 1px solid var(--rand); vertical-align: top; text-align: left; }
      .fsa-mini th { font-weight: 600; color: var(--ink2); font-size: 11px; }
      .fsa-mini .zahl { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; } .fsa-mini th.zahl { white-space: normal; }
      .fsa-mini td small { display: block; color: var(--ink2); font-size: 11px; font-weight: 400; }
      .fsa-mini tr.bank td { font-weight: 600; } .fsa-mini tr.konto td { color: var(--ink2); } .fsa-mini tr.konto td:first-child { padding-left: 14px; }
      .fsa-mini tr.fsa-summe td { font-weight: 700; border-top: 2px solid var(--rand); }
      .fsa-mini tr.gedaempft td, .gedaempft { color: var(--ink2); }
      .fsa-buchungen { padding-left: 16px; margin: 4px 0; } .fsa-buchungen li { margin: 2px 0; }
      .fsa-schritte { list-style: none; padding: 0; margin: 6px 0; display: flex; flex-direction: column; gap: 8px; }
      .fsa-schritte li { display: flex; gap: 6px; align-items: flex-start; line-height: 1.35; }
      .fsa-schritte li > ha-icon { --mdc-icon-size: 18px; flex: none; color: var(--akzent); margin-top: 1px; }
      .fsa-schritte li.dringend > ha-icon { color: ${FSA_STATUS.handeln.farbe}; } .fsa-schritte li.passt > ha-icon { color: ${FSA_STATUS.ok.farbe}; } .fsa-schritte li.passt { color: var(--ink2); }
      .fsa-zurueck { background: color-mix(in srgb, var(--akzent) 7%, transparent); border-radius: 8px; padding: 6px 8px; margin: 6px 0; } .fsa-zurueck ul { margin: 4px 0 0; }
      .fsa-schritt-kopf { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; } .fsa-ziel { font-variant-numeric: tabular-nums; font-weight: 700; white-space: nowrap; color: var(--ink); }
      .fsa-punkt { display: flex; gap: 8px; align-items: flex-start; border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; margin: 6px 0; font-size: 13px; }
      .fsa-punkt > ha-icon { --mdc-icon-size: 20px; flex: none; margin-top: 1px; } .fsa-punkt .tipp { margin-top: 4px; } .fsa-punkt .tipp ha-icon { --mdc-icon-size: 15px; }
      .fsa-inhaber h3 { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; } .fsa-inhaber h3 small { font-weight: 400; }
      .fsa-bank { border: 1px solid var(--rand); border-left: 4px solid var(--f); border-radius: 12px; padding: 8px 10px; margin: 6px 0; font-size: 13px; }
      .fsa-bank-kopf { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; } .fsa-bank-kopf ha-icon { --mdc-icon-size: 18px; }
      .fsa-auftrag { margin-left: auto; font-variant-numeric: tabular-nums; }
      .fsa-zahlen { display: flex; flex-wrap: wrap; gap: 2px 14px; margin: 4px 0; } .fsa-text { margin: 2px 0; } .fsa-aktion { margin: 2px 0 4px; }
      .fsa-vorschlag, .fsa-erstattung { background: color-mix(in srgb, var(--akzent) 7%, transparent); border-radius: 10px; padding: 8px 10px; margin: 8px 0; font-size: 13px; display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
      .fsa-personen { display: flex; flex-direction: column; gap: 6px; margin: 6px 0; } .fsa-person { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; border-bottom: 1px solid var(--rand); padding: 4px 0; }
      .wissen.betrifft { border-color: color-mix(in srgb, #0aac23 55%, transparent); }
      details.fsa-gut > summary, details.fsa-wissen > summary { margin: 8px 0; }
    `;
  }
}

if (!customElements.get("pebs-versicherungen-karte")) {
  customElements.define("pebs-versicherungen-karte", PebsVersicherungenKarte);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "pebs-versicherungen-karte", name: "peBs Versicherungen & Verträge", description: "Verträge, Prüfung, Diagramme, Fristen, Steuern, Vermögen und Krypto", preview: false });
  console.info(`%c peBs Versicherungen & Verträge %c ${VERSION} `, "background:#257de0;color:#fff;border-radius:3px 0 0 3px", "background:#191919;color:#fff;border-radius:0 3px 3px 0");
}
