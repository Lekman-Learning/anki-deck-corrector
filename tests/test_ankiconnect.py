# -*- coding: utf-8 -*-
"""AnkiConnect wrapper with a mocked HTTP layer -- no Anki needed."""
import io
import json

import pytest

import ankiconnect
import baksida

GOD_BAKSIDA = baksida.build(huvudbetydelse="snabb", register="neutral, neutral",
                            synonymer=["kvick"],
                            exempelmening='En <font color="#3498db">rask</font> promenad i parken.')


class FakeResponse(io.BytesIO):
    pass


def fake_urlopen(body, sink=None):
    def _open(request, timeout=None):
        if sink is not None:
            sink.append(json.loads(request.data.decode("utf-8")))
        return FakeResponse(json.dumps(body).encode("utf-8"))
    return _open


def test_invoke_sends_v6_payload_and_returns_result(monkeypatch):
    sent = []
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": [1, 2], "error": None}, sent))
    assert ankiconnect.invoke("findNotes", query="deck:x") == [1, 2]
    assert sent == [{"action": "findNotes", "version": 6, "params": {"query": "deck:x"}}]


def test_invoke_raises_on_error_field(monkeypatch):
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": None, "error": "deck not found"}))
    with pytest.raises(ankiconnect.AnkiConnectError, match="deck not found"):
        ankiconnect.invoke("findNotes", query="deck:x")


def test_invoke_raises_on_per_item_failures(monkeypatch):
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": [[True, ""], [False, "bad card"]], "error": None}))
    with pytest.raises(ankiconnect.AnkiConnectError, match="bad card"):
        ankiconnect.invoke("setSpecificValueOfCard", card=1)


def test_invoke_rejects_malformed_body(monkeypatch):
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": 1, "error": None, "extra": 0}))
    with pytest.raises(ankiconnect.AnkiConnectError, match="fel antal"):
        ankiconnect.invoke("version")


def test_invoke_wraps_connection_errors():
    # conftest blocks the network, which is exactly what "Anki is closed" looks like.
    with pytest.raises(ankiconnect.AnkiConnectError, match="Kunde inte nå AnkiConnect"):
        ankiconnect.invoke("version")


def test_format_gate_blocks_bad_baksida_before_any_request(monkeypatch):
    sent = []
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": None, "error": None}, sent))
    with pytest.raises(ankiconnect.AnkiConnectError, match="Formspärr"):
        ankiconnect.invoke("updateNoteFields",
                           note={"id": 1, "fields": {"Baksida": GOD_BAKSIDA + "<br><br><br>"}})
    assert sent == []


def test_format_gate_allows_valid_and_unrelated_writes(monkeypatch):
    sent = []
    monkeypatch.setattr(ankiconnect.urllib.request, "urlopen",
                        fake_urlopen({"result": None, "error": None}, sent))
    ankiconnect.invoke("updateNoteFields", note={"id": 1, "fields": {"Baksida": GOD_BAKSIDA}})
    ankiconnect.invoke("updateNoteFields", note={"id": 1, "fields": {"Framsida": "rask<br>"}})
    ankiconnect.invoke("addNotes", notes=[{"fields": {"Baksida": GOD_BAKSIDA}}])
    assert len(sent) == 3
