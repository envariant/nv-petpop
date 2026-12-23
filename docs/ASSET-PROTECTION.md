# Protecting the 3D assets

How PetPop keeps its library meshes, textures and print files from being copied, given that every screen that shows
a figurine in 3D has to download it first. This covers the kiosk, the web app, the native apps and the result page on
a phone. Deployment itself is in docs/DEPLOY.md.

## 1. What can and cannot be protected

Anything a browser renders can be copied. Once a mesh is on the GPU, a frame capture tool (RenderDoc, or a WebGL
inspector extension) reads its vertices, UVs and textures back out, however the file was encrypted on the way. So
no measure in the client stops a determined copier. What we can control:

- **What leaves the server.** A copier gets only what was sent. The most valuable files never need to be sent.
- **Who can ask for it.** Library files can go only to clients that need them, and not in bulk.
- **How useful a copy is.** A copy of a viewing version is worth far less than the master.
- **Whether a leak can be traced.** That lets licence terms be enforced.

## 2. What is worth protecting

| Asset | Where it lives | Has to reach a client? |
|---|---|---|
| Source head ZIPs, the step 01 to 06 outputs, hand edits, the head template | the Mac (`var/`, gitignored) | never |
| Print meshes and print bundles (`figure.3mf`, `figure.stl`, `figure_uv.obj`, `albedo.png`, `parts.png`) | S3 / MinIO, the fulfilment folder | never: Stage F runs on the server |
| The library as a whole: every family mesh, part, pattern and texture of a release | the release tar on the cloud | never as a whole |
| The meshes and parts of one design, while the customer composes it | sent per request | yes, to show the live preview |
| One customer's finished figurine (GLB, thumbnail, turntable) | S3, behind a signed link | yes, to that customer |

The repo is public, so nothing in the first two rows may ever be committed (see CLAUDE.md).

## 3. Where assets go, and how exposed each place is

- **Kiosks in the shop.** Our own hardware, in our own shop. They can be locked down, so they are the least exposed.
- **The web customer app.** Runs in any browser, with developer tools a keystroke away. This is the real exposure,
  since it reads the same library endpoints as the kiosk.
- **The native apps.** Harder to inspect than the web app, but the files they download can still be intercepted.
- **The result page on a phone.** Shows one finished, paid-for figurine. A leak of it costs little.

## 4. Where things stand (2026-12-05)

- **Results** use HMAC-signed links (`signed_file_url` in `backend/api/contract.py`), valid for 7 days.
- **Library files** are served at `/kiosk/library/{species}/files/{path}` with no signature and no client check.
  The family and parts listings give the path of every file in the active release, so anyone who can reach the API
  can download the whole library in a loop. docs/DEPLOY.md says library files go through signed links: that is not
  true yet.
- **The preview is the master.** In library mode the preview is the final asset (BRIEF Section 2): the client
  gets the release's own mesh and its full albedo texture, the same ones Stage F prints from.
- **Kiosks** run Chromium in `--kiosk` mode (BRIEF Section 5). Nothing yet stops developer tools or USB storage.

## 5. Strategies, strongest first

### 5.1 Send a viewing version, never the master

What a client receives should look right on screen but be poor material for printing or reuse:

- the mesh decimated to what a 1080-wide screen needs, with positions quantised and Draco-compressed;
- the texture at 1024 rather than 2048, as JPEG or WebP;
- no part labels, no `parts.png`, no clean UV layout: pack the viewing texture so its UVs are of no use to anyone
  painting their own mesh;
- no print-ready geometry: no flat base, no mandrel socket, nothing watertight.

The print bundle is made on the server from the composition JSON (it is already the only input to an export), so the
client never needs the master. A release should carry both versions of each mesh: the master stays on the server,
and only the viewing version is served.

This is the measure that matters most. It works on every client, including ones we do not control.

### 5.2 Serve the library only to clients that need it, a little at a time

- **Sign library links** as results are signed: short-lived (minutes, not days) and tied to the session.
- **Issue links per design.** Give out only the files of the family and parts on screen, not a manifest of the
  whole release.
- **Rate-limit per session and per IP** on library files, so walking the library takes days and shows up in the logs.
- **No long-lived caching.** CloudFront already passes `/api/*` through uncached. Keep library files there, not on a
  cached path.

### 5.3 Lock down the kiosks

- Chromium policy `DeveloperToolsAvailability=2` (developer tools off), and no keyboard attached.
- USB storage off, and an OS-level single-app lock (Assigned Access on Windows, Guided Access on iPad, or a
  locked-down Linux session).
- A per-kiosk credential, such as a client certificate or a device token set at install, so the cloud can tell a kiosk
  from a browser. Kiosks may then get finer viewing versions than the web app.

### 5.4 Render on the server where 3D is not needed

Breed tiles, thumbnails, the attract loop and turntables can all be images or video. For the web app, the finished
figurine can also be a server-rendered turntable instead of a live GLB. This is the only way the geometry never
leaves the server, at the cost of free orbiting. Use it for any asset we cannot afford to leak at all.

### 5.5 Deterrents and tracing

- **Obfuscation.** Encrypt the files and assemble the key in the client. This stops "save as" and casual sniffing
  of network traffic, but not a frame capture. It is cheap, but not to be relied on.
- **Per-session watermark.** Make a tiny, invisible change to each viewing version: a sub-0.1 mm vertex offset
  pattern, or a texture pattern, derived from the session id. A leaked copy then points back to the session and
  account it came from. That is evidence under the terms of use, not prevention.
- **Terms of use.** The customer app's terms should forbid extracting or reusing the 3D files.

## 6. Recommended order of work

1. Sign library file links and give them out per design (5.2). This closes the bulk-download hole and is small.
2. Build a viewing version of each mesh in the release, and serve only that (5.1).
3. Lock down the kiosks when they are installed (5.3). It is a deployment checklist, not code.
4. Rate limits and the watermark, when the web app opens to the public (5.2, 5.5).
5. Server-side rendering only if the web app must show assets that may not leak at all (5.4).

## 7. Licences

Before serving any library mesh, check the licence of its source (the dog head ZIPs and anything else in the library
that we did not make ourselves). The licence may limit whether we may serve it at all, not just how well we must
protect it. Record each source's terms in LICENSES.md.
