# Changelog

## 0.1.0 (unreleased)
- First local draft: scene-director skill and still_check.py.
- Docs: brightness and warmth ranges are frame averages and do not isolate lighting.
- Skill: a single still second is reported, not treated as a problem.
- Fix: a frozen frame with equal brightness but different colours (half red, half grey) was reported `flat` and escaped `--fail-above`; flat now looks at each colour channel (same threshold).
- Fix: decode errors on a damaged file were dropped when ffmpeg exited 0; now a `warning:` line and `decode_warnings` in JSON (exit code unchanged).
- Fix: error messages are one line, with control and bidi characters escaped and ffmpeg's exit code signed.
- Fix: device names and URL or protocol strings are refused with the right reason.
- Fix: no `__pycache__` is written into the plugin folder.
- Fix: a per-user ffmpeg (winget, scoop) was refused when running from the home folder or a drive root. From those folders only an ffmpeg in the current folder itself is refused; project folders keep the old rule.
- Skill and docs: what `flat` and `warning:` mean, a file name with a single quote, and the limits found in the first break round.
- Known limits: periodic changes at the 0.2 s sampling step, whole-second runs, faint frozen frames reported `flat`, the skill command fails when the plugin path contains a space.
- Known limits: a very small mover (about 24 px on a 540x960 frame) and a slow colour shift read as still (the shift still shows in the warmth range).
