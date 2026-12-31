#!/usr/bin/env python3
"""Check a treatment before it goes to the director, and again before it goes out. Prints what's wrong, in plain words.

ERRORS (always): schema · a must-have "answered in" a section that doesn't exist ·
  commercial beats that don't add up to the main length (gaps, overlaps, ends early or late) · a cutdown longer than the
  main film · a reference without image or link · an image file that is missing
ERRORS only with --final (warnings on a draft, where they are expected): a required section still a gap · a brief
  must-have still open · anything still only suggested
WARNINGS (judge them):
  only-suggested sections, beats, people or places (the director hasn't kept them) · words outside a section's range
  (treatments are read in minutes) · a director's note or statement not in the first person · words not traced to an
  answer or the brief · cultural flags for the market (alcohol, dating, revealing dress, gambling…) · production gaps:
  no shoot days, public places or drones without a permit, a night shoot without a note on it, a weather-dependent look
  with no weather risk · versions without a note on how each keeps the idea · a brief line from intake.json that isn't
  in the must-haves · children on screen without guardian consent · access not confirmed · open questions on a final ·
  writing that reads like a template (slop.py: stock words, "not just X but Y", lists posing as sentences, em dashes…) ·
  too few frames for an image-led deck
--deck <pdf>: also looks at the drawn deck: text that runs past the bottom of a slide, slides without a single word.

Usage: python check_treatment.py <job>/treatment.json [--deck <pdf>] [--final] [--json]
Exit code 1 when there are errors.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _t as T  # noqa: E402

CULTURE = re.compile(r"\b(alcohol|beer|wine|whisk(?:e)?y|cocktail|champagne|bar(?:s)?\b|nightclub|club scene|pub|drunk|toast(?:ing)? with|"
                     r"kiss(?:es|ing)?|making out|date night|bikini|lingerie|revealing|cleavage|shirtless|pork|bacon|gambl\w*|casino|"
                     r"betting|tarot|horoscope)\b|خمر|كحول|بيرة|نبيذ|ملهى|قبلة|يقبّل|يقبل|بكيني|قمار|كازينو|لحم خنزير", re.I)
PUBLIC = re.compile(r"\b(beach|street|souq|souk|mall|road|highway|corniche|airport|mosque|fort|museum|wadi|desert|park|harbour|harbor|"
                    r"market|lanes?|old town|municipal)\b|شاطئ|شارع|سوق|مول|طريق|كورنيش|مطار|مسجد|قلعة|متحف|وادي|صحراء|حديقة|ميناء|حارة", re.I)
DRONE = re.compile(r"\b(drone|fpv|aerial)\b|درون|طائرة مسيّرة|تصوير جوي", re.I)
WEATHER = re.compile(r"\b(fog|mist|rain|monsoon|khareef|storm|snow|clouds?|sunset|sunrise|golden hour|dawn|dusk|maghrib|last light|first light|low sun|tide|waves?)\b|"
                     r"ضباب|مطر|خريف|عاصفة|غيوم|غروب|شروق|فجر|المغرب|أمواج", re.I)
MINOR = re.compile(r"\b(child(?:ren)?|kids?|girl|boy|daughter|son|granddaughter|grandson|teen(?:ager)?|minor|baby|aged? (?:[1-9]|1[0-7])\b|\b(?:[1-9]|1[0-7]) ?(?:years?|yo)\b)\b|"
                   r"طفل|طفلة|أطفال|حفيد|حفيدة|ابنة|قاصر|قُصّر|صغير|صغيرة|مراهق", re.I)
GUARDIAN = re.compile(r"guardian|parent(?:al|s)? consent|child performer|chaperone|ولي الأمر|أولياء الأمور|الوصي|موافقة الأهل|موافقة الوالدين", re.I)
NIGHT = re.compile(r"\b(night|after dark|midnight)\b|ليل|منتصف الليل", re.I)


ONE = {"beats": "beat", "people": "person", "places": "place"}


def all_text(t):
    bits = [t.get("title", "")]
    for s in t.get("sections", []):
        bits += [s.get("text", ""), *s.get("bullets", [])]
    for b in t.get("beats", []):
        bits += [b.get("picture", ""), b.get("sound", ""), b.get("text", "")]
    for key in ("people", "places"):
        for x in t.get(key, []):
            bits += [x.get("description", ""), x.get("casting", ""), x.get("name", "")]
    return "\n".join(b for b in bits if b)


def similar(a, b):
    wa, wb = set(re.findall(r"[\w\u0600-\u06FF]{3,}", a.lower())), set(re.findall(r"[\w\u0600-\u06FF]{3,}", b.lower()))
    return bool(wa) and len(wa & wb) / len(wa) >= 0.5


def check(t, answers=None, base=None, final=False, intake=None):
    errs, warns = [], []
    gate = errs if final else warns  # a draft may have gaps and open items; a final may not
    import jsonschema
    try:
        jsonschema.validate(t, T.load(T.SKILL / "schemas" / "treatment.schema.json"))
    except jsonschema.ValidationError as e:
        return [f"schema: {'/'.join(map(str, e.absolute_path))}: {e.message[:160]}"], []
    defs = {d["id"]: d for d in T.sections(t["kind"])}
    secs = {s["id"]: s for s in t["sections"]}
    lang = t.get("lang", "en")
    aids = {a["id"] for a in (answers or [])} | {"brief"}
    # sections
    for sid, d in defs.items():
        s = secs.get(sid)
        if not s:
            (errs if d.get("required") else warns).append(f"section {sid} ({d['title']}) is missing")
            continue
        if s["status"] == "gap":
            (gate if d.get("required") else warns).append(f"{sid}: still a gap" + (f" ({'; '.join(s['questions'][:2])})" if s.get("questions") else ""))
            continue
        if s["status"] == "suggested":
            warns.append(f"{sid}: only suggested; keep it with the director or change it")
        n = T.words(" ".join([s.get("text", ""), *s.get("bullets", [])]))
        lo, hi = d["words"]
        if d["layout"] in ("text", "statement", "list") and n and (n > hi or n < lo / 2):
            warns.append(f"{sid}: {n} words (aim for {lo}-{hi})" + (": too long to read in a glance" if n > hi else ": too thin for a reader"))
        if d.get("first_person") and s.get("text") and not T.first_person(s["text"], lang):
            warns.append(f"{sid}: not in the first person (it's the director talking)")
        traced = bool(s.get("answer_ids")) if answers is None else bool(set(s.get("answer_ids", [])) & aids)
        if s["status"] in ("drafted", "from_director") and not traced:
            warns.append(f"{sid}: no answer it came from (answer_ids): trace it, or mark it suggested")
        bad = [a for a in s.get("answer_ids", []) if a not in aids]
        if bad and answers is not None:
            errs.append(f"{sid}: answer_ids not in answers.json: {', '.join(bad)}")
    for sid in secs:
        if sid not in defs:
            warns.append(f"section {sid} is not part of a {t['kind']} treatment (it won't be drawn)")
    # must-haves
    for m in t.get("must_haves", []):
        if m["status"] == "open":
            gate.append(f"must-have {m['id']} still open: {m['text'][:90]}")
        for where in m.get("addressed_in", []):
            if where not in secs:
                errs.append(f"must-have {m['id']} says it's answered in '{where}', which isn't a section")
    # beats
    beats = t.get("beats", [])
    if t["kind"] == "commercial":
        dur = t.get("duration_s")
        if not dur:
            errs.append("commercial without duration_s")
        timed = [b for b in beats if "t_in" in b and "t_out" in b]
        if beats and len(timed) != len(beats):
            errs.append("commercial beats need t_in and t_out")
        elif timed and dur:
            timed.sort(key=lambda b: b["t_in"])
            if timed[0]["t_in"] > 0.5:
                errs.append(f"the film starts at {timed[0]['t_in']}s, not 0")
            for a, b in zip(timed, timed[1:]):
                if b["t_in"] < a["t_out"] - 0.05:
                    errs.append(f"beats {a['id']} and {b['id']} overlap")
                elif b["t_in"] > a["t_out"] + 0.5:
                    errs.append(f"a hole between {a['id']} and {b['id']} ({a['t_out']}s → {b['t_in']}s)")
            for b in timed:
                if b["t_out"] <= b["t_in"]:
                    errs.append(f"beat {b['id']} ends before it starts")
            end = timed[-1]["t_out"]
            if abs(end - dur) > 0.5:
                errs.append(f"the beats end at {end:g}s but the film is {dur:g}s")
        for dv in t.get("deliverables", []):
            if dur and dv.get("length_s") and dv["length_s"] > dur:
                errs.append(f"version {dv['label']} ({dv['length_s']}s) is longer than the main film ({dur}s)")
        if "versions" in secs and secs["versions"]["status"] != "gap" and t.get("deliverables") and not any(dv.get("note") for dv in t["deliverables"]):
            warns.append("versions: say how each cutdown keeps the idea (not just a trim)")
    for key in ("beats", "people", "places"):
        for x in t.get(key, []):
            if x.get("status") == "suggested":
                warns.append(f"{ONE[key]} '{x.get('name') or x.get('id')}' is only suggested")
    for dv in t.get("deliverables", []):
        if dv.get("status") == "suggested":
            warns.append(f"version '{dv['label']}' is only suggested")
    # the brief: every must-have candidate intake found should be kept, merged or marked not applicable
    for c in (intake or {}).get("must_haves", []):
        if not any(similar(c["text"], m["text"]) or similar(m["text"], c["text"]) for m in t.get("must_haves", [])):
            warns.append(f"brief line not in the must-haves (keep it, or add it as not_applicable): {c['text'][:90]}")
    # people on screen
    people_text = " ".join(f"{p.get('name', '')} {p.get('role', '')} {p.get('description', '')}" for p in t.get("people", []))
    ethics = " ".join(" ".join([x.get("text", ""), *x.get("bullets", [])]) for x in t["sections"] if x["id"] in ("ethics", "casting", "subjects", "production"))
    ethics += " " + " ".join((t.get("production") or {}).get("permits", []))
    answers_text = " ".join(a.get("answer", "") for a in (answers or []))
    if (MINOR.search(people_text) or re.search(r"\bminors?\b|قُصّر|قاصر", answers_text, re.I)) and not GUARDIAN.search(ethics):
        warns.append("children on screen: add guardian consent (and the child-performer rules) to ethics / production")
    for p in t.get("people", []):
        if p.get("access") in ("pending", "none"):
            warns.append(f"access to {p['name']} is {p['access']}: say so in the treatment, or confirm it before it goes out")
    # the writing: phrases that read like a template or a machine (fix them in the director's own words)
    try:
        import slop
        for where, found in slop.treatment_findings(t).items():
            warns.append(f"writing, {where}: " + "; ".join(f"{h} ({w})" for h, w in found[:3]))
    except ImportError:
        pass
    # image-led: real treatments carry most pages with frames
    frames = sum(1 for r in t.get("references", []) if r.get("image"))
    want = 8 if t["kind"] in ("commercial", "branded-doc") else 10
    if frames < want:
        warns.append(f"only {frames} frames: a treatment is image-led (aim for {want}+: the director's own frames, or the shot scout)")
    if final:
        for x in t["sections"]:
            if x["status"] != "gap" and x.get("questions"):
                warns.append(f"{x['id']}: open questions will be dropped from the final deck: {'; '.join(x['questions'][:2])}")
    # references
    refs = t.get("references", [])
    ids = {r["id"] for r in refs}
    for r in refs:
        if not r.get("image") and not r.get("url"):
            errs.append(f"reference {r['id']} has neither an image nor a link")
        if r.get("image") and base and not (Path(r["image"]) if Path(r["image"]).is_absolute() else Path(base) / r["image"]).exists():
            errs.append(f"reference {r['id']}: image {r['image']} not found")
        if r.get("source", "director") != "director" and not (r.get("maker") or r.get("credit")):
            warns.append(f"reference {r['id']}: add who made it (maker or credit)")
    for s in t["sections"]:
        for rid in s.get("references", []):
            if rid not in ids:
                errs.append(f"{s['id']}: reference {rid} doesn't exist")
    for key in ("beats", "people", "places"):
        for x in t.get(key, []):
            if x.get("image") and x["image"] not in ids:
                errs.append(f"{ONE[key]} '{x.get('name') or x.get('id')}': reference {x['image']} doesn't exist")
    if "references" in secs and secs["references"]["status"] != "gap" and not refs:
        warns.append("references: no frames yet (use the shot scout)")
    # culture and production
    text = all_text(t)
    hits = sorted({m.group(0).lower() for m in CULTURE.finditer(text)})
    if hits:
        warns.append(f"cultural check for the market ({t.get('market', 'OM')}): {', '.join(hits)}: fine only if it's a 'no' or clearly respectful")
    prod = t.get("production", {})
    if "production" in secs and secs["production"]["status"] != "gap" and prod.get("shoot_days") is None:
        warns.append("production: how many shoot days?")
    places = " ".join(f"{p.get('name', '')} {p.get('description', '')}" for p in t.get("places", []))
    if PUBLIC.search(places) and not (prod.get("permits") or any(p.get("permit") for p in t.get("places", []))):
        warns.append("public places with no permit noted (municipality, ministry, or the owner's consent)")
    if DRONE.search(text) and not any(DRONE.search(p) or "caa" in p.lower() or "aviation" in p.lower() for p in prod.get("permits", [])):
        warns.append("a drone/aerial shot with no aviation permit noted (Oman: Civil Aviation Authority)")
    risks = " ".join(prod.get("risks", []) + [prod.get("schedule", "")])
    if WEATHER.search(text) and not re.search(r"weather|forecast|contingen|backup|season|fog|rain|wind|طقس|احتياط|موسم|بديل", risks, re.I):
        warns.append("the look depends on weather or light (fog, sunset, rain…): add the weather risk and a contingency to production")
    if NIGHT.search(" ".join(b.get("picture", "") for b in beats)) and not prod.get("schedule"):
        warns.append("night scenes: say when you shoot them (schedule)")
    if final:
        warns = [w for w in warns]  # same list; --final only changes the exit rules below
    return errs, warns


def deck_issues(pdf):
    """Text past the bottom of a slide, slides without words, placeholder text left in a deck."""
    import pymupdf
    if not Path(pdf).exists():
        return [f"deck not found: {pdf} (build it first with build_treatment.py)"]
    out = []
    for i, page in enumerate(pymupdf.open(pdf), 1):
        h = page.rect.height
        words = 0
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for sp in line["spans"]:
                    if not sp["text"].strip():
                        continue
                    words += 1
                    if sp["bbox"][3] > h - 0.012 * h and sp["size"] > 8.5:
                        out.append(f"slide {i}: text runs off the bottom («{sp['text'][:40]}»)")
                        break
        if words == 0:
            out.append(f"slide {i}: no text at all")
        if re.search(r"frame to come|صورة لاحقاً", page.get_text()):
            out.append(f"slide {i}: an empty frame placeholder")
    return sorted(set(out))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("treatment")
    ap.add_argument("--deck")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    tp = Path(a.treatment)
    tp = tp / "treatment.json" if tp.is_dir() else tp
    t = T.load(tp)
    ans = T.load_answers(tp)["answers"] if T.answers_path(tp).exists() else None
    intake = T.load(tp.with_name("intake.json")) if tp.with_name("intake.json").exists() else None
    errs, warns = check(t, ans, tp.parent, a.final, intake)
    if a.final:  # going out: suggestions must be kept or cut
        errs += [w for w in warns if "only suggested" in w]
        warns = [w for w in warns if "only suggested" not in w]
    if a.deck:
        errs += deck_issues(a.deck)
    if a.json:
        print(json.dumps({"errors": errs, "warnings": warns}, ensure_ascii=False, indent=1))
    else:
        for e in errs:
            print("  ERROR", e)
        for w in warns:
            print("  warn ", w)
        print(("FAIL" if errs else "OK") + f": {len(errs)} errors, {len(warns)} warnings · {t['title']} v{t.get('version', 1)}")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
