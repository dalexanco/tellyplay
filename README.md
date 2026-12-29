<div align="center">

<img src="design/icon.svg" alt="tellyplay icon: two nested play triangles" width="180">

# tellyplay

**Drop a video on your Mac, watch it on your TV.**

The right format, the right language, and playback resumes where you left off.

[Installation](#installation) · [Usage](#usage) · [Formats](#formats) · [Development](docs/development.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/playback-dark.png">
  <img src="docs/screenshots/playback-light.png" alt="tellyplay while a film is playing: picture, time left, seek bar, pause and 30-second skips" width="760">
</picture>

</div>

## Why tellyplay

Sending a video file to a Google TV can fail without any explanation: subtitles embedded in an MP4 are enough. tellyplay checks
the file before sending it and fixes what gets in the way.

- **Ready for the TV**: when needed, a compatible copy is prepared. The picture is not re-encoded and the original is never modified.
- **Resume**: the position is kept, even if playback is interrupted or stopped from the remote.
- **Choice of language**: for files with several audio tracks.
- **All local**: from the Mac to the TV, with no account and no media server.
- **Window or terminal**: a Mac app, and the `tellyplay` command.

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/home-dark.png">
        <img src="docs/screenshots/home-light.png" alt="Home: drop zone and list of videos to resume">
      </picture>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/file-dark.png">
        <img src="docs/screenshots/file-light.png" alt="Analyzed file: planned fixes and choice of language">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center">Resume a video you started</td>
    <td align="center">See what will be fixed, choose the language</td>
  </tr>
</table>

## Installation

You need a Mac and a Google TV, or a TV with Chromecast built in, on the same network, as well as:

- Python 3.11 or later;
- ffmpeg: `brew install ffmpeg`;
- for the window, Node.js 22.12 or later and [pnpm](https://pnpm.io/installation).

```sh
git clone https://github.com/dalexanco/tellyplay.git
cd tellyplay
python3 -m venv .venv
.venv/bin/pip install -e .
```

Then, to build the Mac app:

```sh
cd ui
pnpm install
pnpm app
open dist/tellyplay.app
```

On startup, the app checks that nothing is missing. If Python, ffmpeg or the `.venv` environment is not there, an assistant shows
the command that fixes it and only runs it if you click **Installer** (install). Only Homebrew has to be installed separately,
from [brew.sh](https://brew.sh).

> [!IMPORTANT]
> The app needs the repository folder to work. If you move it, run `pnpm app` again.

## Usage

The app and the command are in French for now.

### In the window

1. Choose your TV, at the top right.
2. Drop a video, or click **Ouvrir…** (open).
3. Click **Lire sur la TV** (play on the TV).

Closing the window only hides it: the film goes on, and the Dock icon brings the window back. Quitting the app stops the film and
keeps the position.

### In the terminal

From the repository folder:

```sh
source .venv/bin/activate

tellyplay scan                         # finds TVs, and remembers it if there is only one
tellyplay film.mkv                     # plays, offering to resume
tellyplay film.mkv --at 12:30          # starts at 12 min 30 s
tellyplay film.mkv --audio 1           # second audio track
tellyplay film.mkv --check             # analysis only, without talking to the TV
```

If the app is open, the command hands playback over to it and returns.

## Formats

| | Played as is | Fixed in a copy | Refused |
|---|---|---|---|
| **Container** | MP4 | MKV, MOV and others | |
| **Video** | 8-bit H.264 | | HEVC, AV1, 10-bit… |
| **Audio** | mono or stereo AAC | AC3, 5.1… | |
| **Subtitles** | none | removed | |

<details>
<summary>How the copy is prepared, and what was verified on a TV</summary>

<br>

The copy is equivalent to:

```sh
ffmpeg -i in.mkv -map 0:V:0 -map 0:a:0 -c:v copy -c:a aac -b:a 192k -ac 2 -sn -movflags +faststart out.mp4
```

Observed on a Google TV:

- verified: H.264 High 4.1, from 720×406 to 1920×1080, with stereo AAC;
- an MP4 with `mov_text` subtitles does not play, the same file without them does;
- never tested on their own: AAC 5.1, AC3 in an MP4, MKV sent directly, HEVC and 10-bit.

The TV sometimes refuses to open the player even though it is visible: tellyplay tries three times.

</details>

## Where is my data

Everything stays on the Mac:

- `~/Library/Caches/tellyplay`: the copies, which you can delete from the **Activité** (activity) page;
- `~/Library/Application Support/tellyplay`: the positions, the chosen TV and the log.

## Limitations

One TV at a time, on Mac only. The picture is not re-encoded, and subtitles are not displayed.

## Contributing

For a problem or an idea, open an [issue](../../issues), with the log from the **Activité** page if playback fails. Read it first:
it contains file names and your TV's address. The code, the API and the tests are described in
[docs/development.md](docs/development.md).

## Credits

tellyplay relies on [PyChromecast](https://github.com/home-assistant-libs/pychromecast), [FFmpeg](https://ffmpeg.org) and
[Neutralinojs](https://neutralino.js.org). The screenshots show [Sintel](https://durian.blender.org) and
[Big Buck Bunny](https://peach.blender.org), © Blender Foundation, licensed under
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/); the images are cropped.

## License

© 2026 Dalexanco. tellyplay is licensed under [CC BY 4.0](LICENSE): you may use, modify and share it, even commercially, as long as
you credit the author and indicate your changes.
