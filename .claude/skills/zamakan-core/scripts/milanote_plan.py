#!/usr/bin/env python3
"""Turn a skill's output into a Milanote board plan for pre-production: columns and cards (links, notes, to-do lists),
in the order a team works. milanote_build.py builds it in one command (or Claude does, with the Milanote MCP tools; see
references/milanote.md); this script never talks to Milanote itself, so it runs anywhere and is tested offline.

Reads (the kind is detected from the file):
  references.json   reference scout  → brief & recommendation · one column per territory (references as link + note)
                                       · patterns & white space · sparks · before kickoff (to-do)
  shots.json        shot scout       → the look · one column per technique · people to brief · production · prep (to-do)
  story_map.json    script desk      → the story · characters · one column per beat (the writer's words, then our
                                       questions) · places · open questions (to-do)
  script.json       script desk      → breakdown for prep: scenes · locations (with scene numbers) · cast (scene count)
  plan.json         documentary      → shoot list as to-dos, waiting on access first

Usage:
  python milanote_plan.py <file> [--out milanote-plan.json] [--title "Board title"] [--room N]   # N: cards left
  python milanote_plan.py --pending milanote-plan.json --sent milanote-sent.json    # cards not on the board yet

The plan (zamakan-milanote-plan/2): {board: {title}, density, columns: [{id, title, color?}], cards: [{id,
type: note|link|image|todo, column, text | url (+ fallback_image) | title+tasks [{text, due_date?}], color?, legend?}],
manual: [pictures saved only on this computer, to drag in by hand]}. Link and image cards are both made with add_link:
a picture's own address becomes a real image card. fit() shrinks a plan to the cards left on a free account.
Card ids are stable (built from the content, e.g. ref:R03:link), so a rerun only adds what is new.
"""
import argparse
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

COLORS = {"grey", "cyan", "green", "brown", "yellow", "orange", "red", "pink", "purple", "blue", "deep_blue"}
MAX_TASKS = 50  # Milanote's to-do list limit
L = {"en": {"brief": "Brief & recommendation", "patterns": "Patterns & white space", "sparks": "Sparks from elsewhere",
            "kickoff": "Before kickoff", "more": "More references", "look": "The look", "people": "People to brief",
            "production": "Production", "prep": "Prep", "story": "The story", "chars": "Characters", "places": "Places",
            "questions": "Open questions", "scenes": "Scenes", "locations": "Locations", "cast": "Cast",
            "shoots": "Shoot list", "rec": "Recommendation", "why": "Why", "thesis": "Thesis", "exec": "Executions",
            "risks": "Watch-outs", "white": "White space", "in_scenes": "scenes", "pages": "pages", "gear": "Gear",
            "budget": "Budget", "local": "Local", "ai": "AI", "how": "How", "yours": "Your words", "ours": "To decide",
            "pending": "waiting on access", "refused": "refused", "confirmed": "confirmed", "upload": "Drag in by hand",
            "gap": "Your story doesn't say this yet.", "legend": "How to read this board", "from": "Made from",
            "drag": "The columns, left to right:",
            "key": {"scout": ["green: brief and recommendation", "purple: one territory per column, best first",
                              "deep blue: sparks from other categories", "yellow: white space", "orange: before kickoff"],
                    "shots": ["brown: the look", "cyan: one technique per column", "pink: people to brief",
                              "orange: prep (tick as you go)"],
                    "story": ["blue: the writer's own words, unchanged", "yellow: our questions (never story)",
                              "orange: what the story doesn't say yet"],
                    "breakdown": ["yellow: day scenes", "deep blue: night", "orange: dawn or dusk"],
                    "shoots": ["orange: waiting on access", "red: refused", "green: confirmed"],
                    "treatment": ["green: the idea and the director's note", "purple: the film, beat by beat", "pink and brown: casting, locations",
                                  "blue: versions to deliver (tick them off)", "orange: still to decide"]}},
     "ar": {"brief": "الموجز والتوصية", "patterns": "الأنماط والفراغات", "sparks": "شرارات من بعيد", "kickoff": "قبل الانطلاق",
            "more": "مراجع أخرى", "look": "المظهر", "people": "من نكلّف", "production": "الإنتاج", "prep": "التحضير",
            "story": "القصة", "chars": "الشخصيات", "places": "الأماكن", "questions": "أسئلة مفتوحة", "scenes": "المشاهد",
            "locations": "مواقع التصوير", "cast": "الممثلون", "shoots": "قائمة التصوير", "rec": "التوصية", "why": "لماذا",
            "thesis": "الفكرة", "exec": "تنفيذات", "risks": "انتبه", "white": "فراغات", "in_scenes": "مشاهد",
            "pages": "صفحات", "gear": "المعدات", "budget": "الميزانية", "local": "محلياً", "ai": "ذكاء اصطناعي",
            "how": "كيف", "yours": "كلماتك", "ours": "للقرار", "pending": "بانتظار الموافقة", "refused": "مرفوض",
            "confirmed": "مؤكد", "upload": "اسحبها يدوياً", "gap": "قصتك لا تقول هذا بعد.", "legend": "كيف تقرأ هذه اللوحة",
            "from": "صُنعت من", "drag": "الأعمدة من اليسار إلى اليمين:",
            "key": {"scout": ["أخضر: الموجز والتوصية", "بنفسجي: منطقة لكل عمود، الأفضل أولاً", "أزرق داكن: شرارات من فئات أخرى",
                              "أصفر: فراغات", "برتقالي: قبل الانطلاق"],
                    "shots": ["بني: المظهر", "سماوي: أسلوب لكل عمود", "وردي: من نكلّف", "برتقالي: التحضير"],
                    "story": ["أزرق: كلمات الكاتب كما هي", "أصفر: أسئلتنا (وليست قصة)", "برتقالي: ما لا تقوله القصة بعد"],
                    "breakdown": ["أصفر: مشاهد النهار", "أزرق داكن: الليل", "برتقالي: الفجر أو الغروب"],
                    "shoots": ["برتقالي: بانتظار الموافقة", "أحمر: مرفوض", "أخضر: مؤكد"],
                    "treatment": ["أخضر: الفكرة وكلمة المخرج", "بنفسجي: الفيلم لحظة بلحظة", "وردي وبني: الممثلون والأماكن",
                                  "أزرق: النسخ المطلوبة (علّم ما انتهى)", "برتقالي: ما زال للقرار"]}}}


