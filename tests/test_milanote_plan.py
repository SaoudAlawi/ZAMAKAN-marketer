"""milanote_plan.py: skill outputs → Milanote pre-production board plans (offline; no Milanote calls)."""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / ".claude/skills/zamakan-core/scripts"
sys.path.insert(0, str(SCRIPTS))

import milanote_plan as M  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def test_scout_board_follows_preproduction_order():
    run = load(REPO / "evals/fixtures/scout/rawaq-ramadan-sample-run.json")
    plan = M.from_references(run, "references.json").d
    assert not M.check(plan)
    cols = [c["id"] for c in plan["columns"]]
    assert cols[0] == "brief" and cols[-1] == "kickoff"
    assert [c for c in cols if c.startswith("territory:")], "one column per territory"
    order = (run.get("recommendation") or {}).get("territory_ids")
    if order:
        assert [c.split(":", 1)[1] for c in cols if c.startswith("territory:")][:len(order)] == order
    ref_links = [c for c in plan["cards"] if c["id"].startswith("ref:") and c["type"] == "link"]
    assert len(ref_links) == len({c["id"] for c in ref_links}), "each reference placed once"
    notes = [c["text"] for c in plan["cards"] if c["id"].endswith(":note") and c["id"].startswith("ref:")]
    assert all(t.startswith("R") for t in notes), "short codes match the board and deck"
    assert any(c["type"] == "todo" for c in plan["cards"])


def test_story_board_keeps_writer_words_and_marks_questions():
    sm = load(REPO / "tests/fixtures/story_map_al_mirsah.json")
    plan = M.from_story(sm, "story_map.json").d
    assert not M.check(plan)
    assert plan["columns"][0]["title"] == "القصة" and plan["board"]["title"]
    frags = [c for c in plan["cards"] if ":f" in c["id"]]
    assert frags and all(c["text"].strip("«»") in sm["story"] for c in frags), "writer's words, unchanged"
    assert all(c["color"] == "blue" for c in frags)
    gaps = [b for b, v in sm["beats"].items() if not v.get("fragments")]
    assert all(any(c["id"] == f"beat:{b}:gap" for c in plan["cards"]) for b in gaps)
    qs = [c for c in plan["cards"] if ":q" in c["id"]]
    assert qs and all(c["color"] == "yellow" for c in qs)


def test_breakdown_from_script(tmp_path):
    sc = {"lang": "ar", "title_page": {"title": "المرساة"},
          "scenes": [{"n": 1, "heading": "خارجي - شاطئ صور - فجر", "int_ext": "خارجي", "place": "شاطئ صور", "time": "فجر"},
                     {"n": 2, "heading": "داخلي - البيت - نهار", "int_ext": "داخلي", "place": "البيت", "time": "نهار"},
                     {"n": 3, "heading": "خارجي - شاطئ صور - ليل", "int_ext": "خارجي", "place": "شاطئ صور", "time": "ليل"}],
          "elements": [{"type": "character", "name": "مريم", "scene": 1}, {"type": "character", "name": "مريم", "scene": 3},
                       {"type": "character", "name": "سالم", "scene": 2}]}
    plan = M.from_script(sc, "script.json").d
    assert [c["id"] for c in plan["columns"]] == ["scenes", "locations", "cast"]
    loc = next(c for c in plan["cards"] if c["id"] == "location:شاطئ صور")
    assert "1 3" in loc["text"] and "فجر ×1" in loc["text"]
    cast = [c["id"] for c in plan["cards"] if c["column"] == "cast"]
    assert cast[0] == "cast:مريم", "most scenes first"


def test_shots_board_links_at_timestamp():
    run = {"run": {"title": "Warm dusk"}, "look": {"summary": "Warm low sun.", "palette": ["#C45113"], "traits": ["Warm"]},
           "groups": [{"technique": "hard-light", "note": "Warm faces.", "shot_ids": ["s1"]}],
           "shots": [{"id": "s1", "title": "Moonlight", "year": 2016, "timestamp": "00:32", "status": "verified",
                      "urls": [{"url": "https://vimeo.com/22439234", "kind": "video"}],
                      "credits": {"director": ["Barry Jenkins"], "dop": ["James Laxton"]}, "why": "Skin glows in hard sun.",
                      "production": {"method": "practical", "how": "Late sun, bounce fill.", "budget": 1, "local": "Easy in Oman."}}],
           "people": [{"name": "James Laxton", "role": "dop", "known_for": "Warm portraits", "shot_ids": ["s1"]}],
           "watch_list": ["Watch Moonlight beach scene"]}
    plan = M.from_shots(run, "shots.json").d
    assert not M.check(plan)
    link = next(c for c in plan["cards"] if c["id"] == "shot:s1:link")
    assert link["url"] == "https://vimeo.com/22439234#t=32s"
    note = next(c for c in plan["cards"] if c["id"] == "shot:s1:note")
    assert "DOP: James Laxton" in note["text"] and "$" in note["text"]
    assert plan["manual"], "images are listed to drag in by hand"


def test_shoot_plan_pending_first_and_long_lists_split():
    plan_in = {"title": "صور", "lang": "ar", "items": [{"what": f"لقطة {i}", "access": "confirmed"} for i in range(60)]
               + [{"what": "الورشة", "access": "pending", "where": "صور"}]}
    plan = M.from_shoot_plan(plan_in, "plan.json").d
    todos = [c for c in plan["cards"] if c["type"] == "todo"]
    assert todos[0]["id"] == "shoots:pending"
    assert all(len(c["tasks"]) <= M.MAX_TASKS for c in todos) and len(todos) == 3
    assert not M.check(plan)


