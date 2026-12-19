# -*- coding: utf-8 -*-
"""Tester för ollama_forslag.py. Ingen riktig Ollama, inget nätverk."""
import io
import json
import socket
import urllib.error
import urllib.request

import pytest

import ollama_forslag as of


class FalskSvar:
    def __init__(self, data):
        self._b = json.dumps(data).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def chat(content):
    return {"message": {"role": "assistant", "content": content}}


def patcha_urlopen(monkeypatch, resultat):
    anrop = []

    def falsk(req, timeout=None):
        anrop.append((req, timeout))
        if isinstance(resultat, Exception):
            raise resultat
        return FalskSvar(resultat)

    monkeypatch.setattr(urllib.request, "urlopen", falsk)
    return anrop


POST = {"noteId": 1, "ord": "testord",
        "proposed": {"huvudbetydelse": "fel sak", "synonymer": ["x"]}}
FLAGGOR = [("synonym_utan_stod", "exempel")]


def alla_flaggade(monkeypatch):
    monkeypatch.setattr(of, "flaggade_kort",
                        lambda p, bara_hard=False: [(x, FLAGGOR) for x in p])


def test_bra_json(monkeypatch):
    god = json.dumps({"huvudbetydelse": "en rättad sak", "motivering": "m"})
    anrop = patcha_urlopen(monkeypatch, chat(god))
    text = of.fraga_ollama("hej", modell="m1", timeout=7)
    assert of.validera_svar(text) == {"huvudbetydelse": "en rättad sak",
                                      "motivering": "m"}
    req, timeout = anrop[0]
    assert req.full_url == "http://localhost:11434/api/chat"
    assert json.loads(req.data)["model"] == "m1"
    assert timeout == 7


def test_json_med_prat_runt():
    t = 'Här: {"huvudbetydelse": "ok", "motivering": ""} klart'
    assert of.validera_svar(t)["huvudbetydelse"] == "ok"


@pytest.mark.parametrize("text", [
    "", "inte json alls", '{"huvudbetydelse": ', "[1,2]",
    '{"annat": "x"}', '{"huvudbetydelse": "  "}', '{"huvudbetydelse": 5}',
    '{"huvudbetydelse": "<b>fet</b>"}', '{"huvudbetydelse": "' + "a" * 300 + '"}',
])
def test_trasig_json(text):
    with pytest.raises(of.OgiltigtSvar):
        of.validera_svar(text)


def test_server_nere(monkeypatch):
    patcha_urlopen(monkeypatch, urllib.error.URLError(ConnectionRefusedError()))
    with pytest.raises(of.OllamaFel, match="Kan inte nå Ollama"):
        of.fraga_ollama("hej")


def test_timeout(monkeypatch):
    patcha_urlopen(monkeypatch, socket.timeout())
    with pytest.raises(of.OllamaFel, match="inom"):
        of.fraga_ollama("hej", timeout=1)


def test_timeout_inpackad_i_urlerror(monkeypatch):
    patcha_urlopen(monkeypatch, urllib.error.URLError(socket.timeout()))
    with pytest.raises(of.OllamaFel, match="inom"):
        of.fraga_ollama("hej")


def test_modell_saknas(monkeypatch):
    fel = urllib.error.HTTPError("u", 404, "nf", {}, io.BytesIO(b'{"error":"x"}'))
    patcha_urlopen(monkeypatch, fel)
    with pytest.raises(of.OllamaFel, match="ollama pull"):
        of.fraga_ollama("hej", modell="finns-ej")


def test_forslagspost_ar_aldrig_godkand():
    svar = {"huvudbetydelse": "ny", "motivering": "m"}
    p = dict(POST, approved=True, applicerad=True)
    ny = of.bygg_forslagspost(p, FLAGGOR, svar, "m1")
    assert ny["proposed"]["huvudbetydelse"] == "ny"
    assert ny["proposed"]["synonymer"] == ["x"]
    assert "approved" not in ny and "applicerad" not in ny
    assert ny["ollama_forslag"]["tidigare_huvudbetydelse"] == "fel sak"
    assert POST["proposed"]["huvudbetydelse"] == "fel sak"  # originalet orört


def test_kor_samlar_forslag_och_misslyckade(monkeypatch):
    alla_flaggade(monkeypatch)
    poster = [dict(POST, ord="a"), dict(POST, ord="b", noteId=2)]
    svar = iter([json.dumps({"huvudbetydelse": "bra"}), "skräp"])
    forslag, miss = of.kor(poster, fraga=lambda prompt, **kw: next(svar),
                           ut=lambda s: None)
    assert [f["ord"] for f in forslag] == ["a"]
    assert miss[0]["ord"] == "b"


def test_limit_och_dry_run(monkeypatch):
    alla_flaggade(monkeypatch)
    poster = [dict(POST, ord=str(i)) for i in range(5)]

    def forbjuden(*a, **k):
        raise AssertionError("ska inte anropas vid dry-run")

    utskrift = []
    forslag, _ = of.kor(poster, dry_run=True, limit=2, fraga=forbjuden,
                        ut=utskrift.append)
    assert forslag == [] and len(utskrift) == 2


def test_main_server_nere_ger_felkod(monkeypatch, tmp_path, capsys):
    alla_flaggade(monkeypatch)
    f = tmp_path / "s.json"
    f.write_text(json.dumps([POST]), encoding="utf-8")
    patcha_urlopen(monkeypatch, urllib.error.URLError(ConnectionRefusedError()))
    assert of.main([str(f)]) == 2
    assert "Kan inte nå Ollama" in capsys.readouterr().err
    assert not (tmp_path / "s_ollama-forslag.json").exists()


def test_main_skriver_fil(monkeypatch, tmp_path):
    alla_flaggade(monkeypatch)
    f = tmp_path / "s.json"
    f.write_text(json.dumps([POST]), encoding="utf-8")
    patcha_urlopen(monkeypatch, chat(json.dumps({"huvudbetydelse": "ny"})))
    assert of.main([str(f)]) == 0
    ut = json.loads((tmp_path / "s_ollama-forslag.json").read_text(encoding="utf-8"))
    assert ut[0]["proposed"]["huvudbetydelse"] == "ny"
