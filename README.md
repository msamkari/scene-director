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
- A still or flat run is listed when it is measured at 1.0 s or longer, wherever it falls against the whole seconds. Edges are usually within 0.1 s, but a slow pan just before a freeze can add up to 0.4 s.
- Still and flat are also listed together as `frozen runs`, which is what `--fail-above` reads, so a freeze that moves between the two (a very slow fade into a black hold; a quicker fade counts as motion) is one run. Two runs that touch, with no sample visibly different from the one before it and only a little, faint change over 0.4 s (an encoder stepping a slow fade), are joined; so can a faint movement between two holds. A hard cut, a dissolve of a large area or something small appearing with clear contrast separates runs. A very small movement (a mouth, a clock hand) can still read as still.
- On small or low-bitrate files, keyframe pulses and grain can read as motion. A gap in the timestamps reads as a still run.
- `--timeout` (600 s) is the longest wait for a new frame from ffmpeg, not a limit on the whole run; videos up to 6 hours are measured. Inside Claude Code the Bash tool has its own time limit, so long videos run in the background.
- Exit codes: 0 ran, 3 the longest frozen run is above `--fail-above` (changed in 0.1.1, was 2), 1 tool error. Python itself exits 2 when it cannot open the script, so 2 never means a finding.
- A frozen frame with very low contrast (for example a faint dark scene) is listed as `flat`, not still; `--fail-above` counts it either way.
- A damaged file that ffmpeg can partly decode exits 0 with a `warning:` line. A file cut without any decode error is not detected.
- With several video streams, ffmpeg picks one and the output does not say which.
- The skill's command fails when the plugin's own install path contains a space (seen live: the quoted retry needs a manual approval).
- The plan-first rule lives in the skill, so it applies only when the skill is loaded. With the 0.1.1 description haiku did not load it for a "check this and build it now" message (2 of 2). With the 0.1.2 description haiku and sonnet loaded it and stopped at the plan for that message (3 of 3 each, headless, skill load approved), but haiku still did not load it for an Arabic build-only message (0 of 2) and built; naming the skill is still the sure way.
- The skill calls `python` (not `python3`) and does not take a file name containing a single quote.
- ffmpeg is refused when it sits in the current folder or below it. The "below it" part is not applied from the home folder, a folder above it or a drive root, so per-user installs (winget, scoop) work there; an ffmpeg that PATH already points to below one of those folders is trusted. The home folder is the one the operating system records for the account; `USERPROFILE` / `HOME` are ignored. `PATH` itself is trusted.

The layer checklist is a heuristic from a small sample, not a tested rule.

Tests: `python tests/test_still_check.py`

## Privacy

The script makes no network calls and sends no telemetry. The skill runs inside your Claude Code session, so the script's output and any project file Claude reads go to the model like anything else you open there.

## License

MIT.
