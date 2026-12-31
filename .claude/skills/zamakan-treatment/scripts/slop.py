#!/usr/bin/env python3
"""Find the phrases that make a treatment read like a machine wrote it, so the draft can be rewritten in the director's
voice before anyone sees it. Real treatments (Emil Nava's "River", Robin Piree's commercial decks) tell the film in
plain, confident sentences: "The film opens as we arrive on an empty chair…", "I would love the chance to…".

Each finding names the habit and the words, never a rewrite: the fix is the director's own phrasing.

Usage: python slop.py <treatment.json | text file>          # prints findings per section
"""
import re
import sys
from pathlib import Path

# Words and phrases that mark generated or agency-boilerplate copy (checked case-insensitively, whole words).
EN_WORDS = [
    "elevate", "elevated", "elevates", "seamless", "seamlessly", "captivating", "captivate", "immersive", "immerse",
    "tapestry", "testament", "delve", "vibrant", "unleash", "unlock", "stunning", "breathtaking", "evocative",
    "symphony", "embark", "journey", "resonate", "resonates", "resonant", "transcend", "transcends", "visceral",
    "palpable", "nuanced", "meticulous", "meticulously", "masterful", "bespoke", "curated", "authenticity",
    "game-changer", "game changer", "cutting-edge", "state-of-the-art", "world-class", "next level", "elevating",
    "showcase", "showcasing", "harness", "leverage", "synergy", "holistic", "robust", "dynamic", "compelling",
    "cinematic", "epic", "iconic", "timeless", "unforgettable", "mesmerizing", "mesmerising", "awe-inspiring",
    "heartfelt", "poignant", "powerful", "profound", "rich tapestry", "beacon", "realm", "landscape of",
]
EN_PATTERNS = [
    (r"\bnot (?:just|only|merely) [^.]{0,50}?(?:\bbut\b|[,;] it'?s\b|[,;] (?:this|that) is\b)", "\"not just X but Y\""),
    (r"\bmore than (?:just )?(?:a |an )?\w+\b", "\"more than just\""),
    (r"\bin a world where\b", "\"in a world where\""),
    (r"\bwhether (?:it'?s|you'?re)\b[^.]{0,60}\bor\b", "\"whether it's X or Y\""),
    (r"\b(?:a|the) (?:dance|celebration|symphony|tapestry|story|love letter) (?:of|to)\b", "\"a celebration of / a love letter to\""),
    (r"\bit'?s (?:about|all about)\b[^.]{0,40}\bit'?s (?:about|all about)\b", "\"it's about… it's about…\""),
    (r"\bwhere (?:\w+ ){0,3}meets\b", "\"where X meets Y\""),
    (r"\bfrom (?:the )?\w+ to (?:the )?\w+, (?:from|every)\b", "\"from X to Y, from…\""),
    (r"—", "em dash (write two sentences, or a comma)"),
    (r"\b\w+ · \w+ · \w+\b", "three words with dots (a mood board, not a sentence)"),
    (r"(?:^|[.!?]\s+)(?:\w+(?:\s\w+)?\.\s+){3,}", "a run of one- or two-word sentences"),
    (r"\b(?:we|you) (?:will |can )?(?:feel|experience|witness)\b", "telling the viewer what to feel"),
    (r"\bimagine\b[^.]{0,30}\.\s+now imagine\b", "\"imagine… now imagine\""),
]
AR_WORDS = [
    "رحلة", "تجربة فريدة", "لا مثيل لها", "ينبض بالحياة", "نابض بالحياة", "سيمفونية", "يأخذنا في", "يأخذك في", "عالم من",
    "بكل تفاصيله", "لوحة فنية", "تحفة", "استثنائي", "استثنائية", "ساحر", "ساحرة", "أيقوني", "أيقونية", "خالد", "خالدة",
    "يلامس القلب", "تلامس القلب", "يحاكي", "شغف", "إبداع لا حدود له", "بصمة", "يجسد", "تجسد", "يعكس روح", "مزيج فريد",
]
AR_PATTERNS = [
    (r"ليس مجرد\s+\S+(?:\s+\S+){0,4}\s+بل", "«ليس مجرد… بل»"),
    (r"أكثر من مجرد", "«أكثر من مجرد»"),
    (r"في عالم (?:حيث|يسوده|مليء)", "«في عالم حيث»"),
    (r"سواء (?:كان|كنت)[^.]{0,60}أو", "«سواء… أو»"),
    (r"—", "شرطة طويلة"),
    (r"\S+ · \S+ · \S+", "ثلاث كلمات بنقاط"),
]
BULLET = re.compile(r"^\s*([-•*–·]|\d+[.)])\s", re.M)


