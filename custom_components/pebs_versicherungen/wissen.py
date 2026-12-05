"""Wissen für die Prüfung: Sparten, Kategorien, Richtwerte, Garantiezinsen, Steuerwerte – jeweils mit Quelle.

Alles hier ist bewusst sachlich gehalten: Richtwerte zeigen Spannen aus Tests und Vergleichen, keine Empfehlung für
einen bestimmten Anbieter. Zahlen mit Stand und Quelle, damit sie sich später leicht prüfen und anpassen lassen.
"""

from __future__ import annotations

from typing import Any

STAND_WISSEN = "2026-12"

# ---------------------------------------------------------------- Quellen

Q = {
    "test_phv": ("Stiftung Warentest – Privathaftpflicht-Vergleich (sehr gute Tarife ab 48 €)",
                 "https://www.test.de/Vergleich-Haftpflichtversicherung-4775777-0/"),
    "test_rs": ("Stiftung Warentest – Rechtsschutz im Vergleich (Finanztest 7/2026)",
                "https://www.test.de/Rechtsschutzversicherung-im-Vergleich-4776988-0/"),
    "test_ausland": ("Stiftung Warentest – Auslandskrankenversicherung im Vergleich",
                     "https://www.test.de/Auslandskrankenversicherung-der-grosse-Vergleich-4848150-0/"),
    "test_unfall": ("Stiftung Warentest – Private Unfallversicherung im Vergleich", "https://test.de/unfallversicherung"),
    "ft_ausland": ("Finanztip – Auslandskrankenversicherung (gute kosten 10 bis 30 € im Jahr)",
                   "https://www.finanztip.de/krankenversicherung/auslandskrankenversicherung/"),
    "vz_unnoetig": ("Verbraucherzentrale – Welche Versicherung brauche ich?",
                    "https://www.verbraucherzentrale.de/wissen/geld-versicherungen/weitere-versicherungen/welche-versicherung-brauche-ich-12605"),
    "vz_unfall": ("Verbraucherzentrale – Private Unfallversicherung (Vorsicht bei Beitragsrückgewähr)",
                  "https://www.verbraucherzentrale.de/wissen/geld-versicherungen/weitere-versicherungen/private-unfallversicherung-ueberfluessig-oder-sinnvoll-13888"),
    "ft_ubr": ("Finanztip – Unfallversicherung mit Beitragsrückgewähr",
               "https://www.finanztip.de/unfallversicherung/unfallversicherung-mit-beitragsrueckgewaehr/"),
    "ft_raten": ("Finanztip – Ratenzahlung in der Kfz-Versicherung (im Schnitt 4–9 % Aufschlag)",
                 "https://finanztip.de/kfz-versicherung/ratenzahlung/"),
    "vzhh_raten": ("Verbraucherzentrale Hamburg – Versicherungsbeiträge jährlich oder monatlich zahlen?",
                   "https://www.vzhh.de/themen/versicherungen/lebens-rentenversicherung/versicherungsbeitraege-jaehrlich-monatlich-zahlen"),
    "vvg40": ("§ 40 VVG – Kündigung bei Prämienerhöhung", "https://www.gesetze-im-internet.de/vvg_2008/__40.html"),
    "vz_kuendigen": ("Verbraucherzentrale NRW – Kündigen wegen Beitragserhöhung (PKV: 2 Monate)",
                     "https://www.verbraucherzentrale.nrw/Kuendigung-von-Versicherungsvertraegen-2"),
    "wg_faktor": ("Anpassungsfaktor Wohngebäude 2026 (+4,21 %)",
                  "https://www.transparent-beraten.de/ratgeber/wohngebaeudeversicherung-teurer-was-tun/"),
    "cosmos_faktor": ("Kein Sonderkündigungsrecht bei reiner Indexanpassung, wohl aber bei mehr als dem Anpassungsfaktor",
                      "https://www.cosmosdirekt.de/wohngebaeudeversicherung/anpassungsfaktor/"),
    "hausrat_qm": ("Hausrat: Versicherungssumme meist 650 € je m² mit Unterversicherungsverzicht",
                   "https://www.verbraucherzentrale.nrw/Hausratversicherung"),
    "hausrat_kosten": ("Hausrat: Beiträge meist 50–250 € im Jahr",
                       "https://www.impuls.com/haftung-vermoegen/hausratversicherung-kosten"),
    "elementar": ("Eckpunkte BMJV/BMF vom 21.10.2026 zur Elementarschadenversicherung (noch kein Gesetz)",
                  "https://www.cash-online.de/a/wird-die-elementarversicherung-pflicht-bmjv-und-bmf-legen-eckpunkte-vor-729558/"),
    "kfz_index": ("Verivox Kfz-Versicherungsindex 2026: günstige Tarife +7 % (Vollkasko +8 %)",
                  "https://www.verivox.de/kfz-versicherung/nachrichten/autofahren-wird-noch-teurer-kfz-versicherungspreise-7-prozent-ueber-dem-vorjahr-1121343/"),
    "zahn": ("Zahnzusatz: gute Tarife für Erwachsene ab 7,05 € im Monat (CHECK24, 09/2026)",
             "https://www.check24.de/zahnzusatzversicherung/"),
    "garantiezins": ("Höchstrechnungszins der Lebensversicherung (DAV)",
                     "https://aktuar.de/content/PDF/Fachwissen/H%C3%B6chstrechnungszins_in_der_Lebensversicherung.pdf"),
    "sparerpb": ("Sparer-Pauschbetrag 1.000 € / 2.000 € (Stand 2026)", "https://www.verivox.de/geldanlage/themen/sparer-pauschbetrag/"),
    "frist": ("Finanzamt NRW – Abgabepflichten und -fristen", "https://www.finanzamt.nrw.de/steuerinfos/weitere-themen/steuererklaerung/abgabepflichten-und-fristen"),
    "vorsorge": ("Sonstige Vorsorgeaufwendungen: Höchstbetrag 1.900 € (Arbeitnehmer) / 2.800 €",
                 "https://www.vlh.de/wissen-service/steuer-abc/diese-versicherungen-koennen-sie-absetzen.html"),
    "krypto_steuer": ("Krypto: steuerfrei nach einem Jahr, Freigrenze 1.000 € seit 2024, Staking 256 €",
                      "https://www.cash-online.de/a/kryptowerte-und-steuern-worauf-privatanleger-jetzt-besonders-achten-muessen-716550/"),
    "krypto_kosten": ("Stiftung Warentest – Krypto-Broker: 1,50 € bis 15 € für 1.000 € Bitcoin",
                      "https://www.test.de/kryptowaehrungen-kaufen-krypto-broker-im-vergleich-5926645-0/"),
    "coinbase_adv": ("Coinbase Advanced: 0,40 % Maker / 0,60 % Taker, ohne Spread",
                     "https://brokerchooser.com/de/broker-reviews/coinbase-review"),
    "wop": ("Wohnungsbauprämie: Einkommensgrenze 35.000 € / 70.000 € (zvE), 10 % Prämie",
            "https://www.ihre-vorsorge.de/altersvorsorge-lexikon/w/wohnungsbaupraemie"),
    "wop_antrag": ("Finanztip – Wohnungsbauprämie (Antrag bis zu zwei Jahre rückwirkend)",
                   "https://finanztip.de/bausparvertrag/wohnungsbaupraemie/"),
    "avd": ("Altersvorsorgereformgesetz: Altersvorsorgedepot ab 1.1.2027", "https://finanztip.de/altersvorsorge/altersvorsorgedepot/"),
    "daytrading": ("Chague/De-Losso/Giovannetti: Day Trading for a Living? (97 % der Dauer-Daytrader mit Verlust)",
                   "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101"),
    "risikoleben": ("CHECK24 – Laufzeit der Risikolebensversicherung (bis jüngstes Kind 25 / Kredit getilgt)",
                    "https://www.check24.de/risikolebensversicherung/lexikon/tarifbeitrag"),
    "vz_bu": ("Verbraucherzentrale – über 90 % werden durch Krankheit berufsunfähig",
              "https://www.verbraucherzentrale.nrw/node/13888"),
    "bav": ("SV-Freiheit der Entgeltumwandlung bis 4 % der BBG (2026: 4.056 €)", ""),
    "vpi": ("Destatis – Verbraucherpreisindex (2020 = 100), Inflationsrate 2025: +2,2 %",
            "https://www.destatis.de/DE/Presse/Pressemitteilungen/2026/01/PD26_019_611.html"),
    "krypto_verlust": ("Verluste aus privaten Veräußerungsgeschäften sind nur mit Gewinnen derselben Art verrechenbar "
                       "(§ 23 Abs. 3 EStG)", "https://www.gesetze-im-internet.de/estg/__23.html"),
    "fsa": ("Freistellungsauftrag: bei Ehepaaren gemeinsam bis 2.000 €, auf mehrere Banken verteilbar",
            "https://www.finanztip.de/freistellungsauftrag/"),
    "bav_zuschuss": ("§ 1a Abs. 1a BetrAVG – Arbeitgeberzuschuss 15 % bei Entgeltumwandlung",
                     "https://www.gesetze-im-internet.de/betravg/__1a.html"),
}


