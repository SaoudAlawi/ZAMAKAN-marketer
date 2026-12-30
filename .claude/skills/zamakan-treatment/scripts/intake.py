#!/usr/bin/env python3
"""Read what the director has (a brief, script, song notes or a voice-note transcript: PDF, Word, text) and list what it
already answers, so no question repeats the brief. Writes:
  intake.json   kind and language guesses, lengths, versions and formats, dates, the brief's must-haves (each with
                where it came from), and the round-1 questions still worth asking
  brief.txt     the brief as plain text (read this, not the PDF: same words, fewer tokens)
Everything here is a candidate: Claude reads brief.txt, keeps what's right, and fixes the rest in treatment.json.

Usage: python intake.py <file> [<file> ...] --out <job folder>
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _t as T  # noqa: E402

KIND_WORDS = {
    "commercial": r"\b(tvc|commercial|ad|advert|spot|campaign|cutdowns?|packshot|pack shot|end ?frame|cta|launch film)\b|إعلان|حملة|تلفزيوني",
    "short": r"\b(short film|short|festival|logline)\b|فيلم قصير|مهرجان",
    "feature": r"\b(feature( film)?|90 ?min|screenplay|development fund)\b|فيلم طويل|فيلم روائي طويل",
    "branded-doc": r"\b(documentary|doc series|docuseries|brand film|real people|interviews?|subjects?)\b|وثائقي|سلسلة وثائقية|مقابلات",
}
MUST = re.compile(r"\b(must|mandatory|required|requirement|need(s)? to|has to|have to|should|include|logo|packshot|pack shot|end ?frame|endframe|"
                  r"legal|disclaimer|super(s)?|tagline|cta|call to action|avoid|don't|do not|never|no alcohol|deliverables?)\b|"
                  r"يجب|إلزامي|ضروري|لابد|لا بد|الشعار|شعار|تجنب|ممنوع|لا يظهر|تنويه|العبارة القانونية", re.I)
DUR = re.compile(r"(?<![\d:])(\d{1,3})\s*-?\s*(?:s|sec|secs|second|seconds|”|″|\")(?![a-z])|(\d{1,3})\s*(?:ثانية|ثوان|ثواني|ث)\b", re.I)
MIN = re.compile(r"(?<![\d:])(\d{1,3})\s*(?:min|mins|minutes|دقيقة|دقائق|د)\b", re.I)
FORMATS = re.compile(r"\b(16:9|9:16|1:1|4:5|4:3|2\.39:1)\b|\b(vertical|square|landscape)\b|عمودي|مربع|أفقي", re.I)
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d|\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* ?(?:20\d\d)?|"
                  r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:, ?20\d\d)?)\b", re.I)
DATE_ANY = r"(20\d\d-\d\d-\d\d|\d{1,2} \w+ 20\d\d|\w+ \d{1,2},? 20\d\d)"
DUE = re.compile(r"(?:due|deadline|deliver(?:ed)? by|submit(?:ted)? by|موعد التسليم|التسليم|آخر موعد)[^.\n]{0,40}?" + DATE_ANY, re.I)
PITCH = re.compile(r"treatment|pitch|proposal|director'?s? (?:response|deck)|المعالجة|معالجة|تريتمنت|العرض|الرؤية الإخراجية", re.I)
MUST_HEAD = re.compile(r"^\W*(mandator\w*|must[- ]haves?|requirements?|do'?s and don'?ts|rules|non[- ]negotiables?|"
                       r"المطلوب إلزامياً|إلزامي\w*|المتطلبات|الشروط|يجب)\W*$|^\W*(المطلوب إلزامياً|mandatories)\b", re.I)
HEAD = re.compile(r"^\s*(#+\s|\*\*[^*]+\*\*\s*$|[A-Z\u0600-\u06FF][^.!?؟:]{0,40}:\s*$)")
NEG = re.compile(r"^\W*(no|never|avoid|don'?t|do not|without|nothing)\b|^\W*(لا|بدون|دون|ممنوع|تجنب)\s|"
                 r"\b(subtitle[sd]?|in arabic|in english|arabic first|voice-?over in)\b|ترجمة|بالعربية|بالإنجليزية|باللهجة", re.I)
FORMAT_NAMES = {"vertical": "9:16", "عمودي": "9:16", "square": "1:1", "مربع": "1:1", "landscape": "16:9", "أفقي": "16:9"}


def read(path):
    """[(where, text)]: one entry per page (PDF) or per file."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        import pymupdf
        return [(f"{p.name} p{i}", page.get_text()) for i, page in enumerate(pymupdf.open(p), 1)]
    if ext == ".docx":
        from docx import Document
        d = Document(p)
        parts = [x.text for x in d.paragraphs] + [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]
        return [(p.name, "\n".join(parts))]
    return [(p.name, p.read_text(encoding="utf-8-sig", errors="replace"))]


