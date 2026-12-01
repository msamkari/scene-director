# scene-director

Local draft (not published). One Claude Code skill with two jobs:

1. A direction plan per scene: light, ambient life, camera, one big moment, progress indicator, ending in the same world.
2. `scripts/still_check.py`: which seconds of a rendered video are still, and how much the average brightness and warmth of the frame vary (content changes count, not only lighting).

Needs Python 3.8+, numpy and ffmpeg on PATH. The script reads the video and writes nothing.

    python scripts/still_check.py --per-second -- video.mp4

Limits:

- It measures pixel change, not quality. Strong grain can look like motion; very slow drifts, very small movers and very faint changes can look still.
- Samples are 0.2 s apart: a blink that repeats every 0.2 s (or a divisor of it) and a 1-2 frame flash can be missed.
- Runs are counted in whole one-second slots: a freeze can be reported up to about 1 s shorter than it is, so `--fail-above N` can pass a freeze of almost N+1 s. A last partial second counts as one in the second counts.
- A frozen frame with very low contrast (for example a faint dark scene) is reported `flat`, not still, and `--fail-above` ignores it.
- A damaged file that ffmpeg can partly decode exits 0 with a `warning:` line. A file cut without any decode error is not detected.
- With several video streams, ffmpeg picks one and the output does not say which.
- The skill's command fails when the plugin's own install path contains a space (seen live: the quoted retry needs a manual approval).
- The skill calls `python` (not `python3`) and does not take a file name containing a single quote.
- ffmpeg is refused when it sits in the current folder or below it. The "below it" part is not applied from the home folder, a folder above it or a drive root, so per-user installs (winget, scoop) work there; an ffmpeg that PATH already points to below one of those folders is trusted.

The layer checklist is a heuristic from a small sample, not a tested rule.

Tests: `python tests/test_still_check.py`

License: MIT.