class Plan:
    def __init__(self, kind, title, source, lang="en"):
        self.d = {"schema": "zamakan-milanote-plan/2", "kind": kind, "source": source, "lang": lang,
                  "board": {"title": title}, "columns": [], "cards": [], "manual": []}

    def column(self, cid, title, color=None):
        col = {"id": cid, "title": title[:120]}
        if color:
            col["color"] = color
        self.d["columns"].append(col)
        return cid

    def note(self, cid, column, text, color=None):
        return self._card({"id": cid, "type": "note", "column": column, "text": text.strip()}, color)

    def link(self, cid, column, url, color=None, image=None):
        """A link card (Milanote shows the page's own preview). `image`: a picture to add instead when Milanote
        can't read the page (no title or preview came back)."""
        if url and re.match(r"https?://", url):
            card = {"id": cid, "type": "link", "column": column, "url": url}
            if image and re.match(r"https?://", image):
                card["fallback_image"] = image
            self._card(card, color)

    def image(self, cid, column, url):
        """A real image card: Milanote copies the picture from a public URL, as when you paste an image link."""
        if url and re.match(r"https?://", url):
            self._card({"id": cid, "type": "image", "column": column, "url": url}, None)

    def todo(self, cid, column, title, tasks, color=None):
        tasks = [t if isinstance(t, dict) else {"text": str(t)} for t in tasks]
        tasks = [{**t, "text": t["text"].strip()[:300]} for t in tasks if str(t.get("text", "")).strip()]
        for i in range(0, len(tasks), MAX_TASKS):  # split long lists so none goes over Milanote's limit
            part = tasks[i:i + MAX_TASKS]
            self._card({"id": cid if i == 0 else f"{cid}:{i // MAX_TASKS + 1}", "type": "todo", "column": column,
                        "title": title, "tasks": part}, color)

    def manual(self, what, path=None):
        self.d["manual"].append({"what": what, **({"file": path} if path else {})})

    def _card(self, card, color):
        if color:
            card["color"] = color
        self.d["cards"].append(card)


def lines(*parts):
    return "\n".join(p for p in parts if p)


def bullets(label, items):
    items = [i for i in (items or []) if i]
    return (f"{label}:\n" + "\n".join(f"• {i}" for i in items)) if items else ""


def legend(p):
    """First card of the first column: what the board is and its colour key (dropped first when room is short)."""
    t = L[p.d["lang"]]
    order = " → ".join(c["title"] for c in p.d["columns"])
    text = lines(t["legend"], bullets("", t["key"].get(p.d["kind"], [])).lstrip(":\n"), f"{t['drag']}\n{order}",
                 f"{t['from']}: {p.d['source']}")
    first = p.d["columns"][0]["id"] if p.d["columns"] else None
    p.d["cards"].insert(0, {"id": "legend", "type": "note", "column": first, "text": text, "color": "grey", "legend": True})
    return p


