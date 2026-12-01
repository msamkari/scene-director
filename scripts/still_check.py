# -*- coding: utf-8 -*-
"""still_check.py - measure the seconds of a video in which (almost) nothing on screen changes.

Samples the video 5 times a second at a small size and compares each sample with the two before it (0.2 s and 0.4 s).
For every second it reports:
  changed  share of pixels that changed by more than --pixel-delta (largest value in that second)
  area     share of a 6x8 grid of cells with a visible change (small = local life, large = camera move or cut)
  state    still  (changed < --still), small (changed, area < --wide-area), wide (area >= --wide-area),
           flat   (almost no contrast in any colour channel and nothing changes: reported apart, not counted as still)
It also reports how much the mean brightness and the warmth (red minus blue) vary over the whole video.
Brightness and warmth are frame averages, so content changes move them as much as lighting does.
These are measurements, not a verdict on quality.

Usage
  still_check.py [options] VIDEO

Exit codes: 0 ran (and is within --fail-above, if given), 2 the longest still run exceeds --fail-above,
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

FPS = 5          # samples per second
LAG = 2          # compare with each of the 2 samples before (one lag alone misses a blink with that period)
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
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **group)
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
        raise C.ToolError("ffmpeg ran longer than --timeout %s s and was stopped" % timeout)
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
    """Per-second rows plus brightness and warmth series from a stream of RGB frames."""
    prev = collections.deque(maxlen=LAG)
    secs = {}
    luma_all, warm_all = [], []
    n = 0
    for n, rgb in enumerate(stream, 1):
        f = rgb.astype(np.float32)
        luma = f @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        row = secs.setdefault((n - 1) // FPS, {"changed": None, "area": 0.0, "flat": True})
        row["flat"] = row["flat"] and float(f.std(axis=(0, 1)).max()) < FLAT_STD
        luma_all.append(float(luma.mean()))
        warm_all.append(float(f[..., 0].mean() - f[..., 2].mean()))
        if len(prev) == LAG:
            mask = np.logical_or.reduce([np.abs(f - p).max(axis=2) > pixel_delta for p in prev])
            share = float(mask.mean())
            row["changed"] = share if row["changed"] is None else max(row["changed"], share)
            row["area"] = max(row["area"], grid_area(np, mask))
        prev.append(f)
    if n <= LAG:
        raise C.ToolError("the video is too short to measure motion (under %.1f s)" % ((LAG + 1) / float(FPS)))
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
    return rows, duration, luma_all, warm_all


def runs_of(rows, state):
    runs = []
    for r in rows:
        if r["state"] != state:
            continue
        if runs and runs[-1][1] == r["t"]:
            runs[-1][1] = r["end"]
        else:
            runs.append([r["t"], r["end"]])
    return runs


def build_parser():
    p = C.KKParser(prog="still_check.py", description=__doc__.split("\n\n")[0],
                   formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", metavar="VIDEO")
    p.add_argument("--still", type=C.finite_float, default=0.005, help="changed share below which a second is still (default 0.005)")
    p.add_argument("--pixel-delta", type=C.finite_float, default=12.0, help="change (0-255) that counts for a pixel (default 12)")
    p.add_argument("--wide-area", type=C.finite_float, default=0.5, help="grid share from which a change is wide (default 0.5)")
    p.add_argument("--fail-above", type=C.finite_float, default=None, help="exit 2 when the longest still run exceeds this many seconds")
    p.add_argument("--per-second", action="store_true", help="print one line per second")
    p.add_argument("--timeout", type=C.finite_float, default=600.0, help="kill ffmpeg after this many seconds (default 600)")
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
    rows, duration, luma, warm = analyse(np, frames(np, ffmpeg, video, a.timeout, notes),
                                         a.pixel_delta, a.still, a.wide_area)
    still_runs = runs_of(rows, "still")
    flat_runs = runs_of(rows, "flat")
    longest = round(max([e - s for s, e in still_runs] or [0]), 1)
    counts = {k: sum(1 for r in rows if r["state"] == k) for k in ("still", "small", "wide", "flat")}

    def spread(v):
        return round(float(np.percentile(v, 95) - np.percentile(v, 5)), 1)

    result = {"duration": round(duration, 1), "seconds": counts, "still_runs": still_runs,
              "longest_still": longest, "flat_runs": flat_runs,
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
        print("flat runs: %s" % flat_runs)
        print("brightness range: %s of 255 | warmth range (red-blue): %s"
              % (result["brightness_range"], result["warmth_range"]))
        if a.per_second:
            for r in rows:
                print("  %4d s  %-5s changed=%.4f area=%.2f" % (r["t"], r["state"], r["changed"], r["area"]))
    if a.fail_above is not None and longest > a.fail_above:
        sys.stderr.write("still_check: longest still run %s s is above --fail-above %s\n" % (longest, a.fail_above))
        return C.EXIT_FINDING
    return C.EXIT_OK


if __name__ == "__main__":
    C.run_main(main)