def quelle(schluessel: str) -> dict[str, str] | None:
    q = Q.get(schluessel)
    return {"name": q[0], "url": q[1]} if q else None


# ---------------------------------------------------------------- Kategorien (feste Reihenfolge = Farbreihenfolge)

KATEGORIEN: dict[str, str] = {
    "haus": "Haus & Wohnen",
    "haftung": "Haftung & Recht",
    "fahrzeug": "Fahrzeuge",
    "gesundheit": "Gesundheit & Pflege",
    "existenz": "Unfall & Existenz",
    "vorsorge": "Vorsorge & Sparen",
    "sonstige": "Sonstige",
}

# ---------------------------------------------------------------- Sparten

# bewertung: existenziell | wichtig | sinnvoll | situativ | verzichtbar
# art: versicherung | vorsorge | sparen
# steuer: sonstige (Anlage Vorsorgeaufwand, sonstige Vorsorgeaufwendungen) | kv_zusatz (Wahl-/Zusatzleistungen KV/PV)
#         | haftpflicht_anteil | altvertrag | bav | keine | kapital (Zinsen = Kapitalerträge)
SPARTEN: dict[str, dict[str, Any]] = {
    "haftpflicht": {"name": "Privathaftpflicht", "kat": "haftung", "bewertung": "existenziell", "steuer": "sonstige"},
    "tierhalter": {"name": "Tierhalterhaftpflicht", "kat": "haftung", "bewertung": "wichtig", "steuer": "sonstige"},
    "rechtsschutz": {"name": "Rechtsschutz", "kat": "haftung", "bewertung": "sinnvoll", "steuer": "keine"},
    "wohngebaeude": {"name": "Wohngebäude", "kat": "haus", "bewertung": "existenziell", "steuer": "keine"},
    "hausrat": {"name": "Hausrat", "kat": "haus", "bewertung": "sinnvoll", "steuer": "keine"},
    "glas": {"name": "Glas", "kat": "haus", "bewertung": "verzichtbar", "steuer": "keine"},
    "internet": {"name": "Internetschutz", "kat": "haus", "bewertung": "situativ", "steuer": "keine"},
    "kfz": {"name": "Kfz", "kat": "fahrzeug", "bewertung": "existenziell", "steuer": "haftpflicht_anteil",
            "kuendigung_monate": 1},
    "kranken_zusatz": {"name": "Krankenzusatz", "kat": "gesundheit", "bewertung": "situativ", "steuer": "kv_zusatz"},
    "zahnzusatz": {"name": "Zahnzusatz", "kat": "gesundheit", "bewertung": "situativ", "steuer": "kv_zusatz"},
    "pflege": {"name": "Pflegezusatz", "kat": "gesundheit", "bewertung": "sinnvoll", "steuer": "kv_zusatz"},
    "auslandsreise": {"name": "Auslandsreise-Kranken", "kat": "gesundheit", "bewertung": "wichtig", "steuer": "kv_zusatz"},
    "reise": {"name": "Reiserücktritt/-gepäck", "kat": "sonstige", "bewertung": "situativ", "steuer": "keine"},
    "unfall": {"name": "Unfall", "kat": "existenz", "bewertung": "situativ", "steuer": "sonstige"},
    "unfall_br": {"name": "Unfall mit Beitragsrückgewähr", "kat": "existenz", "bewertung": "verzichtbar",
                  "steuer": "sonstige", "art": "vorsorge"},
    "bu": {"name": "Berufsunfähigkeit", "kat": "existenz", "bewertung": "existenziell", "steuer": "sonstige"},
    "risikoleben": {"name": "Risikoleben", "kat": "existenz", "bewertung": "wichtig", "steuer": "sonstige"},
    "sterbegeld": {"name": "Sterbegeld", "kat": "existenz", "bewertung": "verzichtbar", "steuer": "sonstige"},
    "restschuld": {"name": "Restschuld", "kat": "existenz", "bewertung": "verzichtbar", "steuer": "keine"},
    "geraete": {"name": "Handy-/Geräteversicherung", "kat": "sonstige", "bewertung": "verzichtbar", "steuer": "keine"},
    "kapitalleben": {"name": "Kapital-/Fondspolice", "kat": "vorsorge", "bewertung": "situativ", "steuer": "altvertrag",
                     "art": "vorsorge"},
    "rente_privat": {"name": "Private Rente", "kat": "vorsorge", "bewertung": "situativ", "steuer": "keine",
                     "art": "vorsorge"},
    "bav": {"name": "Betriebsrente (bAV)", "kat": "vorsorge", "bewertung": "sinnvoll", "steuer": "bav", "art": "vorsorge"},
    "riester": {"name": "Riester", "kat": "vorsorge", "bewertung": "situativ", "steuer": "riester", "art": "vorsorge"},
    "ruerup": {"name": "Rürup/Basisrente", "kat": "vorsorge", "bewertung": "situativ", "steuer": "basis", "art": "vorsorge"},
    "bausparen": {"name": "Bausparen", "kat": "vorsorge", "bewertung": "situativ", "steuer": "kapital", "art": "sparen"},
    "depot": {"name": "Depot/Fonds", "kat": "vorsorge", "bewertung": "situativ", "steuer": "kapital", "art": "sparen"},
    "tagesgeld": {"name": "Tages-/Festgeld", "kat": "vorsorge", "bewertung": "situativ", "steuer": "kapital",
                  "art": "sparen"},
    "krypto": {"name": "Krypto", "kat": "vorsorge", "bewertung": "situativ", "steuer": "krypto", "art": "sparen"},
    "drv": {"name": "Gesetzliche Rente", "kat": "vorsorge", "bewertung": "pflicht", "steuer": "keine", "art": "vorsorge"},
    "sonstige": {"name": "Sonstige", "kat": "sonstige", "bewertung": "situativ", "steuer": "keine"},
}