# ---------- reference scout
def from_references(run, src):
    refs = run["references"]
    shown = [r for r in refs if r.get("status") != "rejected"]
    code = {r["id"]: f"R{i:02d}" for i, r in enumerate(shown, 1)}  # the same short codes the board and deck use
    by_id = {r["id"]: r for r in shown}
    p = Plan("scout", run["run"].get("title") or run["run"].get("question") or "References", src)
    t = L["en"]
    c = p.column("brief", t["brief"], "green")
    if run["run"].get("question"):
        p.note("brief:question", c, run["run"]["question"])
    rec = run.get("recommendation")
    if rec:
        p.note("brief:recommendation", c, lines(f"{t['rec']}: {rec['summary']}", rec.get("rationale") and f"{t['why']}: {rec['rationale']}"), "green")
    for ins in run.get("insights", []):
        p.note(f"insight:{ins['id']}", c, lines(ins["text"], f"— {ins.get('source_name') or ''} {ins.get('date') or ''}".strip(), ins["source_url"]))
    placed = set()
    order = (rec or {}).get("territory_ids") or []
    terrs = sorted(run.get("territories", []), key=lambda x: order.index(x["id"]) if x["id"] in order else len(order))
    for i, tr in enumerate(terrs, 1):
        name = tr["name"] + (f" · {tr['name_ar']}" if tr.get("name_ar") else "")
        c = p.column(f"territory:{tr['id']}", f"{i}. {name}", "purple")
        p.note(f"territory:{tr['id']}", c, lines(f"{t['thesis']}: {tr['thesis']}", tr.get("why_this_client") and f"{t['why']}: {tr['why_this_client']}",
                                                  bullets(t["exec"], tr.get("example_executions")), bullets(t["risks"], tr.get("risks"))), "purple")
        for rid in tr.get("reference_ids", []):
            if rid in by_id and rid not in placed:
                ref_cards(p, by_id[rid], code[rid], c)
                placed.add(rid)
    rest = [r for r in shown if r["id"] not in placed and not r.get("spark")]
    if rest:
        c = p.column("more", t["more"])
        for r in rest:
            ref_cards(p, r, code[r["id"]], c)
    pats = run.get("patterns", [])
    if pats or run.get("white_space"):
        c = p.column("patterns", t["patterns"], "blue")
        for j, pt in enumerate(pats, 1):
            p.note(f"pattern:{j}", c, lines(pt["pattern"], " ".join(code.get(x, "") for x in pt.get("reference_ids", []))))
        if run.get("white_space"):
            p.note("white-space", c, bullets(t["white"], run["white_space"]), "yellow")
    sparks = [r for r in shown if r.get("spark") and r["id"] not in placed]
    if sparks:
        c = p.column("sparks", t["sparks"], "deep_blue")
        for r in sparks:
            ref_cards(p, r, code[r["id"]], c, spark=True)
    tasks = list(run.get("before_kickoff", [])) + list(run.get("open_questions", []))
    for comp in run.get("competitor_summary", []):
        tasks += [f"{comp['advertiser']}: {m}" if isinstance(m, str) else f"{comp['advertiser']}: {m.get('what') or m.get('url')}"
                  for m in comp.get("manual_checks", [])]
    if tasks:
        c = p.column("kickoff", t["kickoff"], "orange")
        p.todo("kickoff:tasks", c, t["kickoff"], tasks, "orange")
    return legend(p)


def ref_cards(p, r, code, column, spark=False):
    url = next((u["url"] for u in r.get("urls", []) if u.get("verified")), (r.get("urls") or [{}])[0].get("url"))
    p.link(f"ref:{r['id']}:link", column, url, image=(r.get("thumbnail") or {}).get("url"))
    head = f"{code} · {r['brand']} · {r['title']}" + (f" ({r['year']})" if r.get("year") else "")
    card = r.get("card", {})
    p.note(f"ref:{r['id']}:note", column, lines(head, card.get("idea"), card.get("why_relevant") and f"→ {card['why_relevant']}",
                                                 spark and r.get("spark") and f"✦ {r['spark']}"), "deep_blue" if spark else None)


# ---------- shot scout
def at_time(url, ts):
    if not ts or not url:
        return url
    parts = [int(x) for x in re.findall(r"\d+", ts)][-3:]
    secs = sum(v * 60 ** i for i, v in enumerate(reversed(parts)))
    if "youtube.com" in url or "youtu.be" in url:
        return url + ("&" if "?" in url else "?") + f"t={secs}s"
    if "vimeo.com" in url:
        return url + f"#t={secs}s"
    return url


