#!/usr/bin/env python3
"""treatment.json → the director's treatment deck: a landscape, image-led PowerPoint (editable) and its PDF.

One layout per section type (see references/sections.json): a statement slide for the idea, text slides with frames
beside them, a timeline of beats (timed for commercials), look with the palette, people and places as cards, versions
as a table, production as tiles, a references grid, a closing slide. Dressed in a brand kit: the director's or
production house's design system (--design, or treatment.json "design"), else the neutral house style. Arabic decks are
set right to left with the layout mirrored.

Draft decks (the default) show what is still open: an amber "still to decide" panel for gaps, a "suggested" tag on the
skill's own ideas, a version tag, and a last slide with the brief's checklist. --final draws the clean pitch deck and
refuses while a required section is a gap or anything is still only suggested (pass --allow-suggested to keep them).
Speaker notes on each slide say which answers the words came from.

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

W, H, M = 33.867, 19.05, 1.6  # slide size and margin, cm
AMBER, AMBER_INK = "#FBE7B5", "#5A3B00"
L = {"en": {"draft": "Draft", "todo": "Still to decide", "suggested": "suggested", "checklist": "Brief checklist", "addressed": "answered in",
            "open": "open", "na": "not applicable", "thanks": "Thank you", "rights": "Reference frames © their owners · for this pitch only.",
            "director": "Director", "production": "Production", "days": "shoot days", "prep": "prep days", "budget": "budget",
            "crew": "crew", "kit": "Kit", "permits": "Permits", "risks": "Risks", "schedule": "Schedule", "version": "Version",
            "length": "Length", "format": "Format", "how": "How it keeps the idea", "access": "access", "permit": "Permit",
            "contact": "Contact", "from": "From the director's answers", "s": "s", "min": "min", "no_image": "frame to come"},
     "ar": {"draft": "مسودة", "todo": "ما زال للقرار", "suggested": "مقترح", "checklist": "قائمة الموجز", "addressed": "في",
            "open": "مفتوح", "na": "لا ينطبق", "thanks": "شكراً", "rights": "الصور المرجعية © أصحابها · لهذا العرض فقط.",
            "director": "المخرج", "production": "الإنتاج", "days": "أيام تصوير", "prep": "أيام تحضير", "budget": "الميزانية",
            "crew": "الفريق", "kit": "المعدات", "permits": "التصاريح", "risks": "المخاطر", "schedule": "الجدول", "version": "النسخة",
            "length": "المدة", "format": "المقاس", "how": "كيف تحافظ على الفكرة", "access": "الوصول", "permit": "تصريح",
            "contact": "للتواصل", "from": "من إجابات المخرج", "s": "ث", "min": "د", "no_image": "صورة لاحقاً"}}


def mmss(s):
    s = int(round(s or 0))
    return f"{s // 60:02d}:{s % 60:02d}"


class Deck:
    def __init__(self, t, kit, base, final, cache):
        from pptx import Presentation
        from pptx.util import Emu
        self.t, self.kit, self.base, self.final, self.cache = t, kit, Path(base), final, Path(cache)
        self.lang = t.get("lang", "en")
        self.rtl = self.lang == "ar"
        self.l = L[self.lang]
        th = kit["theme"]
        self.th = th
        self.disp = th["ar_display_font"] if self.rtl else th["display_font"]
        self.body = th["ar_body_font"] if self.rtl else th["body_font"]
        self.radius = 0.0 if kit.get("radius") in ("0px", "0") else 0.03
        self.char_w = RD.avg_char_width(kit) * (0.9 if self.rtl else 1)
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Emu(12192000), Emu(6858000)
        self.blank = self.prs.slide_layouts[6]
        self.refs = {r["id"]: r for r in t.get("references", [])}
        self.logos = {k: RD.logo_png(v, cache) for k, v in (kit.get("logos") or {}).items()}
        self.page = 0

    # ---------- primitives
    def rgb(self, h):
        from pptx.dml.color import RGBColor
        return RGBColor.from_string(h.lstrip("#").upper())

    def cm(self, v):
        from pptx.util import Emu
        return Emu(int(v * 360000))

    def x(self, x, w):
        """Mirror a box for right-to-left decks."""
        return W - x - w if self.rtl else x

    def fit(self, lines, w, h, size, min_size, lh=1.3):
        while size > min_size:
            cpl = max(6, w / (size * 0.0353 * self.char_w))
            n = sum(max(1, math.ceil(len(s) / cpl)) for s in lines)
            if n * size * 0.0353 * lh <= h:
                break
            size -= 1
        return size

    def text(self, s, x, y, w, h, t, size=16, bold=False, color=None, font=None, min_size=9, italic=False, align=None, anchor=None, lh=1.3):
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Pt
        lines = [ln for ln in (t if isinstance(t, list) else [t]) if ln is not None]
        if not lines:
            return None
        size = self.fit(lines, w, h, size, min_size, lh)
        tb = s.shapes.add_textbox(self.cm(self.x(x, w)), self.cm(y), self.cm(w), self.cm(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        if anchor:
            tf.vertical_anchor = anchor
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            r = p.add_run()
            r.text = line
            r.font.size, r.font.bold, r.font.italic, r.font.name = Pt(size), bold, italic, font or self.body
            r.font.color.rgb = self.rgb(color or self.th["ink"])
            self.script_font(r, font or self.body, line)
            p.alignment = align or (PP_ALIGN.RIGHT if self.rtl else PP_ALIGN.LEFT)
            p.space_after = Pt(size * 0.35)
            if self.rtl:
                p._pPr.set("rtl", "1") if p._pPr is not None else p._p.get_or_add_pPr().set("rtl", "1")
        return tb

    def script_font(self, r, font, text):
        """Arabic is drawn with the 'complex script' font slot, not the Latin one: set both, or viewers fall back to a
        generic face (and Arabic in an English deck gets the kit's Arabic font)."""
        from pptx.oxml.ns import qn
        rpr = r._r.get_or_add_rPr()
        ar = self.th["ar_display_font"] if font == self.disp and not self.rtl else (font if self.rtl else self.th["ar_body_font"])
        for old in rpr.findall(qn("a:cs")):
            rpr.remove(old)
        rpr.append(rpr.makeelement(qn("a:cs"), {"typeface": ar}))
        if self.rtl or T.is_arabic(text):
            rpr.set("lang", "ar-OM")

    def rect(self, s, x, y, w, h, fill, rounded=True, line=None):
        from pptx.enum.shapes import MSO_SHAPE
        shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded and self.radius else MSO_SHAPE.RECTANGLE,
                                 self.cm(self.x(x, w)), self.cm(y), self.cm(w), self.cm(h))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        if line:
            shp.line.color.rgb = self.rgb(line)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        if rounded and self.radius:
            shp.adjustments[0] = 0.08 if min(w, h) < 4 else 0.04
        return shp

    def image_bytes(self, ref_id):
        r = self.refs.get(ref_id)
        if not r or not r.get("image"):
            return None
        p = Path(r["image"])
        p = p if p.is_absolute() else self.base / p
        return p.read_bytes() if p.exists() else None

    def picture(self, s, ref_id, x, y, w, h, caption=True):
        b = self.image_bytes(ref_id)
        r = self.refs.get(ref_id, {})
        if b:
            s.shapes.add_picture(io.BytesIO(RD.shaped(b, w, h, False, self.radius)), self.cm(self.x(x, w)), self.cm(y), self.cm(w), self.cm(h))
        else:
            self.rect(s, x, y, w, h, self.th["chip"])
            self.text(s, x + 0.4, y + h / 2 - 0.5, w - 0.8, 1.0, [r.get("title") or self.l["no_image"]], 11, color=self.th["muted"])
        if caption and r:
            cap = " · ".join(str(v) for v in (r.get("title"), r.get("maker"), r.get("year")) if v)
            self.text(s, x, y + h + 0.15, w, 0.5, cap, 8, color=self.th["muted"], min_size=7)

    def slide(self, eyebrow=None, title=None, dark=False, status=None, notes=None):
        s = self.prs.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = self.rgb(self.th["dark"] if dark else self.th["bg"])
        self.page += 1
        ink = self.th["on_dark"] if dark else self.th["heading"]
        muted = mix(self.th["on_dark"], self.th["dark"], 0.35) if dark else self.th["muted"]
        if eyebrow:
            self.text(s, M, 1.0, 18, 0.6, eyebrow.upper() if not self.rtl else eyebrow, 10, True, self.th["accent_text"] if not dark else muted)
        if title:
            self.text(s, M, 1.65, W - 2 * M - 5, 1.6, title, 28, False, ink, self.disp, min_size=18)
        foot = f"{self.page:02d}   {self.t['title']}"
        if not self.final:
            foot += f"   ·   {self.l['draft']} v{self.t.get('version', 1)}"
        self.text(s, M, H - 1.0, 18, 0.5, foot, 8, color=muted)
        mark = self.logos.get("mark_dark" if dark else "mark_light") or self.logos.get("on_dark" if dark else "on_light")
        if mark:
            from PIL import Image
            iw, ih = Image.open(mark).size
            hh = 0.7
            s.shapes.add_picture(str(mark), self.cm(self.x(W - M - hh * iw / ih, hh * iw / ih)), self.cm(H - 1.15), height=self.cm(hh))
        if status == "suggested" and not self.final:
            self.tag(s, self.l["suggested"])
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        return s

    def tag(self, s, label):
        self.rect(s, W - M - 3.2, 1.0, 3.2, 0.75, AMBER)
        self.text(s, W - M - 3.0, 1.12, 2.8, 0.55, label, 10, True, AMBER_INK)

    def todo(self, s, questions, x, y, w, h):
        """The amber panel: what is still to decide (drafts only)."""
        lines = [f"•  {q}" for q in (questions or [])]
        hh = min(h, 2.6 + sum(self.est_h(q, w - 1.6, 20) + 0.25 for q in lines))
        self.rect(s, x, y, w, hh, AMBER)
        self.text(s, x + 0.8, y + 0.6, w - 1.6, 0.9, self.l["todo"], 14, True, AMBER_INK)
        self.text(s, x + 0.8, y + 1.7, w - 1.6, hh - 2.2, lines, 20, color=AMBER_INK, min_size=11)

    # ---------- section layouts
    def notes_for(self, sec):
        bits = []
        if sec.get("answer_ids"):
            bits.append(f"{self.l['from']}: {', '.join(sec['answer_ids'])}")
        if sec.get("questions"):
            bits.append("Open: " + " | ".join(sec["questions"]))
        return "\n".join(bits) or None

    def body_lines(self, sec):
        out = [p.strip() for p in (sec.get("text") or "").split("\n") if p.strip()]
        out += [f"•  {b}" for b in sec.get("bullets", [])]
        return out

    def section(self, d, sec):
        title = sec.get("title") or (d["title_ar"] if self.rtl else d["title"])
        if sec["status"] == "gap":
            if self.final:
                return
            s = self.slide(eyebrow=title, title=title, notes=self.notes_for(sec))
            self.todo(s, sec.get("questions") or [d["purpose"]], M, 4.2, W - 2 * M, H - 6.2)
            return
        getattr(self, "lay_" + d["layout"])(d, sec, title)

    def side_images(self, s, sec, x, y, w, h, n=2):
        ids = [i for i in sec.get("references", []) if i in self.refs][:n]
        if not ids:
            return False
        gap = 0.5
        each = (h - gap * (len(ids) - 1) - 0.6 * len(ids)) / len(ids)
        for k, rid in enumerate(ids):
            self.picture(s, rid, x, y + k * (each + gap + 0.6), w, each)
        return True

    def lay_statement(self, d, sec, title):
        s = self.slide(eyebrow=title, dark=True, status=sec["status"], notes=self.notes_for(sec))
        ids = [i for i in sec.get("references", []) if i in self.refs]
        tw = W - 2 * M if not ids else 17.5
        self.text(s, M, 4.0, tw, 10.5, self.body_lines(sec) or [""], 40, False, self.th["on_dark"], self.disp, min_size=22, lh=1.2)
        if ids:
            self.picture(s, ids[0], M + tw + 1.0, 2.2, W - 2 * M - tw - 1.0, H - 5.2, caption=False)

    def est_h(self, t, w, size, lh=1.3):
        cpl = max(6, w / (size * 0.0353 * self.char_w))
        return max(1, math.ceil(len(t) / cpl)) * size * 0.0353 * lh

    def lay_text(self, d, sec, title):
        if sec.get("bullets") and not sec.get("text"):
            return self.lay_list(d, sec, title)
        s = self.slide(eyebrow=self.t.get("brand") or "", title=title, status=sec["status"], notes=self.notes_for(sec))
        body = self.body_lines(sec)
        has = any(i in self.refs for i in sec.get("references", []))
        if has:
            tw = 18.0
            self.text(s, M, 4.1, tw, H - 6.0, body, 20, min_size=10)
            self.side_images(s, sec, M + tw + 1.0, 4.1, W - 2 * M - tw - 1.0, H - 6.0)
            return
        if len(body) >= 2 or (body and T.words(body[0]) > 45):  # a pull-quote on one side, the rest on the other
            first = re.split(r"(?<=[.!?؟])\s+", body[0], maxsplit=1)
            quote, rest = first[0], ([first[1]] if len(first) > 1 else []) + body[1:]
            qsize = self.fit([quote], 11.5, 9.0, 30, 16, 1.2)
            self.rect(s, M, 4.1, 0.18, min(9.0, self.est_h(quote, 11.5, qsize, 1.2)), self.th["accent"], rounded=False)
            self.text(s, M + 0.8, 4.0, 11.5, 9.0, quote, 30, False, self.th["heading"], self.disp, min_size=16, lh=1.2)
            self.text(s, M + 13.5, 4.1, W - 2 * M - 13.5, H - 6.0, rest, 20, min_size=10)
        else:
            self.text(s, M, 4.1, W - 2 * M - 6, H - 6.0, body, 26, min_size=12)

    def lay_beats(self, d, sec, title):
        beats = self.t.get("beats", [])
        if not beats:
            return self.lay_text(d, sec, title)
        timed = d.get("timed") and all("t_in" in b and "t_out" in b for b in beats)
        n_pages = math.ceil(len(beats) / 5)
        per = math.ceil(len(beats) / n_pages)  # balanced: 5 beats → one slide, 6 → 3 + 3
        pages = [beats[i:i + per] for i in range(0, len(beats), per)]
        total = self.t.get("duration_s") or (beats[-1].get("t_out") if timed else None)
        any_img = any(b.get("image") in self.refs for b in beats)
        for pi, group in enumerate(pages):
            s = self.slide(eyebrow=title, title=(sec.get("text") or "").split("\n")[0][:140] if pi == 0 and sec.get("text") else None,
                           status=sec["status"], notes=self.notes_for(sec))
            top = 4.0 if pi == 0 and sec.get("text") else 2.4
            if timed and total:  # a proportional timeline across the top
                bx, bw = M, W - 2 * M
                for b in beats:
                    on = b in group
                    x0 = bx + bw * b["t_in"] / total
                    ww = max(0.15, bw * (b["t_out"] - b["t_in"]) / total - 0.08)
                    self.rect(s, x0 if not self.rtl else bx + bw - (x0 - bx) - ww, top, ww, 0.35,
                              self.th["accent"] if on else self.th["line"], rounded=False)
                top += 0.9
            gap = 0.5
            cw = (W - 2 * M - (per - 1) * gap) / per
            for k, b in enumerate(group):
                x = M + k * (cw + gap)
                y = top
                n = pi * per + k + 1
                if any_img:  # every beat gets the same frame box, picture or not, so the row lines up
                    fh = cw * 9 / 16
                    if b.get("image") in self.refs:
                        self.picture(s, b["image"], x, y, cw, fh, caption=False)
                    else:
                        self.rect(s, x, y, cw, fh, self.th["chip"])
                        self.text(s, x, y + fh / 2 - 0.9, cw, 1.8, f"{n:02d}", 30, False, self.th["muted"], self.disp, align=__import__("pptx").enum.text.PP_ALIGN.CENTER)
                    y += fh + 0.35
                label = f"{mmss(b['t_in'])}–{mmss(b['t_out'])}" if timed else (b.get("title") or f"{n:02d}")
                self.text(s, x, y, cw, 0.6, label, 12, True, self.th["accent_text"])
                if b.get("status") == "suggested" and not self.final:
                    self.rect(s, x + cw - 0.35, y + 0.05, 0.3, 0.3, AMBER_INK if False else "#E0A526", rounded=False)
                room = H - y - 2.0
                pic = b.get("picture") or b.get("text") or ""
                snd = (("♪  " if not self.rtl else "") + b["sound"]) if b.get("sound") else ""
                size = self.fit([pic], cw, room * 0.72, 15, 9)
                ph = min(room * 0.72, self.est_h(pic, cw, size) + 0.2)
                self.text(s, x, y + 0.75, cw, ph, pic, size, min_size=9)
                if snd:
                    self.text(s, x, y + 0.85 + ph, cw, room - ph - 0.3, snd, 12, italic=True, color=self.th["muted"], min_size=8)

    def lay_look(self, d, sec, title):
        s = self.slide(eyebrow=title, title=(sec.get("text") or "").split("\n")[0][:110] or title, status=sec["status"], notes=self.notes_for(sec))
        pal = self.t.get("palette", [])[:6]
        lines = self.body_lines(sec)[1:] if sec.get("text") else self.body_lines(sec)
        self.text(s, M, 4.2, 11.5, 8.5, lines, 15, min_size=9)
        for k, hx in enumerate(pal):
            self.rect(s, M + k * 1.9, H - 4.0, 1.6, 1.6, hx, line=self.th["line"])
            self.text(s, M + k * 1.9, H - 2.3, 1.8, 0.4, hx.upper(), 7, color=self.th["muted"], min_size=6)
        ids = [i for i in sec.get("references", []) if i in self.refs][:4]
        gx, gw = M + 12.5, W - 2 * M - 12.5
        if ids:
            cols = 2 if len(ids) > 1 else 1
            rows = math.ceil(len(ids) / cols)
            cw = (gw - (cols - 1) * 0.5) / cols
            ch = min(cw * 9 / 16, (H - 6.2 - (rows - 1) * 0.9) / rows)
            for k, rid in enumerate(ids):
                self.picture(s, rid, gx + (k % cols) * (cw + 0.5), 4.2 + (k // cols) * (ch + 0.9), cw, ch)

    def cards(self, d, sec, title, items, fields):
        per = min(4, max(1, len(items))) if len(items) <= 4 else (3 if len(items) % 3 == 0 else 4)
        for pi in range(0, max(1, len(items)), per):
            group = items[pi:pi + per]
            s = self.slide(eyebrow=title, title=title if pi == 0 else None, status=sec["status"], notes=self.notes_for(sec))
            top = 4.0 if pi == 0 else 2.4
            if pi == 0 and sec.get("text"):
                self.text(s, M, top, W - 2 * M, 1.6, self.body_lines(sec)[:2], 18, color=self.th["muted"], min_size=11)
                top += 2.0
            if not group:
                continue
            gap = 0.6
            cw = (W - 2 * M - (per - 1) * gap) / per
            imgs = any(it.get("image") in self.refs for it in group)
            for k, it in enumerate(group):
                x = M + k * (cw + gap)
                y = top
                lines = [v for v in (fn(it) for fn in fields) if v]
                ih = cw * 0.56 if imgs else 0
                text_h = min(H - top - ih - 3.0, 0.6 + sum(self.est_h(v, cw - 1.0, 15) + 0.2 for v in lines))
                self.rect(s, x, y, cw, ih + 1.5 + text_h, self.th["panel"], line=self.th["line"])
                if imgs:
                    if it.get("image") in self.refs:
                        self.picture(s, it["image"], x, y, cw, ih, caption=False)
                    else:
                        self.rect(s, x, y, cw, ih, self.th["chip"])
                    y += ih
                self.text(s, x + 0.5, y + 0.4, cw - 1.0, 1.0, it["name"], 18, False, self.th["heading"], self.disp, min_size=12)
                self.text(s, x + 0.5, y + 1.45, cw - 1.0, text_h, lines, 15, min_size=9)
                if it.get("status") == "suggested" and not self.final:
                    self.rect(s, x, y - (ih if imgs else 0), cw, 0.2, "#E0A526", rounded=False)

    def lay_people(self, d, sec, title):
        l = self.l
        self.cards(d, sec, title, self.t.get("people", []), [
            lambda p: p.get("role"), lambda p: p.get("description"), lambda p: p.get("casting"),
            lambda p: f"{l['access']}: {p['access']}" if p.get("access") not in (None, "n/a") else None])

    def lay_places(self, d, sec, title):
        l = self.l
        self.cards(d, sec, title, self.t.get("places", []), [
            lambda p: p.get("where"), lambda p: p.get("description"), lambda p: f"{l['permit']}: {p['permit']}" if p.get("permit") else None])

    def lay_versions(self, d, sec, title):
        s = self.slide(eyebrow=title, title=title, status=sec["status"], notes=self.notes_for(sec))
        rows = self.t.get("deliverables", [])
        top = 4.0
        if sec.get("text"):
            self.text(s, M, top, W - 2 * M, 2.0, self.body_lines(sec), 14, min_size=10)
            top += 2.3
        if not rows:
            return
        from pptx.util import Pt
        n = min(len(rows), 12)
        tbl = s.shapes.add_table(n + 1, 4, self.cm(M), self.cm(top), self.cm(W - 2 * M), self.cm(min(H - top - 1.8, 0.85 * (n + 1)))).table
        widths = [7.0, 3.0, 3.0, W - 2 * M - 13.0]
        heads = [self.l["version"], self.l["length"], self.l["format"], self.l["how"]]
        cols = list(range(4))[::-1] if self.rtl else list(range(4))
        for ci, col in enumerate(cols):
            tbl.columns[ci].width = self.cm(widths[col])
        for ri, row in enumerate([None] + rows[:n]):
            vals = heads if row is None else [row.get("label", ""), f"{row['length_s']:g}{self.l['s']}" if row.get("length_s") else "", row.get("format", ""), row.get("note", "")]
            for ci, col in enumerate(cols):
                c = tbl.cell(ri, ci)
                c.text = vals[col]
                c.fill.solid()
                c.fill.fore_color.rgb = self.rgb(self.th["dark"] if row is None else (self.th["panel"] if ri % 2 else self.th["bg"]))
                for p in c.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size, r.font.name, r.font.bold = Pt(11 if row is None else 10), self.body, row is None
                        r.font.color.rgb = self.rgb(self.th["on_dark"] if row is None else self.th["ink"])

    def lay_list(self, d, sec, title):
        from pptx.enum.text import PP_ALIGN
        s = self.slide(eyebrow=title, title=title, status=sec["status"], notes=self.notes_for(sec))
        items = sec.get("bullets", [])
        top = 4.0
        if sec.get("text"):
            self.text(s, M, top, W - 2 * M, 1.8, [sec["text"]], 18, min_size=11)
            top += 2.1
        if not items:
            return
        cols = 2 if len(items) > 4 else 1
        per_col = math.ceil(len(items) / cols)
        cw = (W - 2 * M - 1.0 * (cols - 1)) / cols
        rh = min(2.4, (H - top - 1.8) / per_col)
        for k, it in enumerate(items):
            c, r = divmod(k, per_col)
            x, y = M + c * (cw + 1.0), top + r * rh
            self.rect(s, x, y + 0.1, 0.9, 0.9, self.th["accent"])
            self.text(s, x, y + 0.27, 0.9, 0.6, str(k + 1), 13, True, self.th["on_accent"], align=PP_ALIGN.CENTER)
            self.text(s, x + 1.4, y + 0.12, cw - 1.4, rh - 0.3, it, 17, min_size=10)

    def lay_production(self, d, sec, title):
        s = self.slide(eyebrow=title, title=title, status=sec["status"], notes=self.notes_for(sec))
        p = self.t.get("production", {})
        l = self.l
        tiles = [(f"{p['shoot_days']:g}", l["days"]) if p.get("shoot_days") is not None else None,
                 (f"{p['prep_days']:g}", l["prep"]) if p.get("prep_days") is not None else None,
                 ("$" * p["budget_level"], l["budget"]) if p.get("budget_level") else None,
                 (p["crew"], l["crew"]) if p.get("crew") else None]
        tiles = [x for x in tiles if x]
        tw = (W - 2 * M - 0.6 * 3) / 4
        for k, (big, small) in enumerate(tiles):
            x = M + k * (tw + 0.6)
            self.rect(s, x, 4.0, tw, 2.8, self.th["panel"], line=self.th["line"])
            self.text(s, x + 0.5, 4.3, tw - 1.0, 1.4, big, 30, False, self.th["heading"], self.disp, min_size=14)
            self.text(s, x + 0.5, 5.85, tw - 1.0, 0.6, small, 10, color=self.th["muted"])
        groups = [(l["kit"], p.get("kit")), (l["permits"], p.get("permits")), (l["risks"], p.get("risks")),
                  (l["schedule"], [p["schedule"]] if p.get("schedule") else None)]
        groups = [g for g in groups if g[1]]
        body = self.body_lines(sec)
        y0 = 7.6
        if body:
            self.text(s, M, y0, W - 2 * M, 1.6, body, 13, min_size=9)
            y0 += 1.9
        gw = (W - 2 * M - 0.8 * (max(1, len(groups)) - 1)) / max(1, len(groups))
        for k, (label, items) in enumerate(groups):
            self.text(s, M + k * (gw + 0.8), y0, gw, 0.6, label, 11, True, self.th["accent_text"])
            self.text(s, M + k * (gw + 0.8), y0 + 0.7, gw, H - y0 - 2.4, [f"•  {i}" for i in items], 11, min_size=8)

    def lay_refs(self, d, sec, title):
        refs = [r for r in self.t.get("references", []) if r.get("image") or r.get("url")]
        per = 6
        for pi in range(0, max(1, len(refs)), per):
            group = refs[pi:pi + per]
            s = self.slide(eyebrow=title, title=title if pi == 0 else None, status=sec["status"], notes=self.notes_for(sec))
            top = 3.8 if pi == 0 else 2.4
            cw = (W - 2 * M - 2 * 0.6) / 3
            ch = min(cw * 9 / 16, (H - top - 2.0 - 2 * 1.3) / 2)
            for k, r in enumerate(group):
                x = M + (k % 3) * (cw + 0.6)
                y = top + (k // 3) * (ch + 1.3)
                self.picture(s, r["id"], x, y, cw, ch, caption=False)
                cap = " · ".join(str(v) for v in (r.get("title"), r.get("maker"), r.get("year")) if v)
                self.text(s, x, y + ch + 0.12, cw, 0.45, cap, 9, True, min_size=7)
                if r.get("note"):
                    self.text(s, x, y + ch + 0.55, cw, 0.5, r["note"], 8, color=self.th["muted"], min_size=7)

    # ---------- cover, checklist, close
    def cover(self):
        t, l = self.t, self.l
        s = self.slide(dark=True)
        ids = [t["cover"]] if t.get("cover") in self.refs else [r["id"] for r in t.get("references", []) if r.get("image")]
        if ids and self.image_bytes(ids[0]):
            self.picture(s, ids[0], W * 0.45, 0, W * 0.55, H, caption=False)
        kind = T.kind_name(t["kind"], self.lang)
        length = f"{t['duration_s']:g}{l['s']}" if t.get("duration_s") else (f"{t['runtime_min']:g} {l['min']}" if t.get("runtime_min") else "")
        self.text(s, M, 2.0, 13.5, 0.7, " · ".join(x for x in (t.get("brand") or t.get("client"), kind, length) if x), 12, True,
                  mix(self.th["on_dark"], self.th["dark"], 0.25))
        self.text(s, M, 3.0, 13.5, 8.5, t.get("title_ar") if self.rtl and t.get("title_ar") else t["title"], 44, False, self.th["on_dark"], self.disp, min_size=24, lh=1.15)
        who = [f"{l['director']}: {t['director']}" if t.get("director") else None,
               f"{l['production']}: {t['production_company']}" if t.get("production_company") else None]
        self.text(s, M, 12.3, 13.5, 1.6, [w for w in who if w], 13, color=self.th["on_dark"])
        logo = self.logos.get("on_dark")
        if logo:
            from PIL import Image
            iw, ih = Image.open(logo).size
            hh = 1.4
            s.shapes.add_picture(str(logo), self.cm(self.x(M, hh * iw / ih)), self.cm(H - 3.4), height=self.cm(hh))
        if not self.final:
            self.tag(s, f"{l['draft']} v{t.get('version', 1)}")

    def checklist(self):
        mh = self.t.get("must_haves", [])
        if not mh or self.final:
            return
        l = self.l
        s = self.slide(eyebrow=l["checklist"], title=l["checklist"])
        rows = []
        for m in mh[:14]:
            mark = "✓" if m["status"] == "addressed" else ("–" if m["status"] == "not_applicable" else "○")
            where = f"  ({l['addressed']} {', '.join(m.get('addressed_in', []))})" if m.get("addressed_in") else (f"  ({l['open']})" if m["status"] == "open" else "")
            rows.append(f"{mark}  {m['text']}{where}")
        self.text(s, M, 4.0, W - 2 * M, H - 5.8, rows, 13, min_size=8)

    def close(self):
        t, l = self.t, self.l
        s = self.slide(dark=True)
        self.text(s, M, 6.0, W - 2 * M, 2.6, l["thanks"], 48, False, self.th["on_dark"], self.disp, min_size=28)
        lines = [t.get("director"), t.get("production_company"), t.get("contact")]
        self.text(s, M, 9.4, W - 2 * M, 2.4, [x for x in lines if x], 14, color=self.th["on_dark"])
        if t.get("references"):
            self.text(s, M, H - 2.6, W - 2 * M, 0.6, l["rights"], 9, color=mix(self.th["on_dark"], self.th["dark"], 0.35))

    def build(self, path):
        defs = {d["id"]: d for d in T.sections(self.t["kind"])}
        self.cover()
        for sec in self.t["sections"]:
            d = defs.get(sec["id"])
            if d:
                self.section(d, sec)
        self.checklist()
        self.close()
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


def slug(s):
    return re.sub(r"[^\w\u0600-\u06FF-]+", "-", s or "treatment").strip("-").lower()[:60] or "treatment"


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
    name = f"{slug(t['title'])}-treatment" + ("" if a.final else f"-draft-v{t.get('version', 1)}")
    pptx = out / f"{name}.pptx"
    Deck(t, kit, tp.parent, a.final, out / "_cache").build(pptx)
    pdf = None
    if not a.no_pdf:
        import build_outputs as BO
        pdf = BO.to_pdf(str(pptx), kit)
    n = len(__import__("pptx").Presentation(str(pptx)).slides)
    print(f"OK: {n} slides → {pptx}" + (f" + {Path(pdf).name}" if pdf else ("" if a.no_pdf else " (no PDF: LibreOffice missing)")))
    if not a.final:
        why = blockers(t, a.allow_suggested)
        if why:
            print(f"  draft: {len(why)} open item(s) before --final (see the amber panels and the checklist slide)")
    for m in kit.get("missing_assets", []):
        print(f"  note: the design system lists '{m}' as missing; it was not invented")


if __name__ == "__main__":
    main()
