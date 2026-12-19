# -*- coding: utf-8 -*-
"""Mechanical risk signals computed before a card is rewritten (riskflaggor.py)."""
import riskflaggor as rf


def namn(flaggor):
    return {f[0] for f in flaggor}


def legacy(defs=None, syns=None, ex="Han tog en rask promenad i parken."):
    return {"definitioner": defs or [], "synonymer": syns or [], "exempelmening": ex}


def test_old_facit_with_more_meanings_flags_missing_meaning():
    f = rf.berakna("rask", legacy(["snabb"], ["snabb"]), "snabb; frisk och kry; duktig")
    assert "old_har_fler_betydelser" in namn(f)
    assert rf.hogsta_allvar(f) == "hog"


def test_missing_old_facit_is_high():
    f = rf.berakna("rask", legacy(["snabb"], ["kvick"]), "")
    assert "old_saknas" in namn(f)


def test_hidden_meaning_many_synonyms_one_definition():
    f = rf.berakna("rask", legacy(["snabb"], ["kvick", "flink", "frisk"]), "snabb")
    assert "dold_betydelse" in namn(f)


def test_v2_content_counts_meanings_from_huvudbetydelse():
    # A card can be v2 in content without the tag; meanings live in huvudbetydelse.
    l = {"huvudbetydelse": "snabb ; frisk", "synonymer": ["kvick"],
         "exempelmening": "Han var rask i benen idag."}
    f = rf.berakna("rask", l, "snabb; frisk")
    assert "old_har_fler_betydelser" not in namn(f)


def test_no_shared_vocabulary_with_old():
    f = rf.berakna("ingäld", legacy(["inkomst från egendom"], ["avkastning"]),
                   "skuld eller betalning")
    assert "old_delar_inget_ordforrad" in namn(f)


def test_duplicate_definitions():
    f = rf.berakna("rask", legacy(["som rör sig snabbt", "som rör sig snabbt framåt"]),
                   "snabb; snabb framåt")
    assert "dubblettdefinition" in namn(f)


def test_circular_synonym():
    f = rf.berakna("manschett", legacy(["krage runt handleden"], ["ljusmanschett"]),
                   "krage runt handleden")
    assert "cirkular_synonym" in namn(f)


def test_empty_and_fragment_example():
    assert "tom_exempelmening" in namn(rf.berakna("rask", legacy(["snabb"], ex=""), "snabb"))
    assert "fragment_exempel" in namn(rf.berakna("rask", legacy(["snabb"], ex="en rask"), "snabb"))


def test_old_delar_decodes_entities_before_splitting():
    # '&amp;' and '&nbsp;' end in ';' -- a raw split produced garbage parts.
    assert rf._old_delar("Adam &amp; Eva; ett par") == ["Adam & Eva", "ett par"]
    assert rf._old_delar("") == []
    # Long parts are inline example sentences, not meanings.
    assert rf._old_delar("börja; en ny dag randas och solen går upp över sjön") == ["börja"]


def test_sammanfatta_orders_by_severity():
    flaggor = [("b", "lag", ""), ("a", "hog", ""), ("c", "medel", ""), ("d", "hog", "")]
    assert rf.sammanfatta(flaggor) == "hog:a,d medel:c lag:b"
    assert rf.sammanfatta([]) == ""
    assert rf.hogsta_allvar([]) is None
    assert rf.hogsta_allvar([("x", "lag", "")]) == "lag"
