# Send to Milanote (pre-production boards)

Milanote is where many teams run pre-production: mood, references, story, breakdown, prep lists. Every ZAMAKAN skill
can put its result on a Milanote board. Milanote has no official API; this uses the self-hosted **Milanote MCP server**
by Cotlet (`milanote-api-mcp`, Elastic 2.0: free for your own use, your own business included; reviewed November 2026:
it talks only to Milanote, keeps only the Milanote cookies, in a file only you can read).

## 1. Is it connected?
Look for Milanote tools (`create_board`, `add_note`, `add_link`…) under any prefix: `mcp__milanote__…` when the user ran `claude mcp add milanote` on their computer, or a connector name when it was added on claude.ai. If they're missing, offer the setup once and carry on without it
(the skill's own files are the deliverable either way). Setup runs on **the user's own computer**, where their Chrome is
signed in to Milanote (a cloud session can't reach it):
```bash
uv tool install milanote-api-mcp          # or: pip install milanote-api-mcp
milanote-mcp connect                      # reads the Milanote session from Chrome (Chrome asks to allow remote debugging)
claude mcp add milanote -- uvx milanote-api-mcp mcp
```
For **cloud sessions** (claude.ai/code, phone), a server set up with `claude mcp add` on a computer doesn't carry over.
Cotlet's hosted version does: the user signs in to Milanote on cotlet.dev (7-day trial, then paid; a third party then
holds access to their Milanote), adds it at claude.ai/customize/connectors and starts a new session. The hosted version
also has `upload_image`: when it's there, upload the plan's `manual` images instead of listing them.
Never ask for the user's Milanote password or session cookie, and never sign in for them.

## 2. Look first (nothing is sent)
On the user's computer, with the local server installed, **one command does everything**: it uses the server's own
Python API (`milanote_api_mcp.call`, the route the server's README gives for scripts), so the ~3 calls per card don't
cost tokens:
```bash
python3 $CORE/scripts/milanote_build.py <references.json | shots.json | story_map.json | script.json | plan.json> --job $JOB [--title "…"]
```
Without `--yes` it only reads: how many cards the account has left, then it makes the **richest board that fits** and
prints the summary to show. Milanote's free plan has **100 cards per account**. Notes, links, pictures, files and to-do
lists count, one each however many tasks a list has. Columns, boards and tasks are free. When room is short the
layout steps down: full → grouped (notes in a run merged, a beat's questions as one tickable list) → no pictures
(the legend and picture cards go) → key links (one link card per column, the other addresses written into the notes)
→ text only. Nothing a writer or a source said is dropped, only how many cards carry it. If even text only doesn't fit,
it says so and builds nothing: tell the user how many cards are left and offer to free some, upgrade, or leave columns out.

(Cloud session with the hosted connector, or no local server: `milanote_plan.py <file> --room N --out $JOB/milanote-plan.json`
gives the same plan; build it with the tools as in step 5.)

| From | Board for pre-production |
|---|---|
| reference scout | brief & recommendation → one column per territory (each reference as a link + a note with the idea and why; its thumbnail goes on when Milanote can't read the page) → patterns & white space → sparks → before kickoff (to-do) |
| shot scout | the look → one column per technique (shot links at the timestamp, the still as a real picture, credits, why, how to shoot, budget, local) → people to brief → production → prep (to-do) |
| script desk: story map | the story → characters → one column per beat (the writer's words in blue, our questions in yellow, gaps in orange) → places → open questions (to-do) |
| script desk: script.json | breakdown: scenes coloured by time of day (day yellow, night deep blue, dawn/dusk orange) with who is in them → locations (scene numbers, day/night) → cast (scene count) |
| documentary plan.json | shoot list as to-dos: waiting on access first, then refused, then confirmed; a date in `when` becomes the task's due date (Milanote reminds the team) |

Every board opens with a grey **legend** card in the job's language: the colour key and the columns, left to right.
**Pictures:** a link to a picture's own address (`.jpg`, a still, a thumbnail) becomes a real image card: Milanote
copies it, the same as pasting an image link (checked live). Pictures saved only on this computer can't go on with
the free server; those are listed "by hand".

## 3. Ask where, show, then wait for a yes
- Ask which board it goes in: `list_boards` / `search_boards`, then offer the user's own boards or Home. Never invent a
  parent board or a folder structure; the skill is used by many people and teams.
- If the user has their **own pre-production template** board, offer `--template <board>`: it is duplicated and the
  plan's columns go into the template's columns with the same title, which already sit on the canvas. Columns it
  doesn't have are added. (The template's own cards are copied too and count.)
- Show the summary from step 2 and the board title (they can rename it). Build nothing until they say yes.

## 4. Build it
```bash
python3 $CORE/scripts/milanote_build.py <same file> --job $JOB [--parent <board>] [--template <board>] --yes
```
It writes `$JOB/milanote-sent.json` after **every** step. Run it again after a dropped connection: it carries on and
never doubles a card (before retrying an add it checks whether the card arrived anyway). At the end it checks the live
board (every card in its column) and writes `$JOB/milanote-report.json`. A resumed board keeps the layout it was first
built with (so card ids, and the board, stay the same).
**Speed:** about 3 calls per card, each a few seconds when Milanote is quick and up to a minute or more when it is slow
(it then times out and the builder waits and retries, up to five times). In the live run a 15-card board took a few
minutes and a 44-card board with pictures took an hour. **Run it in the background** and tell the user; if it stops
after five timeouts, run the same command again later: it carries on where it stopped.

**Sorted on the canvas.** New cards arrive in the board's Unsorted panel; when the cards are in, the builder lays the
columns left to right on the canvas in the plan's order (the move Milanote's own drag and drop sends; the server has
no tool for it, so this uses its move helper), and with `--parent` it lays the boards in the parent out by title
(1 · …, 2 · …). Rerunning a finished board adds nothing, re-sorts it and refreshes its legend card (the only card the
builder ever rewrites). `--no-arrange` leaves everything in Unsorted. With the canvas filled, `export_board` (png/pdf)
gives a picture of the board to check.

## 5. Building with the tools instead (hosted connector, or no local server)
Follow the plan file in this order, writing `milanote-sent.json` after every step:
1. `create_board(title, parent_board_id?)`.
2. Columns in **reverse** plan order (each new one stacks on top of Unsorted): `add_column`, then `set_card_color`.
3. Each column's cards in **reverse** plan order (a moved card goes to the top of its column): `add_note` / `add_link`
   (link and image cards both) / `add_todo_list` → `move_card(to_column_id)` → `set_card_color`. If an `add_link`
   with `fallback_image` comes back with no title, add the picture too. Calls to different columns can run in parallel;
   moves into the same column go one after another.

`milanote-sent.json`: `{"board_id": "...", "board_url": "...", "columns": {"<plan column id>": "<column_id>"}, "cards": {"<plan card id>": "<card_id>"}}`

## 6. Again later (a new draft, more references)
Run `milanote_build.py` again with the same `--job`: it adds only what isn't on the board yet, to the same board.
(By hand: `milanote_plan.py --pending $JOB/milanote-plan.json --sent $JOB/milanote-sent.json`.) Change an existing card
(`edit_note`) only when the user asks.

## Rules
- Never `publish_board`, `invite_editor`, `remove_editor`, `trash_cards` or `unpublish_board` unless the user asks for that
  exact thing.
- Board text follows the job's language; the writer's words stay exactly as written.
- Report the board link, the layout used (if not full), the cards left on the account and the by-hand list when done.
