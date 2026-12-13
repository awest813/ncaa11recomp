# Deploying the ISO-only NCAA Football 11 launcher

## Playing locally

1. Extract the entire ZIP into a new folder. You need Python 3.9 or later.
2. Open **Play.command** on macOS or **Play.cmd** on Windows. On Linux, or
   to launch manually, run `python3 serve.py --open` in the extracted folder.
   The launcher checks the files before opening the player.
3. Keep the terminal window open during play. If your browser does not open
   or lacks WebGPU, open [the local player](http://127.0.0.1:8622/) in Chrome.
4. Keep using the same address, browser and profile to access your saves.
   Save in the game before closing the tab. Stop the server with Ctrl+C.

For a preview without opening a browser, run `python3 serve.py`.
For a hosted release, upload only the `public/` folder to the configured HTTPS host.

The visitor opens the site, chooses their uncompressed **NCAA Football 11 (USA),
SLUS_219.32 ISO**, and presses **Play**. No BIOS, extracted executable, memory-card
file, account, plugin or compiler is required. The player reads the ISO locally,
extracts and fingerprints the boot executable in memory, and streams disc reads
in bounded chunks. Nothing from the selected ISO is uploaded. Other games,
modified executables and unsupported revisions are rejected.

## Build and package

From the repository, with the existing generated NCAA runtime/toolchain:

```sh
scripts/build_web.sh ncaa11
python3 scripts/package_web.py --build build/web-ncaa11 --out build/deploy-ncaa11
python3 build/deploy-ncaa11/serve.py
```

The output directory must be new. Open `http://127.0.0.1:8622/` for a local preview.
Only deploy the package's `public/` directory. It contains the player HTML,
JavaScript, WebAssembly, tiny boot/fingerprint metadata, precompressed copies,
headers and an asset-checksum manifest. Packaging refuses unexpected preload
content and uses an explicit file allowlist. Do not upload the compiler build
folder: it also contains private audit saves and game-derived files.

## Hosting requirements

Serve over HTTPS, with these headers on the HTML and runtime responses:

```text
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Embedder-Policy: require-corp
Cross-Origin-Resource-Policy: same-origin
```

Serve `.wasm` as `application/wasm`, `.js` as JavaScript and `.data` as
`application/octet-stream`. Preserve normal 404s; do not rewrite missing runtime
files to the HTML page. `_headers` is included for hosts that honor that format;
other hosts need equivalent configuration. Keep all player assets together on
the same origin. Deploy them atomically and revalidate caches on updates.

The included `nginx.conf` serves `/usr/share/nginx/html` on port 8080; put the
contents of `public/` there and terminate HTTPS at the front proxy. It uses
[`gzip_static`](https://nginx.org/en/docs/http/ngx_http_gzip_static_module.html),
so Nginx must have that module. Run `nginx -t` on the deployment host. The header
configuration uses [`add_header … always`](https://nginx.org/en/docs/http/ngx_http_headers_module.html).
Nginx is not required if the static host provides the same behavior. The local
Python preview is for testing, and does not provide public HTTPS.

The uncompressed Wasm artifact is about 32 MB; choose a host that accepts its
actual size shown in `release.json`. Servers that support the provided gzip
files can reduce transfer size. Do not serve a `.gz` file as Wasm without the
correct `Content-Encoding: gzip`. No disc hosting, Range endpoint, write API,
room service or application backend is required for this release.

## Release checks

From the repository, run `python3 scripts/check_web_deployment.py https://your-host/`
to check headers, MIME types, preload size and the absence of server game data.
This does not replace the browser checks below.

Use a fresh browser profile on the deployed HTTPS origin. Confirm that the
launcher reports no unsupported-browser or isolation errors, choose the ISO,
press Play, and reach the title/menu and a live game. Confirm that no ISO or
executable is requested from the server and that no disc data is uploaded.
Try a wrong-game ISO and cancel/reselect the file picker. Save through the
game, reload, select the ISO again, and verify the saved profile/card loads.
Export a memory-card backup and test its import on a separate test origin.

The browser must support this build's WebGPU, shared memory and Wasm features;
unsupported browsers show the missing capability before Play. Local file access
is intentionally not persisted across reloads. Saves belong to the site's
origin, so moving to a new domain requires exporting/importing the card. The
runtime generates the blank card itself; the game may ask to format it.

Offline mode coverage, sustained speed and audio quality still have open gates
in the repository's `docs/ncaa-football-11-status.md`. Packaging does not establish
full game compatibility. Remote invitations are hidden in the public ISO-only
launcher; local keyboard, touch and gamepad support remains available.