def sentences(text, with_heads=False):
    for raw in re.split(r"\n+", text):
        line = raw.strip(" \t•-*–·")
        if with_heads and line:
            yield ("head", raw.strip()) if (HEAD.match(raw.strip()) or MUST_HEAD.match(line)) else ("line", raw.strip())
            continue
    if with_heads:
        return
    for line in re.split(r"\n+", text):
        line = line.strip(" \t•-*–·")
        if not line:
            continue
        if T.words(line) <= 45:  # a bullet or short line stays whole (a legal line can hold its own full stops)
            yield line
            continue
        for s in re.split(r"(?<=[.!?؟])\s+(?=[A-Z\u0600-\u06FF])", line):
            if s.strip():
                yield s.strip()


def scan(pages):
    text = "\n".join(t for _, t in pages).translate(T.DIGITS)
    out = {"lang_guess": "ar" if T.is_arabic(text) else "en"}
    score = {k: len(re.findall(rx, text, re.I)) for k, rx in KIND_WORDS.items()}
    best = max(score, key=score.get)
    out["kind_guess"] = {"value": best if score[best] else None, "scores": score}
    secs = sorted({int(a or b) for a, b in DUR.findall(text) if 3 <= int(a or b) <= 180})
    if secs:
        out["durations_s"] = secs
        out["duration_s"] = max(secs)
    mins = sorted({int(m) for m in MIN.findall(text) if 1 <= int(m) <= 240})
    if mins:
        out["runtime_min"] = max(mins)
    fmts = []
    for m in FORMATS.finditer(text):
        f = FORMAT_NAMES.get(m.group(0).lower(), m.group(0).lower())
        if f not in fmts:
            fmts.append(f)
    if fmts:
        out["formats"] = fmts
    dates = list(dict.fromkeys(m.group(0) for m in DATE.finditer(text)))
    if dates:
        out["dates"] = dates
    for m in DUE.finditer(text):  # the treatment's own due date, not the film's delivery date
        around = text[max(0, m.start() - 60):m.end()]
        if PITCH.search(around):
            out["deadline"] = m.group(1)
            break
        out.setdefault("delivery_date", m.group(1))
    must, seen = [], set()

    def add(s, where):
        key = re.sub(r"\W+", "", s.lower())[:80]
        if 3 <= T.words(s) <= 60 and key not in seen:
            seen.add(key)
            must.append({"id": f"mh{len(must) + 1:02d}", "text": s, "source": where, "status": "open"})

    for where, t in pages:
        in_must = False
        for kind, line in sentences(t.translate(T.DIGITS), with_heads=True):
            clean = line.strip(" \t•-*–·#")
            if kind == "head":
                in_must = bool(MUST_HEAD.match(clean.strip("*: "))) or bool(re.search(r"mandator|must-have|إلزامي|المطلوب", clean, re.I))
                continue
            bullet = bool(re.match(r"^\s*([-•*–·]|\d+[.)])\s", line))
            if (in_must and bullet) or MUST.search(clean) or (bullet and NEG.search(clean)):
                if T.words(clean) <= 45:
                    add(clean, where)
                else:
                    for sub in sentences(clean):
                        if MUST.search(sub) or NEG.search(sub):
                            add(sub, where)
    out["must_haves"] = must
    return out, text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    job = Path(a.out)
    job.mkdir(parents=True, exist_ok=True)
    pages = [x for f in a.files for x in read(f)]
    info, text = scan(pages)
    info["schema"] = "zamakan-treatment-intake/1"
    info["files"] = [str(Path(f).name) for f in a.files]
    info["text_chars"] = len(text)
    (job / "brief.txt").write_text("\n\n".join(f"=== {w} ===\n{t}" for w, t in pages), encoding="utf-8")
    import treatment as TR  # round-1 questions, given what the brief already says
    known = {k: info[k] for k in ("duration_s", "runtime_min", "deadline") if k in info}
    kind = info["kind_guess"]["value"]
    info["round1"] = [q["id"] for q in TR.pick({"kind": kind, **known}, kind, [], round_=1, limit=4)]
    T.save(job / "intake.json", info)
    k = info["kind_guess"]
    print(f"OK: {len(pages)} page(s), {info['text_chars']} chars → {job / 'brief.txt'}")
    print(f"  kind: {k['value'] or 'unclear (ask)'} {k['scores']} · language: {info['lang_guess']}")
    if "durations_s" in info:
        print(f"  lengths: {', '.join(str(s) + 's' for s in info['durations_s'])}")
    if "runtime_min" in info:
        print(f"  runtime: {info['runtime_min']} min")
    if info.get("formats"):
        print(f"  formats: {', '.join(info['formats'])}")
    if info.get("deadline"):
        print(f"  treatment due: {info['deadline']}")
    if info.get("delivery_date"):
        print(f"  a delivery date (the film's, not the treatment's?): {info['delivery_date']}")
    if info.get("dates"):
        print(f"  dates: {', '.join(info['dates'][:4])}")
    print(f"  must-haves: {len(info['must_haves'])} candidates (keep the real ones in treatment.json)")
    for m in info["must_haves"][:12]:
        print(f"    {m['id']} [{m['source']}] {m['text'][:110]}")
    print(f"  round 1 to ask: {', '.join(info['round1']) or 'nothing: the brief answers it'}")
    print(f"→ {job / 'intake.json'}")


if __name__ == "__main__":
    main()
