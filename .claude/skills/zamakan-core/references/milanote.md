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

## 2. Build the plan (no Milanote calls yet)
```bash
python3 $CORE/scripts/milanote_plan.py <references.json | shots.json | story_map.json | script.json | plan.json> --out $JOB/milanote-plan.json
```
It prints a one-line summary and what must be dragged in by hand (images: the free server can't upload them; link
cards show their own preview picture).

| From | Board for pre-production |
|---|---|
| reference scout | brief & recommendation → one column per territory (each reference as a link + a note with the idea and why) → patterns & white space → sparks → before kickoff (to-do) |
| shot scout | the look → one column per technique (shot links at the timestamp + credits, why, how to shoot, budget, local) → people to brief → production → prep (to-do) |
| script desk: story map | the story → characters → one column per beat (the writer's words in blue, our questions in yellow) → places → open questions (to-do) |
| script desk: script.json | breakdown: scenes (with who is in them) → locations (scene numbers, day/night) → cast (scene count) |
| documentary plan.json | shoot list as to-dos: waiting on access first, then refused, then confirmed |

## 3. Ask where, show, then wait for a yes
- Ask which board it goes in: `list_boards` / `search_boards`, then offer the user's own boards or Home. Never invent a
  parent board or a folder structure; the skill is used by many people and teams.
- Show the summary line from step 2 and the board title (they can rename it). Build nothing until they say yes.

## 4. Build it
In this order, writing `$JOB/milanote-sent.json` after **every** step (so a dropped connection resumes, never duplicates):
1. `create_board(title, parent_board_id?)` → `board_id`, `board_url`.
2. For each plan column, in **reverse** plan order (new columns stack on top of the Unsorted panel, so the last one added
   ends up first): `add_column(board_id, title)` → `column_id`; if it has a colour, `set_card_color(board_id, column_id, color)`.
3. For each plan card, by type: `add_link(board_id, url)`, `add_note(board_id, text)`, `add_todo_list(board_id, title, tasks)`
   → `card_id`; then `move_card(board_id, card_id, to_column_id)`; if it has a colour, `set_card_color`.
   Cards land at the top of a column, so add each column's cards in **reverse** plan order to keep the plan's order.
   Calls to different columns can run in parallel; moves into the same column must go one after another.

Everything lands in the board's **Unsorted panel**: the server can't place columns on the canvas. Tell the user to drag
the columns out onto the canvas (it keeps their order and cards).

**Size:** each card is 2 to 3 calls (add, move, colour), so a 17-card board took about 50 calls in the live test. Milanote's
free plan allows 100 cards in the whole account; if step 2's summary shows a WARNING, say so before building and offer
to split the board or leave some columns out.

`milanote-sent.json`: `{"board_id": "...", "board_url": "...", "columns": {"<plan column id>": "<column_id>"}, "cards": {"<plan card id>": "<card_id>"}}`

## 5. Again later (a new draft, more references)
Rebuild the plan, then `python3 $CORE/scripts/milanote_plan.py --pending $JOB/milanote-plan.json --sent $JOB/milanote-sent.json`
lists only the columns and cards that aren't on the board yet; add those to the same board. Change an existing card
(`edit_note`) only when the user asks.

## Rules
- Never `publish_board`, `invite_editor`, `remove_editor`, `trash_cards` or `unpublish_board` unless the user asks for that
  exact thing.
- Board text follows the job's language; the writer's words stay exactly as written.
- Report the board link and the by-hand list when done.
