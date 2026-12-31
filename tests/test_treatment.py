"""Director's treatment skill (zamakan-treatment): sections, question rounds, brief intake, deck, checks, Milanote."""
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / ".claude/skills/zamakan-treatment"
SCRIPTS = SKILL / "scripts"
SAMPLES = REPO / "samples/treatment"
sys.path.insert(0, str(SCRIPTS))

import _t as T  # noqa: E402
import intake as I  # noqa: E402
import treatment as TR  # noqa: E402

SCHEMA = json.loads((SKILL / "schemas/treatment.schema.json").read_text(encoding="utf-8"))


def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


# ---------- T1: sections, question bank, intake, rounds
@pytest.mark.parametrize("kind", ["commercial", "short", "feature", "branded-doc"])
def test_sections_per_kind(kind):
    secs = T.sections(kind)
    ids = [s["id"] for s in secs]
    assert len(ids) == len(set(ids)) and "references" in ids and "production" in ids
    assert any(s.get("first_person") for s in secs), "every kind has a director's note or statement"
    layouts = {"statement", "text", "beats", "look", "people", "places", "versions", "list", "production", "refs"}
    assert all(s["layout"] in layouts and s["words"][0] <= s["words"][1] for s in secs)


def test_feature_inherits_short_with_more_room():
    short = {s["id"]: s for s in T.sections("short")}
    feat = {s["id"]: s for s in T.sections("feature")}
    assert "audience" in feat and set(short) < set(feat)
    assert feat["synopsis"]["words"][1] > short["synopsis"]["words"][1]


def test_question_bank_is_well_formed():
    qs = T.questions()
    ids = [q["id"] for q in qs]
    assert len(ids) == len(set(ids))
    kinds = {"commercial", "short", "feature", "branded-doc"}
    for q in qs:
        assert len(q["header"]) <= 12 and q["ask"] and q["ask_ar"] and 1 <= q["impact"] <= 5 and q["round"] in (1, 2)
        assert bool(q.get("options")) != bool(q.get("suggest")), q["id"]
        assert 2 <= len(q.get("options", [1, 2])) <= 4, q["id"]
        assert q["kinds"] == "all" or set(q["kinds"]) <= kinds
        if q.get("section"):  # the section exists in at least one kind it's asked for
            ks = kinds if q["kinds"] == "all" else q["kinds"]
            assert any(sid in {s["id"] for s in T.sections(k)} for k in ks for sid in [q["section"], *q.get("also", [])]), q["id"]


def test_intake_reads_the_brief(tmp_path):
    out = run(SCRIPTS / "intake.py", SAMPLES / "rawaq-cold-brew-brief.md", "--out", tmp_path)
    info = json.loads((tmp_path / "intake.json").read_text(encoding="utf-8"))
    assert info["kind_guess"]["value"] == "commercial" and info["duration_s"] == 30
    assert set(info["durations_s"]) == {30, 15, 6} and info["formats"] == ["16:9", "9:16"]
    assert info["deadline"] == "2027-03-10"
    texts = " | ".join(m["text"] for m in info["must_haves"])
    assert "Contains caffeine. Not recommended" in texts, "a legal line stays in one piece"
    assert "label facing camera" in texts and "No alcohol" in texts
    assert "deadline" not in info["round1"] and "length" not in info["round1"], "never ask what the brief says"
    assert (tmp_path / "brief.txt").read_text(encoding="utf-8").count("Mandatories") == 1
    assert "round 1 to ask" in out


def test_intake_arabic_short(tmp_path):
    run(SCRIPTS / "intake.py", SAMPLES / "short-idea-ar.txt", "--out", tmp_path)
    info = json.loads((tmp_path / "intake.json").read_text(encoding="utf-8"))
    assert info["lang_guess"] == "ar" and info["kind_guess"]["value"] == "short" and info["runtime_min"] == 15


