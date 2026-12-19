# -*- coding: utf-8 -*-
"""Förslag på rättad huvudbetydelse från en lokal AI-modell (Ollama).

Steget ligger mellan förkontrollen och blindgranskningen:

    forgranska.py  ->  ollama_forslag.py  ->  forgranska.py (på förslagsfilen)
                                          ->  blindgranskning mot SO/SAOL

Det tar de kort som `forgranska.granska_post()` flaggar, skickar varje kort till
en Ollama-server på den egna datorn och ber om en rättad huvudbetydelse som
strikt JSON. Svaret valideras. Det som klarar valideringen skrivs till en ny
fil. Ingenting skickas till något moln, och inget beroende utöver standardbiblioteket.

## Vad det INTE gör

Det ändrar aldrig ett kort. Förslagsfilen har samma form som en sessionsfil
(`ord`, `noteId`, `proposed`), men `approved` och `applicerad` sätts aldrig,
så `kortgranskare.applicera` hoppar över posterna. Ett förslag är en hypotes.
Det är ordboksgranskningen som avgör, som för alla andra kort.

    python ollama_forslag.py sessions/<fil>.json --dry-run
    python ollama_forslag.py sessions/<fil>.json --limit 5
    python ollama_forslag.py sessions/<fil>.json --modell qwen2.5:7b
    python forgranska.py sessions/<fil>_ollama-forslag.json    # nästa steg
"""
import argparse
import copy
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

STANDARD_MODELL = "qwen2.5:7b"
STANDARD_URL = "http://localhost:11434"
STANDARD_TIMEOUT = 120  # sekunder per kort; små modeller på CPU kan vara långsamma
MAX_LANGD = 200         # en huvudbetydelse ska vara kort

_TAGG = re.compile(r"<[^>]+>")


class OllamaFel(RuntimeError):
    """Ollama gick inte att nå, svarade inte i tid eller svarade med ett serverfel."""


class OgiltigtSvar(ValueError):
    """Modellen svarade, men svaret höll inte formatet."""


# --------------------------------------------------------------------------
# Prompt
# --------------------------------------------------------------------------

SYSTEM = (
    "Du är språkgranskare för ett svenskt ordförråd. Du får ett ord, en "
    "huvudbetydelse och de fel som en automatisk kontroll hittade. Skriv en "
    "rättad huvudbetydelse på enkel, tydlig svenska. Använd inget svårare ord "
    "än ordet du förklarar. Hitta inte på betydelser du är osäker på. "
    "Svara ENDAST med ett JSON-objekt: "
    '{"huvudbetydelse": "...", "motivering": "..."}'
)


def bygg_prompt(post, flaggor):
    pr = post.get("proposed") or {}
    rader = [
        f"Ord: {post.get('ord', '')}",
        f"Nuvarande huvudbetydelse: {pr.get('huvudbetydelse', '')}",
        "Fel som kontrollen hittade:",
    ]
    rader += [f"- {regel}: {detalj}" for regel, detalj in flaggor]
    rader.append("Skriv en rättad huvudbetydelse (högst en mening).")
    return "\n".join(rader)


# --------------------------------------------------------------------------
# Anrop och validering
# --------------------------------------------------------------------------

