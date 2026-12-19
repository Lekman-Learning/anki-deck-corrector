# -*- coding: utf-8 -*-
"""Shared test setup.

The pipeline modules live in ``anki-ord/`` (not a package, hyphenated name),
so the directory is put on ``sys.path``. Every test also runs with the network
disabled: ``urllib.request.urlopen`` raises, so a test that accidentally talks
to AnkiConnect (127.0.0.1:8765) or svenska.se fails loudly instead of touching
the real deck.
"""
import os
import sys
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANKI_ORD = os.path.join(ROOT, "anki-ord")
if ANKI_ORD not in sys.path:
    sys.path.insert(0, ANKI_ORD)


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def _blocked(*args, **kwargs):
        raise NetworkBlocked("network access is disabled in tests")

    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