def test_rounds(tmp_path):
    run(SCRIPTS / "intake.py", SAMPLES / "rawaq-cold-brew-brief.md", "--out", tmp_path)
    run(SCRIPTS / "treatment.py", "new", tmp_path, "--kind", "commercial", "--title", "Rawaq Cold Brew")
    t = json.loads((tmp_path / "treatment.json").read_text(encoding="utf-8"))
    jsonschema.validate(t, SCHEMA)
    assert t["duration_s"] == 30 and t["deadline"] == "2027-03-10" and len(t["must_haves"]) >= 5
    assert {d["label"] for d in t["deliverables"]} >= {"30s 16:9", "6s 9:16"}
    nxt = lambda: json.loads(run(SCRIPTS / "treatment.py", "next", tmp_path))  # noqa: E731
    r1 = nxt()
    assert r1["round"] == 1 and len(r1["questions"]) <= 4
    assert [q["id"] for q in r1["questions"]][:3] == ["tell_it", "angle", "feel"], "the director tells the film first"
    assert all(q.get("options") or q.get("suggest") for q in r1["questions"])
    assert len(r1["questions"]) == 4, "round 1 fills its screen with the biggest round-2 questions"
    assert "must_haves" in r1, "options get checked against the brief's must-haves"
    for q in r1["questions"]:
        run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", q["id"], "--text", "x")
    assert nxt().get("draft_first"), "after round 1: write the draft before asking more"
    t = json.loads((tmp_path / "treatment.json").read_text(encoding="utf-8"))
    for s in t["sections"]:
        if s["id"] in ("idea", "note", "film"):
            s["status"] = "drafted"
    (tmp_path / "treatment.json").write_text(json.dumps(t), encoding="utf-8")
    r2 = nxt()
    assert r2["round"] == 2 and r2["questions"] and not {q["id"] for q in r2["questions"]} & {q["id"] for q in r1["questions"]}
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", r2["questions"][0]["id"], "--skip")
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", r2["questions"][1]["id"], "--brief", "brief line")
    again = {q["id"] for q in nxt()["questions"]}
    assert not again & {r2["questions"][0]["id"], r2["questions"][1]["id"]}, "skipped and brief-answered questions never come back"
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", "deadline", "--text", "Today")
    hurry = nxt()
    assert hurry["hurry"] and len(hurry["questions"]) <= 2 and all(
        next(b for b in T.questions() if b["id"] == q["id"])["impact"] >= 4 for q in hurry["questions"])


def test_closed_sections_stop_their_questions(tmp_path):
    run(SCRIPTS / "treatment.py", "new", tmp_path, "--kind", "commercial", "--title", "X", "--lang", "en")
    t = json.loads((tmp_path / "treatment.json").read_text(encoding="utf-8"))
    for s in t["sections"]:
        if s["id"] in ("idea", "look"):
            s["status"] = "from_director"
    (tmp_path / "treatment.json").write_text(json.dumps(t), encoding="utf-8")
    ids = [q["id"] for q in json.loads(run(SCRIPTS / "treatment.py", "next", tmp_path, "--round", "1"))["questions"]]
    assert "angle" not in ids and "feel" not in ids


def test_arabic_options_and_doc_order(tmp_path):
    run(SCRIPTS / "treatment.py", "new", tmp_path, "--kind", "branded-doc", "--title", "X", "--lang", "ar")
    for q in ("angle", "feel", "deadline", "frames", "runtime"):
        run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", q, "--skip")
    t = json.loads((tmp_path / "treatment.json").read_text(encoding="utf-8"))
    for s in t["sections"]:
        s["status"] = "drafted" if s["id"] in ("idea", "note") else s["status"]
    (tmp_path / "treatment.json").write_text(json.dumps(t), encoding="utf-8")
    qs = json.loads(run(SCRIPTS / "treatment.py", "next", tmp_path))["questions"]
    ids = [q["id"] for q in qs]
    assert "cast_type" not in ids and ("consent" in ids or "access" in ids), "a doc asks access and consent early"
    for q in qs:
        for o in q.get("options", []):
            assert T.is_arabic(o["label"]), f"{q['id']}: Arabic label for an Arabic deck"


