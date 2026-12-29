# Development

To install and use tellyplay, see the [README](../README.md).

## Code

- `media.py`: analysis, verdict, converted copy, reference frame
- `tv.py`: the only module that talks to the TV, using pychromecast
- `fileserver.py`: serves the file to the TV, for the duration of one playback
- `player.py`: course of a playback, position tracking, retries, interruptions
- `store.py`: positions, chosen TV, log (`state.json`)
- `installer.py`: installs ffmpeg with Homebrew, on request
- `server.py`: local HTTP API; `cli.py`: command line
- `ui/`: Neutralinojs window, in React and Tailwind CSS (colours in `ui/src/style.css`); `ui/scripts/pack.sh` assembles the `.app`

## Interface

```sh
cd ui
pnpm check      # types only
pnpm build      # types and Vite build, into ui/build
pnpm app        # builds ui/dist/tellyplay.app
pnpm dev        # in a browser, without the open dialog or file drop
```

`pnpm dev` does not start the daemon: keep `tellyplay daemon` running in another terminal, or the demo.

`injectGlobals` is essential in `neutralino.config.json`: without it, the page built by Vite has no access to any native
function and believes it is running in a browser.

On macOS, Neutralino 6.11 only emits `filesDropped` for a drop on the title bar: the web view takes the drags over the page
([neutralinojs#1845](https://github.com/neutralinojs/neutralinojs/pull/1845), not merged). The page gets the drop but no path,
so `ui/src/native.ts` reads it from the macOS drag pasteboard with `osascript`.

## Setup assistant

If ffmpeg, Homebrew, Python or the `.venv` is missing, an assistant appears at startup: it shows the command to run and only
runs it on a click. The daemon installs ffmpeg (`tellyplay/installer.py`); whatever keeps the daemon from starting is found by
`ui/src/setup.sh` and repaired by the app.

To simulate a missing tool without uninstalling anything: `PATH=/usr/bin:/bin` and `TELLYPLAY_EXTRA_PATH=/some/empty/folder`.

## Trying it without a TV

```sh
.venv/bin/python -m tests.demo
```

The demo replaces the daemon, on the same port, with a fake TV and sample videos. The header of `tests/demo.py` explains how to
simulate incidents.

## Tests

```sh
.venv/bin/python -m unittest
```

They build real, small videos with ffmpeg and play them on a local fake TV (`tests/fake_tv.py`) that speaks the real Cast
protocol. Any connection leaving the machine is blocked.

## API

| Route | Purpose |
|---|---|
| `GET /status` | tools, TV, current playback |
| `GET /recents`, `DELETE /recents` {path} | videos already started |
| `GET /frame?path=&at=` | frame at the resume position |
| `POST /analyze` {path, audio} | verdict and fixes |
| `POST /play` {path, device, at, audio, convert} | without `at`, resumes at the last position |
| `POST /control` {action, value} | `pause`, `resume`, `stop`, `seek` (absolute), `skip` (relative) |
| `POST /device` {ip}, `POST /rescan` | choose and search for TVs |
| `POST /install`, `DELETE /install` | installs ffmpeg with Homebrew, or cancels; progress in `/status` |
| `GET /events?since=` | log |
| `GET /cache`, `DELETE /cache` | converted copies |

Phases of a playback: `idle`, `analyzing`, `converting`, `starting`, `playing`, `paused`, then `finished`, `stopped`, `cut`,
`rejected` or `error`. Requests coming from a website are refused.

## Design choices

- No media server: one file at a time, one TV at a time.
- The daemon is a child process of the app, without launchd. Quitting the app stops the film and keeps the position.
- Converted copies stay in the cache until it is emptied from the activity page.
- Neutralinojs window: lightweight, gives the full path of a dropped file, no Rust or Go to install.
- Out of scope for now: Windows and Linux, several TVs at once, re-encoding the picture, extracting subtitles.

## Why not the catt command

From reading the code of catt 0.13.3:

- `catt cast` quits on the first `IDLE` or `UNKNOWN` state, even a brief one, which shuts down the file server;
- its server handles only one request at a time;
- it ignores the error sent by the TV when it refuses a file, hence the exit code 0.

tellyplay therefore uses the same library, pychromecast, directly. With catt, playback would stop without an error; whether this
is really the cause is still to be confirmed on a real TV.
