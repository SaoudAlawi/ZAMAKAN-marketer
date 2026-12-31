#!/usr/bin/env python3
"""treatment.json → the director's treatment deck (PowerPoint, editable, + PDF), laid out like the treatments
directors actually send: full-bleed frames, prose beside one big image, small letter-spaced labels, a lot of air.

Studied from real treatments (Emil Nava's "River", Robin Piree's commercial treatments for Porsche, a watch and an
eyewear brand, the Sundance project-deck guidelines): images carry most pages; text is a column of prose beside a frame,
never cards, tiles, tables, timelines or bullet chips; the film is told moment by moment, one page each; the deck opens
with a short letter from the director and ends with a final word and a note that the frames are references.

Pages, in order: cover (full-bleed frame, title) · hello (the director's note beside their photo or a frame) · the idea
(one line on a frame) · the film (one page per moment: frame + the passage, timecode small) · every other section as a
frame + prose page (look gets a mosaic; casting and places get a page per person or place when there are faces and
photos) · making it (production and versions in plain sentences) · a final word · credits and a disclaimer.
Pages without a frame fall back to a quiet typographic page, never an empty box.

Drafts look like the real thing too: what's open goes in a separate notes file (<deck>-notes.md: gaps and their
questions, suggestions to keep or kill, the brief checklist, writing flags), with only a small "draft" mark and a tiny
"suggested" in the label of pages built on the skill's own ideas. --final refuses while gaps, suggestions or open
must-haves remain (--allow-suggested keeps suggestions).

Usage: python build_treatment.py <job>/treatment.json [--out <dir>] [--design <dir|DESIGN.md>] [--final] [--allow-suggested] [--no-pdf]
"""
import argparse
import io
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parents[1] / "zamakan-reference-scout" / "scripts"))
import _t as T  # noqa: E402
import brandkit as BK  # noqa: E402
import render_deck as RD  # noqa: E402
from theme import mix  # noqa: E402

W, H = 33.867, 19.05  # 16:9, cm
AMBER = "#C98A12"
L = {"en": {"draft": "Draft", "suggested": "suggested", "hello": "Hello", "idea": "The idea", "film": "The film",
            "making": "Making it", "final": "A final word", "thanks": "Thank you", "credits": "Credits",
            "disclaimer": "The frames in this treatment are references for mood and approach only. They belong to their makers.",
            "by": "A film by", "for": "for", "s": "s", "min": "min", "to_come": "Still to come", "days": "shoot days",
            "prep": "prep days", "crew": "crew", "versions": "Versions", "kit": "Kit", "permits": "Permits", "risks": "Risks",
            "budget_v": {1: "a lean budget", 2: "a mid-size budget", 3: "a big budget", 4: "a premium budget"},
            "access_v": {"confirmed": "access confirmed", "pending": "access in talks", "none": "access not yet"}},
     "ar": {"draft": "مسودة", "suggested": "مقترح", "hello": "مرحباً", "idea": "الفكرة", "film": "الفيلم",
            "making": "صناعة الفيلم", "final": "كلمة أخيرة", "thanks": "شكراً", "credits": "المراجع",
            "disclaimer": "الصور في هذه المعالجة مراجع للإحساس والأسلوب فقط، وهي ملك أصحابها.",
            "by": "فيلم من إخراج", "for": "لـ", "s": "ث", "min": "د", "to_come": "ما زال قيد العمل", "days": "أيام تصوير",
            "prep": "أيام تحضير", "crew": "الفريق", "versions": "النسخ", "kit": "المعدات", "permits": "التصاريح", "risks": "المخاطر",
            "budget_v": {1: "ميزانية محدودة", 2: "ميزانية متوسطة", 3: "ميزانية كبيرة", 4: "ميزانية عالية جداً"},
            "access_v": {"confirmed": "الوصول مؤكد", "pending": "الوصول قيد التفاوض", "none": "الوصول ليس بعد"}}}
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
PROSE_GROUPS = ("camera", "wardrobe_art", "music_sound", "sound", "edit", "approach", "statement", "synopsis", "audience")
MAKING = ("production", "versions", "deliverables")


def detail_crop(b, k):
    """A closer crop of a frame already shown: a different part of it, enlarged, so a reused frame reads as a detail."""
    from PIL import Image
    im = Image.open(io.BytesIO(b)).convert("RGB")
    w, h = im.size
    cw, ch = int(w * 0.55), int(h * 0.55)
    spots = [(0.0, 0.5), (1.0, 0.4), (0.5, 1.0), (0.8, 0.0)]
    fx, fy = spots[(k - 1) % len(spots)]
    x0, y0 = int(fx * (w - cw)), int(fy * (h - ch))
    buf = io.BytesIO()
    im.crop((x0, y0, x0 + cw, y0 + ch)).save(buf, "JPEG", quality=88)
    return buf.getvalue()


