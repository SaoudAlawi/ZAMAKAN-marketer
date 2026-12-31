# ZAMAKAN Marketer: Build Plan

A family of **sub-skills that work together** for Claude Code. It is built for an **agency
serving many clients**, works in **Arabic + English with a Gulf/Saudi focus**, and uses **custom
scripts to keep token use low**. Scripts do the mechanical work; the agent spends its tokens on judgement.

Status legend: ⬜ not started · 🟨 in progress · ✅ done & tested

---

## 1. Principles

1. **A shared contract between sub-skills.** Each sub-skill writes files that the next one reads.
   The first contract is the client **design system**: every later sub-skill (social posts,
   ads, decks…) reads it, so its output is on-brand without anyone re-explaining the brand.
2. **Scripts first, model second.** Anything deterministic (parsing PDFs, measuring colours,
   reading fonts, contrast maths, rendering) is a tested script whose *compact* output the
   agent reads. The agent never reads a raw 80-page PDF when a 2 KB digest will do.
3. **Evidence over guesswork.** Every extracted value records where it came from (file + page)
   and a confidence. Conflicts are surfaced, not silently resolved.
4. **When information is missing, the skill proposes a value.** Proposals are clearly marked
   `proposed` (vs `extracted`), so a human can tell them apart at a glance.
5. **Test everything on one fixed sample.** All development runs against the fictional client
   **Rawaq** (`samples/rawaq/`), graded against a hidden answer key.

## 2. Repository layout

```
.claude/skills/
├── zamakan-core/                 # shared conventions: client folders, contracts, quality bar
├── zamakan-design-system/        # FEATURE 1: brand files → design system
└── zamakan-reference-scout/      # FEATURE 2: campaign references + analysis

samples/rawaq/input/              # fixed sample client package (committed)
evals/fixtures/rawaq/             # hidden answer key for grading
tools/sample-builders/            # scripts that generate sample inputs
clients/<slug>/                   # real client work (git-ignored)
```

## 3. Feature 1: Design System Creator (visual only), ⏸ PAUSED after iteration 1

> **Resume here:** iteration 2 = adopt the 4 baseline ideas (section 5b), write harder assertions
> (format consistency, rule-vs-mock-up contradictions), and run 3 times per configuration. Results of iteration 1:
> https://claude.ai/artifact/MTc8Fcf1zEhJq5dTGuq5ti

**Input:** a client folder containing a full guideline PDF, plus any logos, fonts and images.

**Pipeline**
1. `inventory`: list and classify every file (guideline, logo, font, image…).
2. `pdf digest`: per-page text, detected colour values, fonts, images, plus page thumbnails, so
   the agent can check visually where text extraction fails (flattened pages, garbled Arabic).
3. `colours`: parse HEX/RGB/CMYK/Pantone, sample swatches from pages, measure logo colours,
   cross-check for conflicts.
4. `fonts`: read family, weights, scripts covered (Arabic/Latin) and variable axes from font files.
5. `logos`: catalogue the variants (colourway, orientation, background), normalise them, and render
   light/dark previews.
6. **Agent synthesis**: reason over the digests, resolve conflicts, infer rules, propose gaps.
7. `build`: write tokens (JSON + CSS), validate them (schema, WCAG contrast), and render a preview.
8. **Self-check**: the agent compares the preview against the guideline pages and fixes mismatches.

**Output (the contract):** `clients/<slug>/design-system/`
```
brand.md          # agent-facing visual guide: logo rules, colour usage, type, imagery, layout, do/don't
tokens.json       # W3C design-tokens format: colour, typography, spacing, radii…
tokens.css        # same values as CSS custom properties (for HTML/PNG rendering)
manifest.json     # every asset: path, type, variant, colourway, allowed backgrounds, min size
sources.md        # provenance for every value: file + page, extracted|proposed, conflicts
assets/           # normalised logos, fonts
preview.html/png  # visual style tile for human sign-off
```

## 3b. Feature 2: Campaign Reference Scout, 🟨 ACTIVE

