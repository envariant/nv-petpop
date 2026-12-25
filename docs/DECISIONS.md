# Decisions

Standing constraints that the code, the brief and the commit history do not make obvious, and that a future change
must not quietly undo. How things work belongs in the code and its docs (docs/PARTS.md, scripts/heads/README.md, the
READMEs); why a change was made belongs in its commit message. Add an entry here only when a choice overrides the
brief, is Nishant's call, or must not be undone. Never cite an entry by number.

**(Nishant)** marks his calls: change those only with him.

## Overrides of the brief

- **Every figurine keeps its own mesh (Nishant).** Different breeds cannot share one mesh, so the brief's premise (the
  base mesh wrapped onto the generated shape; Sections 5, 6.5, 10, 16) and its fixed paint atlas are withdrawn. What is
  shared is the segmentation schema, `data/segmentation/{species}.json`, frozen before M9. The template meshes stay
  only as the schema's reference, the Build preview and the parametric fallback.
- **Breeds are part kits (Nishant):** a head per breed; a shared library of torsos, legs and tails that each breed
  stretches; torso presets as the customer's shapes. Customers choose variants from their own breed only.
- **The first release is a bust (Nishant):** a breed's head on the base disc, recoloured. Bodies, poses, spots and
  extras come later. No proxy body is ever substituted; a release needs every non-mixed breed's kit clean and
  committed.
- **Commercial GenAI APIs are allowed for providers Nishant chooses** (Tripo3D first). Every other paid service (SES,
  SNS, payments, hosting) stays his call, and ships off or as `log` until he enables it.
- **One responsive customer app, packaged with Capacitor (Nishant),** in place of the React kiosk. Flutter was
  rejected: pre-1.0, and it would mean rewriting the shader and the byte-exact rasteriser. Every front end (the
  customer app on kiosks and phones, Studio, the body editor) is Svelte 5 with runes (Nishant, 2026-12-25); Vue
  and Pinia are gone.
- **The concept prompt is "sharp throughout" (Nishant)**, with bokeh, depth of field and macro in the negative.

## Invariants

- **The kiosk never calls an LLM or GenAI.** A library order is an export job on the kiosk queue, whose worker builds
  no adapter, so orders work with the GenAI host down.
- **Screen and print paint the same pixels.** The Python and TypeScript painters and artwork drawers are
  byte-identical: only + - * / and sqrt, in the same order. Gate 7 and `fixtures/artwork/parity.json` check it. Any
  change to one side changes the other in the same commit. What the screen and the thumbnails add on top is not
  printed (Nishant): each eye an iris (its colour, a black pupil) under a clear glossy hemisphere, from the head's eye
  circle, and the nose glossy. The print paints the eye and nose masks.
- **A composition JSON is the order record** and the only input to an export.
- **One contract, one backend.** The hosted backend is this backend deployed (AWS Singapore, EC2 x86, Compose), with
  `PETPOP_DEPLOY` choosing cloud, studio or all. The shop only calls out to the cloud.
- **Provider task-creating POSTs are never retried** after an ambiguous failure, so credits are not spent twice.
- **Dog heads.**
  - Heads are quad meshes, exactly symmetric about X = 0, genus 0 and closed. "A fault in the mesh is fixed, not worked
    around" (Nishant).
  - Hand edits and paintings at step 05 are authoritative (Nishant): they are taken in again on every run, and no
    rerun, repair or relabelling may overwrite them.
  - The vector map's node counts are fixed (Nishant). A border that misses its fit is kept as `loose`, never given
    more nodes.
  - An artwork colours a region, placed by anchors on the map; there are no free marks. Check artwork in 3D.
  - Step 06 bakes the colour map as supplied, with the ears attached to one island (Nishant).
  - Every eye is a circle in one of three sizes.
  - Coat colours are the 24 master colours (Nishant), snapped by CIEDE2000.
  - Never delete `var/imports/dog-heads/03-oriented/` or `artefacts/parts`: the step 04 output was once lost and had to
    be rebuilt from step 05.
  - Try a new head step on one head under a memory watchdog before a full run: an unbounded walk once crashed the
    Mac.
- **Library GLBs keep only the base colour** (Nishant). Supplied maps stay in the `.obj.zip` masters.

## Tried and dropped

- **De-lighting head textures** (Nishant rejected the result). Do not reintroduce it.
- **Shared UV templates for heads, and a border-collie topology template**: they squeezed or failed heads. Every breed
  has its own vector map instead.
- **Cutting the ears out as their own UV islands**: artwork must run continuously across face and ears.
- **The ComfyUI concept from the proxy's render or depth, or from a white canvas**: procedural look, shrunken subject.
  IP-Adapter style references overwrote breed identity.
- **Per-view SDXL views, a three-quarter concept for MV-Adapter, Hunyuan3D-2mv turbo, hy3dmlx, fixed "golden" seeds.**
- **RMBG-2.0 for matting**: non-commercial licence. BiRefNet (MIT) is used.

## Open

- Whether app orders are delivered or collected, and the prices (`config/pricing.json` holds placeholders).
- Whether customers choose between the anatomical and pebble part styles.
- Tripo: private generation is unverified with a live key; which side its multiview calls "left"; whether its part
  segmentation beats our own labelling.
- The cat's morph list (12) awaits the hand-made cat mesh.
- Self-hosted profiles: the Stage D IoU gate (0.85), concepts that show the tail, no whiskers in cat concepts.
