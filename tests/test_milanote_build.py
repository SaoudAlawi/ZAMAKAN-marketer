"""milanote_build.py against a fake Milanote that behaves like the real one (checked live 2026-11-28): new cards and
columns land on top of Unsorted, a moved card goes to the top of its column, and a call can fail after it arrived."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / ".claude/skills/zamakan-core/scripts"))

import milanote_build as B  # noqa: E402
import milanote_plan as M  # noqa: E402


class Err(Exception):
    def __init__(self, msg, code="target_error"):
        super().__init__(msg)
        self.code = code


class FakeMilanote:
    def __init__(self, fail=()):
        self.n = 0
        self.boards = {}
        self.calls = []
        self.fail = set(fail)  # call numbers that raise after doing their work (a dropped answer)
        self.used = 0

    def _id(self):
        self.n += 1
        return f"c{self.n}"

    def __call__(self, tool, **a):
        self.calls.append(tool)
        k = len(self.calls)
        out = getattr(self, tool)(**a)
        if k in self.fail:
            raise Err("Milanote did not answer: SSLError.")
        return out

    def create_board(self, title, parent_board_id=None):
        bid = self._id()
        self.boards[bid] = {"title": title, "cards": {}, "unsorted": []}
        return {"board_id": bid, "board_url": f"https://app.milanote.com/{bid}"}

    def duplicate_board(self, board_id, title=None, parent_board_id=None):
        r = self.create_board(title)
        src = self.boards[board_id]
        for cid in src["unsorted"]:
            c = src["cards"][cid]
            new = self._id()
            self.boards[r["board_id"]]["cards"][new] = {**c, "id": new, "stack": [], "section": "canvas"}
            self.boards[r["board_id"]]["unsorted"].append(new)
        return {**r, "card_count": len(src["unsorted"])}

    def _add(self, board_id, card):
        cid = self._id()
        b = self.boards[board_id]
        b["cards"][cid] = {"id": cid, **card}
        b["unsorted"].insert(0, cid)
        if card["type"] != "column":
            self.used += 1
        return cid

    def add_column(self, board_id, title):
        return {"column_id": self._add(board_id, {"type": "column", "title": title, "stack": [], "section": "unsorted"})}

    def add_note(self, board_id, text):
        return {"card_id": self._add(board_id, {"type": "note", "text": text})}

    def add_todo_list(self, board_id, tasks, title=None):
        return {"card_id": self._add(board_id, {"type": "todo_list", "title": title, "tasks": tasks})}

    def add_link(self, board_id, url):
        if "unreadable" in url and url.endswith(".html"):
            return {"card_id": self._add(board_id, {"type": "link", "url": url}), "title": None}
        if url.endswith(".jpg"):
            return {"card_id": self._add(board_id, {"type": "image", "image_url": "x"}), "title": None}
        return {"card_id": self._add(board_id, {"type": "link", "url": url}), "title": "Page"}

    def move_card(self, board_id, card_id, to_column_id):
        b = self.boards[board_id]
        for c in b["cards"].values():
            if c["type"] == "column" and card_id in c["stack"]:
                c["stack"].remove(card_id)
        if card_id in b["unsorted"]:
            b["unsorted"].remove(card_id)
        b["cards"][to_column_id]["stack"].insert(0, card_id)
        return {}

    def set_card_color(self, board_id, card_id, color):
        self.boards[board_id]["cards"][card_id]["color"] = color
        return {}

    def get_board(self, board_id):
        b = self.boards[board_id]
        out = []
        for cid in b["unsorted"]:
            c = b["cards"][cid]
            out.append({k: v for k, v in c.items() if k != "stack"} | {"section": c.get("section", "unsorted")})
            for s in c.get("stack", []):
                out.append({**b["cards"][s], "column_id": cid})
        return {"cards": out}

    def edit_note(self, board_id, card_id, text):
        self.boards[board_id]["cards"][card_id]["text"] = text
        return {}

    def place(self, board_id, ids, step=38, y=6):
        b = self.boards[board_id]
        for i, cid in enumerate(ids):
            b["cards"][cid]["section"] = "canvas"
            b["cards"][cid]["x"] = i * step
        self.calls.append("place")
        return len(ids)

    def list_boards(self, parent_board_id=None, limit=50):
        return {"boards": [{"id": k, "title": v["title"]} for k, v in self.boards.items() if v.get("parent") == parent_board_id]}

    def get_usage(self):
        return {"used": self.used, "limit": 100, "unlimited": False}

    def column_texts(self, board_id):
        b = self.boards[board_id]
        cols = [b["cards"][c] for c in b["unsorted"] if b["cards"][c]["type"] == "column"]
        return [(c["title"], [b["cards"][s].get("text") or b["cards"][s].get("url") or b["cards"][s].get("title") or b["cards"][s]["type"]
                              for s in c["stack"]]) for c in cols]


def story_plan():
    sm = json.loads((REPO / "tests/fixtures/story_map_al_mirsah.json").read_text(encoding="utf-8"))
    return M.from_story(sm, "story_map.json").d


def test_board_reads_in_plan_order(tmp_path):
    ml, plan = FakeMilanote(), story_plan()
    b = B.Builder(ml, plan, tmp_path, log=lambda *_: None, sleep=lambda *_: None)
    sent = b.build(plan["board"]["title"])
    cols = ml.column_texts(sent["board_id"])
    assert [t for t, _ in cols] == [c["title"] for c in plan["columns"]], "columns stack in the plan's order"
    for (title, stack), col in zip(cols, plan["columns"]):
        want = [c.get("text") or c.get("title") for c in plan["cards"] if c["column"] == col["id"]]
        assert stack == want, title
    rep = b.verify()
    assert not rep["missing"] and not rep["in_wrong_column"]
    assert rep["columns_on_canvas"] == 0, "the server can't place columns on the canvas"


def test_dropped_answer_never_doubles_a_card(tmp_path):
    plan = story_plan()
    ml = FakeMilanote(fail={12, 30})  # two adds that arrive but whose answer is lost
    b = B.Builder(ml, plan, tmp_path, log=lambda *_: None, sleep=lambda *_: None)
    sent = b.build(plan["board"]["title"])
    texts = [c.get("text") for c in ml.get_board(sent["board_id"])["cards"] if c["type"] == "note"]
    assert len(texts) == len(set(texts)) == sum(c["type"] == "note" for c in plan["cards"])
    assert not b.verify()["missing"]


def test_rerun_adds_only_what_is_new(tmp_path):
    plan = story_plan()
    ml = FakeMilanote()
    B.Builder(ml, plan, tmp_path, log=lambda *_: None, sleep=lambda *_: None).build("x")
    before = len(ml.calls)
    plan["cards"].append({"id": "beat:after:q9", "type": "note", "column": "beat:after", "text": "سؤال جديد؟", "color": "yellow"})
    b = B.Builder(ml, plan, tmp_path, log=lambda *_: None, sleep=lambda *_: None)
    b.build("x")
    assert ml.calls[before:] == ["add_note", "move_card", "set_card_color"]
    assert len(ml.boards) == 1, "same board"


def test_unreadable_page_gets_its_picture(tmp_path):
    p = M.Plan("scout", "t", "f")
    p.column("a", "A")
    p.link("l1", "a", "https://unreadable.example/page.html", image="https://img.example/thumb.jpg")
    p.link("l2", "a", "https://fine.example/page", image="https://img.example/other.jpg")
    ml = FakeMilanote()
    b = B.Builder(ml, p.d, tmp_path, log=lambda *_: None, sleep=lambda *_: None)
    sent = b.build("t")
    stack = ml.column_texts(sent["board_id"])[0][1]
    assert stack == ["image", "https://unreadable.example/page.html", "https://fine.example/page"]


def test_template_columns_are_reused(tmp_path):
    ml = FakeMilanote()
    t = ml.create_board("Template")["board_id"]
    ml.add_column(t, "Characters")
    plan = M.Plan("story", "S", "f", "en")
    plan.column("story", "The story")
    plan.column("characters", "characters")
    plan.note("n1", "characters", "Maryam")
    plan.note("n2", "story", "A girl")
    b = B.Builder(ml, plan.d, tmp_path, log=lambda *_: None, sleep=lambda *_: None)
    sent = b.build("S", template=t)
    board = ml.boards[sent["board_id"]]
    cols = [board["cards"][c] for c in board["unsorted"] if board["cards"][c]["type"] == "column"]
    assert sum(c["title"].lower() == "characters" for c in cols) == 1, "the template's column is used, not a copy"
    tpl = next(c for c in cols if c["title"] == "Characters")
    assert tpl["section"] == "canvas" and [board["cards"][s]["text"] for s in tpl["stack"]] == ["Maryam"]


def test_cli_dry_run_fits_room_and_sends_nothing(tmp_path, monkeypatch, capsys):
    ml = FakeMilanote()
    ml.used = 86
    monkeypatch.setattr(B, "connect", lambda: ml)
    ml.close = lambda: None
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", str(REPO / "tests/fixtures/story_map_al_mirsah.json"), "--job", str(tmp_path)])
    B.main()
    out = capsys.readouterr().out
    assert "layout:" in out and "14 cards left" in out and "Nothing sent yet" in out
    assert ml.calls == ["get_usage"], "a dry run only reads"
    plan = json.loads((tmp_path / "milanote-plan.json").read_text(encoding="utf-8"))
    assert M.cost(plan) <= 14


def test_cli_refuses_when_it_cannot_fit(tmp_path, monkeypatch):
    ml = FakeMilanote()
    ml.used = 95
    ml.close = lambda: None
    monkeypatch.setattr(B, "connect", lambda: ml)
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", str(REPO / "tests/fixtures/story_map_al_mirsah.json"), "--job", str(tmp_path), "--yes"])
    try:
        B.main()
        raise AssertionError("should stop")
    except SystemExit as e:
        assert "doesn't fit" in str(e)
    assert ml.calls == ["get_usage"] and not ml.boards


def test_resume_keeps_the_first_layout(tmp_path, monkeypatch, capsys):
    """Built tight (grouped), resumed with plenty of room: the layout must not change, or ids change and cards double."""
    ml = FakeMilanote()
    ml.close = lambda: None
    monkeypatch.setattr(B, "connect", lambda: ml)
    src = str(REPO / "tests/fixtures/story_map_al_mirsah.json")
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", src, "--job", str(tmp_path), "--room", "14", "--yes"])
    B.main()
    first = json.loads((tmp_path / "milanote-plan.json").read_text(encoding="utf-8"))["density"]
    notes = len([c for c in ml.get_board(next(iter(ml.boards)))["cards"] if c["type"] != "column"])
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", src, "--job", str(tmp_path), "--room", "90", "--yes"])
    B.main()
    assert json.loads((tmp_path / "milanote-plan.json").read_text(encoding="utf-8"))["density"] == first != "full"
    assert len([c for c in ml.get_board(next(iter(ml.boards)))["cards"] if c["type"] != "column"]) == notes


def test_gives_up_cleanly_and_resumes(tmp_path, monkeypatch):
    class Down(FakeMilanote):
        def add_note(self, board_id, text):
            if self.down:
                raise Err("Milanote did not answer: Timeout.")
            return super().add_note(board_id, text)
    ml = Down()
    ml.down = False
    ml.close = lambda: None
    calls = {"n": 0}
    orig = ml.add_note

    def flaky(board_id, text):
        calls["n"] += 1
        if calls["n"] > 3:
            ml.down = True
        return orig(board_id, text)
    ml.add_note = flaky
    monkeypatch.setattr(B, "connect", lambda: ml)
    monkeypatch.setattr(B.time, "sleep", lambda *_: None)
    src = str(REPO / "tests/fixtures/story_map_al_mirsah.json")
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", src, "--job", str(tmp_path), "--room", "90", "--yes"])
    try:
        B.main()
        raise AssertionError("should stop")
    except SystemExit as e:
        assert str(e).startswith("STOPPED:") and "Run the same command again" in str(e)
    ml.down = False
    calls["n"] = -999
    B.main()
    notes = [c["text"] for c in ml.get_board(next(iter(ml.boards)))["cards"] if c["type"] == "note"]
    assert len(notes) == len(set(notes))


def test_columns_land_on_the_canvas_in_order(tmp_path, monkeypatch, capsys):
    ml = FakeMilanote()
    ml.close = lambda: None
    monkeypatch.setattr(B, "connect", lambda: ml)
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", str(REPO / "tests/fixtures/story_map_al_mirsah.json"), "--job", str(tmp_path), "--room", "90", "--yes"])
    B.main()
    out = capsys.readouterr().out
    b = next(iter(ml.boards.values()))
    cols = sorted((c for c in b["cards"].values() if c["type"] == "column"), key=lambda c: c["x"])
    plan = json.loads((tmp_path / "milanote-plan.json").read_text(encoding="utf-8"))
    assert all(c["section"] == "canvas" for c in cols)
    assert [c["title"] for c in cols] == [c["title"] for c in plan["columns"]]
    assert "laid out on the canvas" in out
    rep = json.loads((tmp_path / "milanote-report.json").read_text(encoding="utf-8"))
    assert rep["columns_on_canvas"] == rep["columns"]


def test_natural_board_order():
    assert sorted(["10 · x", "2 · y", "1 · z"], key=M.natural) == ["1 · z", "2 · y", "10 · x"]


def test_rerun_refreshes_only_the_legend(tmp_path, monkeypatch):
    ml = FakeMilanote()
    ml.close = lambda: None
    monkeypatch.setattr(B, "connect", lambda: ml)
    monkeypatch.setattr(sys, "argv", ["milanote_build.py", str(REPO / "tests/fixtures/story_map_al_mirsah.json"), "--job", str(tmp_path), "--room", "90", "--yes"])
    B.main()
    sent = json.loads((tmp_path / "milanote-sent.json").read_text(encoding="utf-8"))
    board = ml.boards[sent["board_id"]]["cards"]
    board[sent["cards"]["legend"]]["text"] = "old legend"
    story = sent["cards"]["story"]
    board[story]["text"] = "the writer edited this in Milanote"
    B.main()
    assert board[sent["cards"]["legend"]]["text"] != "old legend"
    assert board[story]["text"] == "the writer edited this in Milanote", "never overwrite other cards"