**Goal:** bring the best campaign references, both from similar clients and from anywhere (so creativity
isn't limited), and turn them into analysis that people and other agents can both use.

### Modes (the skill detects which one, or asks)
| Mode | Example | Emphasis |
|---|---|---|
| **Brief** | "Rawaq Ramadan campaign, awareness, young Riyadh professionals" | All 4 rings → territories for the creative team |
| **Creative question** | "Best coffee ads that use heritage without clichés" | Wide search on one idea; fewer rings |
| **Competitor watch** | "What are Riyadh coffee brands running right now?" | Live ads (Meta Ad Library, TikTok Creative Center, Google Ads Transparency) + recent posts |
| **Pitch prep** | "References section for our pitch to X" | Fewer, stronger, award-level work; presentation-ready |

### Pipeline
1. **Frame**: read the brief + the client's design system/brand.md (via zamakan-core); fill a short
   `brief.json` (category, market, objective, audience, channels, moment e.g. Ramadan); ask only what's missing.
2. **Check the library first**: `library.py search` returns references the agency already analysed.
3. **Search plan**: queries per ring × source × language (English **and Arabic** queries).
   Rings: ① direct (same category, KSA/GCC, incl. competitors) ② category worldwide
   ③ adjacent categories that share the insight ④ wildcard award-level work.
4. **Collect**: web search → candidate URLs → `fetch_meta.py` pulls a compact record per URL
   (title, brand, agency, country, year, media, credits, thumbnail, video link) using site parsers
   (Ads of the World, Vimeo/YouTube oEmbed, award sites) with an Open Graph fallback.
5. **Verify**: **no invented campaigns.** Every reference must resolve to a real page whose title
   matches (`verify.py`); unverifiable items are dropped or marked `unverified`.
6. **Score & select**: relevance, ring balance, recency, region, awards/results → shortlist of 20–30 + top 5.
7. **Analyse (tiered)**: quick card for each; deep teardown for the top 5 (insight, idea, execution,
   channels, tone, visual devices, published results, **what's transferable to this client**,
   **Saudi/Gulf cultural fit**, risks).
8. **Synthesise**: patterns, white space (what nobody in the category does), 3–5 **creative territories**,
   each tied to the references that support it.
9. **Deliver**: the skill **asks which output(s)**: visual **board** (HTML: thumbnails, filters, cards),
   **deck** (client-ready slides), **report** (written analysis). Agents always get `references.json` + `territories.md`.
10. **Save to the shared library**: dedupe and merge into `library/references.jsonl`.

### Contract (what other agents read)
```
clients/<slug>/jobs/<date>-scout-<topic>/
├── brief.json            # framed brief
├── references.json       # every reference: metadata, ring, scores, card, teardown, provenance
├── territories.md        # 3–5 creative territories + supporting references
├── board.html | deck | report.md   # human outputs, as chosen
└── thumbs/               # thumbnails (internal reference use only)
library/references.jsonl  # agency-wide, deduplicated, grows every run
```

### Web access
Searching works everywhere. **Reading pages** needs the sites allowed in this environment's network
settings (title-bar environment menu → Edit → Network access). Either pick a broader access level, which suits
"references from anywhere", or add these domains under *Allowed domains*:
`adsoftheworld.com`, `vimeo.com`, `player.vimeo.com`, `i.vimeocdn.com`, `youtube.com`, `www.youtube.com`,
`i.ytimg.com`, `lovethework.com`, `dandad.org`, `oneclub.org`, `dubailynx.com`, `campaignme.com`,
`behance.net`, `adforum.com`, `lbbonline.com`, `campaignlive.co.uk`, `adage.com`, `adweek.com`,
`facebook.com` (Ad Library), `ads.tiktok.com` (Creative Center), `adstransparency.google.com`, `pinterest.com`.

### Prior art & reuse (researched 2026-10-13)
| Existing work | Covers | Decision |
|---|---|---|
| [apify/awesome-skills → apify-ads-intelligence](https://github.com/apify/awesome-skills) (Apache-2.0) | Live ads from Meta, Google Transparency, TikTok Library + Creative Center, LinkedIn, X via Apify scrapers; intent routing, cost limits | **Reuse for Competitor-watch mode** (use the skill or its actor routing). Needs an Apify account (pay per result) |
| marketingskills `ads/references/creative-research-automation.md` (MIT) | Ad Library teardown fields (format split, partnership %, longest-running = proven winner), organic teardown, persona gap | **Adopt its teardown fields** in our competitor analysis |
| marketingskills `competitor-profiling` (MIT) | Full competitor dossiers from URLs | Hand off to it when a deep dossier is asked |
| Meta's official Ads MCP (mcp.facebook.com/ads) | Managing *your own* ad accounts | Not for research; ignore |
| Foreplay API, AdForum Creative Library, Cannes Lions "The Work" | Commercial ad/award archives | Optional paid connectors later |
| Award/showcase research (Ads of the World, Vimeo, Love the Work, Dubai Lynx…) + Arabic/GCC lens + territories + shared library | **Nothing found** | **Build: this is ZAMAKAN's core** |
| [Panniantong/agent-reach](https://github.com/Panniantong/agent-reach) (MIT, studied 2026-11-17) | Agents reaching walled platforms: public-first ladder, yt-dlp, honest error codes, a dedicated logged-in browser (OpenCLI + copied Chrome cookies) for Instagram/X/Reddit; no TikTok or Vimeo channel | **Adopted the design** in `social.py`: oEmbed → yt-dlp → the user's own login (`--browser`/`--cookies`), codes NEED_LOGIN/PLATFORM_BLOCKED/RATE_LIMITED, yt-dlp TLS fix; walled ≠ rejected in verify. Not adopted (yet): its browser-automation login and in-platform search |

### Source notes (tested live 2026-10-13)
- **Ads of the World**: works with browser headers. Each campaign page has a standard sentence (country, month/year, brand,
  agency, medium, industry), credits and related campaigns. Search = `/campaigns?search=<ONE keyword>` (multi-word returns
  nothing); lists by `/countries|industries|brands|agencies|medium_types|regions/<slug>`; 60 cards per page.
- **YouTube**: search page and oEmbed work; watch pages are bot-blocked from cloud IPs, so date/views come from search.
- **Vimeo**: oEmbed works; vimeo.com search is bot-blocked, so find Vimeo links via web search.
- **Campaign ME, LBB, Arabad, AdForum…**: read via Open Graph; discovered via web search.
- **TikTok / Instagram (tested 2026-11-17 from the cloud):** TikTok accounts via oEmbed; TikTok posts IP-blocked;
  Instagram login wall / rate limit. Vimeo account lists work through yt-dlp. On the user's computer with their
  (secondary) browser login, yt-dlp reads TikTok and Instagram posts: `social.py ... --browser chrome`.

### Testing
There is no fixed answer key (the web changes), so the grader checks **properties**:
- every URL resolves and matches its title, so nothing is hallucinated;
- the rings are covered and enough GCC references are included;
- the top-5 teardowns are complete;
- each territory is linked to its references;
- Ramadan relevance;
- the schema is valid and the board renders.
It runs with and without the skill, 3 runs each, plus your review.

### Build steps
| # | Step | Test gate | Status |
|---|---|---|---|
| 1 | Contract: `brief.schema.json`, `references.schema.json` (one file the agent writes; outputs are generated), `validate_run.py` (honesty + coverage rules); Rawaq Ramadan test brief (md + json); example run from 3 real search results | 14 tests pass | ✅ |
| 2 | Scripts: `discover.py` (Ads of the World search/lists/related, YouTube search), `fetch_meta.py` (site parsers + oEmbed + Open Graph fallback, thumbnails), `verify.py` (live check, rejects invented/broken), `library.py`, `score.py`; `_web.py` (cache + Chromium fallback) | 14 tests on saved real pages + live; 197 candidates found in seconds | ✅ |
| 3 | `build_outputs.py`: board.html (self-contained, filters, RTL), deck.pptx (+PDF via LibreOffice), report.md, territories.md; shared library committed (`library/references.jsonl`); real sample run (16 verified refs, 4 territories) | 5 tests + visual check; awaiting your review | ✅ |
| 4 | SKILL.md (4 modes) + references (sources, analysis framework, Gulf culture) + worked example + grader | E2E iteration 1: both 11/11, 0 invented links; skill 8.5 vs 12.9 min; 7 tool issues fixed (v0.2.0) | ✅ |
| 5 | Iteration 2: close the packaging gap (see 3c), harder checks, 3 runs each | clear win + your review | ⬜ |

### 3c. Scout iteration-1 learnings (https://claude.ai/artifact/UAd8URauEJzTHKWNeAGJ4Q)
The no-skill baseline packaged the same research better. Adopt into the contract and builders:
1. `insights`: dated, sourced facts about the audience and moment ("Ramadan has two coffees"), shown first.
2. A competitor check by default in brief mode: one row per named competitor in `competitor_summary`.
3. `recommendation`: which territories to brief and how they combine.
4. "Before kickoff" checklist (limits, what to watch or confirm) in the outputs.
5. Default outputs for a kickoff: board + deck. Reference codes (R01…) for citing in territories.
6. A better deck design (dark/light rhythm, arch motif); use the client design system when it exists.
Harder eval checks: insights with sources, competitor coverage, recommendation present, cross-run consistency.

### 3d. Scout iteration 2: plan (agreed 2026-10-13)
| # | Step | Test gate | Status |
|---|---|---|---|
| 2a | **Strategy layer** in the contract: `insights` (dated, sourced), `recommendation`, `before_kickoff`, competitor check per named competitor, reference codes (R01…); validator rules | schema + validator tests | ✅ |
| 2b | **Scope switch** `gcc` / `mena` / `global` in brief and run: scoring weights, search plan (global award shows, more languages), cultural fit still judged for the client's market | scorer + validator tests | ✅ |
| 2c | **DESIGN.md theming** for board and deck: ZAMAKAN house DESIGN.md (default), the client's own `design-system/DESIGN.md` when it exists, or any of the 84 in [awesome-design-md](https://github.com/voltagent/awesome-design-md) (MIT) by name | renders in 3 themes; house file passes Google's linter | ✅ |
| 2d | **Awesome-style library**: one `REFERENCE.md` analysis per campaign + a browsable `library/README.md` index by category, market and moment | export tests | ✅ |
| 2e | **Outputs v2**: insights first, competitor table, recommendation, before-kickoff list; board + deck by default for kickoffs; deck redesign | build tests + visual review | ✅ |
| 2g | **Sparks from elsewhere** (user, during 2d): 3–5 references from outside the client's region *and* category in every brief/pitch/creative question, each with a "What if <client>…?" provocation; `score.py --sparks`; own section in board, deck, report | validator + scorer + output tests | ✅ |
| 3 | **Iteration 3** (from 40+ benchmark-agent reports): 3a housekeeping, 3b fetching/thumbnails, 3c honest verification evidence, 3d competitor-watch rebuilt, 3e output fixes, 3f ranking, 3g blind judge + repeat runs | 173 tests; partial benchmark (stopped to save tokens) | ✅ |
| 2f | **Benchmark suite + scorecard**: 5 scenarios (GCC brief, global creative question, competitor watch, pitch, global-scope brief), with vs without skill, repeated runs; quality, real-link rate, consistency, time, tokens; scorecard page tracked across iterations | grader tests; then the benchmark run | ✅ (first pass) |

## 3c. Feature 3: Shot Scout (cinematic references), ✅ BUILT v0.2.0 (2026-10-18, + Inspire me)

**Goal:** cinematic references for a subject, mood or effect: better than searching Vimeo, because the skill speaks
film language, searches the right source for each need, and tells production how to shoot it.

**Decisions (with the user, 2026-10-18)**
- Separate skill `zamakan-shot-scout`, reusing the reference scout's web, link-checking, brand-kit and board scripts.
- Four modes from day one: **subject/mood** ("desert at dawn, lonely and epic"), **effect/technique** ("dolly zoom",
  "liquid macro"), **match this frame** (an uploaded still → similar shots), **who does this well** (directors, DOPs,
  production houses known for a look).
- Every shot gets **production notes**: how it was done (practical / rig / VFX / edit), budget level, doable in KSA,
  AI-feasible.
- Vimeo without an API key for now: found through web search, each video checked through Vimeo's oEmbed. A free
  Vimeo developer key (environment secret) can be added later for direct search.

**Source map (tested 2026-10-18)**
| Need | Sources (reachable) | Blocked |
|---|---|---|
| Technique / effect | Eyecannndy, YouTube breakdowns, No Film School, ASC | |
| Film stills by look | Film-Grab, Shot.cafe, MovieStillsDB, Flim.ai / Frameset (search depth to test) | ShotDeck |
| Commercials + credits | Vimeo (via search + oEmbed), Shots, LBB, Directors Notes, Ads of the World | Vimeo search page |
| Motion / VFX / titles | Motionographer, Stash, Art of the Title | Behance |

**Steps (each tested before the next)**
- **3a Contract:** shot brief (mode, subject, effect, frame, purpose, client) + `shots.json` schema: technique, shot
  size, movement, lens, light, colour palette, frame rate, credits (director, DOP, production), timestamp, evidence
  level, production notes.
- **3b Film-language dictionary:** `techniques.json` (~60 techniques: movement, lens, speed, light, transitions, VFX,
  edit) with English/Arabic names, synonyms, search terms per source, canonical examples (verified links) and
  production notes. Lets plain words ("time slowing down") become searchable terms (speed ramp, high frame rate).
- **3c Discovery:** `discover_shots.py` adapters per source (above) + Vimeo via search and oEmbed; verify reuses
  the scout's `verify.py`.
- **3d Image tools:** colour palette from stills/thumbnails; frame-match guide (agent describes the frame in film terms,
  then searches).
- **3e Shot board:** grouped by technique; stills, palettes, credits, timestamps, "how to shoot it"; client or house
  look; one self-contained HTML; passes `check_outputs.py`.
**Built (2026-10-18):** all steps 3a–3f. Scripts: `expand.py` (language), `discover_shots.py` (Eyecannndy technique/
search/person, Film-Grab, Shot.cafe, Directors Notes, Motionographer, Stash, YouTube, Vimeo oEmbed, any page),
`contact_sheet.py` (choose by eye), `shotstub.py` (stubs + `--refill`), `verify_shots.py` (scout's verify + library
listings), `palette.py`, `validate_shots.py`, `build_shot_board.py`. 67 techniques, 17 moods. Real runs: Oman Oil
"Maghrib on the road" (subject, 15 shots), "speed ramp" (effect), "warm light DOPs" (who), the station frame
(frame-match; the link check caught a video made private). Learned: Eyecannndy search is single-word; `site:vimeo.com`
search is thin; shots.net is good for commercial credits; film clips on Eyecannndy often have no video link.
**Inspire me (v0.2.0, agreed 2026-10-18):** a mode for filmmakers' own creativity (writer, cinematographer,
director, editor): features, free shorts, scenes and essays in a running order. `film_facts.py` (Wikidata + Wikipedia:
checked credits, runtime, countries, Arabic title, `--craft` how-it-was-made sentences), Short of the Week API,
`roles.json` (watch-for prompts and exercises per craft), a "quiet" mood, programme board (numbered order, watch-for per
role, exercise, double bills). Real run: "The unsaid" (writer + DOP), 10 titles from 7 countries incl. Theeb and Norah.
Learned: Wikimedia rate-limits browser-like agents (use our own agent name + backoff); title search must reject people
("Norah" matched Nora Ephron) and try Arabic titles; a guessed Wikidata id was wrong, so facts only from lookups.
- **3f Tests + one real run** per mode on a small test set (answer keys in `evals/fixtures/shots/`, never shown to the
  agent under test). No benchmark runs without the user's go-ahead on cost.

## 3e. Feature 4: Script Desk (screenwriting help), ✅ BUILT v0.1.0 (2026-10-25)

Agreed with the user: a sub-skill that **helps you write, never writes for you**; film and short film first; Arabic
first. Prior art checked: no Arabic-aware screenwriting skill exists (community Claude skills write scenes for you;
coverage SaaS is closed and English); reused Hekaya's Arabic screenplay vocabulary (MIT), WriterDuet's mirrored RTL
layout, afterwriting's idea of measurable stats; python-docx (MIT) for Word; GPL apps (Trelby, KIT Scenarist) not used.

| Part | Script | Notes |
|---|---|---|
| Templates | `build_template.py` | 7 structures in `references/structures.json` (three acts, Save the Cat, hero's journey, story circle, 8 sequences, kishōtenketsu, short "one moment"); page targets from running time; questions only; draft section in screenplay styles |
| Formatter | `parse_script.py`, `format_script.py` | Word styles → Fountain/Hekaya marks → vocabulary → layout; unsure lines listed for Claude (no full read); Word + PDF (bundled OFL fonts embedded) + Fountain; RTL with mirrored margins (Word/LibreOffice treat left indent/alignment as start side in RTL paragraphs, tested) |
| Reader | `digest.py`, `show.py`, `annotate.py`, `report.py` | ~1.3k-token digest first, then only needed scenes; 10 viewpoints in `references/lenses.json` with colours; green/amber/red; notes schema + checker (scene exists, quote found, every amber/red has a note, rewrite warning); Word comments shaded by viewpoint + one-page HTML report |

Test (2026-10-25): fictional Omani short «المرساة» (`samples/script-desk/`) with 9 planted flaws (answer key in
`evals/fixtures/script-desk/`). Digest alone flagged 4 (repeat, dialect switch, telling line, night-storm cost). Blind
reader agent (~80k tokens, full workflow): **8/9 flaws found** + both planted strengths; missed "empty scene 6" (called
it a quiet strength); extra valid notes (mother disappears, 17-year-old at sea with a 25-year-old man unremarked).
Fixed from its feedback: SKILL.md now says every amber/red viewpoint needs a scene note and how to treat a page/minute
gap; show.py headings cleaned. Open: Arabic page-per-minute ratio and font norms unverified (calibrate with real
Arabic scripts); two-column (documentary/TV) layout not built; FDX import not built.

**v0.2.0 (2026-10-25, user: "visuals and colour codes; notes as comments on the side").** Notes now sit beside their
lines everywhere: Word margin comments with one reviewer per viewpoint (own colour, show/hide in Word), and
`side_notes.py` (script + comment cards in the margin, HTML + A4 PDF; LibreOffice's own margin-comment PDF clips RTL,
so we print through Chromium). `charts.py`: beat map with scene health, tension curve, presence grid, dialect map,
character voices, production stripboard (industry colours), in the report and as pictures on the Word notes page.
Colours follow the dataviz method: ten viewpoints in three validated colour families (only three categorical colours
pass all-pairs CVD checks), always labelled; verdicts use status colours with icons. New: voice profiles (digest),
`compare.py` for draft 2 (scene matching, old-note starting status), notes `turns`, `tension`, `previous`.
Blind test of the new-draft workflow (~90k tokens) against `al-mirsah-draft2-answer-key.json`: every checkable item
matched (incl. the compass note in an unchanged scene, correctly resolved via its new payoff; the telling line kept
open); it also found a real new issue (the engine setup no longer pays off). Fixed from its feedback: ids/strengths and
status definitions in SKILL.md, real path in compare.py output. Open: compare tension between drafts.

**v0.3.0 (2026-10-25, user picked "read to the writer's intent" and "scene cards + arcs").** `intent.py`: a bilingual
Word intent form (about, question, feel, unsure, deliberate choices, audience, minutes, notes wanted, characters with
dialect) read back to intent.json; digest shows the intent and checks dialects against what the writer declared
(a declared switcher is not flagged); notes gain `intent_check`. `replies.py`: the writer's Word replies (threaded
reply via commentsExtended, own comment on the same line, text typed into the note, Resolved) read back by note #n;
`compare.py --replies`; SKILL.md rules (deliberate → dropped, fixed → verify, disagree → withdraw or one new argument,
never repeat). `cards.py`: scene cards board by beat (HTML/PDF), Word cards table, reorder round trip (x drops a
scene). `arc_chart`: up to 3 characters, the three validated colours, direct labels. Blind test with the filled
intent sheet (~80k tokens, `al-mirsah-intent-answer-key.json`): all five musts met (grandmother's deliberate MSA not
flagged, now a strength; mother's MSA line still questioned; both "unsure" points answered; grief-to-action judged
partly because S8 is the uncle's choice; open ending respected, with the sharp note that S12 closes it too early).
Fixed from its feedback: --intent on the build line, blank-field guidance, voices bar wrapping.

**v0.4.0 (2026-10-25, user: "keep going").** Verdict anchors (one sentence per colour per viewpoint, shown in the
report) and note quality warnings. PDF input (text rebuilt in reading order from pdftotext's positioned words, element
type from the indent, title page, paragraph breaks from line pitch, split words re-joined) and Final Draft (.fdx) in;
.fdx out for English. Arabic font switched to Amiri: Noto Naskh produced PDFs whose text could not be copied (13/29
words intact vs 29/29). Focused passes (`scope`: first-pages, lenses) with scoped checks and charts; tension overlay of
the previous draft. Blind test (~90k tokens, PDF in, a 3-page festival read then a dialogue pass): PDF read correctly
(13 scenes); the first-pages pass found the telling line, the on-the-nose mother, the repeated refusal and the passive
heroine in the first 6 scenes; the dialogue pass found both MSA slips, "her father's daughter" said five times and asked
whether Salem's words sound Emirati rather than Sur. Fixed from its feedback: a real CSS clash that emptied the voices
table and stripboard in reports, two PDF words split by pdftotext, the tension warning on focused passes, first-pages
charts now show only the read scenes, per-line dialect voting, phone overflow of wide tables.

**v0.5.0 (2026-10-25, user: "the writer gives the general story and you provide a template").** Story idea → template:
Claude writes a small story_map.json (the writer's exact words placed on the chosen structure's beats, open questions
about this story, gaps); `story_template.py` checks every quote is the writer's own words (invented events are refused)
and builds a Word template around the story (story untouched in blue, what we heard / still open, structure + one
alternative, page targets and a rough scene count per beat, beats with fragments, questions in grey, gaps in amber,
characters, places, styled draft section) and a one-page story map. Blind test (~75k tokens) on a Gulf voice-note
transcript and an English idea: stories kept verbatim (fillers included), kishotenketsu / short-one-moment chosen with
reasons, the unknown middle and endings left as amber gaps, nothing invented; the "no gaps" warning stopped one
stretch (an ending wish placed on a beat). Fixed from its feedback: story map wraps onto one page, working title from
the writer's first words (no more file clashes), rule on reusing a quote.

**v0.6.0 (2026-10-26, user: "what about documentary work? templates and helpers"; "1. everything 2. skip" = build all of
it, no consent/release checklist).** Documentaries, with the same rule (help, never write; quotes from real people are
never typed):
- 7 `doc-` structures (after Bernard, *Documentary Storytelling*) and a 13-section proposal/treatment
  (`references/doc_proposal.json`); blank template = proposal sections, real-people table, beats in minutes, a picture |
  sound draft table; story maps take `kind: documentary` with `sections` and an access check.
- `transcripts.py`: SRT/VTT/timestamped text/Word (incl. tables) → `bites.json` (id, speaker, timecodes; short cues
  joined into sentences; directions like «(يضحك)» kept apart; interviewer marked); `index`/`show` for cheap reading.
- `paper_edit.py` (+ `schemas/selects.schema.json`): selects name bite ids only, so every quote is verbatim; Word
  paper edit (picture | sound, theme tints, ✂ on joins of one speaker's words from different moments, gap rows, time
  per section and per speaker) + CSV cut list; warns on interviewer lines, reuse, joins, running time over or far under.
- `av_script.py`: two-column scripts from Word tables or «صورة:/صوت:» lines → laid-out RTL Word/PDF, numbered through.
- Documentary reader: `references/lenses_doc.json` (story, point of view, evidence, real people, ethics, access,
  visual, sound, archive, fit; same families, verdicts, anchors), chosen by `"lens_set": "documentary"`;
  `doc_to_script.py` (treatment, A/V, paper edit → script.json); margin comments inside the A/V table; notes take a
  `row`; digest flags narration, on-screen claims, reconstructions, archive, superlatives in what the film states,
  unnamed people, and with `--bites` lines no recording holds; the report shows sections, rows, spoken time, voices.
- `doc_helpers.py`: archive log (Word + CSV, merges what the team filled in, marks items no longer used) and shoot
  list (pending access first; skeleton from the A/V script).
- Samples: `samples/script-desk/story-ideas/sur-dhow-doc-idea.txt`, `samples/script-desk/doc/` (an SRT interview, a
  workshop transcript, an A/V draft with 8 planted problems); key `evals/fixtures/script-desk/sur-doc-answer-key.json`.
Blind runs (~78k, ~76k, ~101k tokens): idea → template met every must (access, approach, archive, the question kept
verbatim, nothing invented, crisis/ending left as gaps); paper edit met every must (no interviewer lines except one it
argued for, Rahim given a voice, a gap row for the son, it repaired two ✂ joins the checker caught); the reader found
all 8 planted problems with the right viewpoints plus the sound strength, and one unplanted (the son's line is in no
transcript). Fixed from feedback: story-map proposal panel kept on one page, `--list` shows beat ids, selects schema,
under-target warning, silences not counted as speech, ambience no longer a "speaker", intent fields accept text,
transcript check (`--bites`), row anchors, clearer SKILL steps. Open: real transcription-service exports untested;
the "seen but not heard" hint only catches generic words (it missed the merchant on a video call).

**v0.7.0 (2026-10-26, user: "keep the default to docx unless asked; the skill should interact with questions; explain
how to use the files; explain the story structures").** Word is the only default deliverable: `format_script.py
--also pdf,fountain,fdx`, `story_template.py --map`, `paper_edit.py --csv/--pdf`, `av_script.py --pdf`,
`doc_helpers.py --csv` are opt-in; side notes and the report are built on request; the archive log merges a filled-in
Word log. SKILL "Talk with the writer": one round of choices up front (AskUserQuestion, recommendation first), ask
instead of guessing when the story leaves something needed unclear, end each reply with one or two questions about
their story or the next step (max three), stop asking when told. Structure choice is offered before building (with
`build_template.py --list --fits`). `guide.py` builds the writer's guide (Word, ar/en): how to talk to the desk, colours,
how to use every file (styles, margin replies, cards, paper edit, A/V, archive), and all 14 structures explained;
structures.json gained `when`/`tradeoff` (ar/en), also shown in both templates. Each Word file opens with a short
"how to use this file". Story map: line breaks kept, always one printed page.

## 3f. Milanote (pre-production boards), ✅ BUILT (2026-11-28)
**Decisions with the user (2026-11-28):** route B, the self-hosted Milanote MCP server by Cotlet (`milanote-api-mcp`;
Milanote has no public API). All skills feed it; one direction only (skills → Milanote); designed for **pre-production**;
the skills are public, so **no agency board structure**: Claude asks which board, every time.
**Reviewed** (v1.0.5): Elastic 2.0 (own use incl. own business OK; no reselling as a service); network only to
app/media.milanote.com; reads only Milanote cookies from Chrome via remote debugging, saved 0600; 30 tools; **no image
upload** in the free version (link cards show previews; our own images are listed to drag in by hand).
**Built:** `zamakan-core/scripts/milanote_plan.py` (offline: output → board plan with stable card ids; `--pending` for
reruns); `zamakan-core/references/milanote.md` (setup on the user's computer, ask-show-yes, build order, resume file
`milanote-sent.json`, never publish/share/trash unasked); one line in each skill's deliver step. Boards: scout
(brief → territories → patterns → sparks → before kickoff), shots (look → techniques → people → production → prep),
story map (story → characters → beats: writer's words blue, questions yellow → places → open questions), script
breakdown (scenes → locations → cast), documentary shoot list (to-dos, pending first).
**Tested live (2026-11-28)** on the user's computer: story map «المرساة» → 8 columns, 17 cards, colours, Arabic and
card order all right (user checked); `--pending` then reported 0 left. Fixes from the test: columns are added in reverse
(they stack on top of Unsorted), the user drags them from Unsorted to the canvas, and the summary warns near the free
plan's 100-card limit (about 3 calls per card).
**Upgrade (2026-11-28, "state of the art" boards):** `milanote_build.py` builds a whole board in one command through
the server's own Python API (`milanote_api_mcp.call`, its documented scripting route): dry run reads the room left
(`get_usage`), `--yes` builds with retries, never doubles a card after a dropped answer, resumes, checks the live board
and writes `milanote-report.json`; `--template` reuses the user's own template's columns (already on the canvas).
Found live: Milanote counts only notes, links, images, files and to-do lists (columns, boards, tasks are free), and a
link to a picture's own address becomes a **real image card** (Milanote copies it). Plans (schema /2) now carry a legend
card, stills and thumbnail fallbacks as pictures, scene cards coloured by time of day, shoot-list due dates, and
`fit()` steps the layout down (full → grouped → no pictures → key links → text only) to the room left without losing
any words. Live test: shoot list with due dates, 9 calls in 34 s, rerun added 0. Not yet live: the picture fallback and
`--template` (the account had 4 cards left; offline tests cover both).
**Full live run (2026-11-28):** a documentary brief ("a deaf person trying to find a job") through all three skills:
reference scout (17 refs verified, 3 territories), shot scout (16 shots, 5 groups), script desk documentary (story map
doc-character 52 min, shoot list), then four Milanote boards nested in one pre-production board: look 44 cards with 4 real
pictures, references 19 (key links), story map 15, shoot list 2; all checked live, 0 missing, nothing doubled.
Found: Milanote timed out often (the 44-card board took an hour; the references board stopped twice after five
timeouts and resumed cleanly). Fixed: longer retry waits (up to 90 s), a resumed board keeps its first layout (else ids
change and cards double), a clean STOPPED message instead of a traceback, and the guide says to run builds in the
background. Trashed cards keep counting against the free plan until the trash is emptied in Milanote.
**Sorted on the canvas (2026-11-29):** columns no longer stay in the Unsorted panel: after the cards are in, the builder
lays them left to right on the canvas in plan order (the server's own move helper, the drag-and-drop move; canvas
format read from a hand-laid board: section CANVAS, x/y in grid units, columns ~37 apart), and lays the boards of a
`--parent` out by title. Reruns re-sort and refresh only the legend. Checked live on all four boards (8/8, 8/8, 8/8,
1/1 columns on the canvas) and by eye from Milanote's PNG export.

## 3g. Feature 5: Director's treatment (`zamakan-treatment`), ✅ BUILT v0.2.0 (2026-12-31: rebuilt after the user's review)
**Goal:** a director gets a pitch-ready treatment as fast as possible through a short back-and-forth of questions.
**Decisions with the user (2026-12-30):**
- Formats first: **commercials**, **short / feature film**, **branded doc / content** (music videos later).
- **The skill drafts the prose in the director's voice** (first person, like a treatment writer), built only from the
  brief and the director's answers; anything the skill adds on its own is marked *suggested* until the director keeps it.
  (Different from the script desk on purpose: a treatment is a pitch document, not the director's script.)
- Delivered as a **visual deck (PDF + PPTX)**, landscape and image-led, in the director's or production house's brand
  (design system), plus a **Milanote** pre-production board.
**Prior art (2026-12-30):** no open-source skill with a question workflow and images. a5c-ai/babysitter
`treatment-writing` writes narrative prose only (borrow its section list, not its code); StudioBinder, Assemble and
Soundstripe agree on the core sections (idea, story, look and tone, camera and light, casting, locations, wardrobe and
art, music and sound, edit and pace, references, production).

**Workflow (what the director sees):**
1. Drop in what exists (brief, script, song, voice note). `intake.py` reads it and fills every field it can, so no
   question repeats the brief, and lists the brief's must-haves (product shots, logo, legal line, durations, versions).
2. Round 1: one screen, at most 4 tap-to-answer questions (format and length, the angle in one line, the feeling in
   three words, the deadline), chosen by impact from a question bank.
3. Draft v1 fast: every section present, gaps clearly marked; real reference frames from the shot scout (verified,
   credited).
4. Round 2: only questions that change the treatment (casting, location, wardrobe, music…), each with 2–3 suggested
   answers to tap.
5. Iterate: answers in chat update only the affected sections; each version keeps a short changelog.
6. Checks before it goes out: brief coverage, beat timings vs duration and cutdowns, gaps, feasibility (days, kit,
   permits in Oman / the job's market), cultural fit; then a visual check of the deck.

**Contract:** `treatment.json` (kind, title, brand/agency/director, duration and deliverables, language; must-haves with
where each is answered; sections by kind, each with `text`, `status` drafted | from_director | suggested | gap, the
answers it came from, open questions; references from shots.json) + `answers.json` (every question asked and its
answer, so each sentence traces back to the director or the brief).

**Sections by kind:**
- commercial: idea in one line · director's note · the film beat by beat (timed) · look & tone · camera & light ·
  casting · locations · wardrobe & art · music & sound · edit & pace · cutdowns & formats (30/15/6, 16:9 / 9:16) ·
  product & brand moments · production notes · references
- short / feature: logline · director's statement · synopsis · characters & casting · world & locations · look & tone ·
  camera & light · sound & music · structure & pace · references · production plan (days, budget level, team)
- branded doc: idea · director's note · subjects & access · approach (observational, interview, archive…) · structure ·
  look & tone · sound · deliverables & series plan · ethics & consent · production notes · references

**Build steps (each tested before the next):**
- **T1** contract + question bank (per kind and section, impact-ranked, with suggested answers) + `intake.py`
  (brief → known fields, must-haves, round-1 questions). Tests.
- **T2** `build_treatment.py` (treatment.json → branded landscape deck PPTX + PDF, image-led, gaps visible in drafts,
  `--final` refuses open gaps) + `check_treatment.py` (coverage, timings, gaps, feasibility, cultural flags, visual QA).
  Tests + look at every page.
- **T3** SKILL.md workflow (rounds, voice rules, when to call the shot scout / reference scout / script desk),
  Milanote plan for treatment.json. Tests.
- **T4** sample commercial brief (fictional client Rawaq) and a sample short-film idea; one blind run each where a
  second agent plays the director answering questions; fix what it finds; docs; plugin version.

**Built (2026-12-30), all four steps.** Scripts: `intake.py`, `treatment.py` (new / next / answer / status / bump /
frames), `build_treatment.py`, `check_treatment.py`; `milanote_plan.py` reads treatment.json. Samples in
`samples/treatment/` (Rawaq cold-brew brief + filled treatment, Arabic short idea + filled treatment). 33 tests.
**Blind runs (2026-12-30):** two agents ran the whole flow on briefs they had never seen, with a hidden "director"
answer sheet answering only the questions they asked: an English commercial (Sahil Water, Khareef, 45s + cutdowns) and
an Arabic branded documentary (falaj, a bank's 50th). Both finished end to end. Fixed from their reports:
check severity (gaps and open must-haves warn on drafts, block finals); questions (Arabic option labels, round 1 fills
its screen, drafted sections still get confirming questions, --skip / --brief answers never return, "draft first"
after round 1, must-haves sent with each screen to filter options, new frames / end line / season / languages /
archive questions, docs ask access and consent early); intake (bullets under a Mandatories heading, Arabic and English
negatives and language lines, the treatment's due date told apart from the film's delivery date); checks (brief lines
missing from the must-haves, children without guardian consent, pending access, weather without a contingency, open
questions a final would drop, suggested versions); deck (running head + section titles, continuation slides titled,
short craft sections share a slide, readable right-to-left versions table, designed blocks for missing frames, 2×2
references, draft tag off the picture, Arabic-Indic digits, «المخرجة» for a woman director, budget in words, ASCII file
names); director's own frames (`frames --dir`); Milanote (access, open questions, permits once).
**v0.2 (2026-12-31), after the user called v0.1 "AI sloppy".** Studied real treatments: Emil Nava's "River" (text, via
StudioBinder), Robin Piree's commercial treatments (Porsche, a watch, eyewear: page images), the Sundance project-deck
guidelines, an awarded ECD's Q&A on how agencies pick directors (IDIDTHAT), treatment-writer guides (The Gate, Musicbed).
The video the user sent (Nur Niaz, "Director's Treatment: The Ultimate Guide to A Winning Pitch") couldn't be watched
from the cloud (YouTube bot wall, no transcript online). Findings and changes:
- Writing: real treatments tell the film in order, in plain present-tense prose with "we" and "I", loose and confident;
  v0.1 filled template sections with adjective lists. → the director tells the film first (`tell_it`, plain chat), their
  telling is the raw material; `writing.md` rewritten around the River model with before/after pairs; `slop.py` flags
  stock words, "not just X but Y", lists posing as sentences, dotted triplets, em dashes, same-shape sentences, bullets
  in prose (EN + AR), and passes Nava's real text clean; the check reports them as `writing` warnings.
- Layout: real decks are carried by full-bleed frames, prose beside one image, small letter-spaced labels, a hello letter
  and a final word, a disclaimer. v0.1 had cards, tiles, tables, chips, a timeline, amber panels and a checklist in the
  deck. → new renderer: cover on a frame, hello beside the director's photo or a frame, the idea on a frame, one page per
  moment of the film, a mosaic for the look, a page per person/place with faces, "making it" in sentences, a final word,
  credits + disclaimer; detail crops when frames run out, quiet typographic pages before any empty box; draft machinery
  moved to `<deck>-notes.md`. New fields: `director_photo`, `final_word`. New question: `photo`.
- Tested on real film stills (Film-Grab) in English and Arabic; fixed a right-to-left bug that put text over the frame.
**Known limits:** negative must-haves ("no bank staff interviews") and counts ("the bottle twice") are not checked
against the text: the brief checklist slide shows them for a person to judge; the real AskUserQuestion conversation
with a director is untested (the blind runs simulated it); music videos not built yet.

## 4. Build steps & test gates (Feature 1)

| # | Step | Test gate | Status |
|---|------|-----------|--------|
| 0 | Plan + requirements | You approve | ✅ |
| 1 | Sample client package (Rawaq) + answer key | PDF renders correctly; known traps verified | ✅ |
| 2 | Output contract: spec.json schema + validator, gold Rawaq spec, consumer contract, brand.md template | 17 pytest pass; every deliberate mistake caught | ✅ |
| 3 | Scripts: inventory, pdf digest (colours/swatches/conflicts/flags/renders), fonts, logos, extract_all → digest.md | 59 pytest pass; every answer-key trap detected | ✅ |
| 4 | build_design_system.py: tokens.json (DTCG 2025.10), tokens.css, manifest, sources.md (+contrast), **DESIGN.md** (passes Google's linter: 0 errors), preview style tile | 73 pytest pass; deterministic; preview awaiting your review | ✅ |
| 5 | SKILL.md for zamakan-design-system + zamakan-core (+ client.py, spec guide, grader) | First end-to-end run on Rawaq: 16/16, spec matches gold; 6 skill issues fixed | ✅ |
| 6 | Evals: with-skill vs without-skill, graded against answer key | Iteration 1: both 16/16 (assertions too easy); skill 3.4× faster, 37% fewer tokens, fixed contract. Iteration 2: harder assertions, 3 runs each | 🟨 |
| 7 | Iterate until the answer-key score and your review are both satisfied | — | ⬜ |
| 8 | Trigger tuning (description optimisation) | Trigger accuracy on held-out queries | ⬜ |

## 4b. Prior art & reuse ("don't reinvent the wheel")

| Source | What we take | What we don't |
|---|---|---|
| [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) (MIT, 50 skills) | Architecture confirmation (shared context file read by every skill = our contract); Agent Skills spec conventions (name = dir, description ≤1024 chars, SKILL.md <500 lines, `metadata.version`); `evals/evals.json` per skill (ours live in `evals/skill-evals/`, outside the skill folders, so test agents never see them); plugin packaging. Generic skills (copywriting, ad-creative, social, ab-testing, competitor-profiling…) can be **used alongside** ZAMAKAN instead of rebuilt | Its single per-project context file (we need many clients); no Arabic/Gulf layer; no design-system extraction; no campaign-reference research |
| [google-labs-code/design.md](https://github.com/google-labs-code/design.md) (Apache-2.0, alpha) | Emerging standard for describing a design system to AI agents → we **export a DESIGN.md** from spec.json for interoperability (Stitch, coding agents) | Not our source of truth: UI-only, no logos/photography/Arabic typography rules |

ZAMAKAN focuses on what nobody else covers: brand files → verified design system, the campaign
reference scout, bilingual Arabic/Gulf craft, and agency-scale multi-client structure.

## 5. Decisions log

- Agency with many clients; Arabic + English (Gulf); used in Claude Code.
- Architecture: many sub-skills sharing contracts, with scripts to save tokens.
- Feature 1 = design-system creator, **visual identity only** (verbal identity later).
- Typical input = a full guideline PDF. Missing values → **skill proposes**, marked as proposed.
- Arabic register will be asked per client (relevant for later copy skills).
- Client data lives in git-ignored `clients/`; only the fictional sample is committed.
- Feature 2 = campaign reference scout: tiered depth, award work + live competitor ads,
  shared agency library. Build after Feature 1 is finished and tested.

## 5b. Iteration-1 learnings (adopt from the baseline)

The no-skill baseline did several generic things worth building into the skill:
1. Extract icons / vector graphics from the PDF as SVG assets (script).
2. Generate clear-space-padded logo files (script, from the clear-space rule).
3. Render graphic elements, pattern and icons on the preview style tile.
4. Audit application/mock-up pages against the rules and flag contradictions.
5. Sample on-brand renders → belongs to a future *social post designer* sub-skill.

## 6. Progress log

- 2026-12-31: Treatment v0.2 (§3g): rebuilt from real treatments after the user's review: the director tells the film first, slop filter, image-led layout, draft notes outside the deck; plugin 1.13.0; 357 tests pass.

- 2026-12-30: Feature 5 built (§3g): director's treatment skill, 4 steps, 2 blind runs (EN commercial, AR branded doc) and their fixes; plugin 1.12.0; 353 tests pass.

- 2026-12-30: Feature 5 planned (§3g): director's treatment with a question back-and-forth; commercials, short/feature, branded doc; drafts in the director's voice; deck PDF+PPTX + Milanote.

- 2026-11-28: Milanote (§3f): every skill can build a pre-production board through the self-hosted Milanote MCP server; plan builder + protocol + tests; live test pending on the user's computer.
- 2026-11-28: Milanote live test passed (story map board, 17 cards); columns now added in reverse, Unsorted-panel note, free-plan card warning.
- 2026-11-29: Milanote boards sorted on the canvas (columns left to right, boards by title); legend refresh on rerun.
- 2026-11-28: full live run (deaf jobseeker documentary): 3 skills → 4 Milanote boards, 80 cards; builder hardened (retries, layout kept on resume, clean stop).
- 2026-11-28: Milanote boards upgraded: one-command builder (`milanote_build.py`), real picture cards, legend, fit-to-room layouts, template reuse, due dates; plugin 1.10.0.

- 2026-11-17: Scout: `social.py` for TikTok, Instagram, Vimeo and YouTube posts, after studying Agent Reach (MIT): public routes first, the user's own login only on their computer, honest wall codes; verify keeps walled posts unverified (not rejected); shot scout lists Vimeo accounts with it; yt-dlp added (optional). 298 tests pass.
- 2026-11-11: Script desk: English lines in an Arabic template now read left to right.
- 2026-10-27: Design system run on Waqteeh (user's own brand, local only); positioning scout run for it (21 verified references added to the shared library).

- 2026-10-26: Script desk v0.7 (§3e): Word by default, asks the writer questions (structure choice first), writer's guide with every file and structure explained; plugin 1.7.0.
- 2026-10-26: Script desk v0.6 (§3e): documentaries (doc structures + proposal, transcripts → bites → paper edit, A/V script, documentary reader, archive log, shoot list); 3 blind runs passed; plugin 1.6.0.
- 2026-10-13: Requirements captured; plan drafted.
- 2026-10-13: Re-scoped to the sub-skill architecture; built the Rawaq sample package and answer key.
- 2026-10-13: Feature 2 (reference scout) defined; network limits of the cloud environment noted.
- 2026-10-13: Step 2 done. Design: the agent writes only spec.json + brand.md; scripts generate the rest.
- 2026-10-25: Script desk v0.5 (§3e): story idea → template (story map, Word template, one-page map); blind test on a voice note and an English idea; plugin 1.5.0.
- 2026-10-25: Script desk v0.4 (§3e): verdict anchors, quality warnings, PDF/FDX input, Amiri font, focused passes, tension overlay; blind PDF/first-pages test; plugin 1.4.0.
- 2026-10-25: Script desk v0.3 (§3e): intent sheet, margin conversation, scene cards with reorder, arc chart; blind intent test met all five musts; plugin 1.3.0.
- 2026-10-25: Script desk v0.2 (§3e): side comments (Word reviewers per viewpoint, side-notes PDF), six charts, voice profiles, draft comparison; blind new-draft test matched the answer key; plugin 1.2.0.
- 2026-10-25: Script desk built (§3e): templates, Arabic RTL formatter (Word/PDF/Fountain), ten-viewpoint reader with coloured comments and report; blind test 8/9 planted flaws; plugin 1.1.0.
- 2026-10-25: Installable plugin (user: "a skill that anyone can use"). The repo is now a Claude Code marketplace (`.claude-plugin/marketplace.json`) with one plugin, `plugins/zamakan` (v1.0.0, all four skills, since they share scripts). Skills stay real folders in `.claude/skills/` (cloud sessions load them); `plugins/zamakan/skills` is a link that Claude Code resolves into real files on install (tested in a clean home: install, then client/library/board/deck run from the cache). New `zamakan-core/scripts/workspace.py`: outputs go to the user's project folder (never the plugin cache or ~), and a project `zamakan-agency.json` overrides the home market for other agencies. New `doctor.py` checks Python, packages, Chromium, LibreOffice and web access. `claude plugin validate` passes; tests/test_plugin.py added. Open: no LICENSE yet (the user's choice); the shared library/ is not shipped in the plugin (each user's library starts empty).
- 2026-10-21: Shot scout documentaries (user request): `docs` search (Short of the Week documentary genre + YouTube channels Guardian Documentaries, NYT Op-Docs, Al Jazeera Documentary (Arabic), Al Jazeera English, BBC Stories, POV + YouTube), `channel-search`, `--genre`; 8 documentary techniques (interview, direct address, observational, archival, reenactment, animated doc, diary film, essay film); documentary + mental-health moods; kind documentary/docuseries; ethics rules (consent, trigger warnings, documentaries vs explainers). BPD board now 27 references with a Documentaries part. 221 tests.
- 2026-10-18: Oman Oil campaign recreated in the client's theme: a light design system from the one-page brand sheet (blue #0D80BF, green #99BF3C, grey #DEDEDB; GE Flow / ITC Avant Garde named, stand-ins Tajawal + TeX Gyre Adventor until the files arrive), 21-slide deck (pptx + pdf). Renderer fixes: logo on a white panel on dark covers when no reversed logo exists, fills/rings/muted text nudged to stay readable, deck text fitting measured from the actual font (wide faces). 218 tests.
- 2026-10-18: No limits on output (user): default scope is now `global` (GCC/MENA preference only when asked); reference and shot counts are floors, never caps (brief.target_count max removed); Omani/Gulf work is included when it fits, never as a quota or ordering rule. Oman stays the home market only for production notes, fit and the direct ring. 215 tests.
- 2026-10-18: The user is Omani and ZAMAKAN is based in Oman: home market moved to Oman for every skill (`zamakan-core/agency.json`, OM default in briefs, competitor click-lists, Ads of the World country list, 'Shooting in Oman' production notes, Omani calendar + culture notes incl. National Day 20–21 Nov per RD 15/2025). Inspire me puts Omani cinema first (`references/oman-cinema.md`: sources + checked starting list). Oman Oil boards and 'The unsaid' updated. 214 tests.
- 2026-10-18: Shot scout v0.2.0: Inspire me mode (viewing programmes for writers, DOPs, directors, editors), film_facts.py (Wikidata credits + craft notes), Short of the Week; 33 shot tests.
- 2026-10-18: Feature 3 (Shot Scout) built end to end (§3c): 8 scripts, 67-technique EN/AR dictionary, dark shot board, 27 tests (207 total); one real run per mode.
- 2026-10-18: Feature 3 (Shot Scout) planned with the user; see §3c.
- 2026-10-15: First real client run (Oman Oil, Ramadan for taxi drivers, MENA, board): 23 references all live (10 read, 8 login walls, 5 videos unwatched), 4 territories. Added `build_outputs.py --logo` (house look + client logo). Fixed a privacy leak: client-relative tags (client-own-work, competitor) no longer reach the shared library. 180 tests.
- 2026-10-14: Shipped: final polish (unused imports/f-strings removed), plain-language README.md added; PR to `develop`.
- 2026-10-14: Fixed the remaining agent-reported issues without new runs (see iteration-3-agent-feedback.md, Status); 178 tests.
- 2026-10-14: Iteration 3 benchmark stopped early at the user's request (tokens; usage limit hit twice). Done: blind
  judging of iteration 2 (fixed packets): skill 2 wins, 3 losses, 83% vs 88%; iteration 3 partial checks 31/33 with vs
  22/25 without, no judging. Found: the skill's examples leaked the Rawaq scenario (fixed, test added); YouTube thumbnails
  treated as logos (fixed); broken Snapchat click-list links (fixed). Remaining issues in
  `evals/scorecard/iteration-3-agent-feedback.md`. Next benchmark only when the user wants to spend on it.
- 2026-10-13: Scout iteration 3 built (benchmark not yet re-run). 3a test definitions moved out of skill folders
  (`evals/skill-evals/`), brand.md fallback. 3b fetch_meta: URL normalising, requested URL kept, oEmbed retry + YouTube
  thumbnail fallback, tiny/logo images dropped and flat ones flagged (real flat ads exist: Coinbase QR, VOO), `--out`
  appends; thumbnails keyed by URL, letterbox trimmed, `run.cover`, competitors' ads never cover/lead. 3c verify:
  per-link evidence content/title/video, body-text matching; boards say "page read" / "page exists, details unconfirmed" /
  "video, not watched"; shared award sources allowed; thin-evidence teardowns and repeated thumbnails warned.
  3d competitor watch: `competitors.py` (search plan, click-list for social and ad libraries, recent YouTube uploads),
  `discover.py youtube-channel` (YouTube's new layout), window_months, owns/last_seen/manual_checks; SKILL.md 0.4.0
  with rules for search budget, missing competitors, country, alcohol, unwatched videos, award level, cover. 3e deck
  shows up to 6 insights; placeholders instead of empty tiles. 3f ranking: place names no longer count as relevance,
  off-topic pushed down, award signals, alcohol flag. 3g `evals/judge_scout.py`: blind A/B judgement on a creative
  director's rubric, scorecard shows it; prompts give both sides the same search-budget note. 171 tests pass.
- 2026-10-13: Scout 2f first pass done (user chose 1 run per scenario, ~2M tokens). 5 scenarios (GCC brief, global creative
  question, competitor watch, pitch, global brief) × with/without skill; `evals/bench_scout.py` + scenario-driven
  `grade_scout.py`; scorecard https://claude.ai/artifact/Gmjx7ao4bA2inZKD9CKsDT (history in `evals/scorecard/`).
  Result: with skill 62/62 checks, without 58/62; no invented links on either side; skill ~14% more tokens (202k vs
  177k), ~10% faster (10.5 vs 11.7 min). First grading was unfair to the baseline (8/17 on s1): fixed the grader
  (JSON territories/insights/countries, numbered headings, beauty check with base href, href/PDF link extraction,
  stylesheet @import, bot walls and unresolvable hosts not counted) and regraded. Honest read: property checks are near
  their ceiling; next round needs a blind side-by-side quality judgement and repeat runs for consistency. Competitor
  watch without the skill found more recent activity: that mode needs work. All agents shared a 200-search limit.
  Fixed during the run: client name leaking into the shared library via thumbnail.local; YouTube channel pages marked
  dead (fetch_meta used oEmbed for them); Arabic inline-span false positive in check_outputs. 40+ agent-reported issues
  logged in `evals/scorecard/iteration-2-agent-feedback.md` for iteration 3.
- 2026-10-13: Scout 2d done + sparks (2g). Library is now two layers: SHARED and client-neutral (`library/README.md`
  index by moment/category/market, one `campaigns/<name>/REFERENCE.md` per campaign with front matter, like
  awesome-design-md; usage counted via anonymous run fingerprints) and PRIVATE per client (`clients/<slug>/library/`,
  git-ignored: why it mattered, ring, scores, borrow, fit, territories). Any shared text naming the client is moved to
  the private notes and reported (tested with a planted leak). User asked for global inspiration whatever the scope:
  "Sparks from elsewhere" (3–5 far-away references, each with a provocation), `score.py --sparks`, validator warning,
  dark section in board + slide in deck. Sample run gained 3 real, verified sparks (Burger King Whopper Detour US,
  Heinz Draw Ketchup CA, McDonald's Raise Your Arches UK). Fixed: AotW parser preferred a dead YouTube thumbnail over the
  page's own image (and "first image on page" proved unsafe: it was a related campaign). 149 tests pass.
- 2026-10-13: Scout 2e done (user moved it before 2d): outputs wear the client's brand and are checked for beauty.
  `brandkit.py` reads the whole feature-1 design system: logo variant approved for each background (manifest), the
  client's own font files (subset + embedded in the board, installed for the deck PDF), colours by role, panel radius,
  divider, shadow and the signature element (Rawaq's arch frames the cover image, once, as its guideline says). Missing
  assets (mashrabiya tile) are reported, never drawn. New board (`render_board.py`) and deck (`render_deck.py`, 19
  slides) follow the kickoff story: insights → recommendation → territories → competitors → patterns → deep dives →
  references (R01…) → before kickoff. `check_outputs.py` renders desktop + phone + every slide and fails on sideways
  scroll, broken images, clipped text, low contrast, unloaded fonts, wrongly set Arabic; a sabotaged board is caught
  in tests. House style ships its OFL fonts. SKILL.md 0.3.0: scope question, strategy layer, build → check → look →
  deliver; kickoff default outputs board + deck. 140 tests pass. Weak spots: no ZAMAKAN logo file yet (house outputs
  show a wordmark-free cover); deck text fitting is estimated, not measured; proprietary fonts of borrowed looks fall
  back to system fonts.
- 2026-10-13: Scout 2c done: boards and decks take their look from a DESIGN.md (`theme.py`, `build_outputs.py --design`).
  Order: `--design` > the client's own `design-system/DESIGN.md` (found automatically) > ZAMAKAN house style
  (`assets/zamakan.DESIGN.md`, 0 errors / 0 warnings in Google's linter). `awesome:<name>` pulls any of the 84
  awesome-design-md brands (MIT, credited in the footer). All 84 load with readable text (WCAG AA enforced; brand
  colour kept for fills, nudged only for link text); prose-only files and one with broken YAML handled. Checked
  visually in 4 looks (house, Rawaq, Nike, Al Jazeera). Weak spots: brand fonts that are proprietary fall back to
  system fonts; the deck layout itself is unchanged until 2e. 137 tests pass.
- 2026-10-13: Scout 2a+2b done: strategy layer (insights, recommendation, before-kickoff, competitor check) and scope
  switch gcc/mena/global in contract, scorer and validator.
- 2026-10-13: User added to iteration 2: global scope switch, DESIGN.md theming + awesome-style library (both), full benchmark + scorecard.
- 2026-10-13: Scout step 4 done + iteration-1 eval: both 11/11, no invented links; skill faster, baseline better packaged (3c).
- 2026-10-13: Scout step 3 done: outputs built from a real 16-reference Ramadan run; library committed (user decision).
- 2026-10-13: Scout step 2 done: web access confirmed after restart; all sources tested live.
- 2026-10-13: Scout step 1 done. Network allowed by user but not applied to the running session; restarting the session. Apify skipped.
- 2026-10-13: Feature 1 paused by the user; switching to Feature 2 (reference scout).
- 2026-10-13: Step 5 done + iteration-1 eval (see 5b). Fixed: canonical roles, components, missing_assets, contrast pairing, docs.
- 2026-10-13: Step 4 done. One build command generates all contract files from spec.json; DESIGN.md validated with @google/design.md 0.4.0.
- 2026-10-13: Step 3 done. One command (`extract_all.py`, about 5 s) turns the brand folder into a 6 KB digest + 10 KB page text + 2 contact sheets. Reviewed marketingskills + DESIGN.md (see 4b).
