# -*- coding: utf-8 -*-
"""parse()/build() of the Baksida HTML micro-format (card format v2)."""
import baksida
import config

HL = '<font color="#3498db">%s</font>'
IMG = '<br><br><img src="x.jpg" style="max-width:400px; border-radius:4px;">'


def _simple(**extra):
    kw = dict(
        huvudbetydelse="läran om det sköna",
        register="formell, neutral",
        synonymer=["skönhetslära", "konstfilosofi"],
        exempelmening=f"Hans {HL % 'estetik'} genomsyrade hela utställningen.",
    )
    kw.update(extra)
    return baksida.build(**kw)


def test_build_capitalises_and_formats_blocks():
    html = _simple()
    assert html.startswith("<b>Läran om det sköna</b><br>")
    assert f'<font color="{config.REGISTER_COLOR}">(formell, neutral)</font><br>' in html
    assert f'<font color="{config.SYNONYM_COLOR}">skönhetslära, konstfilosofi</font><br>' in html
    assert html.endswith("</i>")


def test_roundtrip_simple_card():
    p = baksida.parse(_simple())
    assert p["huvudbetydelse"] == "Läran om det sköna"
    assert p["register"] == "formell, neutral"
    assert p["synonymer"] == ["skönhetslära", "konstfilosofi"]
    assert "estetik" in p["exempelmening"]
    assert p["etymologi"] is None
    assert p["bild_html"] is None
    assert p["synonym_groups"] is None


def test_build_parse_build_is_idempotent_with_etymology_and_image():
    first = _simple(etymologi="Av grekiskans aisthesis, 'sinnesintryck'.", bild_html=IMG)
    p = baksida.parse(first)
    assert p["etymologi"] == "Av grekiskans aisthesis, 'sinnesintryck'."
    assert p["bild_html"] == IMG.strip()
    again = baksida.build(**{k: p[k] for k in (
        "huvudbetydelse", "synonymer", "exempelmening", "register",
        "bild_html", "synonym_groups", "etymologi")})
    assert again == first


def test_etymology_is_rendered_grey_with_arrow_before_image():
    html = _simple(etymologi="Av latin.", bild_html=IMG)
    ety = f'<font color="{config.ETYMOLOGI_COLOR}">{config.ETYMOLOGI_PIL} Av latin.</font>'
    assert ety in html
    assert html.index(ety) < html.index("<img")


def test_etymology_arrow_is_not_doubled():
    html = _simple(etymologi="→ Av latin.")
    assert html.count(config.ETYMOLOGI_PIL) == 1


def test_image_after_single_br_is_kept():
    # The 'faun' bug: a hand-edited card with one <br> before the image lost
    # its image on the next parse->build.
    html = _simple() + '<br><img src="faun.jpg">'
    assert baksida.parse(html)["bild_html"] == '<br><img src="faun.jpg">'


def test_placeholder_synonyms_are_dropped():
    html = _simple(synonymer=["skönhetslära", "—", "", "?"])
    assert f'<font color="{config.SYNONYM_COLOR}">skönhetslära</font>' in html


def test_synonym_groups_roundtrip_without_numbering():
    html = baksida.build(
        huvudbetydelse="kraftig ; ordentlig",
        register="neutral, neutral",
        synonym_groups=[["stark", "robust"], ["grundlig"]],
        exempelmening=f"Ett {HL % 'kraftigt'} regn föll.",
    )
    assert "stark, robust ; grundlig" in html
    assert "1." not in html
    p = baksida.parse(html)
    assert p["synonym_groups"] == [["stark", "robust"], ["grundlig"]]
    assert p["synonymer"] == ["stark", "robust", "grundlig"]


def test_empty_synonym_group_never_renders_dash():
    html = baksida.build(
        huvudbetydelse="ackord ; överenskommelse",
        register="neutral, neutral",
        synonym_groups=[["samklang"], ["—"]],
        exempelmening=f"Ett {HL % 'ackord'} ljöd.",
    )
    assert "—" not in html


def test_two_registers_on_one_line_with_indent():
    html = baksida.build(
        huvudbetydelse="en våg i håret ; att fjäska",
        register="dialektal, neutral ; vardaglig, negativ",
        synonymer=["lock"],
        exempelmening=f"Hon hade en {HL % 'krusning'} i håret.",
    )
    assert "&nbsp;(vardaglig, negativ)" in html
    assert baksida.parse(html)["register"] == "dialektal, neutral ; vardaglig, negativ"


def test_numbered_layout_from_three_meanings_with_own_registers():
    html = baksida.build(
        huvudbetydelse="leksak ; del av en maskin ; fångad person",
        register="neutral, neutral ; fackspråklig, neutral ; vardaglig, negativ",
        synonymer=["leksaksfigur"],
        exempelmening=f"Barnet lekte med en {HL % 'docka'}.",
    )
    assert html.count("<b>1. Leksak</b>") == 1
    assert "<b>3. Fångad person</b>" in html
    p = baksida.parse(html)
    assert p["huvudbetydelse"] == "Leksak ; Del av en maskin ; Fångad person"
    assert p["register"] == "neutral, neutral ; fackspråklig, neutral ; vardaglig, negativ"
    # Second round trip is stable (capitalisation enters the model once).
    again = baksida.build(huvudbetydelse=p["huvudbetydelse"], register=p["register"],
                          synonymer=p["synonymer"], exempelmening=p["exempelmening"])
    assert again == html


def test_numbered_layout_with_one_shared_register():
    html = baksida.build(
        huvudbetydelse="tömma ett område ; föra bort människor ; pumpa ut luft",
        register="formell, neutral",
        synonymer=["utrymma"],
        exempelmening=f"Polisen fick {HL % 'evakuera'} området.",
    )
    assert "<b>2. Föra bort människor</b><br>" in html
    assert html.count("(formell, neutral)") == 1
    p = baksida.parse(html)
    assert p["register"] == "formell, neutral"
    assert p["huvudbetydelse"].count(" ; ") == 2


def test_parse_unrecognised_html_returns_empty_model():
    p = baksida.parse("bara lite fri text")
    assert p["huvudbetydelse"] == ""
    assert p["synonymer"] == []
    assert p["register"] is None


def test_betydelser_splits_on_spaced_semicolon_only():
    assert baksida.betydelser("a ; b ;  c") == ["a", "b", "c"]
    assert baksida.betydelser("a;b") == ["a;b"]
    assert baksida.betydelser("") == []


def test_parse_legacy_format():
    legacy = (f'<font color="{config.SYNONYM_COLOR}">snabb, kvick</font><br><br>'
              "<ol><li>som går fort</li><li>som tänker fort</li></ol>"
              "<i>En rask promenad.</i>")
    p = baksida.parse_legacy(legacy)
    assert p["synonymer"] == ["snabb", "kvick"]
    assert p["definitioner"] == ["som går fort", "som tänker fort"]
    assert p["exempelmening"] == "En rask promenad."
    assert p["etymologi"] is None