# Sparten, die eher eine Person betreffen (sonst: ganzer Haushalt bzw. Objekt)
PERSONEN_SPARTEN = {"unfall", "unfall_br", "bu", "risikoleben", "kranken_zusatz", "zahnzusatz", "pflege", "sterbegeld",
                    "kapitalleben", "rente_privat", "bav", "riester", "ruerup", "auslandsreise", "bausparen"}
HAUSHALT_SPARTEN = {"haftpflicht", "rechtsschutz", "wohngebaeude", "hausrat", "glas", "internet", "tierhalter"}


def sparte_name(s: str) -> str:
    return SPARTEN.get(s, {}).get("name", s)


def kategorie(s: str) -> str:
    return SPARTEN.get(s, {}).get("kat", "sonstige")


def art_von(s: str) -> str:
    return SPARTEN.get(s, {}).get("art", "versicherung")


# ---------------------------------------------------------------- Richtwerte (€/Jahr, Familie/Haushalt)

# guenstig: so viel kosten gute Angebote mindestens; typisch_bis: üblicher oberer Rand; teuer_ab: auffällig teuer.
RICHTWERTE: dict[str, dict[str, Any]] = {
    "haftpflicht": {"guenstig": 48, "typisch_bis": 100, "teuer_ab": 150, "q": "test_phv",
                    "text": "Sehr gute Privathaftpflicht-Tarife gibt es laut Stiftung Warentest ab 48 € im Jahr, "
                            "auch mit Extra-Schutz meist für höchstens 100 €."},
    "rechtsschutz": {"guenstig": 299, "typisch_bis": 400, "teuer_ab": 600, "q": "test_rs",
                     "text": "Gute Pakete Privat/Beruf/Verkehr mit 150 € Selbstbeteiligung kosten laut Stiftung "
                             "Warentest 299 bis 978 € im Jahr; unter 400 € ist guter Schutz möglich. Zusatzbausteine "
                             "(z. B. Wohnen/Immobilie) kosten extra."},
    "hausrat": {"guenstig": 50, "typisch_bis": 250, "teuer_ab": 350, "q": "hausrat_kosten",
                "text": "Hausratbeiträge liegen meist zwischen 50 und 250 € im Jahr – abhängig von Wohnfläche, Ort und "
                        "Bausteinen (z. B. Fahrrad, Elementar)."},
    "auslandsreise": {"guenstig": 8, "typisch_bis": 30, "teuer_ab": 60, "q": "ft_ausland",
                      "text": "Gute Auslandsreise-Krankenversicherungen kosten 10 bis 30 € im Jahr, Familien sehr gut "
                              "ab etwa 30 €."},
    "zahnzusatz": {"guenstig": 85, "typisch_bis": 420, "teuer_ab": 600, "q": "zahn", "pro_person": True,
                   "altersabhaengig": True,
                   "text": "Gute Zahnzusatztarife für Erwachsene gibt es ab etwa 7 € im Monat; der Beitrag steigt mit "
                           "dem Alter und der Erstattungshöhe."},
    "unfall": {"guenstig": 100, "typisch_bis": 200, "teuer_ab": 300, "q": "test_unfall", "pro_person": True,
               "text": "Guten Unfallschutz für Erwachsene gibt es laut Stiftung Warentest ab rund 100 € im Jahr; "
                       "für Kinder deutlich günstiger."},
}

