# Swedish Anki Deck Corrector

[![tests](https://github.com/Lekman-Learning/anki-deck-corrector/actions/workflows/tests.yml/badge.svg)](https://github.com/Lekman-Learning/anki-deck-corrector/actions/workflows/tests.yml)

LLM-driven quality review of a ~10 000-card Swedish vocabulary deck in Anki.

The deck (`Humanities::Languages::Svenska 10 000`) is used to study for the
vocabulary part (ORD) of the Swedish university entrance exam
(*högskoleprovet*). Many of its cards had wrong synonyms, missing meanings,
invented words or broken formatting. This repo holds the tooling that rewrites
each card into a strict format, checks it against Swedish dictionaries and
has a second, independent LLM review it blind before it is released into the
study queue.

The goal is quality, not volume: a card that teaches a wrong meaning is worse
than no card.

## How the pipeline works ("v3")

```
Anki (AnkiConnect, localhost:8765)
   │
   ▼
kortbyggare.py      build a daily batch: legacy content + an older "OLD" deck as
                    reference + mechanical risk flags (riskflaggor.py)
   │
   ▼
slaupp.py           look up every word on svenska.se (SO, SAOL, SAOB); raw
                    responses cached in anki-ord/uppslag/
   │
   ▼
(LLM writes card)   card rewritten into "card format v2" (baksida.build)
   │
   ▼
forgranska.py       deterministic pre-check of content vs. the fetched sources
svarighetskoll.py   flags definitions that explain a hard word with another
                    word that is itself in the deck
   │
   ▼
ollama_forslag.py   optional: a local Ollama model suggests a corrected main
                    meaning for each flagged card (suggestions only, see below)
   │
   ▼
kortgranskare.py    applicera → paket → verdikt → slapp
   applicera        write to Anki (blocked unless the source check is present
                    and the hard style rules pass)
   paket            export ONLY headword + reference + finished card
   verdikt          blind review in a fresh context (blindgranska.py runs a
                    separate Claude Code process that never sees how the card
                    was written)
   slapp            unsuspend only cards with every required tag, re-checked
                    against the live Anki content
```

Cards that fail review are not iterated on. They are tagged
`v3_prio::senare` and suspended. Re-reviewing the same unchanged cards showed
the reviewer is not repeatable (see numbers below), so a second round mostly
buys reviewer variance, not quality.

### Card format v2

The back of every card is one HTML blob with a fixed micro-format, parsed and
built only through `anki-ord/baksida.py`:

```html
<b>Main meaning</b><br>
<font color="#9e9e9e">(register: style level, valence[, domain])</font><br>
<br>
<font color="#3498db">synonym1, synonym2</font><br>
<br>
<i>Example sentence with the <font color="#3498db">word</font> highlighted.</i>
<br><br><font color="#9e9e9e">→ optional etymology</font>
<br><br><img src="..."> (optional, last)
```

Cards with three or more meanings switch to a numbered layout. `parse()` and
`build()` are written so a parse→build round trip is byte-identical; earlier
bugs where a round trip silently dropped an image or doubled a colour wrapper
are why that property is tested.

### Rules that are code, not prose

| Where | What it enforces |
|---|---|
| `baksida.validate_adamtal()` | Hard style rules ("Adam-tal": plain, learnable Swedish): no empty example, highlighted headword, no circular synonyms, no placeholders, synonym groups match meanings, and more. Soft rules warn but never block. |
| `baksida.validate_register()` | Locked register vocabulary on two required axes (style level + valence) plus an optional domain. |
| `baksida.validate_format()` | Exactly one blank line (`<br><br>`) between blocks. Run by `ankiconnect.invoke()` on **every** write of the back field, so one-off scripts can't bypass it. |
| `riskflaggor.berakna()` | Pre-write risk signals (missing meaning compared with the reference deck, hidden second meaning, duplicate definitions …). They guide attention and never decide anything themselves. |

## Numbers (from the private working repo's logs)

| | Value | Source |
|---|---|---|
| Notes in the deck | 10 031 | `anki-ord/deck_historik.jsonl`, 2026-09-06 |
| Blind verdicts logged | 3 631 on 3 291 distinct notes, 2026-08-09 to 2026-11-12 | `anki-ord/oberoende_granskningar.jsonl` |
| Approved / rejected | 3 102 / 529 (14.6 % rejected) | same file |
| Fully v3-verified cards | 2 945 (2026-10-31) | `anki-ord/CLAUDE.md`, section "2026-10-31 (kväll)" |
| Reviewer repeatability | 84 unchanged cards reviewed twice: 13 (15 %) changed verdict | `CLAUDE.md`, "Blindgranskningen är inte repeterbar" |
| Review cost | ~4.5–5.3 USD per 100 cards per round | same section |

The per-batch rejection rate has ranged from 0 % to 70 %, depending on the
pool and on how strict the reviewer prompt was (see the dated sections in
`anki-ord/CLAUDE.md`).

## Running it

Requirements: Python 3, Anki desktop with the
[AnkiConnect](https://foosoft.net/projects/anki-connect/) add-on running, and
the Claude Code CLI for the blind review step. The deck name, note type and
field names are in `anki-ord/config.py`.

```bash
cd anki-ord
python kortbyggare.py --spar nya            # build today's batch
python forgranska.py sessions/<file>.json   # pre-check
python kortgranskare.py applicera <file>    # then: paket, verdikt, slapp
python lint_adamtal.py                      # retroactive style lint of the whole deck
```

### Suggestions from a local model (Ollama)

This step is optional. It runs on your own computer. Nothing is sent to a
cloud service. It reads the cards that the pre-check flagged and asks a local
model for a better main meaning. It never changes a card. The dictionary
review still decides.

1. Install [Ollama](https://ollama.com/download).
2. Download the model: `ollama pull qwen2.5:7b`
3. Make sure Ollama is running.
4. Run the step:

```bash
cd anki-ord
python ollama_forslag.py sessions/<file>.json --limit 5
python forgranska.py sessions/<file>_ollama-forslag.json   # check the suggestions
```

Useful options: `--dry-run` prints the prompts and calls nothing. `--limit N`
stops after N cards. `--modell NAME` picks another model. `--timeout SECONDS`
waits longer for slow machines.

The suggestions go to `<file>_ollama-forslag.json`. It has the same shape as a
session file, but no card is marked approved or applied, so
`kortgranskare.py applicera` skips it. If Ollama is not running, the script
stops with a clear error. Bad JSON from the model is skipped and reported.
The tests mock the HTTP call. They do not need Ollama.

`blindgranska.py` refuses to run if `ANTHROPIC_API_KEY` is set, so the review
runs on a subscription and never bills the API by accident.

## Repository layout

```
anki-ord/   the pipeline: 20 modules, standard library only (no pip installs)
tests/      99 offline unit tests, network disabled
```

The deck data, the dictionary cache, the review logs and about 370 one-off
batch scripts live in a private working repo. This repo is the pipeline and its
tests only.

## Tests

Offline unit tests for the pure parts (format parsing/building, style rules,
register vocabulary, format gate, risk flags, AnkiConnect wrapper with a
mocked HTTP layer). The network is disabled in every test.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install pytest     # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m pytest
```

CI runs the suite on Python 3.11 and 3.12 (`.github/workflows/tests.yml`).

---

## Sammanfattning (svenska)

Verktyg för att granska och rätta ett svenskt Anki-deck med ~10 000 ordkort
inför högskoleprovets ORD-del. Varje kort skrivs om till ett fast format,
kontrolleras mot SO, SAOL och SAOB och granskas sedan blint av en
oberoende LLM innan det släpps in i studiekön. Reglerna ligger som kod
(`baksida.py`) och inte som prosa, och formkontrollen körs på varje
skrivning till Anki. Hittills har 3 631 blindgranskningar loggats
(529 underkända) och 2 945 kort var fullt verifierade 2026-10-31.
Testerna körs med `python -m pytest`, helt utan nätverk och utan Anki.