def from_shots(run, src):
    t = L["en"]
    shots = {s["id"]: s for s in run["shots"] if s.get("status") != "rejected"}
    p = Plan("shots", run["run"].get("title") or "Shot references", src)
    look = run.get("look") or {}
    if look:
        c = p.column("look", t["look"], "brown")
        p.note("look", c, lines(look.get("summary"), look.get("summary_ar"), bullets("", look.get("traits")).lstrip(":\n"),
                                look.get("palette") and "Palette: " + " ".join(look["palette"])), "brown")
        p.manual("Contact sheet and palette from the shot board (saved on this computer)", "board.png")
    placed = set()
    for g in run.get("groups", []):
        title = g.get("title") or g.get("technique") or "Shots"
        c = p.column(f"group:{title}", title.replace("-", " ").capitalize(), "cyan")
        if g.get("note"):
            p.note(f"group:{title}:note", c, g["note"], "cyan")
        for sid in g.get("shot_ids", []):
            if sid in shots and sid not in placed:
                shot_cards(p, shots[sid], c)
                placed.add(sid)
    rest = [s for s in shots.values() if s["id"] not in placed]
    if rest:
        c = p.column("more-shots", "More shots")
        for s in rest:
            shot_cards(p, s, c)
    if run.get("people"):
        c = p.column("people", t["people"], "pink")
        for pe in run["people"]:
            p.note(f"person:{pe['name']}", c, lines(f"{pe['name']} · {pe['role']}", pe.get("known_for")))
    ps = run.get("production_summary") or {}
    if ps:
        c = p.column("production", t["production"], "grey")
        p.note("production", c, lines(bullets(t["gear"], ps.get("gear")), ps.get("budget") and f"{t['budget']}: {ps['budget']}",
                                      bullets(t["local"], ps.get("local_notes") or ps.get("ksa_notes")), bullets(t["ai"], ps.get("ai_notes"))))
    tasks = list(run.get("watch_list", [])) + list(run.get("open_questions", []))
    if tasks:
        c = p.column("prep", t["prep"], "orange")
        p.todo("prep:tasks", c, t["prep"], tasks, "orange")
    if any((s.get("thumbnail") or {}).get("local") and not (s.get("thumbnail") or {}).get("url") for s in shots.values()):
        p.manual("Stills saved on this computer only: drag them in from the job's thumbs/ folder", "thumbs/")
    return legend(p)


def shot_cards(p, s, column):
    t = L["en"]
    url = next((u["url"] for u in s.get("urls", []) if u.get("kind") == "video"), s["urls"][0]["url"])
    p.link(f"shot:{s['id']}:link", column, at_time(url, s.get("timestamp")), image=(s.get("thumbnail") or {}).get("url"))
    still = next((x for x in s.get("stills", []) if isinstance(x, str) and re.match(r"https?://", x)), None)
    if still:
        p.image(f"shot:{s['id']}:still", column, still)  # the frame itself, as a real picture
    cr = s.get("credits") or {}
    who = " · ".join(f"{k.upper() if k == 'dop' else k.capitalize()}: {', '.join(v)}" for k, v in cr.items() if v and k in ("director", "dop"))
    pr = s.get("production") or {}
    how = pr and lines(f"{t['how']}: {pr.get('how', '')}", pr.get("gear") and f"{t['gear']}: {pr['gear']}",
                       pr.get("budget") and f"{t['budget']}: {'$' * int(pr['budget'])}", (pr.get("local") or pr.get("ksa")) and f"{t['local']}: {pr.get('local') or pr.get('ksa')}")
    p.note(f"shot:{s['id']}:note", column, lines(f"{s['title']}" + (f" ({s['year']})" if s.get("year") else "") + (f" · {s['timestamp']}" if s.get("timestamp") else ""),
                                                  who, s.get("why"), how))


# ---------- script desk
def from_story(sm, src):
    lang = sm.get("lang", "ar")
    t = L[lang]
    beats_def = beat_names(sm.get("structure"), lang)
    p = Plan("story", working_title(sm), src, lang)
    c = p.column("story", t["story"], "blue")
    blocks = [b for b in sm["story"].split("\n\n") if b.strip()]
    if len(sm["story"]) > 1500 and len(blocks) > 1:  # a long, growing story: its first idea here, the rest sits on the beats
        p.note("story", c, blocks[0] + "\n…", "blue")
    else:
        p.note("story", c, sm["story"], "blue")
    if sm.get("characters"):
        c = p.column("characters", t["chars"], "pink")
        for ch in sm["characters"]:
            p.note(f"char:{ch['name']}", c, lines(ch["name"], ch.get("quote") and f"«{ch['quote']}»"))
    for bid, b in (sm.get("beats") or {}).items():
        c = p.column(f"beat:{bid}", beats_def.get(bid, bid), "purple")
        for k, f in enumerate(b.get("fragments", []), 1):
            p.note(f"beat:{bid}:f{k}", c, f"«{f}»", "blue")  # the writer's own words
        if not b.get("fragments"):
            p.note(f"beat:{bid}:gap", c, t["gap"], "orange")  # not in the story yet (amber in the Word template)
        for k, q in enumerate(b.get("questions", []), 1):
            p.note(f"beat:{bid}:q{k}", c, q, "yellow")  # our questions: never their story
    if sm.get("places"):
        c = p.column("places", t["places"], "brown")
        for pl in sm["places"]:
            p.note(f"place:{pl['place']}", c, lines(pl["place"], pl.get("quote") and f"«{pl['quote']}»", pl.get("cost_note")))
    qs = [h["open_question"] for h in sm.get("heard", []) if h.get("open_question")]
    if qs:
        c = p.column("questions", t["questions"], "orange")
        p.todo("questions", c, t["questions"], qs, "orange")
    return legend(p)


