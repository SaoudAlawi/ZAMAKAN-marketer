#!/usr/bin/env python3
"""Build a Milanote pre-production board from a skill's output in one command, through the self-hosted Milanote MCP
server's own Python API (`milanote_api_mcp.call`, the route its README gives for scripts). Claude asks, shows, waits
for a yes; this script does the many small calls (about three per card), so none of them cost tokens.

  python milanote_build.py <story_map.json | references.json | shots.json | script.json | plan.json | milanote-plan.json>
                           --job DIR [--title "Board"] [--parent BOARD_ID] [--template BOARD_ID] [--yes]

Without --yes it only looks: reads how many cards the account has left (free plan: 100), makes the richest plan
that fits (milanote_plan.fit) and prints the summary to show the user. Nothing changes in Milanote.
With --yes it builds, writing DIR/milanote-sent.json after every step: run it again after a dropped connection,
or after the skill's output grew, and it adds only what is not on the board yet (same board, nothing doubled).

  --template BOARD_ID   the user's own pre-production template: it is duplicated and the plan's columns go into
                        the template's columns with the same title (placed on the canvas already); the rest are added.
  --room N              pretend N cards are left (tests; or to keep some room free)

Order: columns in reverse (each new one stacks on top of the Unsorted panel), then each column's cards in reverse
(each moved card goes to the top of its column), so the board reads in the plan's order. Retries a call that timed
out; before retrying an add it checks the board, so a card that did arrive is never added twice.
Prints the board link, the by-hand list and a check that every card sits in its column (DIR/milanote-report.json).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import milanote_plan as M  # noqa: E402

# Canvas layout, in Milanote grid units (read from a board laid out by hand, 2026-11-29: columns sit ~37 apart)
CANVAS_X, CANVAS_Y, COLUMN_STEP, BOARD_STEP = 4, 6, 38, 14
RETRY = (3, 8, 20, 45, 90)  # seconds between tries when Milanote doesn't answer (it can be slow for minutes)
TRANSIENT = ("target_error", "timeout", "rate_limited", "internal_error")
SETUP = ("The Milanote server isn't installed here. On the computer whose Chrome is signed in to Milanote:\n"
         "  uv tool install milanote-api-mcp && milanote-mcp connect\n(see zamakan-core/references/milanote.md)")


# ---------- the connection
class Milanote:
    """One session for the whole build (the server's Runner), called like the MCP tools."""

    def __init__(self):
        import asyncio
        from milanote_api_mcp.core.errors import ToolError
        from milanote_api_mcp.runner import Runner
        self._loop = asyncio.new_event_loop()
        self._runner = Runner()
        self.ToolError = ToolError

    def __call__(self, tool, **args):
        return self._loop.run_until_complete(self._runner.run(tool, {k: v for k, v in args.items() if v is not None}))

    def place(self, board_id, ids, step=COLUMN_STEP, y=CANVAS_Y):
        """Lay cards (columns, or sub-boards) left to right on the board's canvas, in the order given: the same move
        Milanote's drag and drop sends (the server has no tool for it, so this uses its own move helper)."""
        return self._loop.run_until_complete(self._place(board_id, ids, step, y))

    async def _place(self, bid, ids, step, y):
        from milanote_api_mcp.milanote.client import board, move, sync
        ctx = self._runner._context()
        elements = (await board(ctx, bid)).get("elements") or {}
        mine = set(ids)
        right = [float(((e.get("location") or {}).get("position") or {}).get("x") or 0) for k, e in elements.items()
                 if k not in mine and (e.get("location") or {}).get("parentId") == bid
                 and (e.get("location") or {}).get("section") == "CANVAS"]
        x0 = (max(right) + step) if right else CANVAS_X
        moves = [{"id": cid, "from": (elements.get(cid) or {}).get("location") or {},
                  "location": {"parentId": bid, "section": "CANVAS",
                               "position": {"x": int(x0 + i * step), "y": y, "score": (i + 1) * 65536}}}
                 for i, cid in enumerate(ids) if cid in elements]
        _, link = await sync(ctx)
        try:
            await move(link, moves)
        finally:
            await link.close()
        return len(moves)

    def close(self):
        self._loop.run_until_complete(self._runner.close())
        self._loop.close()


def server_python():
    """The interpreter the server was installed with (uv tool / pipx keep it in its own environment)."""
    exe = shutil.which("milanote-mcp")
    if not exe:
        return None
    first = Path(exe).read_text(errors="ignore").splitlines()[:1]
    py = first[0][2:].strip() if first and first[0].startswith("#!") else ""
    return py if py and Path(py).exists() else None


def connect():
    try:
        return Milanote()
    except ImportError:
        py = server_python()
        # a venv's python is often a link to the same interpreter: compare the venv, not the binary
        if py and os.environ.get("ZAMAKAN_MILANOTE_REEXEC") != "1" and Path(py).parent.parent != Path(sys.prefix):
            os.environ["ZAMAKAN_MILANOTE_REEXEC"] = "1"
            os.execv(py, [py, *sys.argv])  # run again inside the server's environment
        sys.exit(SETUP)


def error_code(err):
    return str(getattr(getattr(err, "code", None), "value", getattr(err, "code", "")) or "")


# ---------- building
class Builder:
    def __init__(self, ml, plan, job, log=print, sleep=None):
        self.ml, self.plan, self.job, self.log = ml, plan, Path(job), log
        self.sleep = sleep or (lambda s: time.sleep(s))
        self.sent_path = self.job / "milanote-sent.json"
        self.sent = json.loads(self.sent_path.read_text(encoding="utf-8")) if self.sent_path.exists() else {}
        self.sent.setdefault("columns", {})
        self.sent.setdefault("cards", {})
        self.sent.setdefault("colored", [])
        self.manual = list(plan.get("manual", []))
        self.calls = 0

    def save(self):
        self.sent_path.write_text(json.dumps(self.sent, ensure_ascii=False, indent=1), encoding="utf-8")

    def arrange(self):
        """Columns onto the canvas, left to right in the plan's order (they arrive in the Unsorted panel)."""
        ids = [self.sent["columns"][c["id"]] for c in self.plan["columns"] if c["id"] in self.sent["columns"]]
        for i, wait in enumerate((0, *RETRY)):
            if wait:
                self.sleep(wait)
            try:
                return self.ml.place(self.sent["board_id"], ids)
            except Exception as err:  # noqa: BLE001
                if i == len(RETRY):
                    raise
                self.log(f"  … Milanote didn't answer ({err}); trying again in {RETRY[i]}s")

    def call(self, tool, adopt=None, **args):
        """One tool call with retries. `adopt(board)` finds the card on the board if an add arrived despite an error."""
        for i, wait in enumerate((0, *RETRY)):
            if wait:
                self.sleep(wait)
                if adopt:
                    found = adopt(self.ml("get_board", board_id=self.sent["board_id"]))
                    if found:
                        return {"card_id": found, "adopted": True}
            try:
                self.calls += 1
                return self.ml(tool, **args)
            except Exception as err:  # noqa: BLE001 - ToolError from the server, or a dropped connection
                if error_code(err) not in TRANSIENT and not isinstance(err, (ConnectionError, OSError)) or i == len(RETRY):
                    raise
                self.log(f"  … Milanote didn't answer ({err}); trying again in {RETRY[i]}s")

    def loose(self, board, match):
        """A card from this plan's kind sitting in Unsorted (no column), not yet in milanote-sent.json."""
        mine = set(self.sent["cards"].values())
        return next((c["id"] for c in board.get("cards", []) if not c.get("column_id") and c["id"] not in mine
                     and c.get("type") != "column" and match(c)), None)

    def build(self, title, parent=None, template=None):
        bid = self.sent.get("board_id")
        if not bid:
            if template:
                r = self.call("duplicate_board", board_id=template, title=title, parent_board_id=parent)
                self.sent.update(board_id=r["board_id"], board_url=r["board_url"], template=template)
                self.save()
                self.match_template()
            else:
                r = self.call("create_board", title=title, parent_board_id=parent)
                self.sent.update(board_id=r["board_id"], board_url=r["board_url"])
            self.save()
            self.log(f"  board «{title}» {self.sent['board_url']}")
        bid = self.sent["board_id"]
        for col in reversed(self.plan["columns"]):
            if col["id"] not in self.sent["columns"]:
                r = self.call("add_column", board_id=bid, title=col["title"])
                self.sent["columns"][col["id"]] = r["column_id"]
                self.save()
            if col.get("color") and col["id"] not in self.sent["colored"]:
                self.call("set_card_color", board_id=bid, card_id=self.sent["columns"][col["id"]], color=col["color"])
                self.sent["colored"].append(col["id"])
                self.save()
        done = 0
        for col in self.plan["columns"]:
            cards = [c for c in self.plan["cards"] if c.get("column") == col["id"]]
            for card in reversed(cards):
                if card["id"] in self.sent["cards"]:
                    continue
                self.add(card, self.sent["columns"][col["id"]])
                done += 1
        self.log(f"  {done} cards added ({self.calls} calls)")
        return self.sent

    def add(self, card, column_id):
        bid = self.sent["board_id"]
        kind = card["type"]
        try:
            if kind == "note":
                r = self.call("add_note", adopt=lambda b: self.loose(b, lambda c: c.get("text") == card["text"]),
                              board_id=bid, text=card["text"])
            elif kind == "todo":
                r = self.call("add_todo_list", adopt=lambda b: self.loose(b, lambda c: c.get("type") == "todo_list"
                                                                          and c.get("title") == card.get("title")),
                              board_id=bid, title=card.get("title"), tasks=card["tasks"])
            else:  # link or image: Milanote reads the address itself
                r = self.call("add_link", adopt=lambda b: self.loose(b, lambda c: c.get("url") == card["url"]),
                              board_id=bid, url=card["url"])
        except Exception as err:  # noqa: BLE001 - a page Milanote can't read leaves no card: list it, carry on
            if kind in ("link", "image"):
                self.manual.append({"what": f"Couldn't add {card['url']} ({err})"})
                self.sent["cards"][card["id"]] = None
                self.save()
                return
            raise
        cid = r["card_id"]
        self.sent["cards"][card["id"]] = cid
        self.save()
        self.call("move_card", board_id=bid, card_id=cid, to_column_id=column_id)
        if card.get("color"):
            self.call("set_card_color", board_id=bid, card_id=cid, color=card["color"])
        if kind == "link" and card.get("fallback_image") and not r.get("adopted") and not r.get("title"):
            # Milanote couldn't read the page (no title, no preview): its own picture goes on just above it
            self.add({"id": card["id"] + ":picture", "type": "image", "url": card["fallback_image"]}, column_id)

    def match_template(self):
        """Plan columns whose title matches a column of the duplicated template go there (already on the canvas)."""
        board = self.call("get_board", board_id=self.sent["board_id"])
        norm = lambda s: " ".join(str(s or "").lower().replace("&", "and").split())
        have = {norm(c.get("title")): c["id"] for c in board.get("cards", []) if c.get("type") == "column"}
        for col in self.plan["columns"]:
            if norm(col["title"]) in have:
                self.sent["columns"][col["id"]] = have[norm(col["title"])]
                self.sent["colored"].append(col["id"])  # the template's own colour stays

    def verify(self):
        """Every card from the plan in its column on the live board."""
        board = self.call("get_board", board_id=self.sent["board_id"])
        where = {c["id"]: c.get("column_id") for c in board.get("cards", [])}
        wrong, missing = [], []
        for card in self.plan["cards"]:
            cid = self.sent["cards"].get(card["id"])
            if cid is None:
                continue
            if cid not in where:
                missing.append(card["id"])
            elif where[cid] != self.sent["columns"].get(card["column"]):
                wrong.append(card["id"])
        canvas = [c for c in board.get("cards", []) if c.get("type") == "column" and c.get("section") == "canvas"]
        return {"board_url": self.sent["board_url"], "cards_on_board": sum(1 for v in self.sent["cards"].values() if v),
                "missing": missing, "in_wrong_column": wrong, "columns_on_canvas": len(canvas),
                "columns": len(self.plan["columns"]), "by_hand": self.manual}


def load_plan(path, title=None):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if str(d.get("schema", "")).startswith("zamakan-milanote-plan"):
        plan = d
    else:
        plan = M.detect(d)(d, Path(path).name).d
    if title:
        plan["board"]["title"] = title
    return plan


def room_left(ml):
    u = ml("get_usage")
    return None if u.get("unlimited") else max(0, int(u["limit"]) - int(u["used"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--job", required=True, help="the job folder: plan, milanote-sent.json and the report go here")
    ap.add_argument("--title")
    ap.add_argument("--parent", help="board to nest the new board in (ID or link); default: Home")
    ap.add_argument("--template", help="the user's own template board to duplicate (ID or link)")
    ap.add_argument("--room", type=int, help="cards left to plan for (default: read from the account)")
    ap.add_argument("--yes", action="store_true", help="build it (the user said yes)")
    ap.add_argument("--no-arrange", action="store_true", help="leave the columns in the Unsorted panel")
    a = ap.parse_args()
    job = Path(a.job)
    job.mkdir(parents=True, exist_ok=True)
    plan = load_plan(a.file, a.title)
    ml = connect()
    try:
        sent = json.loads((job / "milanote-sent.json").read_text(encoding="utf-8")) if (job / "milanote-sent.json").exists() else {}
        room = a.room if a.room is not None else room_left(ml)
        if a.template and not sent.get("board_id") and room is not None:  # the template's own cards are copied too
            tb = ml("get_board", board_id=a.template)
            room -= sum(1 for c in tb.get("cards", []) if c.get("type") in ("note", "link", "image", "file", "todo_list"))
            room = max(room, 0)
        already = sum(1 for v in sent.get("cards", {}).values() if v)
        prev = job / "milanote-plan.json"
        if sent.get("board_id") and prev.exists():
            # the board exists: keep the layout it was built with, so card ids stay the same and nothing doubles
            density = json.loads(prev.read_text(encoding="utf-8")).get("density", "full")
            plan, level = M.at_density(plan, density)
        else:
            plan, level = M.fit(plan, None if room is None else room + already)
        errs = M.check(plan)
        if errs:
            sys.exit("Plan errors:\n  " + "\n  ".join(errs))
        (job / "milanote-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        todo = [c for c in plan["cards"] if c["id"] not in sent.get("cards", {})]
        left = "unlimited" if room is None else f"{room} cards left on the account"
        print(f"{M.summary(plan, None if room is None else room + already)}")
        print(f"  {len(todo)} cards to add · {left}" + (f" · adding to {sent['board_url']}" if sent.get("board_url") else ""))
        for m in plan["manual"]:
            print(f"  by hand: {m['what']}" + (f" ({m['file']})" if m.get("file") else ""))
        if room is not None and M.cost({"cards": todo}) > room:
            sys.exit("Not built: it doesn't fit the room left. Free some cards in Milanote, upgrade, or use --room.")
        if not a.yes:
            print("Nothing sent yet. Show this to the user; build with --yes once they agree.")
            return
        b = Builder(ml, plan, job)
        try:
            b.build(plan["board"]["title"], a.parent, a.template)
            rep = b.verify()
        except Exception as err:  # noqa: BLE001 - Milanote kept timing out: progress is saved, say how to carry on
            done = sum(1 for v in b.sent["cards"].values() if v)
            sys.exit(f"STOPPED: Milanote stopped answering ({err}). {done} of {len(plan['cards'])} cards are on the board "
                     f"and saved in {b.sent_path}. Run the same command again later: it carries on, nothing doubles.")
        legend = next((c for c in plan["cards"] if c.get("legend")), None)
        lid = legend and b.sent["cards"].get(legend["id"])
        if lid:  # the legend is ours to keep current (colour key, column order); no other card is ever rewritten
            live = next((c for c in ml("get_board", board_id=b.sent["board_id"]).get("cards", []) if c["id"] == lid), {})
            if live and live.get("text") != legend["text"]:
                b.call("edit_note", board_id=b.sent["board_id"], card_id=lid, text=legend["text"])
        if rep["columns_on_canvas"] < rep["columns"] and not a.no_arrange:
            try:
                b.arrange()
                rep = b.verify()
            except Exception as err:  # noqa: BLE001 - the board is fine; only the layout is left to do by hand
                print(f"  Couldn't lay the columns on the canvas ({err}).")
        if a.parent and not a.no_arrange:  # the boards in the parent, sorted by title (1 · …, 2 · …) on its canvas
            try:
                subs = sorted(ml("list_boards", parent_board_id=a.parent, limit=200).get("boards", []),
                              key=lambda x: M.natural(x.get("title", "")))
                ml.place(a.parent, [x["id"] for x in subs], step=BOARD_STEP)
            except Exception as err:  # noqa: BLE001
                print(f"  Couldn't lay out the boards in the parent ({err}).")
        (job / "milanote-report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        ok = not rep["missing"] and not rep["in_wrong_column"]
        print(f"{'OK' if ok else 'CHECK'}: {rep['board_url']} · {rep['cards_on_board']} cards · "
              f"{len(rep['missing'])} missing · {len(rep['in_wrong_column'])} in the wrong column")
        if rep["columns_on_canvas"] >= rep["columns"]:
            print(f"  Columns laid out on the canvas, left to right: " + " → ".join(c["title"] for c in plan["columns"]))
        else:
            order = "the first card lists the order" if any(c.get("legend") for c in plan["cards"]) else \
                "order: " + " → ".join(c["title"] for c in plan["columns"])
            print(f"  The columns are in the board's Unsorted panel: drag them onto the canvas ({order}).")
        for m in rep["by_hand"]:
            print(f"  by hand: {m['what']}" + (f" ({m['file']})" if m.get("file") else ""))
        if not ok:
            sys.exit(1)
    finally:
        ml.close()


if __name__ == "__main__":
    main()
