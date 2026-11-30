# scene-director

Local draft (not published). One Claude Code skill with two jobs:

1. A direction plan per scene: light, ambient life, camera, one big moment, progress indicator, ending in the same world.
2. `scripts/still_check.py`: which seconds of a rendered video are still, and how much the average brightness and warmth of the frame vary (content changes count, not only lighting).

Needs Python 3.8+, numpy and ffmpeg on PATH. The script reads the video and writes nothing.

    python scripts/still_check.py --per-second -- video.mp4

Limits: it measures pixel change, not quality; strong grain can look like motion; very slow drift can look still.
The layer checklist is a heuristic from a small sample, not a tested rule.

Tests: `python tests/test_still_check.py`

License: MIT.