def working_title(sm):
    """The script desk's own working title (the writer's title, else their first words), so file and board names match."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "zamakan-script-desk" / "scripts"))
        from story_template import working_title as wt
        return wt(sm)
    except Exception:  # noqa: BLE001 - the plugin may ship without the script desk
        return sm.get("title") or " ".join(sm["story"].split()[:3]) or "Story"


def beat_names(structure, lang):
    f = Path(__file__).resolve().parents[2] / "zamakan-script-desk" / "references" / "structures.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        st = next(s for s in data["structures"] if s["id"] == structure)
        return {b["id"]: b["name_ar"] if lang == "ar" else b["name"] for b in st["beats"]}
    except Exception:  # noqa: BLE001 - names are a nicety; ids still work
        return {}


def from_script(sc, src):
    lang = sc.get("lang", "ar")
    t = L[lang]
    title = (sc.get("title_page") or {}).get("title") or Path(src).stem
    p = Plan("breakdown", title, src, lang)
    cast = OrderedDict()
    for e in sc["elements"]:
        if e["type"] == "character" and e.get("name"):
            cast.setdefault(e["name"], set()).add(e.get("scene"))
    c = p.column("scenes", t["scenes"], "purple")
    for s in sc["scenes"]:
        who = sorted({n for n, ss in cast.items() if s["n"] in ss})
        p.note(f"scene:{s['n']}", c, lines(f"{s['n']} · {s['heading']}", who and "· " + "، ".join(who) if lang == "ar" else who and "· " + ", ".join(who)),
               time_color(s.get("time")))
    places = OrderedDict()
    for s in sc["scenes"]:
        key = (s.get("place") or s["heading"]).strip()
        places.setdefault(key, []).append(s)
    c = p.column("locations", t["locations"], "brown")
    for k, ss in places.items():
        times = Counter(x.get("time") for x in ss if x.get("time"))
        p.note(f"location:{k}", c, lines(k, f"{t['in_scenes']}: " + " ".join(str(x['n']) for x in ss),
                                         " · ".join(f"{a} ×{n}" for a, n in times.items()), ss[0].get("int_ext")))
    if cast:
        c = p.column("cast", t["cast"], "pink")
        for n, ss in sorted(cast.items(), key=lambda kv: -len(kv[1])):
            p.note(f"cast:{n}", c, f"{n} · {len(ss - {None})} {t['in_scenes']}")
    return legend(p)


TIMES = {"yellow": ("day", "نهار", "صباح", "ظهر", "morning", "afternoon"), "deep_blue": ("night", "ليل", "مساء", "evening"),
         "orange": ("dawn", "dusk", "فجر", "غروب", "سحر", "sunset", "sunrise", "magic")}


def time_color(time):
    """Scene cards coloured by time of day, so a glance shows the night shoots."""
    t = (time or "").strip().lower()
    return next((c for c, words in TIMES.items() if any(w in t for w in words)), None) if t else None


def from_shoot_plan(plan, src):
    lang = plan.get("lang", "ar")
    t = L[lang]
    p = Plan("shoots", plan.get("title") or "Shoot list", src, lang)
    c = p.column("shoots", t["shoots"], "orange")
    for status, color in (("pending", "orange"), ("no", "red"), ("confirmed", "green")):
        items = [it for it in plan["items"] if it.get("access") == status]
        if items:
            label = t["pending"] if status == "pending" else t["refused"] if status == "no" else t["confirmed"]
            p.todo(f"shoots:{status}", c, f"{t['shoots']} · {label}",
                   [task_with_date(it) for it in items], color)
    return legend(p)


def task_with_date(it):
    """A shoot-list task; a date in `when` (YYYY-MM-DD) becomes its due date, so Milanote reminds the team."""
    task = {"text": " · ".join(x for x in (it["what"], it.get("where"), it.get("who"), it.get("when"), it.get("needs")) if x)}
    m = re.search(r"\b(20\d\d-[01]\d-[0-3]\d)\b", str(it.get("when") or ""))
    if m:
        task["due_date"] = m.group(1)
    return task


# ---------- director's treatment
def from_treatment(t, src):
    """A pre-production board from a treatment: the idea, the film, look, people, places, craft, versions to deliver,
    production, and everything still to decide. Section titles come from the treatment skill, in the deck's language."""
    lang = t.get("lang", "en")
    ar = lang == "ar"
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "zamakan-treatment" / "scripts"))
        import _t as TT
        defs = {d["id"]: d for d in TT.sections(t["kind"])}
    except Exception:  # noqa: BLE001 - the plugin may ship without the treatment skill
        defs = {}
    name = lambda sid, fallback: (defs.get(sid, {}).get("title_ar" if ar else "title") or fallback)  # noqa: E731
    secs = {s["id"]: s for s in t["sections"]}
    body = lambda s: lines(s.get("text", ""), "\n".join(f"• {b}" for b in s.get("bullets", [])))  # noqa: E731
    p = Plan("treatment", t.get("title_ar") if ar and t.get("title_ar") else t["title"], src, lang)
    todo = []
    c = p.column("idea", name("idea", "The idea") if "idea" in secs else name("logline", "Logline"), "green")
    for sid in ("idea", "logline", "note", "statement"):
        s = secs.get(sid)
        if s and s["status"] != "gap" and body(s):
            p.note(f"sec:{sid}", c, lines(name(sid, sid), body(s)), "green")
    film = next((secs[x] for x in ("film", "structure", "synopsis") if x in secs and secs[x]["status"] != "gap"), None)
    if t.get("beats") or film:
        c = p.column("film", name(film["id"], "The film") if film else name("film", "The film"), "purple")
        if film and body(film):
            p.note(f"sec:{film['id']}", c, body(film))
        for b in t.get("beats", []):
            tc = f"{int(b['t_in']) // 60:02d}:{int(b['t_in']) % 60:02d}–{int(b['t_out']) // 60:02d}:{int(b['t_out']) % 60:02d}" if "t_in" in b and "t_out" in b else (b.get("title") or b["id"])
            p.note(f"beat:{b['id']}", c, lines(tc, b.get("picture") or b.get("text"), b.get("sound") and f"♪ {b['sound']}"),
                   "yellow" if b.get("status") == "suggested" else None)
    look = secs.get("look")
    if look or t.get("references"):
        c = p.column("look", name("look", "Look & tone"), "brown")
        if look and body(look):
            p.note("sec:look", c, lines(body(look), t.get("palette") and " ".join(t["palette"])), "brown")
        for r in t.get("references", []):
            head = " · ".join(str(x) for x in (r.get("title"), r.get("maker"), r.get("year")) if x)
            if r.get("url"):
                p.link(f"ref:{r['id']}:link", c, r["url"])
            p.note(f"ref:{r['id']}:note", c, lines(head, r.get("note")))
            if r.get("image") and not str(r["image"]).startswith("http"):
                p.manual(f"Frame {r['id']} ({head}): drag it in from the job folder", r["image"])
    people = t.get("people", [])
    if people:
        sid = next((x for x in ("casting", "characters", "subjects") if x in secs), "casting")
        c = p.column("people", name(sid, "Casting"), "pink")
        for pe in people:
            acc = {"confirmed": ("مؤكد", "confirmed"), "pending": ("قيد التفاوض", "in talks"), "none": ("ليس بعد", "not yet")}.get(pe.get("access"))
            p.note(f"person:{pe['name']}", c, lines(pe["name"], pe.get("role"), pe.get("description"), pe.get("casting"),
                                                    acc and (f"الوصول: {acc[0]}" if ar else f"Access: {acc[1]}")),
                   "yellow" if pe.get("status") == "suggested" else None)
    places = t.get("places", [])
    if places:
        sid = next((x for x in ("locations", "world") if x in secs), "locations")
        c = p.column("places", name(sid, "Locations"), "brown")
        for pl in places:
            p.note(f"place:{pl['name']}", c, lines(pl["name"], pl.get("where"), pl.get("description"), pl.get("permit") and f"Permit: {pl['permit']}"),
                   "yellow" if pl.get("status") == "suggested" else None)
            if pl.get("permit"):
                todo.append(f"{'تصريح' if ar else 'Permit'}: {pl['name']} · {pl['permit']}")
    craft = [x for x in ("camera", "wardrobe_art", "music_sound", "sound", "edit", "approach", "brand_moments", "ethics") if x in secs and secs[x]["status"] != "gap" and body(secs[x])]
    if craft:
        c = p.column("craft", " · ".join(name(x, x) for x in craft[:3]) + (" …" if len(craft) > 3 else ""), "cyan")
        for x in craft:
            p.note(f"sec:{x}", c, lines(name(x, x), body(secs[x])), "yellow" if secs[x]["status"] == "suggested" else None)
    if t.get("deliverables"):
        c = p.column("versions", name("versions", "Versions") if "versions" in secs else name("deliverables", "Deliverables"), "blue")
        p.todo("versions", c, name("versions", "Versions") if "versions" in secs else name("deliverables", "Deliverables"),
               [" · ".join(str(x) for x in (d["label"], d.get("length_s") and f"{d['length_s']:g}s", d.get("format"), d.get("note")) if x) for d in t["deliverables"]], "blue")
    prod = t.get("production") or {}
    if prod:
        c = p.column("production", name("production", "Production"), "grey")
        p.note("production", c, lines(
            prod.get("shoot_days") is not None and f"{'أيام التصوير' if ar else 'Shoot days'}: {prod['shoot_days']:g}",
            prod.get("budget_level") and ((("الميزانية: " + ["منخفضة", "متوسطة", "عالية", "عالية جداً"][prod["budget_level"] - 1]) if ar else
                                           f"Budget: {'$' * prod['budget_level']} ({['lean', 'mid', 'big', 'premium'][prod['budget_level'] - 1]})")),
            prod.get("crew") and f"{'الفريق' if ar else 'Crew'}: {prod['crew']}",
            prod.get("schedule"), bullets("الأدوات" if ar else "Kit", prod.get("kit")), bullets("المخاطر" if ar else "Risks", prod.get("risks"))))
        todo += [f"{'تصريح' if ar else 'Permit'}: {x}" for x in prod.get("permits", [])]
    for pe in people:
        if pe.get("access") in ("pending", "none"):
            todo.append(f"{'تأكيد الوصول' if ar else 'Confirm access'}: {pe['name']}")
    for s in t["sections"]:
        if s["status"] != "gap" and s.get("questions"):
            todo += s["questions"]
        if s["status"] == "gap":
            todo += s.get("questions") or [f"{name(s['id'], s['id'])}: {'ما زال للقرار' if ar else 'to decide'}"]
        elif s["status"] == "suggested":
            todo.append(f"{name(s['id'], s['id'])}: {'تأكيد المقترح' if ar else 'keep or change the suggestion'}")
    todo += [f"{m['id']}: {m['text']}" for m in t.get("must_haves", []) if m["status"] == "open"]
    seen, uniq = set(), []
    for x in todo:  # the same permit from a place and from production is one task
        key = re.sub(r"\W+", "", x.split(":", 1)[-1].split("·")[-1].lower())
        if key not in seen:
            seen.add(key)
            uniq.append(x)
    todo = uniq
    if todo:
        c = p.column("decide", "ما زال للقرار" if ar else "Still to decide", "orange")
        p.todo("decide", c, "ما زال للقرار" if ar else "Still to decide", list(dict.fromkeys(todo)), "orange")
    return legend(p)