# Unterjährige Zahlweise: typischer Aufschlag gegenüber jährlicher Zahlung (Finanztip, Kfz-Studie)
RATENZUSCHLAG = {"monatlich": 0.08, "vierteljährlich": 0.07, "halbjährlich": 0.04}
ZAHLUNGEN_PRO_JAHR = {"monatlich": 12, "vierteljährlich": 4, "halbjährlich": 2, "jährlich": 1, "einmalig": 0}

# Anpassungsfaktor Wohngebäude (VGB 2000+) – Veränderung zum Vorjahr
ANPASSUNGSFAKTOR_WG = {2024: 0.075, 2026: 0.0421}
KFZ_INDEX = {2026: 0.07}

# Verbraucherpreisindex Deutschland, Jahresdurchschnitt (2020 = 100) – für „Preis gegenüber Inflation“
VPI = {2019: 99.5, 2020: 100.0, 2021: 103.1, 2022: 110.2, 2023: 116.7, 2024: 119.3, 2025: 121.9}

# ---------------------------------------------------------------- Höchstrechnungszins (Garantiezins) nach Vertragsbeginn

GARANTIEZINS = [
    ("1942-01-01", 3.0), ("1987-01-01", 3.5), ("1994-07-01", 4.0), ("2000-07-01", 3.25), ("2004-01-01", 2.75),
    ("2007-01-01", 2.25), ("2012-01-01", 1.75), ("2015-01-01", 1.25), ("2017-01-01", 0.9), ("2022-01-01", 0.25),
    ("2025-01-01", 1.0),
]


