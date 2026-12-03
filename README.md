# scene-director

Direct each scene of a short video before you build it, and find the seconds of the render where nothing moves. One Claude Code skill:

1. A direction plan per scene: light, ambient life, camera, one big moment, progress indicator, ending in the same world; with a voice-over, a beat sheet with sourced facts, then building one approved scene at a time.
2. `scripts/still_check.py`: which seconds of a rendered video are still, and how much the average brightness and warmth of the frame vary (content changes count, not only lighting).

## Install

Install from the marketplace (to try it without installing: `claude --plugin-dir /path/to/scene-director`).

```
/plugin marketplace add msamkari/samkari-plugins
/plugin install scene-director@samkari-plugins
```

## Requirements

| What | Licence | Install |
|---|---|---|
| Python 3.8+ | PSF | python.org or your package manager |
| numpy | BSD-3-Clause | `python -m pip install numpy` |
| ffmpeg on `PATH` | LGPL or GPL, depending on the build you install | Windows `winget install Gyan.FFmpeg`, macOS `brew install ffmpeg`, Debian/Ubuntu `sudo apt install ffmpeg` |

ffmpeg is run as a separate program; this plugin does not bundle or link it. The script reads the video and writes nothing.

    python scripts/still_check.py --per-second -- video.mp4

Limits:

- It measures pixel change, not quality. Strong grain can look like motion; very slow drifts, very small movers and very faint changes can look still.
- The video is read at 30 samples a second: a single-frame flash in a 60 fps video can be missed.
- A still or flat run is listed only when it covers a whole still or flat second, so a freeze of up to about 2.4 s can go unlisted, depending on where it falls. Edges are usually within 0.1 s, but a slow pan just before a freeze can add up to 0.4 s. A last partial second counts as one.
- Still and flat are also listed together as `frozen runs`, which is what `--fail-above` reads, so a freeze that moves between the two (a very slow fade into a black hold; a quicker fade counts as motion) is one run. Any change, even for one sample, still ends a run. In an encoded file a slow fade can step, so one freeze may show as two runs that touch, each counted on its own by `--fail-above`.
- On small or low-bitrate files, keyframe pulses and grain can read as motion. A gap in the timestamps reads as a still run.
- `--timeout` (600 s) covers the whole measurement; about 10x real time was seen on a small video, so very long videos need more.
- Exit 2 is a finding only with the stderr line `still_check: longest ... run`; python also exits 2 when it cannot open the script.
- A frozen frame with very low contrast (for example a faint dark scene) is listed as `flat`, not still; `--fail-above` counts it either way.
- A damaged file that ffmpeg can partly decode exits 0 with a `warning:` line. A file cut without any decode error is not detected.
- With several video streams, ffmpeg picks one and the output does not say which.
- The skill's command fails when the plugin's own install path contains a space (seen live: the quoted retry needs a manual approval).
- The skill calls `python` (not `python3`) and does not take a file name containing a single quote.
- ffmpeg is refused when it sits in the current folder or below it. The "below it" part is not applied from the home folder, a folder above it or a drive root, so per-user installs (winget, scoop) work there; an ffmpeg that PATH already points to below one of those folders is trusted. The home folder is read from the environment (`USERPROFILE` / `HOME`), which is trusted.

The layer checklist is a heuristic from a small sample, not a tested rule.

Tests: `python tests/test_still_check.py`

## Privacy

The script makes no network calls and sends no telemetry. The skill runs inside your Claude Code session, so the script's output and any project file Claude reads go to the model like anything else you open there.

## License

MIT.
