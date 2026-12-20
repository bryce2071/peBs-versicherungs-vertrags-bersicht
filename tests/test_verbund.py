"""peBs-Verbund (ab 1.25.0): Befunde für die Zentrale im peBs Assistenten – erfundene Verträge."""

from custom_components.pebs_versicherungen import verbund

VERTRAG = {"id": "v1", "name": "Muster KV", "versicherer": "Muster Versicherung AG", "nummer": "KV 123-456 789",
           "nummern": ["KV123456789", "999 000 111"], "jahresbeitrag": 1200.0, "status": "aktiv",
           "dokumente": [{"schluessel": "paperless:41"}, {"schluessel": "drive:/Versicherungen/x.pdf"}]}


def test_bezuege_und_eintraege():
    assert verbund.vertrag_bezuege(VERTRAG) == ["vertragsnr:KV123456789", "vertragsnr:999000111", "paperless:41",
                                                "haendler:muster versicherung ag"]
    b = {"id": "preis:v1:2026-04-01", "regel": "preis", "schwere": "mittel", "titel": "Muster KV: Beitrag +12 %",
         "text": "Der Jahresbeitrag stieg …", "vertraege": ["v1"], "aenderung": {"bis": "2026-04-01"}}
    b["bezuege"] = verbund.befund_bezuege(b, {"v1": VERTRAG})
    e = verbund.eintraege([b], {"v1": VERTRAG})[0]
    assert e["thema"] == "preiserhoehung" and e["status"] == "offen" and e["datum"] == "2026-04-01"
    assert e["link"]["parameter"] == {"pebs_befund": "preis:v1:2026-04-01"}
    assert e["schluessel"] == verbund.wg_schluessel(verbund.QUELLE_NAME, "befund:preis:v1:2026-04-01")
    assert verbund.wg_schluessel("peBs Kontoauszüge", "hinweis:neu:777e94a5") == "w1hgpxyn"  # wie in den Karten
    # Antworten: gewollt/geändert = erledigt, Notiz = offen, aus der Zentrale „ignoriert“ bleibt ignoriert
    assert verbund.status({**b, "antwort": {"art": "gewollt"}}) == "erledigt"
    assert verbund.status({**b, "antwort": {"art": "notiz"}}) == "offen"
    assert verbund.status({**b, "antwort": {"art": "gewollt", "verbund": {"status": "ignoriert"}}}) == "ignoriert"
    # andere Regeln behalten ihren Namen als Thema
    assert verbund.eintraege([{**b, "regel": "zahlung"}], {})[0]["thema"] == "zahlung"


def test_suchen():
    t = verbund.suchen([VERTRAG], ["vertragsnr:kv-123 456 789", "paperless:41", "buchung:x"])
    assert [x["id"] for x in t] == ["v1"] and t[0]["link"]["parameter"] == {"pebs_vertrag": "v1"}
    assert "1200,00 € im Jahr" in t[0]["text"] and t[0]["bezug"] == "vertragsnr:kv-123 456 789"
    assert verbund.suchen([VERTRAG], ["paperless:42", "vertragsnr:1"]) == []