def fraga_ollama(prompt, modell=STANDARD_MODELL, url=STANDARD_URL,
                 timeout=STANDARD_TIMEOUT):
    """Ett anrop mot /api/chat. Returnerar modellens svarstext.

    Kastar OllamaFel om servern inte kör, inte svarar i tid eller svarar med fel.
    """
    kropp = json.dumps({
        "model": modell,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        url.rstrip("/") + "/api/chat", data=kropp,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # Ollama svarar 404 med ett felmeddelande om modellen inte är hämtad.
        try:
            detalj = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            detalj = ""
        raise OllamaFel(
            f"Ollama svarade HTTP {e.code}: {detalj}\n"
            f"Är modellen hämtad? Kör: ollama pull {modell}") from e
    except (socket.timeout, TimeoutError) as e:
        raise OllamaFel(
            f"Ollama svarade inte inom {timeout} s. Prova --timeout med ett "
            "högre värde, eller en mindre modell.") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise OllamaFel(
                f"Ollama svarade inte inom {timeout} s. Prova --timeout med "
                "ett högre värde, eller en mindre modell.") from e
        raise OllamaFel(
            f"Kan inte nå Ollama på {url} ({e.reason}).\n"
            "Är Ollama installerat och igång? Starta det (ollama serve, eller "
            "starta appen) och försök igen.") from e
    except json.JSONDecodeError as e:
        raise OllamaFel(f"Ollama svarade med något som inte är JSON: {e}") from e
    try:
        return data["message"]["content"]
    except (KeyError, TypeError) as e:
        raise OllamaFel("Ollamas svar saknar message.content.") from e


def validera_svar(text):
    """Tolkar modellens svar. Returnerar {'huvudbetydelse', 'motivering'}.

    Kastar OgiltigtSvar vid trasig JSON, fel nycklar eller en oanvändbar text.
    """
    if not isinstance(text, str) or not text.strip():
        raise OgiltigtSvar("tomt svar")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        # Vissa modeller lägger prat runt objektet trots format=json.
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise OgiltigtSvar("ingen JSON i svaret")
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError as e:
            raise OgiltigtSvar(f"trasig JSON: {e}") from e
    if not isinstance(obj, dict):
        raise OgiltigtSvar("JSON är inte ett objekt")
    hb = obj.get("huvudbetydelse")
    if not isinstance(hb, str) or not hb.strip():
        raise OgiltigtSvar("huvudbetydelse saknas eller är tom")
    hb = hb.strip()
    if _TAGG.search(hb):
        raise OgiltigtSvar("huvudbetydelse innehåller HTML")
    if len(hb) > MAX_LANGD:
        raise OgiltigtSvar(f"huvudbetydelse är {len(hb)} tecken (max {MAX_LANGD})")
    mot = obj.get("motivering", "")
    if not isinstance(mot, str):
        raise OgiltigtSvar("motivering är inte text")
    return {"huvudbetydelse": hb, "motivering": mot.strip()}


# --------------------------------------------------------------------------
# Urval och utdata
# --------------------------------------------------------------------------

def flaggade_kort(poster, bara_hard=False):
    """[(post, [(regel, detalj), ...])] för poster som förkontrollen flaggar."""
    import forgranska  # sent: importen läser bara kod, inget nätverk
    ut = []
    for p in poster:
        if not (p.get("proposed") or {}).get("huvudbetydelse"):
            continue
        fel = forgranska.granska_post(p)
        if bara_hard:
            fel = [f for f in fel if f[0] in forgranska.HARDA]
        if fel:
            ut.append((p, fel))
    return ut


def bygg_forslagspost(post, flaggor, svar, modell):
    """En post i sessionsformat. `approved`/`applicerad` sätts ALDRIG."""
    ny = {k: copy.deepcopy(v) for k, v in post.items()
          if k in ("noteId", "ord", "old_facit", "sokkoll")}
    ny["proposed"] = copy.deepcopy(post.get("proposed") or {})
    ny["proposed"]["huvudbetydelse"] = svar["huvudbetydelse"]
    ny["ollama_forslag"] = {
        "modell": modell,
        "tidigare_huvudbetydelse": (post.get("proposed") or {}).get("huvudbetydelse"),
        "motivering": svar["motivering"],
        "flaggor": [{"regel": r, "detalj": d} for r, d in flaggor],
        "status": "forslag -- ej granskat mot ordbok",
    }
    return ny


def utfil_for(sokvag):
    stam, _ = os.path.splitext(sokvag)
    return f"{stam}_ollama-forslag.json"


def kor(poster, modell=STANDARD_MODELL, url=STANDARD_URL, timeout=STANDARD_TIMEOUT,
        limit=None, dry_run=False, bara_hard=False, fraga=fraga_ollama, ut=print):
    """Returnerar (forslag, misslyckade). Kastar OllamaFel om servern inte nås."""
    kort = flaggade_kort(poster, bara_hard=bara_hard)
    if limit is not None:
        kort = kort[:limit]
    forslag, misslyckade = [], []
    for post, flaggor in kort:
        ord_ = post.get("ord")
        prompt = bygg_prompt(post, flaggor)
        if dry_run:
            ut(f"--- {ord_} ---\n{prompt}\n")
            continue
        text = fraga(prompt, modell=modell, url=url, timeout=timeout)
        try:
            svar = validera_svar(text)
        except OgiltigtSvar as e:
            misslyckade.append({"ord": ord_, "noteId": post.get("noteId"),
                                "orsak": str(e)})
            ut(f"  SKIP {ord_}: ogiltigt svar ({e})")
            continue
        forslag.append(bygg_forslagspost(post, flaggor, svar, modell))
        ut(f"  OK   {ord_}: {svar['huvudbetydelse']}")
    return forslag, misslyckade


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("fil", help="sessionsfil (lista av poster med `proposed`)")
    ap.add_argument("--modell", default=STANDARD_MODELL)
    ap.add_argument("--url", default=STANDARD_URL)
    ap.add_argument("--timeout", type=float, default=STANDARD_TIMEOUT)
    ap.add_argument("--limit", type=int, help="högst så här många kort")
    ap.add_argument("--bara-hard", action="store_true",
                    help="bara kort med hårda anmärkningar")
    ap.add_argument("--dry-run", action="store_true",
                    help="skriv ut prompterna, anropa inget, skriv ingen fil")
    ap.add_argument("--ut", help="målfil (standard: <fil>_ollama-forslag.json)")
    a = ap.parse_args(argv)

    with open(a.fil, encoding="utf-8") as f:
        d = json.load(f)
    poster = d["poster"] if isinstance(d, dict) and "poster" in d else d

    try:
        forslag, misslyckade = kor(
            poster, modell=a.modell, url=a.url, timeout=a.timeout,
            limit=a.limit, dry_run=a.dry_run, bara_hard=a.bara_hard)
    except OllamaFel as e:
        print(f"FEL: {e}", file=sys.stderr)
        return 2

    if a.dry_run:
        print("Dry run: inget anropades, ingen fil skrevs.")
        return 0

    mal = a.ut or utfil_for(a.fil)
    with open(mal, "w", encoding="utf-8") as f:
        json.dump(forslag, f, ensure_ascii=False, indent=2)
    print(f"\n{len(forslag)} förslag, {len(misslyckade)} med ogiltigt svar. Skrev {mal}")
    print("Förslagen är inte applicerade. Nästa steg: "
          f"python forgranska.py {mal}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