def test_answers_are_numbered_and_traced(tmp_path):
    run(SCRIPTS / "treatment.py", "new", tmp_path, "--kind", "short", "--title", "X", "--lang", "ar")
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", "want", "--text", "أن يعيد الخنجر")
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", "free", "--text", "ملاحظة")
    a = json.loads((tmp_path / "answers.json").read_text(encoding="utf-8"))["answers"]
    assert [x["id"] for x in a] == ["a01", "a02"] and a[0]["section"] == "synopsis" and a[0]["question"].startswith("ماذا")


# ---------- T2: deck and checks
import build_treatment as BT  # noqa: E402
import check_treatment as CT  # noqa: E402


def frames(job):
    from PIL import Image
    (job / "frames").mkdir(parents=True, exist_ok=True)
    for n, c in (("r1", (232, 176, 75)), ("r2", (122, 74, 42)), ("r3", (201, 105, 44))):
        Image.new("RGB", (640, 360), c).save(job / "frames" / f"{n}.jpg")


@pytest.fixture
def rawaq(tmp_path):
    t = json.loads((SAMPLES / "rawaq-cold-brew-treatment.json").read_text(encoding="utf-8"))
    frames(tmp_path)
    (tmp_path / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    return tmp_path, t


def slides_text(pptx):
    from pptx import Presentation
    prs = Presentation(str(pptx))
    out = []
    for s in prs.slides:
        txt = " ".join(p.text for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs)
        notes = s.notes_slide.notes_text_frame.text if s.has_notes_slide else ""
        out.append((txt, notes, s))
    return out


def test_samples_are_valid():
    for f in ("rawaq-cold-brew-treatment.json", "khanjar-short-treatment.json"):
        jsonschema.validate(json.loads((SAMPLES / f).read_text(encoding="utf-8")), SCHEMA)


def test_draft_deck(rawaq):
    job, t = rawaq
    out = run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--no-pdf")
    pptx = next(job.glob("*draft-v2.pptx"))
    sl = slides_text(pptx)
    assert "pages" in out and len(sl) >= 14
    allt = " ".join(x for x, _, _ in sl)
    assert "The heat breaks" in allt and "DRAFT 2" in allt and "SUGGESTED" in allt.upper()
    assert "Brief checklist" not in allt and "Still to decide" not in allt, "draft machinery stays out of the deck"
    assert "00:05 – 00:12" in allt, "timed moments"
    assert "We open on a bleached afternoon" in allt, "the film is told as prose"
    assert any("a01" in n for _, n, _ in sl), "speaker notes trace the words to the answers"
    pics = sum(1 for _, _, s in sl for sh in s.shapes if sh.shape_type == 13)
    assert pics >= len(sl) - 4, "image-led: frames (or details of them) on nearly every page"
    notes = next(job.glob("*draft-v2-notes.md")).read_text(encoding="utf-8")
    assert "## Suggested" in notes and "## The brief" in notes and "The grandfather" in notes


def test_final_refuses_then_draws_clean(rawaq):
    job, t = rawaq
    r = subprocess.run([sys.executable, SCRIPTS / "build_treatment.py", job / "treatment.json", "--final", "--no-pdf"], capture_output=True, text=True)
    assert r.returncode == 1 and "wardrobe_art" in r.stdout and "grandfather" in r.stdout.lower()
    for s in t["sections"]:
        if s["status"] == "suggested":
            s["status"] = "approved"
    for p in t["people"]:
        p["status"] = "approved"
    (job / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--final", "--no-pdf")
    allt = " ".join(x for x, _, _ in slides_text(next(job.glob("*-treatment.pptx"))))
    assert "Draft" not in allt and "DRAFT" not in allt and "suggested" not in allt.lower()
    assert not list(job.glob("*-treatment-notes.md")), "no draft notes for a final"


def test_gap_shows_what_to_decide(rawaq):
    job, t = rawaq
    next(s for s in t["sections"] if s["id"] == "camera").update(status="gap", questions=["Handheld or locked?"])
    (job / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--no-pdf")
    allt = " ".join(x for x, _, _ in slides_text(next(job.glob("*draft-v2.pptx"))))
    assert "Still to come" in allt and "Handheld or locked?" in allt
    assert "Handheld or locked?" in next(job.glob("*draft-v2-notes.md")).read_text(encoding="utf-8")


def test_arabic_deck_is_right_to_left(tmp_path):
    t = json.loads((SAMPLES / "khanjar-short-treatment.json").read_text(encoding="utf-8"))
    frames(tmp_path)
    (tmp_path / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", tmp_path / "treatment.json", "--no-pdf")
    sl = slides_text(next(tmp_path.glob("*.pptx")))
    assert "الليلة الأخيرة" in sl[0][0] and "ما زال قيد العمل" in " ".join(x for x, _, _ in sl)
    xml = "".join(sh._element.xml for _, _, s in sl[:4] for sh in s.shapes if sh.has_text_frame)
    assert 'rtl="1"' in xml and 'algn="r"' in xml and "a:cs" in xml and "IBM Plex Sans Arabic" in xml


def test_check_passes_sample_and_blocks_final(rawaq):
    job, t = rawaq
    errs, warns = CT.check(t, None, job)
    assert not errs and any("only suggested" in w for w in warns)
    r = subprocess.run([sys.executable, SCRIPTS / "check_treatment.py", job / "treatment.json", "--final"], capture_output=True, text=True)
    assert r.returncode == 1


def test_check_catches_real_problems(rawaq):
    job, t = rawaq
    t["beats"][1]["t_in"] = 4          # overlap
    t["beats"][-1]["t_out"] = 28       # ends early
    t["must_haves"][0]["addressed_in"] = ["nowhere"]
    t["must_haves"][1]["status"] = "open"
    t["references"][0]["image"] = "frames/missing.jpg"
    t["deliverables"].append({"label": "Long", "length_s": 45})
    next(s for s in t["sections"] if s["id"] == "note")["text"] = "The street changes when the sun drops and the friends arrive with coffee for everyone in the lane."
    t["places"][0]["permit"] = ""
    t["production"]["permits"] = []
    t["beats"][2]["picture"] += " A drone rises over the lane."
    t["sections"][0]["text"] += " Like a cocktail bar on the corner."
    errs, warns = CT.check(t, None, job)
    e, w = " | ".join(errs), " | ".join(warns)
    assert "overlap" in e and "end at 28" in e and "'nowhere'" in e and "mh02 still open" in w, "open must-haves: draft warning"
    assert any("mh02 still open" in x for x in CT.check(t, None, job, final=True)[0]), "…and an error on a final"
    assert "missing.jpg" in e and "longer than the main film" in e
    assert "first person" in w and "cocktail" in w and "drone" in w and "permit" in w


def test_check_traces_answers(rawaq):
    job, t = rawaq
    errs, _ = CT.check(t, [{"id": "a01"}], job)
    assert any("answer_ids not in answers.json" in x for x in errs)


@pytest.mark.skipif(not (__import__("shutil").which("soffice") or __import__("shutil").which("libreoffice")), reason="LibreOffice not installed")
def test_pdf_has_nothing_running_off_the_slides(rawaq):
    job, t = rawaq
    run(SCRIPTS / "build_treatment.py", job / "treatment.json")
    pdf = next(job.glob("*draft-v2.pdf"))
    assert CT.deck_issues(pdf) == []


# ---------- T3: shot-scout frames, Milanote board, skill wiring
def test_frames_from_the_shot_scout(tmp_path):
    from PIL import Image
    shots_job = tmp_path / "shots"
    (shots_job / "thumbs").mkdir(parents=True)
    Image.new("RGB", (320, 180), (200, 120, 40)).save(shots_job / "thumbs" / "a.jpg")
    run_ = {"run": {"id": "x"}, "look": {"palette": ["#c45113", "#602714"]}, "shots": [
        {"id": "s1", "title": "Moonlight", "year": 2016, "status": "verified", "why": "Skin glows in hard sun.",
         "credits": {"director": ["Barry Jenkins"], "dop": ["James Laxton"]}, "thumbnail": {"local": "thumbs/a.jpg"},
         "urls": [{"url": "https://vimeo.com/1", "kind": "video"}]},
        {"id": "s2", "title": "Gone", "status": "rejected", "urls": [{"url": "https://x.example", "kind": "video"}]}]}
    (shots_job / "shots.json").write_text(json.dumps(run_), encoding="utf-8")
    job = tmp_path / "job"
    run(SCRIPTS / "treatment.py", "new", job, "--kind", "commercial", "--title", "X", "--lang", "en")
    run(SCRIPTS / "treatment.py", "frames", job, "--shots", shots_job / "shots.json", "--for", "look")
    t = json.loads((job / "treatment.json").read_text(encoding="utf-8"))
    assert len(t["references"]) == 1, "rejected shots never come in"
    r = t["references"][0]
    assert r["maker"] == "Barry Jenkins, DOP James Laxton" and r["url"] == "https://vimeo.com/1" and r["for"] == ["look"]
    assert (job / r["image"]).exists() and t["palette"] == ["#C45113", "#602714"]
    jsonschema.validate(t, SCHEMA)
    run(SCRIPTS / "treatment.py", "frames", job, "--shots", shots_job / "shots.json")
    assert len(json.loads((job / "treatment.json").read_text(encoding="utf-8"))["references"]) == 1, "no duplicates on rerun"


def test_milanote_board_for_a_treatment():
    sys.path.insert(0, str(REPO / ".claude/skills/zamakan-core/scripts"))
    import milanote_plan as M
    t = json.loads((SAMPLES / "rawaq-cold-brew-treatment.json").read_text(encoding="utf-8"))
    plan = M.detect(t)(t, "treatment.json").d
    assert not M.check(plan) and plan["kind"] == "treatment"
    cols = [c["id"] for c in plan["columns"]]
    assert cols[:2] == ["idea", "film"] and "versions" in cols and cols[-1] == "decide"
    versions = next(c for c in plan["cards"] if c["id"] == "versions")
    assert versions["type"] == "todo" and len(versions["tasks"]) == len(t["deliverables"])
    decide = next(c for c in plan["cards"] if c["id"] == "decide")
    assert any("Wardrobe" in x["text"] for x in decide["tasks"]) and any("Permit" in x["text"] for x in decide["tasks"])
    assert sum(1 for c in plan["cards"] if c["id"].startswith("beat:")) == len(t["beats"])
    ar = json.loads((SAMPLES / "khanjar-short-treatment.json").read_text(encoding="utf-8"))
    p2 = M.detect(ar)(ar, "treatment.json").d
    assert p2["columns"][0]["title"] == "الفكرة في سطر" and p2["columns"][-1]["title"] == "ما زال للقرار"


def test_skill_is_wired():
    md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert md.startswith("---\nname: zamakan-treatment") and "version: 0.2.0" in md
    for script in ("intake.py", "treatment.py", "check_treatment.py", "build_treatment.py", "milanote_plan.py", "slop.py"):
        assert script in md
    jsonschema.validate(json.loads((SKILL / "references/example-commercial.json").read_text(encoding="utf-8")), SCHEMA)
    assert (REPO / "plugins/zamakan/skills/zamakan-treatment/SKILL.md").exists(), "ships with the plugin"


def test_check_blind_run_findings(rawaq):
    """What the blind runs found the checks missed: dropped brief lines, children without guardian consent, pending
    access, weather without a contingency, open questions on a final, suggested versions."""
    job, t = rawaq
    intake = {"must_haves": [{"text": "No littering or plastic in nature without someone carrying it out."}]}
    t["people"].append({"name": "Mariam", "role": "daughter, 8", "description": "counts the kilometres", "access": "pending"})
    t["production"]["risks"] = ["Traffic"]
    t["production"]["permits"] = [x for x in t["production"]["permits"] if "Guardian" not in x]
    next(s for s in t["sections"] if s["id"] == "camera")["questions"] = ["Car rig or tow?"]
    t["deliverables"][0]["status"] = "suggested"
    errs, warns = CT.check(t, None, job, final=True, intake=intake)
    w = " | ".join(warns)
    assert "littering" in w and "guardian consent" in w and "access to Mariam is pending" in w
    assert "weather" in w and "Car rig or tow?" in w and any("version 'Hero' is only suggested" in x for x in warns + errs)
    r = subprocess.run([sys.executable, SCRIPTS / "check_treatment.py", job / "treatment.json", "--deck", job / "nope.pdf"], capture_output=True, text=True)
    assert "deck not found" in r.stdout and "Traceback" not in r.stderr


def test_intake_mandatories_section_and_arabic_negatives(tmp_path):
    brief = tmp_path / "b.md"
    brief.write_text("# Brief\n\nTreatments due 2027-06-02. Delivery of the film 2027-08-01.\n\n## Mandatories\n"
                     "- Show the new bottle twice.\n- No littering in nature.\n- Arabic voice-over in Omani dialect.\n\n"
                     "## العميل\n- لا نريد مقابلات مع موظفي البنك.\n- الفيلم بالعربية مع ترجمة إنجليزية.\n", encoding="utf-8")
    run(SCRIPTS / "intake.py", brief, "--out", tmp_path / "job")
    info = json.loads((tmp_path / "job/intake.json").read_text(encoding="utf-8"))
    texts = [m["text"] for m in info["must_haves"]]
    assert len(texts) == 5 and info["deadline"] == "2027-06-02"


# ---------- blind-run deck fixes
def test_deck_after_blind_runs(rawaq):
    job, t = rawaq
    t["people"][0]["image"] = "r9-missing"  # a person whose frame isn't there: a designed block, never "frame to come"
    t["references"].append({"id": "r9-missing", "title": "x", "source": "director", "url": "https://example.com"})
    (job / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--no-pdf")
    pptx = next(job.glob("*draft-v2.pptx"))
    assert pptx.name.isascii()
    sl = slides_text(pptx)
    titles = " | ".join(x for x, _, _ in sl)
    assert "frame to come" not in titles and "CREDITS" not in titles.split("|")[0]
    assert "A FINAL WORD" in titles and "I'd love to make it with you" in titles, "the deck closes with the director's own word"


def test_arabic_digits_gender_and_rtl_table(tmp_path):
    t = json.loads((SAMPLES / "khanjar-short-treatment.json").read_text(encoding="utf-8"))
    t["director_gender"] = "f"
    t["deliverables"] = [{"label": "الفيلم", "length_s": 900, "format": "16:9", "note": "كاملاً"}]
    t["sections"].append({"id": "x-unused", "status": "drafted", "text": "x"})
    frames(tmp_path)
    (tmp_path / "frames" / "f1.jpg").write_bytes((tmp_path / "frames" / "r1.jpg").read_bytes())
    t["kind"] = "short"
    t["sections"] = [s for s in t["sections"] if s["id"] != "x-unused"]
    (tmp_path / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", tmp_path / "treatment.json", "--no-pdf")
    pptx = next(tmp_path.glob("*.pptx"))
    assert pptx.name.isascii()
    allt = " ".join(x for x, _, _ in slides_text(pptx))
    assert "رؤية المخرجة" in allt and "١٥ د" in allt and "15 د" not in allt


def test_own_frames_and_milanote_cleanup(tmp_path):
    from PIL import Image
    own = tmp_path / "mine"
    own.mkdir()
    for n in ("desert-road", "fog-line"):
        Image.new("RGB", (320, 180), (90, 120, 100)).save(own / f"{n}.jpg")
    job = tmp_path / "job"
    run(SCRIPTS / "treatment.py", "new", job, "--kind", "commercial", "--title", "X", "--lang", "en")
    run(SCRIPTS / "treatment.py", "frames", job, "--dir", own, "--titles", "Desert road|Fog line")
    t = json.loads((job / "treatment.json").read_text(encoding="utf-8"))
    assert [r["title"] for r in t["references"]] == ["Desert road", "Fog line"] and all(r["source"] == "director" for r in t["references"])
    sys.path.insert(0, str(REPO / ".claude/skills/zamakan-core/scripts"))
    import milanote_plan as M
    s = json.loads((SAMPLES / "rawaq-cold-brew-treatment.json").read_text(encoding="utf-8"))
    s["people"][0]["access"] = "pending"
    next(x for x in s["sections"] if x["id"] == "camera")["questions"] = ["Car rig or tow?"]
    s["production"]["permits"].append("Muscat Municipality filming permit")
    plan = M.detect(s)(s, "treatment.json").d
    tasks = [x["text"] for x in next(c for c in plan["cards"] if c["id"] == "decide")["tasks"]]
    assert any("Confirm access" in x for x in tasks) and "Car rig or tow?" in tasks
    assert tasks.count("Permit: Muscat Municipality filming permit") == 1, "the same permit twice is one task"


# ---------- v0.2: real-treatment writing and layout
import slop as SL  # noqa: E402

NAVA = ("The film opens as we arrive on an empty chair in an interview style set up. The visual glitches showing the "
        "rawness of the old tape style. In the glitches we reveal Em, then it glitches as we reveal Ed. We cut between two "
        "interviews with Ed and Em straight to camera. We ask questions about love, lust, adultery, passion, pain.")


def test_slop_passes_a_real_treatment_and_catches_template_copy():
    assert SL.find(NAVA) == [], "a real director's treatment (Emil Nava, River) reads clean"
    found = " | ".join(h for h, _ in SL.find("Low gold sun, warm skin, deep blue shadows. This is not just a coffee, it's a "
                                            "celebration of togetherness. A truly immersive, cinematic journey — warm · quiet · proud."))
    for habit in ("stock word", "not just X but Y", "a celebration of", "em dash", "three words with dots", "a list of phrases"):
        assert habit in found, habit
    assert SL.find("ليس مجرد قهوة بل رحلة", "ar"), "Arabic stock phrases too"
    t = json.loads((SAMPLES / "rawaq-cold-brew-treatment.json").read_text(encoding="utf-8"))
    assert SL.treatment_findings(t) == {}, "the sample is written the way the guide asks"


def test_check_flags_writing_and_thin_frames(rawaq):
    job, t = rawaq
    t["sections"][0]["text"] = "A seamless, immersive journey."
    errs, warns = CT.check(t, None, job)
    assert any(w.startswith("writing, idea") for w in warns) and any("only 3 frames" in w for w in warns)


def test_split_pages_keep_words_off_the_frame(tmp_path):
    """Right to left too: the text column sits on the other half from the picture, never over it."""
    for name in ("khanjar-short-treatment.json", "rawaq-cold-brew-treatment.json"):
        job = tmp_path / name
        job.mkdir()
        t = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
        frames(job)
        if name.startswith("khanjar"):
            for i, f in enumerate(("f1", "f2")):
                (job / "frames" / f"{'r2' if i == 0 else 'r1'}.jpg").exists()
        (job / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
        run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--no-pdf")
        for _, _, s in slides_text(next(job.glob("*.pptx"))):
            pics = [sh for sh in s.shapes if sh.shape_type == 13 and sh.width < s.part.package.presentation_part.presentation.slide_width * 0.9]
            if len(pics) != 1:
                continue
            p = pics[0]
            for sh in s.shapes:
                if sh.has_text_frame and sh.text_frame.text.strip() and len(sh.text_frame.text) > 30:
                    overlap = min(p.left + p.width, sh.left + sh.width) - max(p.left, sh.left)
                    assert overlap <= 0, f"{name}: text over the frame: {sh.text_frame.text[:40]}"


def test_detail_crops_when_frames_run_out(rawaq):
    job, t = rawaq
    t["references"] = t["references"][:1]
    for s in t["sections"]:
        s["references"] = [r for r in s.get("references", []) if r == "r1"]
    for b in t["beats"]:
        b.pop("image", None)
    t["cover"] = "r1"
    (job / "treatment.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    run(SCRIPTS / "build_treatment.py", job / "treatment.json", "--no-pdf")
    sl = slides_text(next(job.glob("*draft-v2.pptx")))
    pics = sum(1 for _, _, s in sl for sh in s.shapes if sh.shape_type == 13)
    assert pics >= len(sl) - 4, "one frame still carries the deck through detail crops"