def find(text, lang="en"):
    """[(habit, matched words)] for one piece of text."""
    if not text:
        return []
    out = []
    words, pats = (AR_WORDS, AR_PATTERNS) if lang == "ar" else (EN_WORDS, EN_PATTERNS)
    low = text.lower()
    for w in words:
        if lang == "ar":
            if w in text:
                out.append(("stock phrase", w))
        elif re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low):
            out.append(("stock word", w))
    for rx, name in pats:
        m = re.search(rx, text, re.I | re.M)
        if m:
            out.append((name, m.group(0).strip()[:60]))
    sents = [s.strip() for s in re.split(r"(?<=[.!?؟])\s+", text) if s.strip()]
    lists = [s for s in sents if re.fullmatch(r"(?:[^\W\d][\w'-]*\s){0,3}[^\W\d][\w'-]*(?:,\s(?:and\s)?(?:[^\W\d][\w'-]*\s){0,3}[^\W\d][\w'-]*){2,}[.!]", s)
             and not re.search(r"\b(is|are|was|were|we|i|opens?|cuts?|see|has|have|moves?|sits?|runs?|stands?)\b", s, re.I)]
    if lists:
        out.append(("a list of phrases instead of a sentence", lists[0][:60]))
    triads = re.findall(r"\b[^\W\d]+, [^\W\d]+,? (?:and|or|و) [^\W\d]+\b", text)
    if len(triads) >= 2:
        out.append(("the rule of three, again and again", " | ".join(triads[:2])))
    if len(sents) >= 4:  # every sentence built the same way
        starts = [re.sub(r"\W", "", s.split()[0].lower()) for s in sents if s.split()]
        top = max(set(starts), key=starts.count)
        if starts.count(top) / len(starts) > 0.6 and top not in ("we", "i", "نحن", "أنا"):
            out.append(("every sentence starts the same way", top))
        lengths = [len(s.split()) for s in sents]
        if max(lengths) - min(lengths) <= 3 and len(sents) >= 5:
            out.append(("every sentence the same length", f"{min(lengths)}-{max(lengths)} words"))
    return out


def treatment_findings(t):
    """{where: [(habit, words)]} across a treatment's own words (not the brief's quoted must-haves)."""
    lang = t.get("lang", "en")
    res = {}

    def add(where, text):
        f = find(text, lang)
        if f:
            res[where] = f
    for s in t.get("sections", []):
        add(s["id"], "\n".join([s.get("text", ""), *s.get("bullets", [])]))
        if s.get("text") and BULLET.search(s["text"]):
            res.setdefault(s["id"], []).append(("bullets inside prose", "write it as sentences"))
    for b in t.get("beats", []):
        add(f"beat {b['id']}", " ".join(x for x in (b.get("picture"), b.get("text"), b.get("sound")) if x))
    for key in ("people", "places"):
        for x in t.get(key, []):
            add(f"{key[:-1] if key == 'places' else 'person'} {x['name']}", " ".join(x.get(k, "") for k in ("description", "casting")))
    return res


def main():
    import json
    p = Path(sys.argv[1])
    if p.suffix == ".json":
        res = treatment_findings(json.loads(p.read_text(encoding="utf-8")))
    else:
        txt = p.read_text(encoding="utf-8")
        f = find(txt, "ar" if re.search(r"[\u0600-\u06FF]", txt) else "en")
        res = {p.name: f} if f else {}
    for where, f in res.items():
        print(f"{where}: " + "; ".join(f"{h} ({w})" for h, w in f))
    print(f"{sum(len(v) for v in res.values())} findings")


if __name__ == "__main__":
    main()
