"""Tarife und Originalwortlaut (erfundene Beispiele, keine echten Daten)."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import auslesen, tarife, vertraege

# Nachtrag einer Sachversicherung: Beitragsrechnung, Abschnitte je Sparte, Leistungsübersicht
SACH = """Muster Versicherung AG
Beispielweg 1, 12345 Musterstadt
Sie erhalten heute Ihren Änderungsnachtrag
KOMPAKTflex Nr. 12345678901
Muster Versicherung AG
Nachtrag 2
Versicherungs-Nr.: 12345678901
vom 01.03.2026, Seite 1
Beitragsrechnung
KOMPAKTflex
Wohngebäudeversicherung
Versicherungsort: 12345 Musterstadt, Beispielweg 1
Wohngebäude KOMPAKTflex
Baustein Premium
Baustein Elementar
Versicherte Gefahren:
Feuer (Brand, Blitzschlag, Explosion), Leitungswasser (Rohrbruch, Frost) und Sturm/Hagel
Die Versicherungsteuer in Höhe von 19% wird auf den Nettobeitrag von 10,00 EUR erhoben.
Beitrag Wohngebäudeversicherung monatlich 11,90 EUR
Glasversicherung
Versicherungsort: 12345 Musterstadt, Beispielweg 1
Gebäudeverglasung
Mobiliarverglasung
Die Versicherungsteuer in Höhe von 19% wird auf den Nettobeitrag von 2,00 EUR erhoben.
Beitrag Glasversicherung monatlich 2,38 EUR
Gesamtbeitrag monatlich 14,28 EUR
a1b2c3d4-0000-11ef-9334-0a580a5eb06f/3/20/
*ABCD XY123 12345678901 11*
Muster Versicherung AG
Nachtrag 2
Versicherungs-Nr.: 12345678901
vom 01.03.2026, Seite 5
Wohngebäudeversicherung
Wann beginnt Ihr Vertrag?
Versicherungsbeginn 01.06.2024
Was ist versichert?
Versichert ist das beschriebene Gebäude.
Es besteht Versicherungsschutz ohne Höchstentschädigungsgrenzen für den Wiederaufbau des versi-
cherten Gebäudes samt Zubehör und für die Reparatur beschädigter Teile auf dem Grundstück.
Die Einzelheiten sind in den Versicherungsbedingungen geregelt.
Versicherungsschutz besteht gegen Schäden durch Feuer (Brand, Blitzschlag, Explosion), Leitungs-
wasser (Rohrbruch, Frost) und Sturm/Hagel.
Risikoangaben zu Ihrem Versicherungsschutz
Versicherungsort: 12345 Musterstadt, Beispielweg 1
Wohnfläche: 120 qm
Welchen Versicherungsschutz haben Sie gewählt?
Übersicht
Wohngebäude KOMPAKTflex versichert
Baustein Premium versichert
Baustein Elementar versichert
Baustein Notfallservice nicht versichert
Informationen zum Versicherungsumfang entnehmen Sie bitte der beigefügten Leistungsübersicht zur
Wohngebäudeversicherung.
Selbstbeteiligung
Vereinbarte Selbstbeteiligung je Versicherungsfall keine
Ihre Vertragsgrundlagen
Die gegenseitigen Rechte und Pflichten regeln sich nach dem Antrag und den Bedingungen.
- Allgemeine Wohngebäudeversicherungsbedingungen (01.2024)
- Besondere Bedingungen für den Wohngebäude-Baustein Premium (01.2024)
Muster Versicherung Aktiengesellschaft L Musterallee 1 L Postanschrift: 12345 Musterstadt
Sitz der Gesellschaft: Musterstadt L Handelsregister Musterstadt HR B Nr. 1
Vorsitzender des Aufsichtsrats: Erika Beispiel; Vorstand: Max Muster, Vorsitzender;
Dr. Lena Probe, Tom Test.
Glasversicherung
Wann beginnt Ihr Vertrag?
Versicherungsbeginn 01.06.2024
Was ist versichert?
Bruch von Glasscheiben in Wohnräumen.
Welchen Versicherungsschutz haben Sie gewählt?
Übersicht
Gebäudeverglasung versichert
Mobiliarverglasung versichert
Selbstbeteiligung
Vereinbarte Selbstbeteiligung je Versicherungsfall keine
Ihre Vertragsgrundlagen
Die gegenseitigen Rechte und Pflichten regeln sich nach dem Antrag und den Bedingungen.
- Allgemeine Glasversicherungsbedingungen (01.2024)
Leistungsübersicht Wohngebäudeversicherung
Im Versicherungsfall sind folgende Leistungen mitversichert, sofern die Gefahren gewählt wurden.
Wohngebäude KOMPAKTflex
Was ist versichert?
Mut- und böswillige Beschädigung bis 2.000 EUR
Schäden durch Nagetiere bis 300 EUR
Baustein Premium
Was ist versichert?
höhere Entschädigungsgrenzen
Mut- und böswillige Beschädigung bis 8.000 EUR
Gebäudeverglasung
Was ist versichert?
Bruch von Scheiben bis 1.000 EUR
Verletzung von Anzeigepflichten
Unvollständige Angaben können zum Verlust des Versicherungsschutzes führen.
"""

KFZ = """Muster Versicherung AG
Versicherungsschein
Kfz-Versicherung Nr. 99887766554 für das Fahrzeug MS-XY 123
Kfz-Versicherung
Wie lange läuft Ihr Vertrag?
Versicherungsbeginn 01.01.2020
Versicherungsablauf 01.01.2027
Übersicht Kfz-Versicherung
Rechtlich selbstständige Verträge SF-Klasse Beitrag inkl. Vers. Steuer
Kfz-Haftpflichtversicherung 12 250,00 EUR
Kaskoversicherung 400,00 EUR
Gesamtbeitrag in Euro jährlich 650,00 EUR
Welchen Versicherungsschutz haben Sie gewählt?
Kfz-Haftpflichtversicherung komfort plus
Für Schäden, die Sie mit Ihrem Fahrzeug Anderen zufügen
50 Millionen Euro pauschal,
für Personenschäden maximal 8 Mio. Euro je geschädigter Person 250,00 EUR
Kaskoversicherung komfort plus
Für Schäden an Ihrem Fahrzeug
Vollkasko mit 300 Euro Selbstbeteiligung, Teilkasko mit 150 Euro Selbstbeteiligung 400,00 EUR
Bemerkungen
Schadenfreie Jahre bei anderen Versicherern werden angerechnet, wenn eine Bescheinigung vorliegt.
Ihre Vertragsgrundlagen
Die gegenseitigen Rechte und Pflichten regeln sich nach dem Antrag, den gesetzlichen Bestimmungen
und den Bedingungen.
Allgemeine Bedingungen für die Kfz-Versicherung (AKB) komfort plus, Stand: 01.01.2026
Die Bedingungen liegen dem Dokument nicht bei.
Fahrzeugverwendung
Wird das Fahrzeug anders verwendet, kann der Versicherungsschutz entfallen.
"""

_PROSA = ("Wir zahlen für Schäden, die bei Gebrauch des Fahrzeugs entstehen, im Rahmen der vereinbarten Summen.\n"
          * 6)
AKB = ("""Antrag Kfz-Versicherung
Kfz-Versicherung Nr. 99887766554
Allgemeine Bedingungen für die Kfz-Versicherung (AKB) komfort plus
Inhaltsübersicht
A.1 Kfz-Haftpflichtversicherung – für Schäden, die Sie mit Ihrem Fahrzeug Anderen zufügen
A.1.1 Was ist versichert?
A.2 Kaskoversicherung – für Schäden an Ihrem Fahrzeug
A.2.1 Was ist versichert?
A.3 Schutzbrief – Hilfe für unterwegs
B Beginn des Vertrags
A.1 Kfz-Haftpflichtversicherung – für Schäden, die Sie mit Ihrem Fahrzeug Anderen zufügen
A.1.1 Was ist versichert?
""" + _PROSA + """A.2 Kaskoversicherung – für Schäden an Ihrem Fahrzeug
A.2.1 Was ist versichert?
""" + _PROSA + """A.2.2.1 Welche Ereignisse sind in der Teilkasko versichert?
Brand und Explosion, Entwendung, Sturm, Hagel, Blitzschlag und Überschwemmung sind versichert.
A.3 Schutzbrief – Hilfe für unterwegs
""" + _PROSA + """B Beginn des Vertrags und vorläufiger Versicherungsschutz
Der Versicherungsschutz beginnt mit der Zahlung des ersten Beitrags, wie es hier vereinbart ist.
""")

KRANKEN = """Muster Krankenversicherung AG
Kranken-/Pflege-Versicherung Nr. 12345678 9X - Bitte immer angeben
Nachtrag zum Versicherungsschein
Tarif/ Tagegeld/ Monatsbeitrag Monatsbeitrag Änderungsgründe
Stufe Pflegegeld/ bisher neu
Summe
Versicherung ab 01.01.2027:
PFLEGEplus/ 30 300,00 20,00 22,00 1
ZAHN Komfort 30,00 33,00 83
Monatsbeitrag 50,00 55,00
Kurzerläuterung zu den oben genannten Tarifen:
PFLEGEplus, Vertragsgrundlage 1 2
Ergänzende Pflegeversicherung (Pflege-Bahr). Das monatliche Pflegegeld wird bei Pflegegrad 5 zu 100%
ausgezahlt, bei Grad 4 zu 80%.
VN123
Muster Krankenversicherung AG Musterallee 1, Postanschrift: 12345 Musterstadt
Vorsitzender des Aufsichtsrats: Max Muster; Vorstand: Erika Beispiel
Dr. Lena Probe, Tom Test, Anna Muster
Bankverbindung: Musterbank, IBAN DE00 0000 0000 0000 0000 00, BIC MUSTDEFFXXX
hfort, Vertragsgrundlage 3, 4
Zahnzusatzversicherung für gesetzlich Versicherte
(Probe)
"""


def _tarif(liste, schluessel):
    return next(t for t in liste if t["schluessel"] == schluessel)


def test_zeilen_ohne_seitenraender():
    z = tarife.zeilen(SACH)
    assert not any("Seite 5" in s or s.startswith("*ABCD") or "/3/20/" in s or "Handelsregister" in s
                   or s.startswith("Dr. Lena") for s in z)
    assert "Wohngebäudeversicherung" in z and "Muster Versicherung AG" not in z


def test_sach_tarife():
    t = {x["schluessel"]: x for x in tarife.lesen(SACH)}
    wg = t["wohngebaeude"]
    assert wg["name"] == "Wohngebäude KOMPAKTflex" and wg["sparte"] == "wohngebaeude" and wg["abschnitt"]
    assert wg["gefahren"] == ["Feuer (Brand, Blitzschlag, Explosion)", "Leitungswasser (Rohrbruch, Frost)", "Sturm/Hagel"]
    assert wg["merkmale"] == [["Baustein Premium", True], ["Baustein Elementar", True],
                              ["Baustein Notfallservice", False]]
    assert wg["sb"] == "keine" and len(wg["grundlagen"]) == 2
    assert wg["versichert"].startswith("Versichert ist das beschriebene Gebäude. Es besteht Versicherungsschutz")
    assert "versicherten Gebäudes" in wg["versichert"] and "Einzelheiten" not in wg["versichert"]
    gl = t["glas"]
    assert gl["name"] == "Glasversicherung"
    assert gl["merkmale"] == [["Gebäudeverglasung", True], ["Mobiliarverglasung", True]]


def test_sach_originaltext():
    wg = _tarif(tarife.lesen(SACH), "wohngebaeude")
    teile = tarife.originaltext(SACH, wg, "12345678901")
    assert [x["titel"] for x in teile] == ["Abschnitt im Dokument", "Leistungsübersicht"]
    abschnitt = teile[0]["bloecke"]
    assert abschnitt[0] == {"t": "h", "x": "Wohngebäudeversicherung"}
    assert {"t": "h", "x": "Was ist versichert?"} in abschnitt
    assert {"t": "nein", "x": "Baustein Notfallservice"} in abschnitt
    assert {"t": "li", "x": "Allgemeine Wohngebäudeversicherungsbedingungen (01.2024)"} in abschnitt
    # Trennstrich am Zeilenende geschlossen, Absatz zusammengefügt
    assert any(b["t"] == "p" and "des versicherten Gebäudes samt Zubehör" in b["x"] for b in abschnitt)
    lue = teile[1]["bloecke"]
    texte = [b["x"] for b in lue]
    assert texte[0] == "Leistungsübersicht Wohngebäudeversicherung"
    assert {"t": "wert", "x": "Mut- und böswillige Beschädigung", "w": "bis 8.000 EUR"} in lue
    assert not any(b["x"] == "Bruch von Scheiben" for b in lue)
    glas = tarife.originaltext(SACH, _tarif(tarife.lesen(SACH), "glas"))
    assert [x["titel"] for x in glas] == ["Abschnitt im Dokument", "Leistungsübersicht"]
    assert {"t": "wert", "x": "Bruch von Scheiben", "w": "bis 1.000 EUR"} in glas[1]["bloecke"]
    assert not any("Anzeigepflichten" in b["x"] for b in glas[1]["bloecke"])


def test_tabelle_der_leistungsuebersicht():
    """Werte der zweiten Spalte stehen beim Lesen oft zwischen den umbrochenen Zeilen der ersten."""
    zeilen = ["wenn es brennt ... und Sie die Gefahr \"Feuer\" versichert haben", "Brand versichert",
              "Ladestationen am Gebäude be-", "versichert", "festigt",
              "Rohre außerhalb des", "bis 10.000 EUR", "Gebäudes auf dem Grundstück",
              "bis 150 EUR am Tag,", "Hotelkosten für Haustiere", "max. 150 Tage",
              "Leerstand des sonst bewohnten", "bis 6 Monate", "Hauses",
              "Schäden durch Nagetiere bis 500 EUR", "Baustein Komfort", "Was ist versichert?",
              "höhere Entschädigungsgrenzen", "Graffiti bis 8.000 EUR"]
    b = tarife.bloecke(zeilen, tabelle=True)
    assert b == [
        {"t": "h", "x": "wenn es brennt ... und Sie die Gefahr \"Feuer\" versichert haben"},
        {"t": "ja", "x": "Brand"},
        {"t": "ja", "x": "Ladestationen am Gebäude befestigt"},
        {"t": "wert", "x": "Rohre außerhalb des Gebäudes auf dem Grundstück", "w": "bis 10.000 EUR"},
        {"t": "wert", "x": "Hotelkosten für Haustiere", "w": "bis 150 EUR am Tag, max. 150 Tage"},
        {"t": "wert", "x": "Leerstand des sonst bewohnten Hauses", "w": "bis 6 Monate"},
        {"t": "wert", "x": "Schäden durch Nagetiere", "w": "bis 500 EUR"},
        {"t": "h", "x": "Baustein Komfort"}, {"t": "h", "x": "Was ist versichert?"},
        {"t": "h", "x": "höhere Entschädigungsgrenzen"},
        {"t": "wert", "x": "Graffiti", "w": "bis 8.000 EUR"}]
    # Fließtext: Zeile endet mit „des“ → geht weiter, „100%“ mit kleinem Anschluss ebenso
    p = tarife.bloecke(["Es gilt, wenn die Angaben zur Ausstattung des", "Gebäudes stimmen.",
                        "Das Pflegegeld wird zu 100%", "ausgezahlt."])
    assert [x["x"] for x in p] == ["Es gilt, wenn die Angaben zur Ausstattung des Gebäudes stimmen.",
                                   "Das Pflegegeld wird zu 100% ausgezahlt."]


def test_tabelle_mit_aufzaehlungen_und_umbruechen():
    """Weitere Fälle der zweispaltigen Leistungsübersicht (erfundene Zeilen)."""
    zeilen = ["Was ist versichert?",
              "Haustiere wie Hunde, Katzen etc. versichert",  # „etc.“ am Ende ist kein Satzende
              "Wertgegenstände gesamt versichert bis 20.000 EUR",
              "davon außerhalb eines Tresors",
              "- Münzen etc. bis 1.000 EUR",
              "- Schmuck etc. bis 20.000 EUR",
              "Gutachterkosten bei Schäden über 40.000 EUR versichert",
              "versichert bis 120 EUR am Tag,", "Pensionskosten für Haustiere", "max. 100 Tage",
              # ein Wert mitten in der Aufzählung gilt für die ganze Aufzählung
              "Diebstahl aus dem Garten von", "- Wäsche", "- Gartengeräten (auch Grills)",
              "versichert bis 1.000 EUR", "- Kinderwagen", "- Gehhilfen",
              # unvollständiger Wert vor der Zeile gehört nicht zum Punkt davor
              "versichert innerhalb von Ge-", "Wasseraustritt aus Dachrinnen", "bäuden",
              "Baustein Reise", "Was ist versichert?",
              "unbefristet,", "Sachen auf Reisen (weltweit)", "versichert bis 20.000 EUR",
              # „…versicherung“ zwischen zwei Werten ist eine Zeile, keine Überschrift
              "versichert bis 20.000 EUR,", "Wertgegenstände im Rahmen der Reiseversicherung",
              "davon Münzen bis 1.500 EUR",
              # Wert schon in der ersten Zeile, Bezeichnung geht weiter; „25 km/h“ ist kein Wert
              "Schäden an aufgegebenen Fahrrädern, Fahr- versichert", "radanhängern oder Pedelecs bis 25 km/h"]
    b = tarife.bloecke(zeilen, tabelle=True)
    assert b == [
        {"t": "h", "x": "Was ist versichert?"},
        {"t": "ja", "x": "Haustiere wie Hunde, Katzen etc."},
        {"t": "wert", "x": "Wertgegenstände gesamt", "w": "bis 20.000 EUR"},
        {"t": "p", "x": "davon außerhalb eines Tresors"},
        {"t": "li", "x": "Münzen etc. bis 1.000 EUR"}, {"t": "li", "x": "Schmuck etc. bis 20.000 EUR"},
        {"t": "ja", "x": "Gutachterkosten bei Schäden über 40.000 EUR"},
        {"t": "wert", "x": "Pensionskosten für Haustiere", "w": "bis 120 EUR am Tag, max. 100 Tage"},
        {"t": "wert", "x": "Diebstahl aus dem Garten von", "w": "bis 1.000 EUR"},
        {"t": "li", "x": "Wäsche"}, {"t": "li", "x": "Gartengeräten (auch Grills)"},
        {"t": "li", "x": "Kinderwagen"}, {"t": "li", "x": "Gehhilfen"},
        {"t": "wert", "x": "Wasseraustritt aus Dachrinnen", "w": "innerhalb von Gebäuden"},
        {"t": "h", "x": "Baustein Reise"}, {"t": "h", "x": "Was ist versichert?"},
        {"t": "wert", "x": "Sachen auf Reisen (weltweit)", "w": "unbefristet, bis 20.000 EUR"},
        {"t": "wert", "x": "Wertgegenstände im Rahmen der Reiseversicherung",
         "w": "bis 20.000 EUR, davon Münzen bis 1.500 EUR"},
        {"t": "ja", "x": "Schäden an aufgegebenen Fahrrädern, Fahrradanhängern oder Pedelecs bis 25 km/h"}]
    # Spartenüberschrift ja, Satz mit „…versicherung“ am Ende nicht
    assert tarife._ist_kopf("Haus- und Grundbesitzer-Haftpflichtversicherung")
    assert not tarife._ist_kopf("Sie haben eine Hausratversicherung")


def test_tabelle_mehrzeilige_bezeichnungen():
    """Bezeichnungen über mehrere Zeilen, Werte davor, dazwischen oder in der Zeile (erfundene Zeilen)."""
    zeilen = ["Was ist versichert?",
              # Artikel am Zeilenende, Wert zwischen den Teilen, Trennstrich
              "Die im Vertrag genannten Häuser mit ihren", "Bestandteilen und Zubehör einschließlich unmit-",
              "versichert", "telbar angrenzender Terrassen",
              # einzelnes Wort nach offener Zeile vor einer Frage ist keine Überschrift
              "Pools im Gebäude oder auf dem", "versichert", "Grundstück",
              "Welche Schäden sind versichert?",
              # „innerhalb …“ gehört hier zur Bezeichnung, der Wert steht in der nächsten Zeile
              "Frostschäden an Leitungen innerhalb des Hauses", "versichert", "sowie auf dem Grundstück",
              # Bezeichnung beginnt vor dem Wert und geht mit Trennstrich weiter
              "Reparaturen in Mietwohnungen nach Feuer-, Ein-", "bruch- und Sturmschäden an Böden, Wän- versichert",
              "den und Decken",
              # Rest der Bezeichnung ohne eigenen Wert, danach eine Frage
              "Transportschäden - Beschädigung/Verlust versicherter", "versichert bis 10.000 EUR",
              "Sachen durch Unfall des Fahrzeugs",
              "Welche Kosten sind versichert?",
              # Wert in der Zeile, Bezeichnung endet auf „durch“
              "Schäden an Fahrrädern bis 25 km/h durch versichert", "Unfall des Fahrzeugs", "Erdbeben versichert",
              # Bezeichnung und Wert gehen beide in der nächsten Zeile weiter
              "Ersatz von Mietzinsen nach Unbewohnbarkeit des ab dem 31. Tag -", "eigenen Hauses max. 12 Monate",
              "Verzicht auf Kürzung bei Pflicht- bei Schäden", "verletzung bis 2.000 EUR",
              # unvollständiger Wert davor, Zeile mit unvollständigem Wert, Rest danach
              "ab dem 2. Tag -", "Nutzungsausfall (entgangene Erträge) 3 EUR/Tag - bis max.", "2 Monaten (Haftzeit)",
              # Wert in der Zeile eines Punkts gilt für die ganze Aufzählung
              "Diebstahl vom Balkon von", "- Wäsche", "- Sonnenschirmen versichert bis 800 EUR", "- Blumenkästen",
              "Maximierung der Summe 2-fach",
              "Baustein Plus", "Was ist versichert", "Garantie versichert",
              # Bezeichnung endet mit Komma, danach gleich der Wert der nächsten Zeile
              "Wasseraustritt aus Becken, Fässern,", "versichert", "Brunnen und Teichen",
              "versichert innerhalb von Ge-", "Wasseraustritt aus Rinnen", "bäuden"]
    b = tarife.bloecke(zeilen, tabelle=True)
    assert b == [
        {"t": "h", "x": "Was ist versichert?"},
        {"t": "ja", "x": "Die im Vertrag genannten Häuser mit ihren Bestandteilen und Zubehör einschließlich "
                         "unmittelbar angrenzender Terrassen"},
        {"t": "ja", "x": "Pools im Gebäude oder auf dem Grundstück"},
        {"t": "h", "x": "Welche Schäden sind versichert?"},
        {"t": "ja", "x": "Frostschäden an Leitungen innerhalb des Hauses sowie auf dem Grundstück"},
        {"t": "ja", "x": "Reparaturen in Mietwohnungen nach Feuer-, Einbruch- und Sturmschäden an Böden, Wänden und Decken"},
        {"t": "wert", "x": "Transportschäden - Beschädigung/Verlust versicherter Sachen durch Unfall des Fahrzeugs",
         "w": "bis 10.000 EUR"},
        {"t": "h", "x": "Welche Kosten sind versichert?"},
        {"t": "ja", "x": "Schäden an Fahrrädern bis 25 km/h durch Unfall des Fahrzeugs"},
        {"t": "ja", "x": "Erdbeben"},
        {"t": "wert", "x": "Ersatz von Mietzinsen nach Unbewohnbarkeit des eigenen Hauses",
         "w": "ab dem 31. Tag - max. 12 Monate"},
        {"t": "wert", "x": "Verzicht auf Kürzung bei Pflichtverletzung", "w": "bei Schäden bis 2.000 EUR"},
        {"t": "wert", "x": "Nutzungsausfall (entgangene Erträge)", "w": "ab dem 2. Tag - 3 EUR/Tag - bis max. 2 Monaten (Haftzeit)"},
        {"t": "wert", "x": "Diebstahl vom Balkon von", "w": "bis 800 EUR"},
        {"t": "li", "x": "Wäsche"}, {"t": "li", "x": "Sonnenschirmen"}, {"t": "li", "x": "Blumenkästen"},
        {"t": "wert", "x": "Maximierung der Summe", "w": "2-fach"},
        {"t": "h", "x": "Baustein Plus"}, {"t": "h", "x": "Was ist versichert"}, {"t": "ja", "x": "Garantie"},
        {"t": "ja", "x": "Wasseraustritt aus Becken, Fässern, Brunnen und Teichen"},
        {"t": "wert", "x": "Wasseraustritt aus Rinnen", "w": "innerhalb von Gebäuden"}]
    # bekannte Überschriften (Tarifname) auch ohne Frage danach
    k = tarife.bloecke(["Musterhaftpflicht KOMPAKT", "Versicherungssumme", "pauschale Summe für Personen-, Sach- und",
                        "10.000.000 EUR", "Vermögensschäden"], tabelle=True,
                       koepfe=frozenset({tarife._norm("Musterhaftpflicht KOMPAKT")}))
    assert k == [{"t": "h", "x": "Musterhaftpflicht KOMPAKT"}, {"t": "h", "x": "Versicherungssumme"},
                 {"t": "wert", "x": "pauschale Summe für Personen-, Sach- und Vermögensschäden", "w": "10.000.000 EUR"}]
    assert not any("\x1f" in str(x) for x in b + k)


def test_tabelle_gruppen_und_fortsetzungen():
    """Gruppen innerhalb der Tabelle und Fortsetzungszeilen wie in Haftpflicht-Übersichten (erfundene Zeilen)."""
    zeilen = ["Versicherungssumme", "pauschale Summe für Personen-, Sach- und", "10.000.000 EUR", "Vermögensschäden",
              "Geltungsbereich", "vorübergehender Aufenthalt weltweit ohne Begrenzung",
              "Haushalt und Familie", "Kinderbetreuung versichert",
              "Verlust fremder Schlüssel versichert bis 20.000 EUR", "und Chipkarten inkl. 7 Tage Objektschutz",
              "Freizeit und Sport", "Ausübung von Sport (außer Jagd) versichert",
              "Halten zahmer Haustiere (nicht", "Hunde und Pferde sowie das gewerbliche Halten von versichert", "Nutztieren)",
              "eigene Segelboote mit Segelfläche bis 10 qm oder", "versichert", "5 m Länge",
              "Flugmodelle und Drachen (gleich, ob", "diese versicherungspflichtig sind oder durch versichert bis 3 kg Gewicht",
              "Motoren angetrieben werden)",
              "Sonstiges", "Schäden aus Nebentätigkeit bis 10.000 versichert", "EUR",
              "aufgrund dienstlich veranlasster Tätigkeiten",
              "eingetretene Schäden gegenüber Kollegen versichert bis 3.000 EUR", "und sonstigen Dritten",
              "Rückstufung nach Schaden mit geliehenen",
              "und überlassenen Fahrzeugen: Erstattung des Schadens, der durch die Rückstufung versichert",
              "in der Kfz-Versicherung entsteht",
              "Vorsorge", "für neu hinzukommende Risiken beitragsfrei bis zur nächsten Fälligkeit und bis zur versichert",
              "Versicherungssumme",
              "Für den Umfang sind die Bedingungen in diesem", "Vertrag maßgebend."]
    assert tarife.bloecke(zeilen, tabelle=True) == [
        {"t": "h", "x": "Versicherungssumme"},
        {"t": "wert", "x": "pauschale Summe für Personen-, Sach- und Vermögensschäden", "w": "10.000.000 EUR"},
        {"t": "h", "x": "Geltungsbereich"},
        {"t": "p", "x": "vorübergehender Aufenthalt weltweit ohne Begrenzung"},
        {"t": "h", "x": "Haushalt und Familie"}, {"t": "ja", "x": "Kinderbetreuung"},
        {"t": "wert", "x": "Verlust fremder Schlüssel und Chipkarten inkl. 7 Tage Objektschutz", "w": "bis 20.000 EUR"},
        {"t": "h", "x": "Freizeit und Sport"}, {"t": "ja", "x": "Ausübung von Sport (außer Jagd)"},
        {"t": "ja", "x": "Halten zahmer Haustiere (nicht Hunde und Pferde sowie das gewerbliche Halten von Nutztieren)"},
        {"t": "ja", "x": "eigene Segelboote mit Segelfläche bis 10 qm oder 5 m Länge"},
        {"t": "wert", "x": "Flugmodelle und Drachen (gleich, ob diese versicherungspflichtig sind oder durch Motoren "
                           "angetrieben werden)", "w": "bis 3 kg Gewicht"},
        {"t": "h", "x": "Sonstiges"}, {"t": "ja", "x": "Schäden aus Nebentätigkeit bis 10.000 EUR"},
        {"t": "wert", "x": "aufgrund dienstlich veranlasster Tätigkeiten eingetretene Schäden gegenüber Kollegen und "
                           "sonstigen Dritten", "w": "bis 3.000 EUR"},
        {"t": "ja", "x": "Rückstufung nach Schaden mit geliehenen und überlassenen Fahrzeugen: Erstattung des Schadens, "
                         "der durch die Rückstufung in der Kfz-Versicherung entsteht"},
        {"t": "h", "x": "Vorsorge"},
        {"t": "ja", "x": "für neu hinzukommende Risiken beitragsfrei bis zur nächsten Fälligkeit und bis zur "
                         "Versicherungssumme"},
        {"t": "p", "x": "Für den Umfang sind die Bedingungen in diesem Vertrag maßgebend."}]


def test_beitragsrechnung_mit_weiteren_angaben():
    text = """Beitragsrechnung