def mmss(s):
    s = int(round(s or 0))
    return f"{s // 60:02d}:{s % 60:02d}"


def length_label(sec, l):
    if sec is None:
        return ""
    return f"{sec / 60:g} {l['min']}" if sec >= 120 else f"{sec:g}{l['s']}"


class Deck:
    def __init__(self, t, kit, base, final, cache):
        from pptx import Presentation
        from pptx.util import Emu
        self.t, self.kit, self.base, self.final, self.cache = t, kit, Path(base), final, Path(cache)
        self.lang = t.get("lang", "en")
        self.rtl = self.lang == "ar"
        self.fem = self.rtl and t.get("director_gender") == "f"
        self.l = {k: (v.replace("المخرج", "المخرجة") if self.fem and isinstance(v, str) else v) for k, v in L[self.lang].items()}
        th = kit["theme"]
        self.th = th
        self.disp = th["ar_display_font"] if self.rtl else th["display_font"]
        self.body = th["ar_body_font"] if self.rtl else th["body_font"]
        self.char_w = RD.avg_char_width(kit) * (0.9 if self.rtl else 1)
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Emu(12192000), Emu(6858000)
        self.blank = self.prs.slide_layouts[6]
        self.refs = {r["id"]: r for r in t.get("references", []) if self.image_bytes_of(r)}
        self.used = set()
        self.reuse = {}  # frame id → times reused as a detail crop
        self.logos = {k: RD.logo_png(v, cache) for k, v in (kit.get("logos") or {}).items()}
        self.page = 0
        self.side = 0  # alternate image left/right on split pages

    # ---------- primitives
    def rgb(self, h):
        from pptx.dml.color import RGBColor
        return RGBColor.from_string(h.lstrip("#").upper())

    def cm(self, v):
        from pptx.util import Emu
        return Emu(int(v * 360000))

    def n(self, text):
        return str(text).translate(AR_DIGITS) if self.rtl else str(text)

    def sec_title(self, d):
        t = d["title_ar"] if self.rtl else d["title"]
        return t.replace("المخرج", "المخرجة") if self.fem else t

    def x(self, x, w):
        return W - x - w if self.rtl else x

    def fit(self, lines, w, h, size, min_size, lh=1.35):
        while size > min_size:
            cpl = max(6, w / (size * 0.0353 * self.char_w))
            n = sum(max(1, math.ceil(len(s) / cpl)) for s in lines)
            if n * size * 0.0353 * lh + 0.3 * size * 0.0353 * len(lines) <= h:
                break
            size -= 1
        return size

    def text(self, s, x, y, w, h, t, size=15, bold=False, color=None, font=None, min_size=9, italic=False, align=None,
             lh=1.35, spacing=None, mirror=True):
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Pt
        lines = [ln for ln in (t if isinstance(t, list) else [t]) if ln]
        if not lines:
            return None
        size = self.fit(lines, w, h, size, min_size, lh)
        tb = s.shapes.add_textbox(self.cm(self.x(x, w) if mirror else x), self.cm(y), self.cm(w), self.cm(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.line_spacing = lh
            r = p.add_run()
            r.text = line
            r.font.size, r.font.bold, r.font.italic, r.font.name = Pt(size), bold, italic, font or self.body
            r.font.color.rgb = self.rgb(color or self.th["ink"])
            if spacing:
                r._r.get_or_add_rPr().set("spc", str(spacing))
            self.script_font(r, font or self.body, line)
            p.alignment = align or (PP_ALIGN.RIGHT if self.rtl else PP_ALIGN.LEFT)
            p.space_after = Pt(size * 0.55)
            if self.rtl:
                p._p.get_or_add_pPr().set("rtl", "1")
        return tb

    def script_font(self, r, font, text):
        from pptx.oxml.ns import qn
        rpr = r._r.get_or_add_rPr()
        ar = self.th["ar_display_font"] if font == self.disp and not self.rtl else (font if self.rtl else self.th["ar_body_font"])
        for old in rpr.findall(qn("a:cs")):
            rpr.remove(old)
        rpr.append(rpr.makeelement(qn("a:cs"), {"typeface": ar}))
        if self.rtl or T.is_arabic(text):
            rpr.set("lang", "ar-OM")

    def rect(self, s, x, y, w, h, fill, alpha=None, mirror=True):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.oxml.ns import qn
        shp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, self.cm(self.x(x, w) if mirror else x), self.cm(y), self.cm(w), self.cm(h))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        shp.line.fill.background()
        shp.shadow.inherit = False
        if alpha is not None:
            clr = shp.fill._xPr.find(qn("a:solidFill"))[0]
            clr.append(clr.makeelement(qn("a:alpha"), {"val": str(int(alpha * 100000))}))
        return shp

    def image_bytes_of(self, r):
        if not r.get("image"):
            return None
        p = Path(r["image"])
        p = p if p.is_absolute() else self.base / p
        return p.read_bytes() if p.exists() else None

    def frame(self, ids=(), for_=None, take=True):
        """The next frame for a page: the page's own references, then frames meant for this section, then any unused."""
        cand = [i for i in ids if i in self.refs and i not in self.used]
        if not cand and for_:
            cand = [i for i, r in self.refs.items() if i not in self.used and for_ in (r.get("for") or [])]
        if not cand:
            cand = [i for i in self.refs if i not in self.used]
        if not cand:  # out of fresh frames: a detail of one already shown (real decks crop in, they don't leave pages bare)
            pool = [i for i in self.refs if not i.startswith("_")]
            if not pool or not take:
                return None
            rid = min(pool, key=lambda i: (self.reuse.get(i, 0), pool.index(i)))
            self.reuse[rid] = self.reuse.get(rid, 0) + 1
            return f"{rid}#detail{self.reuse[rid]}"
        if take:
            self.used.add(cand[0])
        return cand[0]

    def picture(self, s, rid, x, y, w, h, mirror=True):
        base, _, detail = rid.partition("#detail")
        b = self.image_bytes_of(self.refs[base])
        if detail:
            b = detail_crop(b, int(detail))
        s.shapes.add_picture(io.BytesIO(RD.shaped(b, w, h, False, 0.0)), self.cm(self.x(x, w) if mirror else x), self.cm(y), self.cm(w), self.cm(h))

    def photo_path(self, p):
        if not p:
            return None
        q = Path(p) if Path(p).is_absolute() else self.base / p
        return q if q.exists() else None

    # ---------- page frame
    def page_(self, dark=False):
        s = self.prs.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = self.rgb(self.th["dark"] if dark else self.th["bg"])
        self.page += 1
        return s

    def label(self, s, x, y, w, text, dark=False, suggested=False, mirror=True):
        lab = text.upper() if not self.rtl else text
        if suggested and not self.final:
            lab += f"   ·   {self.l['suggested']}"
        col = (mix(self.th["on_dark"], self.th["dark"], 0.3) if dark else self.th["muted"])
        self.text(s, x, y, w, 0.5, lab, 9, True, AMBER if suggested and not self.final else col, spacing=None if self.rtl else 300, mirror=mirror)

    def folio(self, s, dark=False):
        col = mix(self.th["on_dark"], self.th["dark"], 0.45) if dark else mix(self.th["muted"], self.th["bg"], 0.25)
        txt = self.n(f"{self.page:02d}")
        if not self.final:
            txt = f"{self.l['draft']} {self.n(self.t.get('version', 1))}   {txt}"
        from pptx.enum.text import PP_ALIGN
        self.text(s, W - 9.2, H - 1.0, 8.0, 0.4, txt, 7, color=col, align=PP_ALIGN.LEFT if self.rtl else PP_ALIGN.RIGHT,
                  spacing=None if self.rtl else 200)
        if s is not None and self.notes_buffer:
            s.notes_slide.notes_text_frame.text = self.notes_buffer
            self.notes_buffer = ""

    notes_buffer = ""

    def notes(self, sec):
        bits = []
        if sec.get("answer_ids"):
            bits.append("From: " + ", ".join(sec["answer_ids"]))
        if sec.get("questions"):
            bits.append("Open: " + " | ".join(sec["questions"]))
        self.notes_buffer = "\n".join(bits)

    # ---------- layouts
    def split(self, label, heading, body, rid, suggested=False, sub=None, dark=False, items=None):
        """The workhorse: one frame full-height on one side, the words on the other. Without a frame: a typographic
        page (a narrow centred column, the first sentence set large in the display face)."""
        s = self.page_(dark)
        ink = self.th["on_dark"] if dark else self.th["ink"]
        head_ink = self.th["on_dark"] if dark else self.th["heading"]
        if rid:
            img_left = self.side % 2 == 0
            self.side += 1
            iw = W * 0.52
            ix = 0 if img_left else W - iw
            self.picture(s, rid, ix, 0, iw, H, mirror=False)
            tx, tw = (iw + 2.0, W - iw - 4.0) if img_left else (2.4, W - iw - 4.6)  # absolute: always opposite the frame
            y = 2.2
            self.label(s, tx, y, tw, label, dark, suggested, mirror=False)
            y += 1.0
            if heading:
                hs = self.fit([heading], tw, 3.6, 30, 18, 1.15)
                self.text(s, tx, y, tw, 3.6, heading, hs, False, head_ink, self.disp, lh=1.15, mirror=False)
                y += self.est(heading, tw, hs, 1.15) + 0.5
            if sub:
                self.text(s, tx, y, tw, 0.6, sub, 11, True, self.th["accent_text"], mirror=False)
                y += 0.9
            if items:
                self.entries(s, tx, y, tw, items, ink, head_ink, mirror=False)
            else:
                self.text(s, tx, y, tw, H - y - 2.0, body, 15, color=ink, min_size=9, mirror=False)
        else:
            tw = 17.5
            tx = (W - tw) / 2
            first, rest = (body[0], body[1:]) if body and not heading else (heading, body)
            fs = self.fit([first], tw, 4.2, 30, 18, 1.15) if first else 0
            hh = self.est(first, tw, fs, 1.15) if first else 0
            if items:
                rest_h = sum(self.est(p, tw, 13) + 2.0 for _, _, p in items)
            else:
                rest_h = sum(self.est(x, tw, 15) + 0.3 for x in rest)
            total = 1.2 + hh + 0.6 + min(rest_h, H - 6)
            y = max(2.2, (H - total) / 2)
            self.label(s, tx, y, tw, label, dark, suggested)
            y += 1.2
            if first:
                self.text(s, tx, y, tw, hh + 0.4, first, fs, False, head_ink, self.disp, lh=1.15)
                y += hh + 0.6
            if items:
                self.entries(s, tx, y, tw, items, ink, head_ink)
            elif rest:
                self.text(s, tx, y, tw, H - y - 1.8, rest, 15, color=ink, min_size=9)
        self.folio(s, dark)
        return s

    def est(self, t, w, size, lh=1.35):
        cpl = max(6, w / (size * 0.0353 * self.char_w))
        return max(1, math.ceil(len(t or "") / cpl)) * size * 0.0353 * lh

    def entries(self, s, x, y, w, items, ink, head_ink, mirror=True):
        """People or places: a small line above, the name in the display face, a short paragraph."""
        room = H - y - 1.8
        each = room / max(1, len(items))
        for kicker, name, para in items:
            if kicker:
                self.text(s, x, y, w, 0.5, kicker.upper() if not self.rtl else kicker, 8, True, self.th["muted"], spacing=None if self.rtl else 250, mirror=mirror)
                y += 0.55
            self.text(s, x, y, w, 1.0, name, 19, False, head_ink, self.disp, min_size=13, lh=1.1, mirror=mirror)
            y += 0.95
            ph = min(max(0.8, each - 1.6), self.est(para, w, 13) + 0.3)
            self.text(s, x, y, w, ph, para, 13, color=ink, min_size=8, mirror=mirror)
            y += ph + 0.55

    def cover(self):
        t, l = self.t, self.l
        s = self.page_(dark=True)
        rid = self.frame([t.get("cover")] if t.get("cover") else [], take=True)
        if rid:
            self.picture(s, rid, 0, 0, W, H, mirror=False)
            self.rect(s, 0, 0, W, H, self.th["dark"], alpha=0.38, mirror=False)
        title = t.get("title_ar") if self.rtl and t.get("title_ar") else t["title"]
        self.text(s, 2.4, H - 8.2, 22, 4.8, title, 54, False, self.th["on_dark"], self.disp, min_size=28, lh=1.05)
        who = " · ".join(x for x in ((t.get("brand") or t.get("client") or "").upper() if not self.rtl else (t.get("brand") or t.get("client")),
                                      f"{l['by']} {t['director']}".upper() if t.get("director") and not self.rtl else (f"{l['by']} {t['director']}" if t.get("director") else None)) if x)
        self.text(s, 2.4, H - 3.1, 26, 0.6, who, 10, True, self.th["on_dark"], spacing=None if self.rtl else 300)
        logo = self.logos.get("on_dark")
        if logo:
            from PIL import Image
            iw, ih = Image.open(logo).size
            hh = 1.1
            s.shapes.add_picture(str(logo), self.cm(self.x(W - 2.4 - hh * iw / ih, hh * iw / ih)), self.cm(H - 3.4), height=self.cm(hh))
        if not self.final:
            self.text(s, W - 10.4, 1.4, 8.0, 0.5, f"{l['draft']} {self.n(t.get('version', 1))}".upper() if not self.rtl else f"{l['draft']} {self.n(t.get('version', 1))}",
                      9, True, AMBER, spacing=None if self.rtl else 300)

    def hello(self, d, sec):
        body = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()]
        if self.t.get("director"):
            body.append(f"{'— ' if not self.rtl else ''}{self.t['director']}")
        photo = self.photo_path(self.t.get("director_photo"))
        if photo:
            self.refs["_director"] = {"id": "_director", "image": str(photo)}
            rid = "_director"
        else:
            rid = self.frame(sec.get("references", []), d["id"])
        self.notes(sec)
        self.split(self.sec_title(d) if sec.get("title") is None else sec["title"], None, body, rid, sec["status"] == "suggested")

    def statement(self, d, sec):
        s = self.page_(dark=True)
        rid = self.frame(sec.get("references", []), d["id"])
        if rid:
            self.picture(s, rid, 0, 0, W, H, mirror=False)
            self.rect(s, 0, 0, W, H, self.th["dark"], alpha=0.5, mirror=False)
        self.notes(sec)
        self.label(s, 3.0, 3.0, 20, self.sec_title(d), True, sec["status"] == "suggested")
        line = " ".join(p.strip() for p in (sec.get("text") or "").split("\n") if p.strip())
        self.text(s, 3.0, 4.6, 24, 10, line, 40, False, self.th["on_dark"], self.disp, min_size=22, lh=1.15)
        self.folio(s, True)

    def film(self, d, sec):
        beats = self.t.get("beats", [])
        if not beats:
            return self.prose(d, sec)
        timed = all("t_in" in b and "t_out" in b for b in beats)
        intro = (sec.get("text") or "").strip()
        title = self.sec_title(d)
        for k, b in enumerate(beats):
            passage = [x for x in ((b.get("picture") or b.get("text") or "").strip(), (b.get("sound") or "").strip()) if x]
            sub = (f"{mmss(b['t_in'])} – {mmss(b['t_out'])}" if timed else "") + (f"   {b['title']}" if b.get("title") else "")
            rid = b.get("image") if b.get("image") in self.refs else self.frame([], d["id"])
            if rid and "#" not in rid:
                self.used.add(rid)
            heading = intro if k == 0 and intro else None
            self.notes(sec if k == 0 else b)
            self.split(title, heading, passage, rid, b.get("status") == "suggested", sub=self.n(sub.strip()) or None)

    def prose(self, d, sec):
        body = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()] + [f"{b}" for b in sec.get("bullets", [])]
        rid = self.frame(sec.get("references", []), d["id"])
        self.notes(sec)
        self.split(sec.get("title") or self.sec_title(d), None, body, rid, sec["status"] == "suggested")

    def look(self, d, sec):
        s = self.page_()
        self.notes(sec)
        body = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()]
        ids = [i for i in sec.get("references", []) if i in self.refs and i not in self.used][:4]
        for i in ids:
            self.used.add(i)
        while len(ids) < 3:  # a mosaic needs three; details of earlier frames when the fresh ones run out
            nxt = self.frame([], d["id"])
            if not nxt or nxt in ids:
                break
            ids.append(nxt)
        tw = 11.0
        mx = W - (tw + 4.0) if not ids else tw + 4.0  # mosaic starts after the text column
        if ids:
            gw = W - mx
            g = 0.12
            if len(ids) == 1:
                cells = [(mx, 0, gw, H)]
            elif len(ids) == 2:
                cells = [(mx, 0, gw, H / 2 - g / 2), (mx, H / 2 + g / 2, gw, H / 2 - g / 2)]
            elif len(ids) == 3:
                cells = [(mx, 0, gw, H * 0.58 - g / 2), (mx, H * 0.58 + g / 2, gw / 2 - g / 2, H * 0.42 - g / 2),
                         (mx + gw / 2 + g / 2, H * 0.58 + g / 2, gw / 2 - g / 2, H * 0.42 - g / 2)]
            else:
                cells = [(mx + (k % 2) * (gw / 2 + g / 2), (k // 2) * (H / 2 + g / 2), gw / 2 - g / 2, H / 2 - g / 2) for k in range(4)]
            for rid, (cx, cy, cw, ch) in zip(ids, cells):
                self.picture(s, rid, (W - cx - cw) if self.rtl else cx, cy, cw, ch, mirror=False)
        tx = 2.2
        self.label(s, tx, 2.2, tw, self.sec_title(d), False, sec["status"] == "suggested")
        if body:
            first, rest = body[0], body[1:]
            self.text(s, tx, 3.2, tw, 4.4, first, 24, False, self.th["heading"], self.disp, min_size=15, lh=1.15)
            self.text(s, tx, 7.8, tw, H - 11.2, rest, 13, min_size=9)
        pal = self.t.get("palette", [])[:6]
        for k, hx in enumerate(pal):
            self.rect(s, tx + k * 1.0, H - 2.6, 0.8, 0.8, hx)
        self.folio(s)

    def people_or_places(self, d, sec, items, kind):
        with_img = [it for it in items if it.get("image") in self.refs]
        intro = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()]
        self.notes(sec)
        if with_img and len(items) <= 4:  # a page each: the face or the place, and who or what it is
            for k, it in enumerate(items):
                kicker, para = self.item_parts(it, kind)
                body = ([intro[0]] if k == 0 and intro else []) + [x for x in (kicker, para) if x]
                rid = it.get("image") if it.get("image") in self.refs else self.frame([], d["id"])
                if rid and "#" not in rid:
                    self.used.add(rid)
                self.split(self.sec_title(d), it["name"], body, rid, it.get("status") == "suggested" or sec["status"] == "suggested")
            return
        rid = self.frame(sec.get("references", []), d["id"])
        items_ = [(k, it["name"], p) for it in items for k, p in [self.item_parts(it, kind)]]
        self.split(self.sec_title(d), intro[0] if intro else None, [], rid, sec["status"] == "suggested", items=items_)

    def item_parts(self, it, kind):
        """(small line above the name, the paragraph under it)."""
        l = self.l
        if kind == "people":
            acc = l["access_v"].get(it.get("access")) if it.get("access") not in (None, "n/a") else None
            return it.get("role"), " ".join(x for x in (it.get("description"), it.get("casting"), acc and f"({acc})") if x)
        permit = it.get("permit") and (f"Permit: {it['permit']}" if not self.rtl else f"التصريح: {it['permit']}")
        return it.get("where"), " ".join(x for x in (it.get("description"), permit) if x)

    def listing(self, d, sec):
        """Brand moments, ethics: a short paragraph and plain lines (no chips), beside a frame."""
        body = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()] + sec.get("bullets", [])
        rid = self.frame(sec.get("references", []), d["id"])
        self.notes(sec)
        self.split(self.sec_title(d), None, body, rid, sec["status"] == "suggested")

    def making(self, secs, defs):
        """Production and versions in plain sentences, then the facts as a quiet list. No tiles, no tables."""
        t, l = self.t, self.l
        p = t.get("production", {})
        body = []
        for sid in MAKING:
            if sid in secs and secs[sid]["status"] != "gap":
                body += [x.strip() for x in (secs[sid].get("text") or "").split("\n") if x.strip()] + secs[sid].get("bullets", [])
        facts = []
        line = []
        if p.get("shoot_days") is not None:
            line.append(f"{self.n(f'{p['shoot_days']:g}')} {l['days']}")
        if p.get("prep_days") is not None:
            line.append(f"{self.n(f'{p['prep_days']:g}')} {l['prep']}")
        if p.get("crew"):
            line.append(f"{l['crew']} {self.n(p['crew'])}" if len(str(p["crew"])) <= 10 else str(p["crew"]))
        if p.get("budget_level"):
            line.append(l["budget_v"].get(p["budget_level"], ""))
        if line:
            facts.append(" · ".join(line))
        if p.get("schedule"):
            facts.append(p["schedule"])
        dv = t.get("deliverables", [])
        if dv:
            lengths = sorted({x["length_s"] for x in dv if x.get("length_s")}, reverse=True)
            fmts = list(dict.fromkeys(x["format"] for x in dv if x.get("format")))
            facts.append(f"{l['versions']}: " + " · ".join(self.n(length_label(x, l)) for x in lengths) + (f"  ({', '.join(fmts)})" if fmts else ""))
        for key, lab in (("kit", "kit"), ("permits", "permits"), ("risks", "risks")):
            if p.get(key):
                facts.append(f"{l[lab]}: " + "; ".join(p[key]))
        if not body and not facts:
            return
        rid = self.frame([], "production")
        self.notes(secs.get("production", {}))
        sugg = any(secs.get(x, {}).get("status") == "suggested" for x in MAKING)
        self.split(l["making"], body[0] if body else None, body[1:] + facts, rid, sugg)

    def gap(self, d, sec):
        if self.final:
            return
        qs = sec.get("questions") or [d["purpose"]]
        s = self.page_()
        self.label(s, 6.0, 2.2, W - 12, self.sec_title(d))
        self.text(s, 6.0, 3.4, W - 12, 1.2, self.l["to_come"], 26, False, mix(self.th["muted"], self.th["bg"], 0.2), self.disp, italic=True)
        self.text(s, 6.0, 5.2, W - 12, H - 8, qs, 15, color=self.th["muted"], italic=True)
        self.folio(s)

    def final_word(self):
        t, l = self.t, self.l
        words = [p.strip() for p in (t.get("final_word") or "").split("\n") if p.strip()]
        if words:
            photo = self.photo_path(t.get("director_photo"))
            rid = None
            if photo:
                self.refs["_director_end"] = {"id": "_director_end", "image": str(photo)}
                rid = "_director_end"
            sign = [x for x in (t.get("director"), t.get("production_company"), t.get("contact")) if x]
            self.split(l["final"], None, words + sign, rid)
        else:
            s = self.page_(dark=True)
            self.text(s, 3.0, 6.4, 24, 2.4, l["thanks"], 48, False, self.th["on_dark"], self.disp, min_size=28)
            self.text(s, 3.0, 9.6, 24, 2.6, [x for x in (t.get("director"), t.get("production_company"), t.get("contact")) if x] or [t["title"]],
                      13, color=self.th["on_dark"])
            self.folio(s, True)

    def credits(self):
        t, l = self.t, self.l
        ext = [r for r in t.get("references", []) if r.get("source", "director") != "director"]
        s = self.page_(dark=True)
        self.label(s, 3.0, 3.0, 20, l["credits"], True)
        lines = list(dict.fromkeys(" · ".join(str(v) for v in (r.get("title"), r.get("maker"), r.get("year")) if v) for r in ext))[:24]
        if lines:
            self.text(s, 3.0, 4.2, W - 6, H - 8.4, lines, 10, color=mix(self.th["on_dark"], self.th["dark"], 0.2), min_size=7, lh=1.2)
        self.text(s, 3.0, H - 3.4, W - 6, 0.8, l["disclaimer"], 9, color=mix(self.th["on_dark"], self.th["dark"], 0.35))
        self.folio(s, True)

    # ---------- the deck
    def build(self, path):
        t = self.t
        defs = {d["id"]: d for d in T.sections(t["kind"])}
        secs = {s["id"]: s for s in t["sections"]}
        self.cover()
        making_done = False
        for sec in t["sections"]:
            d = defs.get(sec["id"])
            if not d:
                continue
            if sec["status"] == "gap":
                self.gap(d, sec)
                continue
            sid, lay = sec["id"], d["layout"]
            if sid in MAKING:
                if not making_done:
                    self.making(secs, defs)
                    making_done = True
                continue
            if d.get("first_person"):
                self.hello(d, sec)
            elif lay == "statement":
                self.statement(d, sec)
            elif lay == "beats":
                self.film(d, sec)
            elif lay == "look":
                self.look(d, sec)
            elif lay == "people":
                self.people_or_places(d, sec, t.get("people", []), "people")
            elif lay == "places":
                self.people_or_places(d, sec, t.get("places", []), "places")
            elif lay == "list":
                self.listing(d, sec)
            elif lay == "refs":
                continue  # the frames run through the whole deck; credits close it
            else:
                self.prose(d, sec)
        self.final_word()
        if any(r.get("source", "director") != "director" for r in t.get("references", [])) or t.get("references"):
            self.credits()
        RD.set_link_colour(self.prs, self.th["accent_text"])
        self.prs.save(path)
        return path


def blockers(t, allow_suggested=False):
    """Why a --final deck can't be drawn yet."""
    defs = {d["id"]: d for d in T.sections(t["kind"])}
    out = [f"section {s['id']} is still a gap" for s in t["sections"] if s["status"] == "gap" and defs.get(s["id"], {}).get("required")]
    if not allow_suggested:
        out += [f"section {s['id']} is only suggested (the director hasn't kept it)" for s in t["sections"] if s["status"] == "suggested"]
        for key in ("beats", "people", "places"):
            one = {"beats": "beat", "people": "person", "places": "place"}[key]
            out += [f"{one} '{x.get('name') or x.get('id')}' is only suggested" for x in t.get(key, []) if x.get("status") == "suggested"]
        out += [f"version '{d['label']}' is only suggested" for d in t.get("deliverables", []) if d.get("status") == "suggested"]
    out += [f"must-have {m['id']} is still open: {m['text'][:60]}" for m in t.get("must_haves", []) if m["status"] == "open"]
    return out


def draft_notes(t, path):
    """What's open, kept out of the deck so the deck looks like the real thing."""
    import slop
    defs = {d["id"]: d for d in T.sections(t["kind"])}
    out = [f"# {t['title']} · draft {t.get('version', 1)} · notes", ""]
    gaps = [s for s in t["sections"] if s["status"] == "gap"]
    if gaps:
        out += ["## Still to come", ""] + [f"- **{defs.get(s['id'], {}).get('title', s['id'])}**: " + " / ".join(s.get("questions") or ["(no question yet)"]) for s in gaps] + [""]
    sug = [s for s in t["sections"] if s["status"] == "suggested"]
    sug_items = [f"{k}: {x.get('name') or x.get('id')}" for k in ("beats", "people", "places") for x in t.get(k, []) if x.get("status") == "suggested"]
    if sug or sug_items:
        out += ["## Suggested (keep, change or cut)", ""] + [f"- {defs.get(s['id'], {}).get('title', s['id'])}" for s in sug] + [f"- {x}" for x in sug_items] + [""]
    mh = t.get("must_haves", [])
    if mh:
        mark = {"addressed": "✓", "open": "○", "not_applicable": "–"}
        out += ["## The brief", ""] + [f"- {mark[m['status']]} {m['text']}" + (f" → {', '.join(m.get('addressed_in', []))}" if m.get("addressed_in") else "") for m in mh] + [""]
    flags = slop.treatment_findings(t)
    if flags:
        out += ["## Writing to fix (reads like a template)", ""] + [f"- {w}: " + "; ".join(f"{h} ({x})" for h, x in f) for w, f in flags.items()] + [""]
    Path(path).write_text("\n".join(out), encoding="utf-8")
    return path


def slug(s, kind="treatment"):
    out = re.sub(r"[^a-z0-9-]+", "-", (s or "").lower()).strip("-")[:60]
    return out if len(out) >= 3 else kind


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("treatment")
    ap.add_argument("--out")
    ap.add_argument("--design", help="design system folder (spec.json) or a DESIGN.md: the director's or production house's look")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--allow-suggested", action="store_true")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    tp = Path(a.treatment)
    tp = tp / "treatment.json" if tp.is_dir() else tp
    t = T.load(tp)
    import jsonschema
    jsonschema.validate(t, T.load(T.SKILL / "schemas" / "treatment.schema.json"))
    if a.final:
        why = blockers(t, a.allow_suggested)
        if why:
            print("Not ready for --final:")
            for w in why:
                print("  ·", w)
            sys.exit(1)
    out = Path(a.out) if a.out else tp.parent
    out.mkdir(parents=True, exist_ok=True)
    design = a.design or t.get("design")
    if design and not Path(design).is_absolute():
        design = str((tp.parent / design).resolve()) if (tp.parent / design).exists() else design
    kit = BK.load_kit(design or "zamakan", None)
    name = f"{slug(t['title'], t['kind'])}-treatment" + ("" if a.final else f"-draft-v{t.get('version', 1)}")
    pptx = out / f"{name}.pptx"
    deck = Deck(t, kit, tp.parent, a.final, out / "_cache")
    deck.build(pptx)
    pdf = None
    if not a.no_pdf:
        import build_outputs as BO
        pdf = BO.to_pdf(str(pptx), kit)
    n = len(__import__("pptx").Presentation(str(pptx)).slides)
    frames = sum(1 for r in t.get("references", []) if r.get("image"))
    print(f"OK: {n} pages, {frames} frames → {pptx}" + (f" + {Path(pdf).name}" if pdf else ("" if a.no_pdf else " (no PDF: LibreOffice missing)")))
    if frames < 6:
        print(f"  thin on frames ({frames}): real treatments carry most pages with images; add the director's frames or run the shot scout")
    if not a.final:
        notes = draft_notes(t, out / f"{name}-notes.md")
        why = blockers(t, a.allow_suggested)
        print(f"  draft notes → {notes}" + (f" ({len(why)} open item(s) before --final)" if why else ""))
    for m in kit.get("missing_assets", []):
        print(f"  note: the design system lists '{m}' as missing; it was not invented")


if __name__ == "__main__":
    main()
