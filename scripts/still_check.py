# -*- coding: utf-8 -*-
"""still_check.py - measure the seconds of a video in which (almost) nothing on screen changes.

Reads the video at 30 samples a second and a small size, and compares each sample with the ones 1/30 s, 0.2 s and
0.4 s before it.
For every second it reports:
  changed  share of pixels that changed by more than --pixel-delta (largest value in that second)
  area     share of a 6x8 grid of cells with a visible change (small = local life, large = camera move or cut)
  state    still  (changed < --still), small (changed, area < --wide-area), wide (area >= --wide-area),
           flat   (almost no contrast in any colour channel and nothing changes: reported apart, not counted as still)
A still or flat run is listed when it covers at least one whole still or flat second; its start and end are then
measured sample by sample (usually to about 0.1 s). Frozen runs are the same measurement with still and flat taken
together, so a freeze that moves between the two is one run; --fail-above applies to the longest frozen run.
Exit 2 is a finding only with the `still_check: longest ... run` line on stderr.
It also reports how much the mean brightness and the warmth (red minus blue) vary over the whole video.
Brightness and warmth are frame averages, so content changes move them as much as lighting does.
These are measurements, not a verdict on quality.

Usage
  still_check.py [options] VIDEO

Exit codes: 0 ran (and is within --fail-above, if given), 2 the longest frozen (still and/or flat) run exceeds --fail-above,
1 tool error. A `warning:` line on stderr means ffmpeg reported decode errors and the numbers may cover only
part of the file. Needs: numpy and ffmpeg on PATH. Reads the video, writes nothing.
"""
import argparse
import collections
import json
import os
import signal
import subprocess
import sys
import threading

sys.dont_write_bytecode = True  # "writes nothing": no __pycache__ in the plugin folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

FPS = 30         # samples per second
LAGS = (1, 6, 12)  # compare with 1/30, 0.2 and 0.4 s before (one lag alone misses a blink with that period)
W, H = 108, 192  # analysis size (aspect does not matter: only differences are measured)
GRID_X, GRID_Y = 6, 8
CELL_MIN = 0.02  # share of a cell's pixels that must change for the cell to count
FLAT_STD = 3.0   # a frame is flat when every colour channel's standard deviation is below this
# common video containers only, so a list / playlist text file renamed to .mp4 is refused by ffmpeg itself
FORMAT_WHITELIST = ("mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,flv,mpeg,ogg,asf,gif,apng,"
                    "m4v,h264,hevc,mpegvideo,ivf,nut,mxf,dv")
PLAYLIST_EXTS = (".m3u8", ".m3u", ".ffconcat", ".txt")


def kill_tree(proc):
    """Stop the process this script started (by PID, never by name) and its children."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=20)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def ffmpeg_env():
    """The environment without ffmpeg's logging variables: FFREPORT makes it write a log file."""
    return {k: v for k, v in os.environ.items()
            if k.upper() != "FFREPORT" and not k.upper().startswith("AV_LOG_")}