Wohngebäudeversicherung
Versicherungsort: 12345 Musterstadt, Beispielweg 1
Wohngebäude KOMPAKTflex
Baustein Premium
Versicherte Gefahren:
Feuer, Leitungswasser und Sturm/Hagel
Gleitender Neuwertfaktor: 12,34
Erläuterung zu Ihrem Beitrag: Durch Anpassung ändert sich der Beitrag um 1,23 EUR.
Die Versicherungsteuer in Höhe von 19% wird erhoben.
Hausratversicherung
Hausrat KOMPAKTflex
AB12345678CD/3/6/
Beitragsrechnung
Baustein Fahrrad
Die Versicherungsteuer in Höhe von 19% wird erhoben.
Muster Versicherung AG
Versicherungsschein
Versicherungs-Nr.: 12345678901
vom 01.03.2026, Seite 2
Internetschutz
Internetschutz
Die Versicherungsteuer in Höhe von 19% wird erhoben.
"""
    t = {x["schluessel"]: x for x in tarife.lesen(text)}
    assert t["wohngebaeude"]["gefahren"] == ["Feuer", "Leitungswasser", "Sturm/Hagel"]
    assert t["hausrat"]["name"] == "Hausrat KOMPAKTflex" and t["hausrat"]["merkmale"] == [["Baustein Fahrrad", True]]
    assert t["internet"]["name"] == "Internetschutz" and "merkmale" not in t["internet"]
    assert "Versicherungsschein" not in tarife.zeilen(text)


def test_kfz_tarife_und_text():
    t = {x["schluessel"]: x for x in tarife.lesen(KFZ)}
    hp, ka = t["kfz_haftpflicht"], t["kfz_kasko"]
    assert hp["name"] == "Kfz-Haftpflichtversicherung komfort plus" and hp["beitrag"] == 250.0
    assert hp["versichert"] == "Für Schäden, die Sie mit Ihrem Fahrzeug Anderen zufügen"
    assert hp["leistungen"] == ["50 Millionen Euro pauschal, für Personenschäden maximal 8 Mio. Euro je geschädigter Person"]
    assert hp["grundlagen"] == ["Allgemeine Bedingungen für die Kfz-Versicherung (AKB) komfort plus, Stand: 01.01.2026"]
    assert ka["beitrag"] == 400.0 and ka["merkmale"] == [["Vollkasko", True], ["Teilkasko", True]]
    assert "sb" not in ka  # zwei Selbstbeteiligungen stehen in der Leistung
    assert "kfz" not in t and "name:bersichtkfzversicherung" not in t  # Übersichtstabelle ist kein Tarif
    teile = tarife.originaltext(KFZ, ka)
    assert [x["titel"] for x in teile] == ["Gewählter Versicherungsschutz", "Vertragsgrundlagen"]
    assert teile[0]["bloecke"][0] == {"t": "h", "x": "Kaskoversicherung komfort plus"}
    assert any("Stand: 01.01.2026" in b["x"] for b in teile[1]["bloecke"])
    assert not any("Fahrzeugverwendung" in b["x"] for b in teile[1]["bloecke"])


def test_bedingungen_im_antrag():
    bed = tarife.bedingungen(AKB)
    assert bed["titel"].startswith("Allgemeine Bedingungen für die Kfz-Versicherung (AKB) komfort plus")
    assert [(k["nr"], k.get("teil")) for k in bed["kapitel"]] == [
        ("A.1", "kfz_haftpflicht"), ("A.2", "kfz_kasko"), ("A.3", "kfz_schutzbrief")]
    kasko = tarife.bedingungen_text(AKB, "kfz_kasko")
    texte = [b["x"] for b in kasko[0]["bloecke"]]
    assert kasko[0]["titel"] == "Bedingungen, Kapitel A.2" and texte[0].startswith("A.2 Kaskoversicherung")
    assert "A.2.2.1 Welche Ereignisse sind in der Teilkasko versichert?" in texte
    assert not any(x.startswith("A.3") for x in texte)
    schutzbrief = [b["x"] for b in tarife.bedingungen_text(AKB, "kfz_schutzbrief")[0]["bloecke"]]
    assert not any("Beginn des Vertrags" in x for x in schutzbrief)
    assert tarife.bedingungen(KFZ) is None
    # beim Lesen des Dokuments als Fakt gemerkt
    assert auslesen.beleg_lesen({"id": 1, "titel": "Antrag", "text": AKB})["bedingungen"]["kapitel"][1]["nr"] == "A.2"


def test_kranken_tarife():
    t = {x["name"]: x for x in tarife.lesen(KRANKEN)}
    pf, za = t["PFLEGEplus/30"], t["ZAHN Komfort"]
    assert pf["schluessel"] == "pflege" and pf["sparte"] == "pflege"
    assert pf["leistungen"] == ["Tagegeld/Pflegegeld/Summe: 300,00 EUR"] and pf["beitrag"] == 22.0
    assert pf["versichert"].startswith("Ergänzende Pflegeversicherung (Pflege-Bahr). Das monatliche Pflegegeld")
    assert "VN123" not in pf["versichert"] and "Musterallee" not in pf["versichert"]
    # angeschnittener und verlesener Name der Texterkennung („…hfort“ statt „…mfort“) passt trotzdem
    assert za["schluessel"] == "zahnzusatz" and za["versichert"] == "Zahnzusatzversicherung für gesetzlich Versicherte"
    teile = tarife.originaltext(KRANKEN, za)
    assert [x["titel"] for x in teile] == ["Tarifübersicht", "Kurzerläuterung"]
    # Vertragsnummer mit Prüfbuchstabe nach Leerzeichen
    assert [n for _p, n in auslesen.nummern(auslesen.normalisieren(KRANKEN))] == ["12345678 9X"]
    assert auslesen.nummer_norm("12345678 9X") == "123456789X"


def test_tarif_zeile_allgemein():
    text = ("Leistungsübersicht\nIhre Unfallversicherung\nNr.: 75123456789\nVersicherte Person: Lena Muster\n"
            "Tarif: XYZ1, Beginn: 01.01.2020\n")
    t = tarife.lesen(text)
    assert [(x["name"], x["schluessel"]) for x in t] == [("XYZ1", "name:xyz1")]
    teile = tarife.originaltext(text, t[0])
    assert teile and teile[0]["bloecke"][0]["x"] == "Leistungsübersicht"
    assert tarife.lesen("Tarifgruppe Normal\nTarif: Normal\n") == []


def test_tarife_im_beleg_und_vertrag():
    beleg = auslesen.beleg_lesen({"id": 1, "titel": "Änderungsnachtrag", "datum": "2026-03-01", "text": SACH})
    f = beleg["vertraege"][0]
    assert {t["schluessel"] for t in f["tarife"]} == {"wohngebaeude", "glas"}
    # spätere Beitragsrechnung nennt nur, was versichert ist – „nicht versichert“ aus dem Nachtrag bleibt
    rechnung = SACH.split("Gesamtbeitrag monatlich")[0].replace("Baustein Elementar\n", "Baustein Elementar\nBaustein "
                                                                                          "Optimum\n")
    b2 = auslesen.beleg_lesen({"id": 2, "titel": "Beitragsrechnung", "datum": "2026-06-01", "text": rechnung})
    belege = [{**beleg, "quelle": "paperless", "id": 1, "titel": "Änderungsnachtrag"},
              {**b2, "quelle": "paperless", "id": 2, "titel": "Beitragsrechnung"},
              {"quelle": "paperless", "id": 3, "titel": "Übersicht", "datum": "2026-07-01", "art": "uebersicht",
               "versicherer": "Muster", "vertraege": [{"nummer": "12345678901", "quelle_art": "uebersicht",
                                                     "umfang": ["Wohngebäudeversicherung", "Glasversicherung",
                                                                "Internetschutz"]}]}]
    v = vertraege.zusammenfuehren(belege, heute=HEUTE)["vertraege"][0]
    t = {x["schluessel"]: x for x in v["tarife"]}
    wg = t["wohngebaeude"]
    assert wg["merkmale"] == [["Baustein Premium", True], ["Baustein Elementar", True], ["Baustein Optimum", True],
                              ["Baustein Notfallservice", False]]
    assert wg["quelle"]["dokument"] == "paperless:1" and wg["stand"] == "2026-06-01"  # Text aus dem Nachtrag
    assert wg["gefahren"][0] == "Feuer (Brand, Blitzschlag, Explosion)"
    assert t["internet"]["nur_uebersicht"] and t["internet"]["name"] == "Internetschutz"
    assert [x["schluessel"] for x in v["tarife"]][:2] == ["wohngebaeude", "glas"]


def test_bedingungen_fuer_tarif_aus_der_uebersicht():
    antrag = auslesen.beleg_lesen({"id": 2, "titel": "Antrag", "datum": "2025-12-01", "text": AKB})
    ueb = {"quelle": "paperless", "id": 3, "titel": "Übersicht", "datum": "2026-07-01", "art": "uebersicht",
           "versicherer": "Muster", "vertraege": [{"nummer": "99887766554", "quelle_art": "uebersicht",
                                                  "umfang": ["Kfz-Haftpflichtversicherung", "Schutzbrief"]}]}
    v = vertraege.zusammenfuehren([{**antrag, "quelle": "paperless", "id": 2, "titel": "Antrag"}, ueb],
                                  heute=HEUTE)["vertraege"][0]
    t = {x["schluessel"]: x for x in v["tarife"]}
    assert t["kfz_schutzbrief"]["nur_uebersicht"] and t["kfz_schutzbrief"]["bedingungen"]["kapitel"] == "A.3"


def test_bedingungen_verknuepfen():
    kfz = auslesen.beleg_lesen({"id": 1, "titel": "Versicherungsschein", "datum": "2026-01-02", "text": KFZ})
    antrag = auslesen.beleg_lesen({"id": 2, "titel": "Antrag", "datum": "2025-12-01", "text": AKB})
    belege = [{**kfz, "quelle": "paperless", "id": 1, "titel": "Versicherungsschein"},
              {**antrag, "quelle": "paperless", "id": 2, "titel": "Antrag"}]
    v = vertraege.zusammenfuehren(belege, heute=HEUTE)["vertraege"][0]
    t = {x["schluessel"]: x for x in v["tarife"]}
    assert t["kfz_kasko"]["bedingungen"]["dokument"] == "paperless:2"
    assert t["kfz_kasko"]["bedingungen"]["kapitel"] == "A.2"
    assert t["kfz_haftpflicht"]["beitrag"] == 250.0


ZWEI_SPARTEN = """Wohngebäudeversicherung
Wann beginnt Ihr Vertrag?
Versicherungsbeginn 01.06.2024
Was ist versichert?
Versichert ist das beschriebene Gebäude.
Welchen Versicherungsschutz haben Sie gewählt?
Übersicht
Wohngebäude KOMPAKTflex versichert
Ihre Vertragsgrundlagen
- Allgemeine Wohngebäudeversicherungsbedingungen (01.2024)
Hausratversicherung
Wann beginnt Ihr Vertrag?
Versicherungsbeginn 01.06.2024
Was ist versichert?
Ihr Hausrat zum Neuwert.
Welchen Versicherungsschutz haben Sie gewählt?
Übersicht
Hausrat KOMPAKTflex versichert
Baustein Komfort versichert
Ihre Vertragsgrundlagen
- Allgemeine Hausratversicherungsbedingungen (01.2024)
Leistungsübersicht Wohngebäudeversicherung
In Ihrer Wohngebäudeversicherung sind folgende Leistungen mitversichert.
Wohngebäude KOMPAKTflex
Was ist versichert?
Graffiti bis 2.000 EUR
Die aufgeführten Leistungsbeschreibungen sind verkürzt dargestellt. Maßgebend sind die Bedingungen.
Leistungsübersicht Hausratversicherung
Die Entschädigung ist auf die vereinbarte Höchstentschädigung begrenzt.
Hausrat KOMPAKTflex
Welche Höchstentschädigung wurde vereinbart?
Höchstentschädigung zum Neuwert 500.000 EUR
Was ist versichert?
Kleintiere versichert
einfacher Diebstahl von Sachen (ohne Bargeld) versichert bis 400 EUR
Stromausfall - Schäden an Lebensmitteln
versichert bis 2.000 EUR
in Kühlgeräten
versichert bis 150 EUR am Tag,
Hotelkosten
max. 100 Tage
Baustein Komfort
Was ist versichert?
Umzugskosten versichert bis 800 EUR
Verletzung von Anzeigepflichten
Unvollständige Angaben können den Versicherungsschutz gefährden.
"""


def test_leistungsuebersicht_je_ueberschrift():
    """Jede Leistungsübersicht beginnt mit „Leistungsübersicht <Sparte>“ – auch wenn der Kopf danach keine Frage
    „Was ist versichert?“ trägt; Werte stehen als „versichert bis …“ in der zweiten Spalte."""
    tf = {t["schluessel"]: t for t in tarife.lesen(ZWEI_SPARTEN)}
    wg = tarife.originaltext(ZWEI_SPARTEN, tf["wohngebaeude"])[1]["bloecke"]
    assert wg[0] == {"t": "h", "x": "Leistungsübersicht Wohngebäudeversicherung"}
    assert not any("Hausrat" in b["x"] for b in wg)
    hr = tarife.originaltext(ZWEI_SPARTEN, tf["hausrat"])
    assert [x["titel"] for x in hr] == ["Abschnitt im Dokument", "Leistungsübersicht"]
    b = hr[1]["bloecke"]
    assert b[0] == {"t": "h", "x": "Leistungsübersicht Hausratversicherung"}
    for erwartet in ({"t": "wert", "x": "Höchstentschädigung zum Neuwert", "w": "500.000 EUR"},
                     {"t": "ja", "x": "Kleintiere"},
                     {"t": "wert", "x": "einfacher Diebstahl von Sachen (ohne Bargeld)", "w": "bis 400 EUR"},
                     {"t": "wert", "x": "Stromausfall - Schäden an Lebensmitteln in Kühlgeräten", "w": "bis 2.000 EUR"},
                     {"t": "wert", "x": "Hotelkosten", "w": "bis 150 EUR am Tag, max. 100 Tage"},
                     {"t": "h", "x": "Baustein Komfort"},
                     {"t": "wert", "x": "Umzugskosten", "w": "bis 800 EUR"}):
        assert erwartet in b, erwartet
    assert not any("Anzeigepflichten" in x["x"] for x in b)
