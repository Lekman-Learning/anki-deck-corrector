# -*- coding: utf-8 -*-
"""The mechanical "Adam-tal" style rules, the register vocabulary and the
<br><br> format gate -- all pure functions in baksida.py."""
import pytest

import baksida

HL = '<font color="#3498db">%s</font>'
EX = f"Hon fick {HL % 'evakuera'} hela huset snabbt."


def regler(lista):
    return {m.split(":", 1)[0] for m in lista}


def adamtal(**kw):
    base = dict(huvudbetydelse="Tömma ett område på människor", synonymer=["utrymma"],
                exempelmening=EX, register="formell, neutral", ord_="evakuera")
    base.update(kw)
    return baksida.validate_adamtal(**base)


# --- validate_adamtal ---------------------------------------------------------

def test_clean_card_has_no_errors_or_warnings():
    assert adamtal() == ([], [])


@pytest.mark.parametrize("kw, regel", [
    (dict(exempelmening=""), "tom_exempelmening"),
    (dict(exempelmening="Hon fick evakuera hela huset snabbt."), "saknar_highlight"),
    (dict(huvudbetydelse="Tömma ett område."), "avslutande_skiljetecken_hb"),
    (dict(huvudbetydelse="tömma;utrymma"), "semikolon_utan_mellanslag"),
    (dict(huvudbetydelse="<b>Tömma</b> ett område"), "formatering_i_hb"),
    (dict(synonymer=["utrymma", ""]), "tom_synonym"),
    (dict(synonymer=["evakueringsplan"]), "cirkular_synonym"),
    (dict(huvudbetydelse="tömma ett område ; ; flytta"), "tom_betydelse"),
    (dict(register="formell, neutral ; neutral, neutral"), "fler_register_an_betydelser"),
    (dict(exempelmening=f"<span>Hon fick {HL % 'evakuera'} huset.</span>"), "html_skrap"),
])
def test_hard_rules_block(kw, regel):
    fel, _ = adamtal(**kw)
    assert regel in regler(fel)
    assert regel in baksida.ADAMTAL_HARDA


def test_synonym_group_rules():
    fel, varn = adamtal(huvudbetydelse="tömma ett område ; flytta bort folk",
                        synonymer=None,
                        synonym_groups=[["—"]])
    assert {"platshallare_i_synonym", "tom_synonymgrupp",
            "grupper_matchar_ej_betydelser"} <= regler(fel)


def test_asymmetric_groups_is_only_a_warning():
    fel, varn = adamtal(huvudbetydelse="tömma ett område ; flytta bort folk",
                        synonymer=None,
                        synonym_groups=[["utrymma", "tömma", "rensa"], ["förflytta"]])
    assert fel == []
    assert "osymmetriska_grupper" in regler(varn)


def test_soft_rules_warn_but_never_block():
    lang_ety = " ".join(["ord"] * (baksida.ETYMOLOGI_MAX_ORD + 1))
    fel, varn = adamtal(
        exempelmening=f"Hon fick {HL % 'evakuera'} huset. Sedan gick hon hem.",
        etymologi=lang_ety)
    assert fel == []
    assert {"flera_meningar", "etymologi_langd"} <= regler(varn)


def test_abbreviations_do_not_count_as_sentence_ends():
    fel, varn = adamtal(exempelmening=f"Man kan t.ex. {HL % 'evakuera'} skolor vid brand.")
    assert "flera_meningar" not in regler(varn)


def test_fragment_and_many_meanings_warnings():
    _, varn = adamtal(exempelmening=f"{HL % 'evakuera'} nu",
                      huvudbetydelse="a1 ; b2 ; c3 ; d4")
    assert {"fragment_exempel", "manga_betydelser"} <= regler(varn)


def test_overlapping_meanings_warning():
    _, varn = adamtal(huvudbetydelse=(
        "flytta människor från fara ; flytta människor från hemmet ; pumpa luft"))
    assert "overlappande_betydelser" in regler(varn)


def test_tillat_suppresses_a_named_rule():
    fel, varn = adamtal(exempelmening=f"Hon fick {HL % 'evakuera'} huset. Sedan gick hon.",
                        tillat=["flera_meningar"])
    assert "flera_meningar" not in regler(varn)


def test_circular_synonym_ignored_for_multiword_headword():
    fel, _ = adamtal(ord_="dra på munnen", synonymer=["dra på smilbanden"])
    assert "cirkular_synonym" not in regler(fel)


# --- validate_register --------------------------------------------------------

def test_register_missing():
    assert baksida.validate_register(None) == [
        "register saknas helt — obligatoriskt, se style_guide.md"]


@pytest.mark.parametrize("reg", [
    "neutral, neutral",
    "formell, neutral",
    "neutral, starkt nedsättande",
    "formell, neutral, juridik",
    "vardaglig, negativ ; formell, neutral",
])
def test_register_valid(reg):
    assert baksida.validate_register(reg) == []


def test_register_unknown_tag():
    w = baksida.validate_register("neutral, påhittad")
    assert any('okänd register-tagg "påhittad"' in x for x in w)


def test_register_requires_both_axes():
    w = baksida.validate_register("arkaisk")
    assert any("saknar valör-tagg" in x for x in w)
    w = baksida.validate_register("juridik")
    assert any("saknar stilnivå-tagg" in x for x in w)


def test_register_two_tags_on_same_axis():
    w = baksida.validate_register("formell, vardaglig, neutral")
    assert any("flera stilnivå-taggar" in x for x in w)


def test_register_escape_tag_is_counted():
    w = baksida.validate_register("oklart, neutral")
    assert any(x.startswith("OKLART:") for x in w)


# --- validate_format ----------------------------------------------------------

def _kort(**kw):
    base = dict(huvudbetydelse="tömma ett område", register="formell, neutral",
                synonymer=["utrymma"], exempelmening=EX)
    base.update(kw)
    return baksida.build(**base)


def test_build_output_passes_format_gate():
    assert baksida.validate_format(_kort()) == []
    assert baksida.validate_format(_kort(etymologi="Av latin.",
                                         bild_html='<br><br><img src="a.jpg">')) == []


@pytest.mark.parametrize("html, regel", [
    ("<b>x</b><br><br><br><i>y</i>", "mellanrum_for_stort"),
    ("<i>Meningen.<br></i><br><br>x", "br_inuti_tagg"),
    ("<b>x</b><br>", "br_i_slutet"),
    ("<br><b>x</b>", "br_i_borjan"),
    ("<b>1. </b><br><i>y</i>", "tom_numrerad_rad"),
    ("<i>y</i><br><img src=a.jpg>", "mellanrum_fore_bild"),
])
def test_format_violations(html, regel):
    assert regel in {r for r, _ in baksida.validate_format(html)}


def test_image_first_or_inside_link_is_allowed():
    assert baksida.validate_format('<img src="a.jpg">') == []
    assert baksida.validate_format('<i>y</i><br><br><a href="u"><img src="a.jpg"></a>') == []