def detect(d):
    if str(d.get("schema", "")).startswith("zamakan-treatment/"):
        return from_treatment
    if "references" in d and "run" in d:
        return from_references
    if "shots" in d and "run" in d:
        return from_shots
    if str(d.get("schema", "")).startswith("zamakan-story-map"):
        return from_story
    if "scenes" in d and "elements" in d:
        return from_script
    if isinstance(d.get("items"), list) and all("access" in i for i in d["items"]):
        return from_shoot_plan
    raise SystemExit("Not a file I know: references.json, shots.json, story_map.json, script.json, treatment.json or a shoot plan.json")


def check(plan):
    errs, ids = [], set()
    cols = {c["id"] for c in plan["columns"]}
    for c in plan["columns"]:
        if c.get("color") and c["color"] not in COLORS:
            errs.append(f"column {c['id']}: colour {c['color']}")
    for card in plan["cards"]:
        if card["id"] in ids:
            errs.append(f"duplicate card id {card['id']}")
        ids.add(card["id"])
        if card.get("column") and card["column"] not in cols:
            errs.append(f"card {card['id']}: unknown column {card['column']}")
        if card.get("color") and card["color"] not in COLORS:
            errs.append(f"card {card['id']}: colour {card['color']}")
        if card["type"] == "todo" and not 1 <= len(card["tasks"]) <= MAX_TASKS:
            errs.append(f"card {card['id']}: 1 to {MAX_TASKS} tasks")
        if card["type"] == "todo":
            errs += [f"card {card['id']}: due date {t['due_date']}" for t in card["tasks"]
                     if t.get("due_date") and not re.fullmatch(r"\d{4}-\d\d-\d\d", t["due_date"])]
        if card["type"] in ("link", "image") and not re.match(r"https?://", card.get("url", "")):
            errs.append(f"card {card['id']}: url")
        if card["type"] not in ("note", "link", "image", "todo"):
            errs.append(f"card {card['id']}: type {card['type']}")
    return errs


