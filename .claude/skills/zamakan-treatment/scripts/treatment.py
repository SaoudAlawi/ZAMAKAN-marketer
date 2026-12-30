#!/usr/bin/env python3
"""The question rounds and the treatment file.

  new     start treatment.json: every section of the kind, all marked gap; meta and must-haves from intake.json
  next    the next questions worth asking (max 4: one tap-to-answer screen), as JSON ready for the question tool:
          round 1 first, then the open sections by impact; never one already asked, never one the brief answers;
          `suggest` = write 2-3 options from the brief and earlier answers (recommendation first)
  answer  record what the director said (answers.json): every sentence in the treatment must trace back to one
  status  which sections are gaps, suggestions, drafts, the director's words, approved
  bump    new version with a one-line changelog (after a round of changes)
  frames  bring the shot scout's verified frames into the treatment: copies each thumbnail into frames/, adds it to
          references with title, director/DOP, year, link and why it's there; fills the palette if it's empty

Usage:
  python treatment.py new <job> --kind commercial|short|feature|branded-doc --title "…" [--lang en|ar]
  python treatment.py next <job> [--round 1|2] [--max 4]
  python treatment.py answer <job> --q <question id or 'free'> --text "what they said" [--section look,camera]
  python treatment.py answer <job> --q <id> --brief "the brief's line"      # the brief answers it: never ask
  python treatment.py answer <job> --q <id> --skip                          # asked, no answer: don't ask again
  python treatment.py status <job>
  python treatment.py bump <job> --note "what changed"
  python treatment.py frames <job> --shots <shots job>/shots.json [--ids s1,s4] [--for look,camera]
  python treatment.py frames <job> --dir <folder of the director's own frames> [--titles "Desert road|Fog line"]
A deadline answer of 'Today' keeps round 2 to the questions that change everything (impact 4+, two at most).
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _t as T  # noqa: E402

OPEN = ("gap", "suggested")


def tfile(job):
    p = Path(job)
    return p if p.suffix == ".json" else p / "treatment.json"


CLOSED = ("from_director", "approved")


def pick(known, kind, asked, round_=None, limit=4, open_sections=None, min_impact=1, drafted=None):
    """Questions still worth asking, best first. known: fields already filled; asked: question ids already answered
    (or skipped). open_sections: gap or suggested; drafted: sections the skill wrote from the brief or answers, whose
    questions still help (asked after the open ones). Sections the director wrote or approved close their questions."""
    kind_sections = {s["id"] for s in T.sections(kind)} if kind else set()
    out = []
    for q in T.questions():
        if q["id"] in asked or q["impact"] < min_impact:
            continue
        if q["kinds"] != "all" and (not kind or kind not in q["kinds"]):
            continue
        if q.get("skip_if") and known.get(q["skip_if"]) not in (None, "", []):
            continue
        if round_ == 1 and q["round"] != 1:
            continue
        rank = 0
        if q.get("section") and kind:
            secs = [s for s in [q["section"], *q.get("also", [])] if s in kind_sections]
            if not secs:
                continue
            if open_sections is not None:
                if any(s in open_sections for s in secs):
                    rank = 0
                elif drafted is not None and any(s in drafted for s in secs):
                    rank = 1  # confirm what the skill drafted, after the open sections
                else:
                    continue
        out.append((q, rank))
    out.sort(key=lambda x: (x[0]["round"], x[1], -x[0]["impact"]))
    return [q for q, _ in out[:limit]]


def ask_format(q, lang):
    ar = lang == "ar"
    item = {"id": q["id"], "header": q["header"][:12], "question": q["ask_ar"] if ar else q["ask"], "multiSelect": False,
            "section": q.get("section"), "fills": q.get("fills")}
    if q.get("options"):
        item["options"] = [{"label": o.get("label_ar", o["label"]) if ar else o["label"], "description": o["description"]} for o in q["options"]]
    else:
        item["suggest"] = q["suggest"]
    if q.get("note"):
        item["note"] = q["note"]
    return item


def new(job, kind, title, lang):
    tp = tfile(job)
    if tp.exists():
        sys.exit(f"{tp} already exists: edit it, or remove it to start over")
    tp.parent.mkdir(parents=True, exist_ok=True)
    intake = T.load(tp.with_name("intake.json")) if tp.with_name("intake.json").exists() else {}
    t = {"schema": "zamakan-treatment/1", "kind": kind, "lang": lang or intake.get("lang_guess", "en"), "title": title, "version": 1,
         "changelog": [{"version": 1, "date": T.now()[:10], "note": "first draft"}],
         "must_haves": intake.get("must_haves", []),
         "sections": [{"id": s["id"], "status": "gap"} for s in T.sections(kind)]}
    if kind == "commercial" and intake.get("duration_s"):
        t["duration_s"] = intake["duration_s"]
        lengths = sorted(intake.get("durations_s", [t["duration_s"]]), reverse=True)
        fmts = intake.get("formats") or [None]
        t["deliverables"] = [{"label": f"{d}s" + (f" {f}" if f else ""), "length_s": d, **({"format": f} if f else {})}
                             for d in lengths for f in fmts]  # every length in every format: trim what the brief doesn't need
    if intake.get("deadline"):
        t["deadline"] = intake["deadline"]
    if kind != "commercial" and intake.get("runtime_min"):
        t["runtime_min"] = intake["runtime_min"]
    T.save(tp, t)
    print(f"OK: {tp} · {len(t['sections'])} sections (all gaps) · {len(t['must_haves'])} must-haves from the brief")


def nxt(job, round_, limit):
    tp = tfile(job)
    t = T.load(tp)
    ans = T.load_answers(tp)["answers"]
    asked = {a["q"] for a in ans}
    open_ = {s["id"] for s in t["sections"] if s["status"] in OPEN}
    drafted = {s["id"] for s in t["sections"] if s["status"] not in OPEN and s["status"] not in CLOSED}
    known = {k: t.get(k) for k in ("kind", "duration_s", "runtime_min", "deadline", "lang", "references")}
    hurry = any(a["q"] == "deadline" and re.search(r"today|اليوم", a["answer"], re.I) for a in ans)
    r1 = pick(known, t["kind"], asked, round_=1, limit=limit, open_sections=open_, drafted=drafted)
    all_gaps = all(s["status"] == "gap" for s in t["sections"])
    if round_ == 1 or (round_ is None and r1):
        qs, rnd = r1, 1
        if len(qs) < limit:  # fill the screen: the most important round-2 questions ride along
            qs += [q for q in pick(known, t["kind"], asked | {q["id"] for q in qs}, round_=None, limit=limit, open_sections=open_, drafted=drafted, min_impact=4)
                   if q["round"] == 2][:limit - len(qs)]
    elif all_gaps and asked and round_ is None:
        print(json.dumps({"round": 2, "draft_first": True, "questions": [],
                          "message": "Round 1 is answered: write draft v1 now and show it; then run next again for round 2."}, ensure_ascii=False, indent=1))
        return
    else:
        qs = pick(known, t["kind"], asked, round_=None, limit=2 if hurry else limit, open_sections=open_, drafted=drafted, min_impact=4 if hurry else 1)
        rnd = 2
    out = {"round": rnd, "hurry": hurry, "questions": [ask_format(q, t["lang"]) for q in qs], "open_sections": sorted(open_)}
    mh = [m["text"] for m in t.get("must_haves", []) if m["status"] != "not_applicable"]
    if mh and qs:
        out["must_haves"] = mh  # drop any option that would break one of these before you show it
    print(json.dumps(out, ensure_ascii=False, indent=1))


def answer(job, q, text, question=None, sections=None, how="director"):
    """how: director (their words), brief (the brief already answers it), skip (asked, no answer: don't ask again)."""
    tp = tfile(job)
    data = T.load_answers(tp)
    bank = {x["id"]: x for x in T.questions()}
    aid = f"a{len(data['answers']) + 1:02d}"
    t = T.load(tp) if tp.exists() else {}
    item = {"id": aid, "q": q, "question": question or (bank[q]["ask_ar" if t.get("lang") == "ar" else "ask"] if q in bank else ""),
            "answer": text, "at": T.now()}
    if how != "director":
        item["source"] = how
    secs = sections or ([bank[q]["section"]] if q in bank and bank[q].get("section") else [])
    if secs:
        item["section"] = secs[0]
        if len(secs) > 1:
            item["sections"] = secs
    data["answers"].append(item)
    T.save(T.answers_path(tp), data)
    print(f"OK: {aid} ({q}{', ' + how if how != 'director' else ''}) recorded → {T.answers_path(tp)}")


def status(job):
    tp = tfile(job)
    t = T.load(tp)
    defs = {s["id"]: s for s in T.sections(t["kind"])}
    by = {}
    for s in t["sections"]:
        by.setdefault(s["status"], []).append(s["id"])
    print(f"{t['title']} · {T.kind_name(t['kind'])} · v{t.get('version', 1)} · {len(T.load_answers(tp)['answers'])} answers")
    for st in ("gap", "suggested", "drafted", "from_director", "approved"):
        if by.get(st):
            req = [i for i in by[st] if defs.get(i, {}).get("required")]
            print(f"  {st:<14} {', '.join(by[st])}" + (f"   (required: {', '.join(req)})" if st in OPEN and req else ""))
    mh = [m for m in t.get("must_haves", []) if m["status"] == "open"]
    if mh:
        print(f"  must-haves still open: {', '.join(m['id'] for m in mh)}")


def bump(job, note):
    tp = tfile(job)
    t = T.load(tp)
    t["version"] = t.get("version", 1) + 1
    t.setdefault("changelog", []).append({"version": t["version"], "date": T.now()[:10], "note": note})
    T.save(tp, t)
    print(f"OK: v{t['version']}: {note}")


def own_frames(job, folder, titles=None, for_=None):
    """The director's own frames (stills, mood images, past work): copied in as references with source 'director'."""
    import shutil
    tp = tfile(job)
    t = T.load(tp)
    have = {r["id"] for r in t.get("references", [])}
    dst = tp.parent / "frames"
    dst.mkdir(exist_ok=True)
    files = sorted(f for f in Path(folder).iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    added = 0
    for i, f in enumerate(files):
        rid = re.sub(r"[^a-z0-9_-]+", "-", f"own-{f.stem}".lower()).strip("-")
        if rid in have:
            continue
        if f.resolve() != (dst / f.name).resolve():
            shutil.copy(f, dst / f.name)
        ref = {"id": rid, "title": (titles[i] if titles and i < len(titles) else f.stem.replace("-", " ").replace("_", " ")),
               "image": f"frames/{f.name}", "source": "director"}
        if for_:
            ref["for"] = for_
        t.setdefault("references", []).append(ref)
        added += 1
    T.save(tp, t)
    print(f"OK: {added} of the director's frames added → {dst} (give each a title and what to take from it in references[].note)")


def frames(job, shots_path, ids=None, for_=None):
    import shutil
    tp = tfile(job)
    t = T.load(tp)
    sp = Path(shots_path)
    run = T.load(sp)
    shots = [s for s in run["shots"] if s.get("status") != "rejected" and (not ids or s["id"] in ids)]
    have = {r["id"] for r in t.get("references", [])}
    dst = tp.parent / "frames"
    dst.mkdir(exist_ok=True)
    added = 0
    for s in shots:
        rid = re.sub(r"[^a-z0-9_-]", "-", f"shot-{s['id']}".lower())
        if rid in have:
            continue
        local = (s.get("thumbnail") or {}).get("local")
        img = None
        if local and (sp.parent / local).exists():
            img = f"frames/{rid}{Path(local).suffix or '.jpg'}"
            shutil.copy(sp.parent / local, tp.parent / img)
        cr = s.get("credits") or {}
        maker = ", ".join(cr.get("director", [])[:1] + [f"DOP {d}" for d in cr.get("dop", [])[:1]]) or s.get("maker")
        url = next((u["url"] for u in s.get("urls", []) if u.get("kind") == "video"), (s.get("urls") or [{}])[0].get("url"))
        ref = {"id": rid, "title": s["title"], "source": f"{sp.name} {s['id']}"}
        for k, v in (("maker", maker), ("year", s.get("year")), ("image", img), ("url", url), ("note", s.get("why") or s.get("shot_note")),
                     ("credit", "© " + (maker or s["title"])), ("for", for_)):
            if v:
                ref[k] = v
        t.setdefault("references", []).append(ref)
        added += 1
    if not t.get("palette") and (run.get("look") or {}).get("palette"):
        t["palette"] = [h.upper() for h in run["look"]["palette"][:6]]
    T.save(tp, t)
    print(f"OK: {added} frames added from {sp.name} → {dst}" + (" · palette from the shot board" if t.get("palette") else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("new")
    a.add_argument("job")
    a.add_argument("--kind", required=True, choices=["commercial", "short", "feature", "branded-doc"])
    a.add_argument("--title", required=True)
    a.add_argument("--lang", choices=["en", "ar"])
    b = sub.add_parser("next")
    b.add_argument("job")
    b.add_argument("--round", type=int, choices=[1, 2])
    b.add_argument("--max", type=int, default=4)
    c = sub.add_parser("answer")
    c.add_argument("job")
    c.add_argument("--q", required=True)
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--text", help="the director's answer, word for word")
    g.add_argument("--brief", help="the brief already answers it: quote the line")
    g.add_argument("--skip", action="store_true", help="asked, no answer: don't ask it again")
    c.add_argument("--question")
    c.add_argument("--section", help="sections this answer feeds, comma-separated (for --q free)")
    d = sub.add_parser("status")
    d.add_argument("job")
    e = sub.add_parser("bump")
    e.add_argument("job")
    e.add_argument("--note", required=True)
    f = sub.add_parser("frames")
    f.add_argument("job")
    src = f.add_mutually_exclusive_group(required=True)
    src.add_argument("--shots", help="a shot-scout shots.json")
    src.add_argument("--dir", help="a folder of the director's own frames")
    f.add_argument("--titles", help="titles for --dir frames, in file order, separated by |")
    f.add_argument("--ids")
    f.add_argument("--for", dest="for_")
    x = ap.parse_args()
    if x.cmd == "new":
        new(x.job, x.kind, x.title, x.lang)
    elif x.cmd == "next":
        nxt(x.job, x.round, min(4, x.max))
    elif x.cmd == "answer":
        how = "brief" if x.brief else ("skip" if x.skip else "director")
        answer(x.job, x.q, x.text or x.brief or "(no answer)", x.question, x.section.split(",") if x.section else None, how)
    elif x.cmd == "status":
        status(x.job)
    elif x.cmd == "frames":
        if x.dir:
            own_frames(x.job, x.dir, x.titles.split("|") if x.titles else None, x.for_.split(",") if x.for_ else None)
        else:
            frames(x.job, x.shots, x.ids.split(",") if x.ids else None, x.for_.split(",") if x.for_ else None)
    else:
        bump(x.job, x.note)


if __name__ == "__main__":
    main()
