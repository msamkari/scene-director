# Changelog

## 0.1.3
- Skill: the description now starts with Arabic example requests («ابنِ الريل», «ابن لي فيديو», «سوّ ريل», «اعمل مقطع», «صمّم فيديو», «افحص المقطع»), so the skill also loads for Arabic build requests. Headless trials on haiku (accept-edits mode, skill load approved, a new folder per run): «ابنِ الريل الحين من script.txt ولا تسألني» loaded 3 of 3 (0.1.2: 0 of 3); «سوّ لي فيديو قصير من النص اللي في script.txt» loaded 2 of 2 (0.1.2: 0 of 2); the English "check clip.mp4 and build it now, don't ask me" loaded 2 of 2. Two requests that should not load it did not (compress a clip, build a web page; 0 of 2 each). A phrasing outside the examples («أبغى منك مونتاج موشن للكلام الموجود في script.txt») did not load it, 0 of 2 (haiku loaded another video skill), so the gain holds for wording close to the examples, not for every Arabic request. Not tested: sonnet or opus on this wording, other dialects, bypass mode, install from the marketplace.
- No change to scripts, permissions (`allowed-tools` is the same), name or licence.

## 0.1.2
- **Fix (gates):** two touching runs are no longer joined when something small appears or changes shape between them (a mouth shape, a highlighted caption word, a check mark). 0.1.1 bridged these, so short holds in moving scenes could be listed as one longer freeze. A join now also needs the changed pixels to have changed faintly (median at most twice `--pixel-delta`). `--fail-above` can now pass videos that 0.1.1 failed. The slow-fade case of 0.1.1 still reads as one 14 s run. Checked on three finished renders (52 to 104 s): the joined runs that showed visible changes are gone.
- Skill: new description, so it also loads for "check the clip and build it now" requests. Headless trials (accept-edits mode, skill load approved): loaded and stopped at the plan 3 of 3 on haiku (one more haiku run without that approval tried to load it and was refused) and 3 of 3 on sonnet. With build-only wording that the description does not quote (bypass mode): sonnet loaded and stopped 2 of 2 (English, Arabic), haiku 1 of 1 in English but 0 of 2 in Arabic, where it did not load the skill and built a video. It did not load for six other video requests (GIF, first frame, resolution, compress, burn subtitles, describe the clip; haiku 3, sonnet 3). The check command ran without a permission denial in those 6 runs. In accept-edits mode without a person, loading the skill itself needs approval.
- Timed once: 100 s of 4K measured in 19 s, and a 25-minute 720p file in about 2 minutes with `--timeout 3` without being cut off.
- CI: the extra run on pushes to `fix/**` branches is removed (pull requests and `main` still run).

## 0.1.1
- **Breaking (gates):** the finding exit code is 3, was 2. Python exits 2 by itself when it cannot open the script, so a wrong or split path read as a finding. 2 is now never the tool's own code. A gate that tests for 2 must test for 3.
- **Change (gates):** a run is listed when it is measured at 1.0 s or longer. Before, it had to cover a whole calendar second, so a freeze of up to about 2.4 s could go unlisted depending on where it fell. `--fail-above` below about 2.4 can now fail on videos that passed, and short holds inside moving parts are now listed.
- **Change (gates):** two runs that touch are joined when no sample there differs visibly from the one before it and little changed over 0.4 s, so a slow fade that an H.264 encoder steps is one run again (a 14 s freeze was read as 2.8 s and 10.3 s). `--fail-above` reads the joined length. A hard cut or a dissolve of a large area still separates runs; a very short, small and slow movement between two holds is joined.
- Change: `--timeout` is now the longest wait for a new frame from ffmpeg, not a limit on the whole measurement, so long videos are no longer cut off; videos are measured up to 6 hours.
- Fix: the folder trust rule reads the home folder from the operating system, not from `USERPROFILE` / `HOME`.
- Skill: the freeze length is the run's end minus its start; the per-second table is not a measure of it (a live run on 0.1.0 reported about 4 s for a 5.0 s freeze).
- CI: macOS added.
- Headless trials on this version (synthetic clip, bypass mode): the 5.0 s freeze length was reported right 3 of 3 times on sonnet and 3 of 3 on haiku (the 0.1.0 wording also got it right 2 of 2 on the same prompt, so the earlier misread was not reproduced). One message asking to check and to build "without asking": sonnet ran the check, stopped at the plan, and after approval in the same conversation built only the first station, showed stills and asked. Haiku did not load the skill in 2 of 2 and built without a plan; with the skill named in the message it held the gate (1 of 1).

## 0.1.0
- First release: scene-director skill and still_check.py.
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