FREE_PLAN_CARDS = 100   # Milanote free plan: 100 cards in the whole account
FREE_PLAN_WARN = 80
# What Milanote counts against that limit (checked live with get_usage, 2026-11-28): notes, links, images, files and
# to-do lists, one each however many tasks. Columns, boards, tasks inside a list, lines and comments are free.
COUNTED = {"note", "link", "image", "todo"}
DENSITY = ["full", "grouped", "no pictures", "key links", "text only"]


def cost(plan):
    """Cards this plan adds to the account's count (a link that falls back to its picture may add one more)."""
    return sum(c["type"] in COUNTED for c in plan["cards"])


def fit(plan, room):
    """The richest version of the plan that fits `room` cards: full → grouped (notes in a run merged, questions as
    one to-do list) → no pictures (legend and image cards dropped) → key links (one link card per column, the other
    addresses written into the notes) → text only (every address in the notes).
    Nothing the writer or a source said is lost on the way; only how many cards carry it. Returns (plan, level)."""
    level = 0
    p = json.loads(json.dumps(plan))
    while room is not None and cost(p) > room and level < len(DENSITY) - 1:
        level += 1
        p = [None, grouped, no_pictures, key_links, text_only][level](p)
    p["density"] = DENSITY[level]
    return p, level


def natural(title):
    """Sort key that puts «2 · …» before «10 · …»."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", str(title))]


def at_density(plan, density):
    """The plan at a given layout (the one a board was first built with), whatever the room is now."""
    level = DENSITY.index(density) if density in DENSITY else 0
    p = json.loads(json.dumps(plan))
    for i in range(1, level + 1):
        p = [None, grouped, no_pictures, key_links, text_only][i](p)
    p["density"] = DENSITY[level]
    return p, level


def grouped(plan):
    out, run = [], []

    def flush():
        if not run:
            return
        if len(run) == 1:
            out.append(run[0])
        elif run[0].get("color") == "yellow":  # questions: one tickable list
            out.append({"id": run[0]["id"] + f"+{len(run) - 1}", "type": "todo", "column": run[0]["column"],
                        "title": None, "tasks": [{"text": c["text"][:300]} for c in run], "color": "yellow"})
        else:
            out.append({**run[0], "id": run[0]["id"] + f"+{len(run) - 1}", "text": "\n\n".join(c["text"] for c in run)})
        run.clear()

    for c in plan["cards"]:
        same = run and c["type"] == "note" and not c.get("legend") and c["column"] == run[-1]["column"] \
            and c.get("color") == run[-1].get("color") and len(run) < MAX_TASKS
        if c["type"] == "note" and not c.get("legend") and (same or not run):
            run.append(c)
            continue
        flush()
        if c["type"] == "note" and not c.get("legend"):
            run.append(c)
        else:
            out.append(c)
    flush()
    plan["cards"] = out
    for c in out:
        if c["type"] == "todo" and not c.get("title"):
            c.pop("title", None)
    return plan


def no_pictures(plan):
    plan["cards"] = [c for c in plan["cards"] if c["type"] != "image" and not c.get("legend")]
    for c in plan["cards"]:
        c.pop("fallback_image", None)
    return plan


def key_links(plan):
    return text_only(plan, keep=1)


def text_only(plan, keep=0):
    out, pending_urls, kept = [], {}, Counter()
    for c in plan["cards"]:
        if c["type"] == "link":
            if kept[c["column"]] < keep:
                kept[c["column"]] += 1
                out.append(c)
            else:
                pending_urls.setdefault(c["column"], []).append(c["url"])
            continue
        urls = pending_urls.pop(c["column"], None)
        if urls and c["type"] == "note":
            c = {**c, "text": lines(c["text"], *urls)}
        elif urls:
            out.append({"id": f"links:{c['column']}:{len(out)}", "type": "note", "column": c["column"], "text": "\n".join(urls)})
        out.append(c)
    for col, urls in pending_urls.items():
        out.append({"id": f"links:{col}", "type": "note", "column": col, "text": "\n".join(urls)})
    plan["cards"] = out
    return grouped(plan)


def summary(plan, room=None):
    n = Counter(c["type"] for c in plan["cards"])
    s = (f"Board «{plan['board']['title']}» · {len(plan['columns'])} columns · {cost(plan)} cards "
         f"({n['link']} links, {n['image']} pictures, {n['note']} notes, {n['todo']} to-do lists)")
    if plan.get("density") and plan["density"] != "full":
        s += f" · layout: {plan['density']} (to fit the room left)"
    if plan["manual"]:
        s += f" · {len(plan['manual'])} to drag in by hand"
    if room is not None and cost(plan) > room:
        s += (f" · DOES NOT FIT: {room} cards left on this Milanote account; free some cards, upgrade, or leave "
              "columns out")
    elif room is None and cost(plan) > FREE_PLAN_WARN:
        s += (f" · WARNING: {cost(plan)} cards; Milanote's free plan stops at {FREE_PLAN_CARDS} cards per account, "
              "so check the room left (milanote_build.py shows it) before building")
    return s


def pending(plan, sent):
    have = set((sent or {}).get("cards", {}))
    cols = set((sent or {}).get("columns", {}))
    return [c for c in plan["columns"] if c["id"] not in cols], [c for c in plan["cards"] if c["id"] not in have]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--title")
    ap.add_argument("--pending", help="a milanote-plan.json")
    ap.add_argument("--sent", help="the milanote-sent.json written while building the board")
    ap.add_argument("--room", type=int, help="cards left on the Milanote account: the plan is made to fit")
    a = ap.parse_args()
    if a.pending:
        plan = json.loads(Path(a.pending).read_text(encoding="utf-8"))
        sent = json.loads(Path(a.sent).read_text(encoding="utf-8")) if a.sent and Path(a.sent).exists() else {}
        cols, cards = pending(plan, sent)
        print(f"{len(cols)} columns and {len(cards)} cards not on the board yet" + (f" ({sent.get('board_url')})" if sent.get("board_url") else ""))
        for c in cols:
            print(f"  column {c['id']}: {c['title']}")
        for c in cards:
            print(f"  {c['type']:<5} {c['id']}")
        return
    if not a.file:
        ap.error("give a file, or --pending")
    src = Path(a.file)
    d = json.loads(src.read_text(encoding="utf-8"))
    plan = detect(d)(d, src.name).d
    if a.title:
        plan["board"]["title"] = a.title
    plan, _ = fit(plan, a.room)
    errs = check(plan)
    for e in errs:
        print("  ERROR", e)
    if errs:
        sys.exit(1)
    out = Path(a.out) if a.out else src.with_name("milanote-plan.json")
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {summary(plan, a.room)} → {out}")
    for m in plan["manual"]:
        print(f"  by hand: {m['what']}")


if __name__ == "__main__":
    main()
