# Body editor

Reshape and review every breed's body, one breed at a time, drawn the way the contact sheets draw it: to scale on a
10 cm grid, the dog in charcoal, its head in orange. Each breed keeps a line of versions in
`data/breeds/dog_body_versions.json`; what the shape is and how its starting values are set is in
[scripts/breeds/README.md](../../scripts/breeds/README.md#the-body-editor).

## Running it

From the repo root, after `npm install` and `make setup` (for `.venv`):

| Command | What it does |
|---|---|
| `make body-editor-user NAME=Nishant` | adds a reviewer, or changes their password; it asks for the password |
| `make body-editor-reset-user NAME=...` | takes every version and draft by one reviewer out of the versions file (say after testing): it lists them per breed and asks for the name before changing anything, numbers each breed's remaining versions again from 1, and keeps the file as it was in `var/body-editor/backups/`. The reviewer can still sign in. Safe while the editor runs, which reads the file afresh on every request; a page already open shows the change on its next reload |
| `make body-editor-start` | builds the app if it changed and serves it with its API: http://127.0.0.1:8766/ (`PORT=...` moves it) |
| `make body-editor` | development: the app with hot reload at http://127.0.0.1:5176/, its API on :8766 |

Ctrl-C stops either. Inside this folder the same are `npm start`, `npm run dev`, `npm run build`, `npm run check` and
`npm test`. `BODY_EDITOR_PORT` moves the API, `BODY_EDITOR_HOST=0.0.0.0` opens it to your network (then anyone there
who can sign in can record versions), and `PETPOP_PYTHON` picks the Python (default: the repo's `.venv`).

## Serving it to reviewers elsewhere

Run `make body-editor-start` and point a Cloudflare tunnel's public hostname at `http://127.0.0.1:8766`; the
server keeps listening on this computer only. It is made to stand on the open internet that way:

- The sign-in cookie is HttpOnly, SameSite=Strict, and Secure whenever the request reached the tunnel over HTTPS.
- Failed sign-ins are throttled: 5 in 15 minutes from one client (Cloudflare's `CF-Connecting-IP`), and 10 in 15
  minutes for one name from anywhere. Past either, sign-in answers 429 until the oldest failure is 15 minutes old;
  a success clears the count. The counts are in memory, so a restart forgets them.
- Every answer forbids framing and content sniffing.

Give each reviewer their own name and a long password (`make body-editor-user NAME=...`).

## What is where

- `server/body_editor.py`: the API (standard library only) and the built app's files. Sign-in, the breeds, versions
  and drafts; each version's pose is resolved by `node packages/body-shape/src/cli.js`. Reviewers and the signing key
  live in `var/body-editor/`, never committed.
- `src/`: the app, Svelte 5 with runes and Tailwind.
  - `lib/editor.svelte.ts`: all the state and every edit; a draft is saved 600 ms after the last change.
  - `lib/smooth.ts`: every outline is drawn as a smooth spline through its points (a sharp turn, such as an ear's
    tip, stays a corner), so nothing shows facets. The leg sections bow outward like muscle, most on the thigh and
    upper arm; the far pair of legs sits just behind the near pair.
  - `components/`: `Sidebar` (the breeds and progress), `Stage` (the drawing and its handles), `Params`,
    `ParamRow` (a slider) and `DragRow` (a value set on the drawing), `PressMenu` (what holding a part offers),
    `Card` (what floats on the drawing), holding `Review` (the verdict buttons) and `Versions`.
  - The screen is the breed list and the drawing. Over the drawing float the display toggles, icons at its top right
    (`Toolbar`: the handles, the starting shape behind, the smallest and largest breeds behind, the reference
    photographs under the drawing), and one card at its
    bottom right (`Card`). The card's grip drags it across: let go and it snaps to the nearer side, remembered between
    visits, and the drawing mirrors (drawn from the far side, the height scale on the side away from the card). Top
    to bottom: what the shape is (`Status`: a version, changed since the latest, or the starting shape); a Parameters
    row with how many values changed since the latest version, opening the parameters beneath it (remembered between
    visits); anything wrong with the shape, each with its fix (`Problems`: a leg short of the ground, "Fit to the
    ground"); the notes and the two verdicts; and the breed's versions (opened from the box beside its name in the
    list, or the card's "Versions" link). Closed, the dog is drawn from the far side with a little room on the card's,
    so its head (or, with the card on the left, its rump and tail) sits above the card and its paws stay clear; where the screen is short of room (a tablet), the dog
    shrinks until its paws end clear of the card, or rises above it, whichever leaves it bigger. Once the card opens,
    the dog moves out of its way. "Looks right" is green and "Needs work" orange, a pair of the same brightness.
- The height scale stands at the drawing's edge away from the card, from the ground to the withers, with three handles: the
  withers, which sets the height in cm (`size.height`; the whole dog scales with it, head and all), and where the
  body meets the legs, the brisket in front (the body's depth) and the loin behind (its tuck-up). Dragging the
  brisket or the loin refits both legs so the feet stay on the ground, each keeping its bend, its pastern or hock
  scaled with the pivot's height (`setLevel` in packages/body-shape). The header gives the height, and the breed
  standard's when they differ.
- Every value has a handle on the drawing (`HANDLES` in packages/body-shape): the rump, the loin, the brisket and the
  point of the shoulder; the throat; the neck's length (an upright arrow on the neck's top line, wherever that is clear of the head and its pivot,
  else on the back behind the withers: drag it up for a longer neck); the head's eye (swings the head
  about the withers: the neck's angle); the head's pivot (a ring with a cross on the neck's pivot point, a quarter
  of the neck's thickness in from the middle of its flat end, which the head turns about; that point comes from the
  neck's shape alone, so dragging the pivot slides the head over it, the neck unchanged, and whichever point of the
  head is then on it is its new pivot; while dragging, the area of the head the pivot can be is outlined); the nose; each leg's
  pivot, elbow or stifle, wrist or hock, foot and toe; the tail's tip. Dragging one solves just its own values so the
  point lands where it is dropped (within their ranges). Each width is a two-headed arrow on its section's centre
  line (the line joining its joints), pulled across it: outward (the fore leg's front, the hind leg's back, the
  tail's top) widens. Roundness, which rounds every corner, is a small corner in the trunk's middle, square at 0 and a
  quarter circle at 1, that slides along a level track centred there: to the right the rounder. Two are shape handles, a small picture of their value between chevrons, each just above what it
  shapes: wedge to oblong over the back at the trunk's middle, a little trunk whose rear deepens with the value; and
  the tail's kind over the tail, the tail as it is. Pressing one opens a card above it on its own background: for the
  tail, all seven kinds drawn on this dog (`KindStrip`); for the trunk, this dog's trunk as a wedge and as an oblong
  with a plain slider between them (`ShapeSlider`). Dragging sideways moves along the card, the kind or the value
  under the finger chosen, and letting go keeps it; a tap leaves the card open to tap a kind or use the slider,
  until it is tapped away. A drag moves a handle by as much as the pointer
  moves from where it caught it, so nothing jumps. Those values show without sliders unless a section's "Show
  sliders" is on. A press takes the handle nearest it within reach (34 pixels for a finger, 24 for a pen, 16 for a mouse), the
  nearest winning where reaches overlap, so close handles stay easy to tell apart and nothing drawn over a handle hides
  it; a press near none goes to the drawing. Hovering with a mouse lights and names the handle it would take. Every
  slider has a tall hit area and a large thumb for a finger. While one is dragged, the drawing
  shows where it can go (`handleRange`: the path from its least to its greatest value, or for a two-value handle the
  region it can reach) and its values as they change. Pressing and holding the tail opens its shapes, drawn on the
  dog, to choose from; holding a leg offers "Fit to the ground" (`PressMenu`).
- Zoom and pan, to work where handles crowd: pinch with two fingers (a tablet) or on a trackpad, or scroll with Ctrl
  or Cmd held, to zoom about the fingers or the pointer. Pan with two fingers (as you pinch), a trackpad's scroll,
  the middle mouse button, or the left with Space held; one finger or the left button alone never pans, so a press
  that just misses a handle leaves the view where it is.
  Handles keep their size on screen, so zooming in spreads them apart. While zoomed, a "Fit" button at the top right
  (or a double click on the drawing) brings the whole dog back; another breed starts fitted. The drawing fills the
  stage; fitted, the dog sits in the room beside (or above) the card, and zoomed it runs under the card.
- A long press on the drawing never selects or highlights anything on a tablet (`.no-select` in `app.css`, with
  Safari's own prefixed forms); the notes stay selectable.
  - `app.css`: the theme. Every colour is a CSS variable there, used through Tailwind names (`text-muted`,
    `fill-dog-head`, …) set up in `tailwind.config.js`.
- `scripts/`: `dev.mjs`, `start.mjs` and `python.mjs`, which finds the Python.
  - Reference photographs (`References`, opened by the photograph icon, which is greyed out and can't be pressed for
    a breed with none; the breed list marks the breeds that have some with a small photograph): every side-view photograph of the breed
    that passed the side-view checks, cut out and turned to face right, as a row to choose from (the dot marks the
    one the breed's outline was traced from; the choice is remembered for each breed). The chosen one is drawn under
    everything else, scaled from the breed standard's height to the drawing's and slid so its nose meets the
    drawing's, the ground on the ground; the frame widens to take it in. A slider sets how solid the drawing is over
    it, from 100% (the drawing alone) to 0 (the photograph alone); the handles stay as they are. Under the row is the
    photograph's author and licence, linked to its page: the licences ask for that credit wherever it is shown.
    Clicking the panel's title folds it to one line (the title, the drawing's opacity and the credit) while the
    photograph stays under the drawing; it stays folded or open between visits. The
    cut-outs come from `scripts/breeds/reference_library.py` into `var/imports/breed-profiles/library/` (not
    committed), so they are there only on the computer that fetched the photographs; without them the panel says so.
- The geometry is its own package, [packages/body-shape](../../packages/body-shape), shared with the server.

## API

All under `/api/`, all but `login` signed in (an HttpOnly cookie, 30 days):

| Method and path | |
|---|---|
| `POST /api/login` `{name, password}`, `POST /api/logout`, `GET /api/me` | signing in |
| `GET /api/breeds` | every breed: facts, fitted proportions, head outline; the smallest and largest |
| `GET /api/versions` | every breed's versions and draft |
| `POST /api/versions/<breed>` `{shape, verdict: right\|fix, notes}` | records the next version; 409 if the shape's newest version already has that verdict |
| `PUT /api/drafts/<breed>` `{shape \| null, notes}` | keeps the edits between versions |
| `GET /api/references` | how many reference photographs each breed has (breeds with none left out), for the list's photograph column and the toolbar |
| `GET /api/references/<breed>` | the breed's reference photographs: where each stands in cm, and its credit; `library: false` when there is no library |
| `GET /api/references/<breed>/<id>.webp` | one of them, cut out |
