# tellyplay

Plays a local video on a Google TV from a Mac: Python daemon (`tellyplay/`), Neutralinojs window in React (`ui/`).
Read before changing any behaviour, and keep up to date with the code: the README for usage and accepted formats,
`docs/development.md` for the role of each module, the API and the design choices.

## Commands

```sh
python3 -m venv .venv && .venv/bin/pip install -e .     # setup; ffmpeg is required, for the tests too
.venv/bin/python -m unittest                            # all tests, about 45 s
.venv/bin/python -m unittest tests.test_player          # a single module
.venv/bin/python -m tests.demo                          # daemon on a fake TV, with sample videos

cd ui && pnpm install
pnpm check                                              # types only
pnpm build                                              # types and Vite build, into ui/build
pnpm app                                                # ui/dist/tellyplay.app
```

The interface has no tests: check it with `pnpm check`, then on screen with the demo and `pnpm dev`.

## Architecture

- Window and command line → local HTTP API (`server.py`) → `player.py` → `media.py` (ffmpeg) and `tv.py` (pychromecast).
  Without a daemon, the command line uses `Player` directly.
- Each playback lives in its own thread. The TV fetches the file itself, from the `FileServer` that is open during playback.
- The window polls the daemon every second (`ui/src/useDaemon.ts`); `ui/src/native.ts` is the only access to native functions.

## Rules and pitfalls

- The original is never modified and the picture is never re-encoded: copies go to the cache.
- Every file path goes through `media.canonical`, otherwise the resume position is lost (symlinks, NFC and NFD accents).
- ffmpeg and ffprobe get their arguments as a list, never through a shell.
- The API only listens on `127.0.0.1` and refuses requests coming from a website (`_allowed` in `server.py`): do not relax this.
- The tests block any connection leaving the machine. Use `tests/fake_tv.py`, never a real TV.
- The demo and the daemon use the same port, 8421. To change it: `python -m tests.demo PORT`, `TELLYPLAY_PORT` for the daemon.
- `TELLYPLAY_BIN` and `TELLYPLAY_PORT` are baked into the window at build time (`ui/vite.config.js`).
- A new native function must be added to `nativeAllowList` in `ui/neutralino.config.json`. Keep `injectGlobals` there.
- Missing tools: the daemon installs ffmpeg (`tellyplay/installer.py`), the app repairs what keeps the daemon from starting
  (`ui/src/setup.sh`, embedded at build time: rebuild the app after changing it). `setup.sh` only looks and writes nothing.
- Nothing is installed without a click, and the command shown is exactly the one that runs. `POST /install` reads nothing from
  the request.
- Do not cache the path to ffmpeg: `Config` looks it up on every use, so a tool installed in the meantime is recognised.
- To simulate a missing tool: `PATH=/usr/bin:/bin` and `TELLYPLAY_EXTRA_PATH=/some/empty/folder`, never by uninstalling it.
- No menu bar icon: with one, Neutralino 6.11 crashes on quit.
- Tailwind's default colours are disabled: use those in `ui/src/style.css` (`ink`, `soft`, `accent`…).
- The version is written in three places: `pyproject.toml`, `ui/package.json`, `ui/neutralino.config.json`.

## Conventions

- Documentation, comments and commit messages in English, text shown to users in French: see `.claude/rules/english-docs.md`.
- Conventional commits: `feat:`, `fix:`, `refactor:`, `docs:`…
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
- `design/icons/`: the ideas explored and their boards (`planche.html`), kept as an archive, in French and under the former name.
