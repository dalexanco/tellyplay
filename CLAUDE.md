# tellyplay

Plays a local video on a Google TV from a Mac: Python daemon (`tellyplay/`), Neutralinojs window in React (`ui/`).
Read before changing any behaviour, and keep up to date with the code: the README for usage and accepted formats,
`docs/development.md` for the role of each module, the API and the design choices.

## Commands

```sh
python3 -m venv .venv && .venv/bin/pip install -e .     # setup, Python 3.11 or later; ffmpeg is required, for the tests too
.venv/bin/python -m unittest                            # all tests, about 45 s
.venv/bin/python -m unittest tests.test_player          # a single module; add .Class.test_name for one test
.venv/bin/python -m tests.demo                          # daemon on a fake TV, with sample videos

cd ui && pnpm install
pnpm check                                              # types only
pnpm build                                              # types and Vite build, into ui/build
pnpm dev                                                # in a browser; needs the daemon or the demo running
pnpm app                                                # ui/dist/tellyplay.app
```

- The React code has no tests: check it with `pnpm check`, then on screen with the demo and `pnpm dev`.
  `ui/src/setup.sh` is tested, by `tests/test_setup.py`.
- The demo can simulate incidents (TV disconnected, file refused…): see the header of `tests/demo.py`.
- CI runs the tests, `pnpm check` and `pnpm build`. Pushing a `v*` tag publishes a release: follow "CI and releases" in
  `docs/development.md`, and only when asked to.

## Architecture

- Window and command line → local HTTP API (`server.py`) → `player.py` → `media.py` (ffmpeg) and `tv.py` (pychromecast).
  Without a daemon, the command line uses `Player` directly.
- Each playback lives in its own thread. The TV fetches the file itself, from the `FileServer` that is open during playback.
- The window polls the daemon every second (`ui/src/useDaemon.ts`); `ui/src/native.ts` is the only access to native functions.

## Rules and pitfalls

Playback and files

- The original is never modified and the picture is never re-encoded: copies go to the cache.
- Every file path goes through `media.canonical`, otherwise the resume position is lost (symlinks, letter case, NFC and NFD
  accents).
- ffmpeg and ffprobe get their arguments as a list, never through a shell.
- Do not cache the path to ffmpeg: `Config` looks it up on every use, so a tool installed in the meantime is recognised.

Security

- The API only listens on `127.0.0.1` and refuses requests coming from a website (`_allowed` in `server.py`): do not relax this.
- Nothing is installed without a click, and the command shown is exactly the one that runs. `POST /install` reads nothing from
  the request.

Tests and demo

- The tests block any connection leaving the machine. Use `tests/fake_tv.py`, never a real TV.
- The demo and the daemon use the same port, 8421. To change it: `.venv/bin/python -m tests.demo PORT`, `TELLYPLAY_PORT` for the
  daemon. The window must then be started or built with the same `TELLYPLAY_PORT`.
- To run the daemon without touching the real positions and copies: `TELLYPLAY_DATA` and `TELLYPLAY_CACHE`.
- To simulate a missing tool: `PATH=/usr/bin:/bin` and `TELLYPLAY_EXTRA_PATH=/some/empty/folder`, never by uninstalling it.

Window

- `TELLYPLAY_BIN` and `TELLYPLAY_PORT` are baked into the window at build time (`ui/vite.config.js`).
  A leading `~/` in `TELLYPLAY_BIN` is the home folder of whoever runs the app (`ui/src/native.ts`, `ui/src/setup.sh`):
  releases use it.
- A new native function must be added to `nativeAllowList` in `ui/neutralino.config.json`. Keep `injectGlobals` there.
- Missing tools: the daemon installs ffmpeg (`tellyplay/installer.py`), the app repairs what keeps the daemon from starting
  (`ui/src/setup.sh`, embedded at build time: rebuild the app after changing it). `setup.sh` only looks and writes nothing.
- No menu bar icon: with one, Neutralino 6.11 crashes on quit.
- Tailwind's default colours are disabled: use those in `ui/src/style.css` (`ink`, `soft`, `accent`…).

## Conventions

- Everything is in English, whatever the language of the conversation: code, comments, documentation, text shown to users,
  commits and pull requests. Only the French file names and titles used as test data stay as they are.
- Comments and documentation: short sentences, saying why rather than what.
- Conventional commits: `feat:`, `fix:`, `refactor:`, `docs:`…
- The version is written in three places: `pyproject.toml`, `ui/package.json`, `ui/neutralino.config.json`. A release fails if
  they do not match the tag.
- The repository is meant to be public: no personal data (home folder path, IP address, TV name, title of a video someone owns),
  including in examples and tests.

## README

- It is for people discovering the project: technical details go to `docs/development.md`.
- `docs/screenshots/`: each screen in light and dark, to be redone when the interface changes. Only free films, credited in the
  README, and a made-up TV.

## Icon

- `design/icon.svg`: the approved app icon, "Double lumière" (two nested play triangles, Fluent 2 style). This is the source to
  use wherever the icon appears.
- `ui/icon.svg`: the copy that `ui/scripts/pack.sh` puts in the Mac app and that the window's top bar shows. Copy it again from
  `design/icon.svg` if that one changes.
- No SVG filter (`filter`, blur) in the icon: `sips`, used by `pack.sh`, ignores them. Shadows are made of stacked outlines.
