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
    assert [q["id"] for q in r1["questions"]][:2] == ["angle", "feel"]
    assert all(q.get("options") or q.get("suggest") for q in r1["questions"])
    for q in r1["questions"]:
        run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", q["id"], "--text", "x")
    r2 = nxt()
    assert r2["round"] == 2 and r2["questions"] and not {q["id"] for q in r2["questions"]} & {q["id"] for q in r1["questions"]}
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


def test_answers_are_numbered_and_traced(tmp_path):
    run(SCRIPTS / "treatment.py", "new", tmp_path, "--kind", "short", "--title", "X", "--lang", "ar")
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", "want", "--text", "أن يعيد الخنجر")
    run(SCRIPTS / "treatment.py", "answer", tmp_path, "--q", "free", "--text", "ملاحظة")
    a = json.loads((tmp_path / "answers.json").read_text(encoding="utf-8"))["answers"]
    assert [x["id"] for x in a] == ["a01", "a02"] and a[0]["section"] == "synopsis" and a[0]["question"].startswith("ماذا")