def frames(np, ffmpeg, video, timeout, notes):
    """Yield RGB frames (H, W, 3) at FPS. Raises ToolError on ffmpeg failure.

    Errors ffmpeg printed although it finished with exit 0 are appended to notes.
    """
    cmd = [ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-format_whitelist", FORMAT_WHITELIST,
           "-i", video, "-an", "-sn", "-vf", "fps=%d,scale=%d:%d:flags=area" % (FPS, W, H),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    if os.name == "nt":
        group = {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    else:
        group = {"start_new_session": True}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            env=ffmpeg_env(), **group)
    errbuf, timed_out = [], []

    def drain():
        errbuf.append(proc.stderr.read(20000))
        proc.stderr.read()

    def on_timeout():
        timed_out.append(True)
        kill_tree(proc)

    t_err = threading.Thread(target=drain, daemon=True)
    t_err.start()
    timer = threading.Timer(timeout, on_timeout)
    timer.start()
    size, count = W * H * 3, 0
    try:
        while True:
            chunk = proc.stdout.read(size)
            if len(chunk) < size:
                break
            count += 1
            yield np.frombuffer(chunk, np.uint8).reshape(H, W, 3)
    finally:
        timer.cancel()
        try:
            proc.stdout.close()
        except OSError:
            pass
        if proc.poll() is None:
            kill_tree(proc)
        proc.wait()
        t_err.join(timeout=5)
    msg = errbuf[0].decode("utf-8", "replace").strip() if errbuf else ""
    if timed_out:
        raise C.ToolError("the measurement took longer than --timeout %s s and ffmpeg was stopped" % timeout)
    if proc.returncode != 0:
        code = proc.returncode - (1 << 32) if proc.returncode >= (1 << 31) else proc.returncode  # Windows
        raise C.ToolError("ffmpeg failed (exit %s): %s" % (code, C.one_line(msg, 400) or "no message"))
    if count == 0:
        raise C.ToolError("no frames were decoded from the video%s" % (": " + C.one_line(msg, 400) if msg else ""))
    if msg:
        notes.append(C.one_line(msg, 300))


def grid_area(np, mask):
    ys = np.linspace(0, H, GRID_Y + 1).astype(int)
    xs = np.linspace(0, W, GRID_X + 1).astype(int)
    hit = sum(1 for j in range(GRID_Y) for i in range(GRID_X)
              if mask[ys[j]:ys[j + 1], xs[i]:xs[i + 1]].mean() >= CELL_MIN)
    return hit / float(GRID_X * GRID_Y)


def analyse(np, stream, pixel_delta, still, wide_area):
    """Per-second rows, brightness and warmth series, and still / flat runs from a stream of RGB frames."""
    prev = collections.deque(maxlen=LAGS[-1])
    secs = {}
    luma_all, warm_all = [], []
    flats, quiet, held = [], [], []   # per sample: flat frame, still by all lags, same as the sample before
    n = 0
    for n, rgb in enumerate(stream, 1):
        f = rgb.astype(np.float32)
        luma = f @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        row = secs.setdefault((n - 1) // FPS, {"changed": None, "area": 0.0, "flat": True})
        flat = float(f.std(axis=(0, 1)).max()) < FLAT_STD
        row["flat"] = row["flat"] and flat
        flats.append(flat)
        luma_all.append(float(luma.mean()))
        warm_all.append(float(f[..., 0].mean() - f[..., 2].mean()))
        masks = {k: np.abs(f - prev[-k]).max(axis=2) > pixel_delta for k in LAGS if k <= len(prev)}
        held.append(bool(masks) and float(masks[1].mean()) < still)
        is_quiet = False
        if len(prev) == LAGS[-1]:
            mask = np.logical_or.reduce(list(masks.values()))
            share = float(mask.mean())
            row["changed"] = share if row["changed"] is None else max(row["changed"], share)
            if mask.any():
                row["area"] = max(row["area"], grid_area(np, mask))
            is_quiet = share < still
        quiet.append(is_quiet)
        prev.append(f)
    if n <= LAGS[-1]:
        raise C.ToolError("the video is too short to measure motion (under %.1f s)" % ((LAGS[-1] + 1) / float(FPS)))
    duration = n / float(FPS)
    rows = []
    for sec in sorted(secs):
        r = secs[sec]
        if r["changed"] is None:
            continue
        if r["changed"] >= still:
            state = "wide" if r["area"] >= wide_area else "small"
        else:
            state = "flat" if r["flat"] else "still"
        rows.append({"t": sec, "end": round(min(sec + 1, duration), 1),
                     "changed": round(r["changed"], 4), "area": round(r["area"], 2), "state": state})
    return rows, duration, luma_all, warm_all, runs_of(rows, quiet, held, flats)


def runs_of(rows, quiet, held, flats):
    """Runs [start, end] in seconds: one list for still samples, one for flat ones, one for both together (frozen).

    A sample is quiet when it matches all the earlier samples it is compared with, so a freeze is first seen 0.4 s
    after it starts: the start is walked back over the samples that already matched their neighbour. Only a run
    that covers a whole still or flat second is kept, so short holds inside moving seconds are not listed.
    """
    total = len(quiet)
    # (first, last) measured sample of every second that is still or flat as a whole
    anchors = [(max(r["t"] * FPS, LAGS[-1]), min((r["t"] + 1) * FPS, total) - 1)
               for r in rows if r["state"] in ("still", "flat")]

    def walk(kinds):
        """(kind, [start, end]) of every listed run of quiet samples of one kind."""
        i, last_end = 0, 0
        while i < total:
            if not quiet[i]:
                i += 1
                continue
            kind, j = kinds[i], i
            while j + 1 < total and quiet[j + 1] and kinds[j + 1] == kind:
                j += 1
            start = i
            while start > last_end and i - start < LAGS[-1] and held[start] and kinds[start - 1] == kind:
                start -= 1
            if any(i <= first and j >= last for first, last in anchors):
                last_end = j + 1   # only a listed run blocks the next walk-back; a dropped fragment must not
                yield kind, [round(start / float(FPS), 1), round((j + 1) / float(FPS), 1)]
            i = j + 1

    found = {"still": [], "flat": [], "frozen": [run for _, run in walk([False] * total)]}
    for flat, run in walk(flats):
        found["flat" if flat else "still"].append(run)
    return found


def build_parser():
    p = C.KKParser(prog="still_check.py", description=__doc__.split("\n\n")[0],
                   formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", metavar="VIDEO")
    p.add_argument("--still", type=C.finite_float, default=0.005, help="changed share below which a second is still (default 0.005)")
    p.add_argument("--pixel-delta", type=C.finite_float, default=12.0, help="change (0-255) that counts for a pixel (default 12)")
    p.add_argument("--wide-area", type=C.finite_float, default=0.5, help="grid share from which a change is wide (default 0.5)")
    p.add_argument("--fail-above", type=C.finite_float, default=None, help="exit 2 when the longest frozen (still and/or flat) run exceeds this many seconds")
    p.add_argument("--per-second", action="store_true", help="print one line per second")
    p.add_argument("--timeout", type=C.finite_float, default=600.0, help="stop if the whole measurement takes longer (seconds, default 600)")
    p.add_argument("--format", choices=("text", "json"), default="text")
    return p


def main():
    a = build_parser().parse_args()
    if not (0 < a.still <= 1):
        raise C.ToolError("--still must be above 0 and at most 1")
    if not (0 < a.pixel_delta < 255):
        raise C.ToolError("--pixel-delta must be between 0 and 255")
    if not (0 < a.wide_area <= 1):
        raise C.ToolError("--wide-area must be above 0 and at most 1")
    if not (1 <= a.timeout <= 86400):
        raise C.ToolError("--timeout must be between 1 and 86400")
    if a.fail_above is not None and a.fail_above < 0:
        raise C.ToolError("--fail-above must be >= 0")
    np = C.need_module("numpy")
    ffmpeg = C.find_ffmpeg()
    video = C.existing_file(a.video, "video")
    if os.path.splitext(video)[1].lower() in PLAYLIST_EXTS:
        raise C.ToolError("a playlist or list file is not a video: %s" % a.video)
    notes = []
    rows, duration, luma, warm, runs = analyse(np, frames(np, ffmpeg, video, a.timeout, notes),
                                         a.pixel_delta, a.still, a.wide_area)
    still_runs, flat_runs = runs["still"], runs["flat"]
    longest = round(max([e - s for s, e in still_runs] or [0]), 1)
    longest_flat = round(max([e - s for s, e in flat_runs] or [0]), 1)
    counts = {k: sum(1 for r in rows if r["state"] == k) for k in ("still", "small", "wide", "flat")}

    def spread(v):
        return round(float(np.percentile(v, 95) - np.percentile(v, 5)), 1)

    # never below the one-kind runs: their walk-back can reach a few samples further than the joined one
    longest_frozen = round(max([e - s for s, e in runs["frozen"]] + [longest, longest_flat]), 1)
    result = {"duration": round(duration, 1), "seconds": counts, "still_runs": still_runs,
              "longest_still": longest, "flat_runs": flat_runs, "longest_flat": longest_flat,
              "frozen_runs": runs["frozen"], "longest_frozen": longest_frozen,
              "brightness_range": spread(luma), "warmth_range": spread(warm),
              "decode_warnings": notes[0] if notes else None}
    if notes:
        sys.stderr.write("still_check: warning: ffmpeg reported errors, so the file may be damaged or cut short and "
                         "the numbers may cover only part of it. ffmpeg says: %s\n" % notes[0])
    if a.format == "json":
        if a.per_second:
            result["per_second"] = rows
        print(json.dumps(result))
    else:
        print("duration: %.1f s | seconds still: %d, small motion: %d, wide motion: %d, flat: %d"
              % (duration, counts["still"], counts["small"], counts["wide"], counts["flat"]))
        print("still runs: %s | longest: %s s" % (still_runs, longest))
        print("flat runs: %s | longest: %s s" % (flat_runs, longest_flat))
        print("frozen runs (still and flat together): %s | longest: %s s" % (runs["frozen"], longest_frozen))
        print("brightness range: %s of 255 | warmth range (red-blue): %s"
              % (result["brightness_range"], result["warmth_range"]))
        if a.per_second:
            for r in rows:
                print("  %4d s  %-5s changed=%.4f area=%.2f" % (r["t"], r["state"], r["changed"], r["area"]))
    if a.fail_above is not None and longest_frozen > a.fail_above:
        kind = "still" if longest >= longest_frozen else "flat" if longest_flat >= longest_frozen else "frozen"
        sys.stderr.write("still_check: longest %s run %s s is above --fail-above %s\n"
                         % (kind, longest_frozen, a.fail_above))
        return C.EXIT_FINDING
    return C.EXIT_OK


if __name__ == "__main__":
    C.run_main(main)