def test_pending_lists_only_new_cards():
    run = load(REPO / "evals/fixtures/scout/rawaq-ramadan-sample-run.json")
    plan = M.from_references(run, "references.json").d
    sent = {"columns": {c["id"]: "x" for c in plan["columns"]}, "cards": {c["id"]: "y" for c in plan["cards"][:-2]}}
    cols, cards = M.pending(plan, sent)
    assert cols == [] and [c["id"] for c in cards] == [c["id"] for c in plan["cards"][-2:]]


def test_check_catches_bad_plans():
    p = M.Plan("x", "t", "f")
    p.column("a", "A", "magenta")
    p.note("n", "missing", "text")
    assert len(M.check(p.d)) == 2


def test_cli_writes_plan(tmp_path):
    out = tmp_path / "plan.json"
    r = subprocess.run([sys.executable, SCRIPTS / "milanote_plan.py", REPO / "tests/fixtures/story_map_sur_doc.json", "--out", out],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "Board «" in r.stdout
    assert load(out)["schema"] == "zamakan-milanote-plan/2"


def test_summary_warns_near_free_plan_limit():
    p = M.Plan("x", "Big", "f")
    p.column("a", "A")
    assert "WARNING" not in M.summary(p.d)
    for i in range(M.FREE_PLAN_WARN + 1):
        p.note(f"n{i}", "a", f"note {i}")
    assert "WARNING" in M.summary(p.d) and "100" in M.summary(p.d)
    assert "DOES NOT FIT" in M.summary(p.d, room=10) and "WARNING" not in M.summary(p.d, room=10)


def test_columns_are_free_and_legend_leads():
    sm = load(REPO / "tests/fixtures/story_map_al_mirsah.json")
    plan = M.from_story(sm, "story_map.json").d
    assert M.cost(plan) == len(plan["cards"]), "columns don't count against Milanote's limit"
    first = plan["cards"][0]
    assert first["id"] == "legend" and first["column"] == plan["columns"][0]["id"]
    assert "كيف تقرأ" in first["text"] and "أزرق" in first["text"], "legend in the job's language with the colour key"


def test_fit_keeps_every_word_while_shrinking():
    sm = load(REPO / "tests/fixtures/story_map_al_mirsah.json")
    plan = M.from_story(sm, "story_map.json").d
    full = M.cost(plan)
    same, level = M.fit(plan, full)
    assert level == 0 and same["density"] == "full"
    small, level = M.fit(plan, full - 3)
    assert level >= 1 and M.cost(small) <= full - 3 and not M.check(small)
    words = lambda p: " ".join(c.get("text", "") + " ".join(t["text"] for t in c.get("tasks", [])) for c in p["cards"]
                               if not c.get("legend"))
    for c in plan["cards"]:
        if not c.get("legend") and c["type"] == "note":
            assert c["text"] in words(small), "nothing the writer said is lost"
    qs = [c for c in small["cards"] if c["type"] == "todo" and c.get("color") == "yellow"]
    assert qs, "a beat's questions become one tickable list"
    _, level = M.fit(plan, 1)
    assert level == len(M.DENSITY) - 1


def test_text_only_folds_links_into_notes():
    run = load(REPO / "evals/fixtures/scout/rawaq-ramadan-sample-run.json")
    plan = M.from_references(run, "references.json").d
    tiny, level = M.fit(plan, 5)
    assert level == 4 and not [c for c in tiny["cards"] if c["type"] in ("link", "image")]
    urls = [c["url"] for c in plan["cards"] if c["type"] == "link"]
    text = " ".join(c.get("text", "") for c in tiny["cards"])
    assert all(u in text for u in urls), "every link still on the board, as text"
    mid, level = M.fit(plan, 30)
    assert level == 3 and M.cost(mid) <= 30
    cols = [c["column"] for c in mid["cards"] if c["type"] == "link"]
    assert cols and len(cols) == len(set(cols)), "key links: one link card per column"


def test_pictures_from_public_urls():
    run = load(REPO / "evals/fixtures/scout/rawaq-ramadan-sample-run.json")
    plan = M.from_references(run, "references.json").d
    assert any(c.get("fallback_image") for c in plan["cards"]), "a thumbnail stands in when Milanote can't read the page"
    shots = {"run": {"title": "t"}, "groups": [{"technique": "x", "shot_ids": ["s1"]}],
             "shots": [{"id": "s1", "title": "A", "urls": [{"url": "https://film-grab.com/a", "kind": "stills"}],
                        "thumbnail": {"url": "https://film-grab.com/a.jpg", "local": "thumbs/a.jpg"},
                        "stills": ["https://film-grab.com/a2.jpg"]}]}
    sp = M.from_shots(shots, "shots.json").d
    img = [c for c in sp["cards"] if c["type"] == "image"]
    assert img and img[0]["url"].endswith("a2.jpg")
    assert not any("thumbs/" in (m.get("file") or "") for m in sp["manual"]), "online pictures go on the board, not by hand"


def test_breakdown_night_scenes_and_shoot_due_dates():
    sc = {"lang": "ar", "title_page": {"title": "ت"},
          "scenes": [{"n": 1, "heading": "خارجي - شاطئ - ليل", "place": "شاطئ", "time": "ليل"},
                     {"n": 2, "heading": "داخلي - بيت - نهار", "place": "بيت", "time": "نهار"}], "elements": []}
    plan = M.from_script(sc, "script.json").d
    col = {c["id"]: c.get("color") for c in plan["cards"]}
    assert col["scene:1"] == "deep_blue" and col["scene:2"] == "yellow"
    sp = M.from_shoot_plan({"items": [{"what": "الميناء", "access": "confirmed", "when": "2026-12-03 فجراً"}]}, "plan.json").d
    task = next(c for c in sp["cards"] if c["type"] == "todo")["tasks"][0]
    assert task["due_date"] == "2026-12-03" and not M.check(sp)
