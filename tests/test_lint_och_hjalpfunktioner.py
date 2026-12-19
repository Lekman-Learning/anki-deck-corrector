# -*- coding: utf-8 -*-
"""lint_adamtal.lint_card, forgranska's source-matching helpers, kortfakta
paths and the svarighetskoll ("explained with another hard word") check."""
import json

import baksida
import forgranska
import kortfakta
import lint_adamtal
import svarighetskoll

HL = '<font color="#3498db">%s</font>'


def _kort(**kw):
    base = dict(huvudbetydelse="tömma ett område på människor", register="formell, neutral",
                synonymer=["utrymma"], exempelmening=f"Hon fick {HL % 'evakuera'} hela huset.")
    base.update(kw)
    return baksida.build(**base)


# --- lint_adamtal.lint_card ---------------------------------------------------

def test_lint_clean_card():
    assert lint_adamtal.lint_card("evakuera", _kort()) == []


def test_lint_non_v2_card():
    assert lint_adamtal.lint_card("x", "<ol><li>gammalt</li></ol>")[0][0] == "ej_v2_format"


def test_lint_reports_register_and_bold_outside_headline():
    raw = _kort(register="påhittad, neutral")
    raw = raw.replace("<i>Hon", "<i><b>Hon").replace("huset.</i>", "huset.</b></i>")
    regler = {r for r, _ in lint_adamtal.lint_card("evakuera", raw)}
    assert {"register_ogiltigt", "fet_utanfor_hb"} <= regler


def test_lint_reports_format_violation():
    regler = {r for r, _ in lint_adamtal.lint_card("evakuera", _kort() + "<br>")}
    assert "br_i_slutet" in regler


# --- forgranska helpers ------------------------------------------------------

def test_bara_kvalificerare():
    assert forgranska._bara_kvalificerare("äv.")
    assert forgranska._bara_kvalificerare("el.")
    assert forgranska._bara_kvalificerare("best. form")
    assert forgranska._bara_kvalificerare("")
    assert not forgranska._bara_kvalificerare("äv. bildligt")


def test_stam_strips_common_endings_but_keeps_short_words():
    assert forgranska._stam("springande") == "spring"
    assert forgranska._stam("båtar") == "båtar"   # stem would be < 4 chars
    assert forgranska._stam("hus") == "hus"


def test_har_stod_direct_stem_and_multiword():
    pase = {"segra", "jubla", "vinna"}
    text = "segra; jubla efter att ha vunnit framgång"
    assert forgranska._har_stod("segra", pase, text)
    assert forgranska._har_stod("jublande", pase, text)      # via stem
    assert forgranska._har_stod("vinna stort", pase, text)   # multi-word: head word
    assert not forgranska._har_stod("förlora", pase, text)
    assert forgranska._har_stod("", pase, text)              # empty is baksida's rule


# --- kortfakta --------------------------------------------------------------

def test_sokvag_sanitises_windows_unsafe_characters():
    assert kortfakta.sokvag("företa /företaga").endswith("företa _företaga.json")


def test_ord_ur_fil_handles_both_shapes(tmp_path):
    a = tmp_path / "a.json"
    a.write_text(json.dumps({"poster": [{"ord": "rask"}, {"ord": "kvick"}, {}]}), encoding="utf-8")
    b = tmp_path / "b.json"
    b.write_text(json.dumps(["rask", "kvick", 3]), encoding="utf-8")
    assert kortfakta.ord_ur_fil(str(a)) == ["rask", "kvick"]
    assert kortfakta.ord_ur_fil(str(b)) == ["rask", "kvick"]


# --- svarighetskoll ---------------------------------------------------------

def test_svarighetskoll_flags_explanation_using_another_deck_word(tmp_path, monkeypatch, capsys):
    sess = tmp_path / "s.json"
    sess.write_text(json.dumps([
        {"ord": "krupp", "proposed": {"huvudbetydelse": "Inflammation i luftstrupen"}},
        {"ord": "rask", "proposed": {"huvudbetydelse": "Som går fort"}},
        {"ord": "orörd"},
    ]), encoding="utf-8")
    monkeypatch.setattr(svarighetskoll, "deckord", lambda: {"inflammation", "krupp", "rask"})
    monkeypatch.setattr("sys.argv", ["svarighetskoll.py", str(sess)])
    svarighetskoll.main()
    out = capsys.readouterr().out
    assert "SVÅRA ORD I FÖRKLARINGEN: inflammation" in out
    assert "1 av 2 skrivna kort" in out