def garantiezins(beginn: str | None) -> float | None:
    if not beginn:
        return None
    wert = None
    for ab, zins in GARANTIEZINS:
        if beginn >= ab:
            wert = zins
    return wert


# ---------------------------------------------------------------- Steuerwerte (Stand 2026)

STEUER = {
    "sparerpauschbetrag": {"einzeln": 1000, "zusammen": 2000},
    "freigrenze_23": 1000,  # private Veräußerungsgeschäfte (Krypto, Gold …), je Person, seit 2024
    "freigrenze_22_3": 256,  # sonstige Leistungen (z. B. Staking, Lending)
    "vorsorge_hoechst_an": 1900,
    "vorsorge_hoechst_selbst": 2800,
    "wop_grenze": {"einzeln": 35000, "zusammen": 70000},
    "wop_max_sparbetrag": {"einzeln": 700, "zusammen": 1400},
    "wop_satz": 0.10,
    "anspz_grenze": {"einzeln": 40000, "zusammen": 80000},
    "bav_sv_frei": 4056,
    "bav_steuer_frei": 8112,
    "pflege_bahr_zulage_monat": 5.0,
}


def abgabefrist(jahr: int, beraten: bool = False) -> str:
    """Frist für die Steuererklärung des Jahres ``jahr`` (Pflichtveranlagung)."""
    if beraten:
        return f"{jahr + 2}-02-28"
    return f"{jahr + 1}-07-31"


