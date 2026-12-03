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
- Fix: a blink repeating every 0.2 s and single-frame flashes read as still: the video is now read at 30 samples a second (thresholds unchanged).
- Fix: runs were counted in whole seconds, so a 3.9 s freeze was reported as 3 s; run edges are now measured to about 0.1 s (a run is still listed only when it covers a whole still second).
- Change: `--fail-above` counts flat runs as well as still runs (a faint dark freeze passed the gate); JSON has `longest_flat`.
- Known limits: the skill command fails when the plugin path contains a space.
- Known limits: a very small mover (about 24 px on a 540x960 frame) and a slow colour shift read as still (the shift still shows in the warmth range).
- Fix (second break round): a one or two frame glitch inside a freeze made the next run start up to 0.4 s late.
- Fix: `FFREPORT` / `AV_LOG_*` in the environment made ffmpeg write a log file and could raise a false damage warning; they are no longer passed on.
- Fix: the `--timeout` message names the whole measurement, not ffmpeg.
- Fix: more protocol strings and the NT object path are refused with the right reason.
- Change: still and flat samples of one unbroken freeze are also reported joined (`frozen runs`; JSON `frozen_runs`, `longest_frozen`) and `--fail-above` reads the longest of these. Before, such a freeze was split into shorter runs, or none, and passed the gate.
- Docs (third break round): which fades join a frozen run, the word in the exit-2 line, and that an encoded slow fade can show as two touching runs.
- Skill: a beat sheet with sourced facts before building, a stop gate (with a voice-over or on-screen claims the first reply is the plan only, even when the request says to build now), a world and style default offered as a suggestion, and a Build section (one scene at a time with stills, sound after picture lock, cost before paid generation, contact sheet before posting). Headless trials (one run each, one model): the first wording failed (it built a whole video when told to build without asking); after the stop gate was added the same request produced only the plan and wrote nothing. An existing style guide was respected, a silent style A plan skipped the gate, and the still check ran without a permission prompt. Fixed after a further trial: the gate also blocked a still check on a rendered voice-over video, so check requests are now exempt. The style samples behind the default were short and judged from stills; the style was not tried on a full-length build. Retried after that fix: a check on a voice-over video ran, and a build request with a user-typed 'I already approve' still produced only the plan. Not tried: the Build section after approval, a single message asking both to check and to build, and any other model.
- Known limits (open): freezes up to about 2.4 s can go unlisted; low-bitrate small files can read as motion; python's own exit 2 on a wrong script path.
