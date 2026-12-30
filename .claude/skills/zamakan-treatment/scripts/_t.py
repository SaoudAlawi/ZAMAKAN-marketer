"""Shared helpers for the treatment scripts: sections per kind, the question bank, answers, words."""
import copy
import datetime as dt
import json
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REFS = SKILL / "references"
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
KIND_ALIASES = {"commercial": "commercial", "short": "short", "short film": "short", "feature": "feature", "feature film": "feature",
                "branded-doc": "branded-doc", "branded documentary": "branded-doc", "documentary": "branded-doc"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, data):
    Path(p).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sections(kind):
    """Ordered section definitions for a kind (a feature inherits the short's, with longer word ranges and extras)."""
    data = load(REFS / "sections.json")["kinds"]
    k = data[kind]
    if "inherits" not in k:
        return copy.deepcopy(k["sections"])
    out = copy.deepcopy(data[k["inherits"]]["sections"])
    scale = k.get("words_scale", 1)
    for s in out:
        s["words"] = [int(s["words"][0] * scale), int(s["words"][1] * scale)]
    for x in k.get("extra", []):
        i = next((n for n, s in enumerate(out) if s["id"] == x.get("after")), len(out) - 1)
        out.insert(i + 1, {k2: v for k2, v in x.items() if k2 != "after"})
    return out


def kind_name(kind, lang="en"):
    k = load(REFS / "sections.json")["kinds"][kind]
    return k["name_ar"] if lang == "ar" else k["name"]


def questions():
    return load(REFS / "questions.json")["questions"]


def answers_path(tpath):
    return Path(tpath).with_name("answers.json")


def load_answers(tpath):
    p = answers_path(tpath)
    return load(p) if p.exists() else {"schema": "zamakan-treatment-answers/1", "answers": []}


def words(text):
    return len(re.findall(r"[\w\u0600-\u06FF']+", text or ""))


FIRST_PERSON = {"en": re.compile(r"\b(I|I'm|I'll|I've|I'd|my|me|we|our|us)\b"),
                "ar": re.compile(r"(^|\s)(أنا|أريد|أرى|أحب|سأ\w+|نحن|نريد|سن\w+|لي|عندي|أردت|أخرج)")}


def first_person(text, lang):
    return bool(FIRST_PERSON["ar" if lang == "ar" else "en"].search(text or ""))


def is_arabic(text):
    letters = re.findall(r"[A-Za-z\u0600-\u06FF]", text or "")
    return bool(letters) and sum(1 for c in letters if "\u0600" <= c <= "\u06FF") / len(letters) > 0.5