# ---------------------------------------------------------------- Geldanlage-Wissen (sachlich, keine Empfehlung)

ANLAGE_WISSEN = [
    {
        "titel": "Tagesgeld und Festgeld",
        "text": "Einlagen sind in der EU je Person und Bank bis 100.000 € gesetzlich abgesichert. Zinsen sind "
                "Kapitalerträge: bis zum Sparer-Pauschbetrag (1.000 €, bei Zusammenveranlagung 2.000 €) "
                "steuerfrei, wenn ein Freistellungsauftrag vorliegt.",
        "risiko": "niedrig", "verfuegbar": "Tagesgeld täglich, Festgeld erst zum Laufzeitende",
    },
    {
        "titel": "Bundeswertpapiere und Geldmarktfonds",
        "text": "Geldmarktfonds/-ETFs bilden kurzfristige Zinsen nach und sind täglich handelbar; sie sind "
                "Sondervermögen, aber nicht über die Einlagensicherung geschützt. Bundeswertpapiere lassen sich über "
                "Banken und Broker kaufen.",
        "risiko": "niedrig bis mittel", "verfuegbar": "börsentäglich",
    },
    {
        "titel": "Breit gestreute Aktien-ETFs",
        "text": "Langfristig höhere Ertragschancen, aber deutliche Schwankungen. Laufende Kosten breiter Index-ETFs "
                "liegen oft bei 0,1–0,3 % im Jahr, aktiv gemanagte Fonds häufig bei 1–2 %. Ab 2027 gibt es das "
                "staatlich geförderte Altersvorsorgedepot.",
        "risiko": "mittel bis hoch", "verfuegbar": "börsentäglich", "q": "avd",
    },
    {
        "titel": "Daytrading",
        "text": "Eine Studie mit allen 19.646 neuen Daytradern im brasilianischen Terminmarkt (2013–2015) fand: 97 % "
                "derer, die länger als 300 Tage durchhielten, machten Verlust; nur 1,1 % verdienten mehr als den "
                "Mindestlohn. Gewinne sind zudem voll steuerpflichtig.",
        "risiko": "sehr hoch", "verfuegbar": "–", "q": "daytrading",
    },
    {
        "titel": "Bitcoin und andere Kryptowerte",
        "text": "Sehr hohe Schwankungen. Gewinne sind nach mehr als einem Jahr Haltedauer steuerfrei, davor "
                "steuerpflichtig (Freigrenze 1.000 € im Jahr für alle privaten Veräußerungsgeschäfte). Seit Juli 2026 "
                "dürfen in der EU nur Anbieter mit MiCA-Lizenz Kryptodienste anbieten.",
        "risiko": "sehr hoch", "verfuegbar": "jederzeit", "q": "krypto_steuer",
    },
]

KRYPTO_TIPPS = [
    "Gebühren entscheiden mit: Beim einfachen Kauf über die App zahlst du Gebühr und Spread, bei Coinbase Advanced "
    "(Orderbuch) 0,40 % (Maker) bzw. 0,60 % (Taker) ohne Spread. Stiftung Warentest fand für eine 1.000-€-"
    "Bitcoin-Order Kosten zwischen 1,50 € und 15 €.",
    "Steuerlich zählt jede Kaufrate einzeln: Jede Sparplan-Rate wird nach mehr als einem Jahr steuerfrei verkaufbar "
    "(Reihenfolge: zuerst gekauft, zuerst verkauft – je Wallet).",
    "Verkaufen innerhalb eines Jahres: Liegen alle Gewinne aus privaten Veräußerungsgeschäften im Jahr unter "
    "1.000 €, bleiben sie steuerfrei (Freigrenze je Person – sie gilt für den, dem die Coins gehören). Wird "
    "sie auch nur um einen Cent überschritten, ist der ganze Gewinn steuerpflichtig.",
    "Staking- oder Lending-Erträge sind sonstige Einkünfte (Freigrenze 256 € im Jahr) und gehören in die "
    "Steuererklärung (Anlage SO).",
    "Sicherheit: Nur Anbieter mit MiCA-Lizenz nutzen, Zwei-Faktor-Anmeldung mit App oder Passkey, für größere "
    "Beträge ein eigenes Hardware-Wallet. Niemand Seriöses fragt nach Wiederherstellungswörtern.",
]
