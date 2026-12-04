# -*- coding: utf-8 -*-
"""Tests on small videos generated with ffmpeg (H.264 encoded, so compression noise is included)."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "still_check.py")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(SCRIPT))
import _common as C  # noqa: E402
import still_check as SC  # noqa: E402
FRAME = SC.W * SC.H * 3
FF = shutil.which("ffmpeg")
BASE = ("color=c=0x2a3a50:s=540x960:r=30:d={d},drawbox=x=60:y=120:w=200:h=300:color=0xd0b080:t=fill,"
        "drawbox=x=300:y=500:w=180:h=260:color=0x60a070:t=fill,drawbox=x=0:y=800:w=540:h=160:color=0x151515:t=fill")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="sd test مشهد ")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def make(self, name, graph):
        out = os.path.join(self.dir, name)
        cmd = [FF, "-v", "error", "-y", "-filter_complex", graph + "[v]", "-map", "[v]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", out]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
        return out

    def run_tool(self, *args, env=None):
        p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT] + list(args), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, stdin=subprocess.DEVNULL, timeout=180)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

    def measure(self, path, *args):
        code, out, err = self.run_tool("--format", "json", "--per-second", *args, "--", path)
        self.assertEqual(code, 0, err)
        return json.loads(out)


class Motion(Base):
    def test_fully_still_with_content(self):
        r = self.measure(self.make("still.mp4", BASE.format(d=5)))
        self.assertEqual(r["seconds"], {"still": 5, "small": 0, "wide": 0, "flat": 0})
        self.assertEqual(r["longest_still"], 5.0)
        self.assertEqual(r["still_runs"], [[0, 5.0]])
        self.assertLess(r["brightness_range"], 1.0)

    def test_plain_colour_is_flat_not_still(self):
        r = self.measure(self.make("flat.mp4", "color=c=0xfff8ef:s=540x960:r=30:d=3"))
        self.assertEqual(r["seconds"]["flat"], 3)
        self.assertEqual(r["seconds"]["still"], 0)

    def test_local_motion_is_small(self):
        g = (BASE.format(d=4) + "[b];color=c=white:s=60x60:r=30:d=4[s];"
             "[b][s]overlay=x='100+50*mod(t*3,3)':y=620:shortest=1")
        r = self.measure(self.make("local.mp4", g))
        self.assertEqual(r["seconds"]["small"], 4, r["per_second"])

    def test_blink_matching_the_sample_period_is_seen(self):
        # 12 frames at 30 fps = 0.4 s, the same as the longer comparison lag
        g = BASE.format(d=4) + ",drawbox=x=300:y=300:w=120:h=120:color=white:t=fill:enable='lt(mod(n,12),6)'"
        r = self.measure(self.make("blink.mp4", g))
        self.assertEqual(r["seconds"]["still"], 0, r["per_second"])

    def test_pan_is_wide(self):
        r = self.measure(self.make("pan.mp4", "testsrc2=s=1080x960:r=30:d=4,crop=540:960:x='t*100':y=0"))
        self.assertEqual(r["seconds"]["wide"], 4, r["per_second"])

    def test_still_then_motion_gives_run(self):
        g = (BASE.format(d=6) + "[b];color=c=white:s=80x80:r=30:d=6[s];"
             "[b][s]overlay=x='if(lt(t,3),100,100+(t-3)*90)':y=620:shortest=1")
        r = self.measure(self.make("half.mp4", g))
        self.assertEqual(len(r["still_runs"]), 1, r["still_runs"])
        self.assertEqual(r["still_runs"][0][0], 0)
        self.assertAlmostEqual(r["still_runs"][0][1], 3.0, delta=0.25)   # the box starts slowly
        self.assertEqual([x["state"] for x in r["per_second"]][:4], ["still", "still", "still", "small"])

    def test_hard_cut_is_one_wide_second(self):
        g = ("color=c=0x202020:s=540x960:r=30:d=2,drawbox=x=0:y=0:w=270:h=960:color=white:t=fill[a];"
             "color=c=0x802020:s=540x960:r=30:d=2,drawbox=x=270:y=0:w=270:h=960:color=0x20c0c0:t=fill[b];"
             "[a][b]concat=n=2:v=1")
        r = self.measure(self.make("cut.mp4", g))
        self.assertEqual([x["state"] for x in r["per_second"]], ["still", "still", "wide", "still"])

    def test_fade_moves_light(self):
        r = self.measure(self.make("fade.mp4", BASE.format(d=4) + ",fade=t=in:st=0:d=4"))
        self.assertGreater(r["brightness_range"], 20)
        self.assertEqual(r["seconds"]["still"], 0, r["per_second"])

    def test_mild_grain_is_still(self):
        r = self.measure(self.make("grain.mp4", BASE.format(d=3) + ",noise=alls=8:allf=t"))
        self.assertEqual(r["seconds"]["still"], 3, r["per_second"])

    def test_landscape_with_audio(self):
        out = os.path.join(self.dir, "land audio.mp4")
        subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=gray:s=640x360:r=30:d=2,drawbox=w=100:h=100:t=fill",
                        "-f", "lavfi", "-i", "sine=d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", out], check=True, stdin=subprocess.DEVNULL)
        self.assertEqual(self.measure(out)["seconds"]["still"], 2)


class Exits(Base):
    def test_fail_above(self):
        v = self.make("s.mp4", BASE.format(d=3))
        self.assertEqual(self.run_tool("--fail-above", "2", "--", v)[0], 3)
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 0)

    def test_text_output(self):
        v = self.make("t.mp4", BASE.format(d=2))
        code, out, _ = self.run_tool("--per-second", "--", v)
        self.assertEqual(code, 0)
        self.assertIn("longest: 2", out)
        self.assertEqual(out.count("changed="), 2)

    def check_error(self, args, needle, env=None):
        code, out, err = self.run_tool(*args, env=env)
        self.assertEqual(code, 1, out + err)
        self.assertIn(needle, err)
        self.assertNotIn("Traceback", err)

    def test_errors(self):
        self.check_error(["--", os.path.join(self.dir, "nope.mp4")], "not found")
        self.check_error(["--", self.dir], "not a regular file")
        self.check_error(["--", "//server/share/a.mp4"], "network")
        self.check_error(["--", "http://example.com/a.mp4"], "scene-director:")
        junk = os.path.join(self.dir, "junk.mp4")
        with open(junk, "w") as fh:
            fh.write("ffconcat version 1.0\nfile 's.mp4'\n")
        self.check_error(["--", junk], "ffmpeg failed")
        lst = os.path.join(self.dir, "a.m3u8")
        shutil.copy(junk, lst)
        self.check_error(["--", lst], "playlist")
        self.check_error(["--still", "0", "--", junk], "--still")
        self.check_error(["--still", "nan", "--", junk], "finite")
        self.check_error(["--bogus", "--", junk], "see --help")

    def test_very_short(self):
        self.check_error(["--", self.make("short.mp4", BASE.format(d=0.2))], "too short")

    def test_missing_ffmpeg(self):
        v = self.make("m.mp4", BASE.format(d=1))
        env = dict(os.environ, PATH=self.dir)
        self.check_error(["--", v], "ffmpeg was not found", env=env)


class BreakRound1(Base):
    """Regressions for the first break round (SD numbers as in its report)."""

    def test_sd2_isoluminant_frame_is_not_flat(self):
        # half red, half grey with about the same luma: not one plain colour
        g = "color=c=0x4c4c4c:s=540x960:r=30:d=4,drawbox=x=0:y=0:w=270:h=960:color=0xff0000:t=fill"
        v = self.make("iso.mp4", g)
        r = self.measure(v)
        self.assertEqual(r["seconds"]["flat"], 0, r)
        self.assertEqual(r["seconds"]["still"], 4, r)
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 3)

    def test_sd5_damaged_file_warns(self):
        good = os.path.join(self.dir, "whole.mp4")
        subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x568:r=30:d=8",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", good],
                       check=True, stdin=subprocess.DEVNULL)
        with open(good, "rb") as fh:
            data = fh.read()
        cut = os.path.join(self.dir, "cut40.mp4")
        with open(cut, "wb") as fh:
            fh.write(data[:len(data) * 4 // 10])
        code, out, err = self.run_tool("--format", "json", "--", cut)
        self.assertEqual(code, 0, err)
        self.assertIn("warning:", err)
        self.assertTrue(json.loads(out)["decode_warnings"])
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        code, out, err = self.run_tool("--format", "json", "--", good)
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(json.loads(out)["decode_warnings"])

    def test_sd7_ffmpeg_error_is_one_line_with_signed_code(self):
        junk = os.path.join(self.dir, "bad.mp4")
        with open(junk, "wb") as fh:
            fh.write(b"not a video at all" * 200)
        code, _, err = self.run_tool("--", junk)
        self.assertEqual(code, 1)
        self.assertEqual(len(err.strip().splitlines()), 1, repr(err))
        self.assertNotIn("exit 429496", err)
        self.assertNotIn("exit 31", err)

    def test_sd9_control_characters_are_escaped(self):
        name = "x.mp4\nstill runs: [] | longest: 0 s\x1b[2K" + chr(0x202E)
        code, out, err = self.run_tool("--", name)
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(len(err.strip().splitlines()), 1, repr(err))
        self.assertNotIn("\x1b", err)
        self.assertNotIn(chr(0x202E), err)

    @unittest.skipUnless(os.name == "nt", "Windows wording")
    def test_sd10_refusal_reasons(self):
        for arg, needle in (("NUL", "device"), ("http://example.invalid/x.mp4", "URL or protocol"),
                            ("file:x.mp4", "URL or protocol")):
            code, _, err = self.run_tool("--", arg)
            self.assertEqual(code, 1)
            self.assertIn(needle, err, arg)
        code, _, err = self.run_tool("--", "a.mp4:stream")
        self.assertIn("alternate data stream", err)

    def planted(self, root):
        name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        os.makedirs(root, exist_ok=True)
        path = os.path.join(root, name)
        with open(path, "wb") as fh:   # dummy file: it is only judged, never started
            fh.write(b"x")
        os.chmod(path, 0o755)
        return path

    def problem_from(self, cwd, path, home):
        old_home, old_cwd = C.os_home, os.getcwd()
        C.os_home = lambda: home
        try:
            os.chdir(cwd)
            return C.ffmpeg_problem(path)
        finally:
            os.chdir(old_cwd)
            C.os_home = old_home

    def test_sd8_ffmpeg_below_home_runs_from_home(self):
        # a per-user install (winget, scoop) sits below the home folder; running from there must work
        home = os.path.join(self.dir, "home a")
        path = self.planted(os.path.join(home, "tools", "bin"))
        for cwd in (home, os.path.dirname(home)):
            self.assertIsNone(self.problem_from(cwd, path, home), cwd)

    def test_sd8_planted_ffmpeg_still_refused(self):
        home = os.path.join(self.dir, "home b")
        below = self.planted(os.path.join(home, "project", "bin"))
        direct = self.planted(home)
        for cwd, path in ((os.path.join(home, "project"), below), (home, direct)):
            self.assertIn("current folder", self.problem_from(cwd, path, home))
        self.assertIn("current folder", self.problem_from(os.path.join(home, "project"), below, None))

    def test_r2_10_home_variables_do_not_widen_the_trust(self):
        project = os.path.join(self.dir, "project c")
        path = self.planted(os.path.join(project, "bin"))
        video = os.path.join(project, "v.mp4")
        open(video, "wb").close()
        env = dict(os.environ, PATH=os.path.dirname(path), HOME=project, USERPROFILE=project)
        p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--", video], cwd=project, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn(b"current folder", p.stderr)

    def test_os_home_ignores_the_environment(self):
        old = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
        before = C.os_home()
        try:
            os.environ["HOME"] = os.environ["USERPROFILE"] = self.dir
            self.assertEqual(C.os_home(), before)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.assertTrue(before and os.path.isabs(before), before)

    def test_sd1_fast_blink_and_single_frame_flash_are_seen(self):
        for name, enable in (("blink6.mp4", "lt(mod(n,6),3)"), ("flash.mp4", "eq(mod(n,6),1)")):
            g = BASE.format(d=4) + ",drawbox=x=300:y=300:w=120:h=120:color=white:t=fill:enable='%s'" % enable
            r = self.measure(self.make(name, g))
            self.assertEqual(r["seconds"]["still"], 0, (name, r["per_second"]))
            self.assertEqual(r["longest_still"], 0, (name, r))

    def test_sd3_freeze_length_is_not_cut_to_whole_seconds(self):
        # moving, frozen from frame 105 for 117 more frames (3.9 s), moving again
        v = self.make("freeze39.mp4", "testsrc2=s=540x960:r=30:d=10,loop=loop=117:size=1:start=105,setpts=N/30/TB")
        r = self.measure(v)
        self.assertAlmostEqual(r["longest_still"], 3.9, delta=0.15, msg=r["still_runs"])
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 3)

    def test_sd2_faint_dark_freeze_fails_the_gate(self):
        g = ("color=c=0x101418:s=540x960:r=30:d=6,drawbox=x=60:y=120:w=200:h=300:color=0x181c20:t=fill,"
             "drawbox=x=300:y=500:w=180:h=260:color=0x0c1014:t=fill")
        v = self.make("dark.mp4", g)
        r = self.measure(v)
        self.assertEqual(r["seconds"]["flat"], 6, r)
        self.assertEqual(r["longest_flat"], 6.0, r)
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 3)

    def test_sd11_no_bytecode_written(self):
        copy = os.path.join(self.dir, "copy scripts")
        shutil.copytree(os.path.dirname(SCRIPT), copy, ignore=shutil.ignore_patterns("__pycache__"))
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
        env.pop("PYTHONPYCACHEPREFIX", None)
        v = self.make("pc.mp4", BASE.format(d=1))
        p = subprocess.run([sys.executable, os.path.join(copy, "still_check.py"), "--", v], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=180)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(os.path.exists(os.path.join(copy, "__pycache__")))


class BreakRound2(Base):
    """Regressions for the second break round (R2 numbers as in its report)."""

    def test_r2_4_glitch_does_not_delay_the_next_run(self):
        # frozen 1.0-6.0 s with one different frame at 2.0 s: the second part is 3.97 s long
        g = ("testsrc2=s=540x960:r=30:d=7,loop=loop=149:size=1:start=30,trim=end_frame=210,setpts=N/30/TB,"
             "drawbox=x=0:y=0:w=540:h=400:color=white:t=fill:enable='eq(n,60)'")
        v = self.make("glitch.mp4", g)
        r = self.measure(v)
        self.assertAlmostEqual(r["longest_still"], 3.97, delta=0.12, msg=r["still_runs"])
        code, _, err = self.run_tool("--fail-above", "3.8", "--", v)
        self.assertEqual(code, 3, err)
        self.assertIn("still_check: longest still run", err)

    def test_r2_7_ffreport_writes_nothing(self):
        v = self.make("rep.mp4", BASE.format(d=1))
        cwd = os.path.join(self.dir, "report cwd")
        os.makedirs(cwd)
        p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--", v], cwd=cwd, env=dict(os.environ, FFREPORT="1"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=180)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertEqual(os.listdir(cwd), [])

    def frames_from(self, code, timeout):
        """still_check.frames() with ffmpeg replaced by a small Python program."""
        import numpy as np

        def fake(cmd, **kw):
            return subprocess.Popen([sys.executable, "-c", code], **kw)

        # only the module's own view of subprocess is swapped, so kill_tree's taskkill still runs
        SC.subprocess = types.SimpleNamespace(**dict(vars(subprocess), Popen=fake))
        try:
            return sum(1 for _ in SC.frames(np, "ffmpeg", "v.mp4", timeout, []))
        finally:
            SC.subprocess = subprocess

    def test_timeout_stops_a_stalled_ffmpeg(self):
        for code in ("import time; time.sleep(60)",
                     "import sys,time; sys.stdout.buffer.write(bytes(%d)); sys.stdout.flush(); time.sleep(60)" % FRAME,
                     "import sys,os,time; sys.stdout.buffer.write(bytes(%d)); os.close(1); time.sleep(60)" % FRAME):
            start = time.monotonic()
            with self.assertRaises(C.ToolError) as caught:
                self.frames_from(code, 2)
            self.assertIn("no new frame", str(caught.exception))
            self.assertLess(time.monotonic() - start, 15)

    def test_timeout_does_not_cut_off_a_video_that_keeps_coming(self):
        code = ("import sys,time\nfor i in range(8):\n sys.stdout.buffer.write(bytes(%d)); sys.stdout.flush(); "
                "time.sleep(0.6)" % FRAME)
        self.assertEqual(self.frames_from(code, 3), 8)   # 4.8 s in all, never 3 s without a frame

    def test_a_video_longer_than_the_limit_is_stopped(self):
        old = SC.MAX_HOURS
        SC.MAX_HOURS = 2.0 / 3600
        try:
            with self.assertRaises(C.ToolError) as caught:
                self.frames_from("import sys; sys.stdout.buffer.write(bytes(%d*90))" % FRAME, 30)
            self.assertIn("longer than", str(caught.exception))
        finally:
            SC.MAX_HOURS = old

    def test_r2_12_a_wrong_script_path_is_not_the_finding_code(self):
        p = subprocess.run([sys.executable, SCRIPT + ".missing", "--fail-above", "3", "--", "v.mp4"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(p.returncode, 2)
        self.assertNotEqual(p.returncode, C.EXIT_FINDING)

    @unittest.skipUnless(os.name == "nt", "Windows wording")
    def test_r2_9_refusal_reasons(self):
        for arg in ("hls:x.m3u8", "srt://example.invalid:9", "concatf:list.mp4", "gopher://example.invalid/x"):
            code, _, err = self.run_tool("--", arg)
            self.assertEqual(code, 1)
            self.assertIn("URL or protocol", err, arg)
        bs = chr(92)
        code, _, err = self.run_tool("--", bs + "??" + bs + "C:" + bs + "x.mp4")
        self.assertEqual(code, 1)
        self.assertIn("device", err)


class Raw(Base):
    """Lossless videos from exact frames."""

    # a grey frame with a patch on its top fifth: channel std = 0.4 x patch step, so 7 is flat (2.8) and 8 is not (3.2)
    W, H = 216, 384

    def grey(self, patch, level=100):
        top = int(self.H * 0.2)
        return bytes([patch]) * (self.W * top * 3) + bytes([level]) * (self.W * (self.H - top) * 3)

    def noisy(self, k):
        n = self.W * self.H * 3
        if not hasattr(self, "_tex"):
            self._tex = random.Random(7).getrandbits(8 * n).to_bytes(n, "little")
        shift = (k * 7 * 3) % n
        return self._tex[shift:] + self._tex[:shift]

    def raw(self, name, frames):
        out = os.path.join(self.dir, name)
        subprocess.run([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                        "%dx%d" % (self.W, self.H), "-r", "30", "-i", "-", "-c:v", "ffv1", out],
                       input=b"".join(frames), check=True)
        return out

    def assert_gate(self, video, kind, longest):
        code, out, err = self.run_tool("--format", "json", "--fail-above", "3", "--", video)
        self.assertEqual(code, 3, out + err)
        self.assertIn("still_check: longest %s run" % kind, err)
        r = json.loads(out)
        self.assertAlmostEqual(r["longest_frozen"], longest, delta=0.12, msg=r["frozen_runs"])
        return r

class JoinedRuns(Raw):
    """Still and flat samples of one unbroken freeze count as one run (R2-1, R2-2). Lossless, exact grey levels."""

    def test_r2_1_contrast_hovering_at_the_flat_limit(self):
        a, b = self.grey(107), self.grey(108)
        r = self.assert_gate(self.raw("hover.mkv", [a if (k // 15) % 2 == 0 else b for k in range(300)]),
                             "frozen", 10.0)
        self.assertEqual((r["still_runs"], r["flat_runs"]), ([], []))

    def test_r2_2_still_and_flat_parts_are_added(self):
        moving = [self.noisy(k) for k in range(30)]
        r = self.assert_gate(self.raw("split.mkv", moving + [self.grey(107)] * 87 + [self.grey(108)] * 87 + moving),
                             "frozen", 5.8)
        self.assertLess(max(r["longest_still"], r["longest_flat"]), 3.2)

    def test_motion_between_still_and_flat_is_not_joined(self):
        frames = [self.grey(108)] * 75 + [self.noisy(k) for k in range(60)] + [self.grey(107)] * 75
        r = self.measure(self.raw("gap.mkv", frames))
        self.assertEqual(len(r["frozen_runs"]), 2, r["frozen_runs"])
        self.assertLess(r["longest_frozen"], 3.0)

    def test_hard_cut_between_two_freezes_is_not_joined(self):
        r = self.measure(self.raw("cutblack.mkv", [self.noisy(0)] * 90 + [self.grey(0, 0)] * 90))
        self.assertEqual(len(r["frozen_runs"]), 2, r["frozen_runs"])
        self.assertLess(r["longest_frozen"], 3.2)


class OpenLimits(Raw):
    """0.1.1: freezes listed by measured length (R2-3) and runs that touch joined (R3-1). Lossless."""

    def test_r2_3_listing_does_not_depend_on_the_second_grid(self):
        for lead in (20, 30, 49):
            frames = ([self.noisy(k) for k in range(lead)] + [self.noisy(500)] * 69
                      + [self.noisy(k) for k in range(60)])
            r = self.assert_gate_above(self.raw("phase%d.mkv" % lead, frames), "2", 2.3)
            self.assertEqual(len(r["still_runs"]), 1, r["still_runs"])

    def test_a_hold_under_a_second_is_not_listed(self):
        frames = [self.noisy(k) for k in range(40)] + [self.noisy(500)] * 24 + [self.noisy(k) for k in range(40)]
        r = self.measure(self.raw("short hold.mkv", frames))
        self.assertEqual((r["still_runs"], r["frozen_runs"]), ([], []))

    def test_a_last_hold_of_just_over_a_second_is_listed(self):
        frames = [self.noisy(k) for k in range(50)] + [self.noisy(500)] * 36
        r = self.measure(self.raw("tail.mkv", frames))
        self.assertAlmostEqual(r["longest_still"], 1.2, delta=0.11, msg=r["still_runs"])

    def drift(self, share, step=14, over=12):
        """A 3 s freeze, a `share` of the pixels drifting by `step` levels over `over` frames, a 3 s freeze."""
        size = self.W * self.H
        n = int(size * share) * 3

        def shot(level):
            return bytes([level]) * n + bytes([60]) * (size * 3 - n - self.W * 3 * 100) + self.noisy(0)[:self.W * 300]
        ramp = [shot(60 + round(step * (k + 1) / float(over))) for k in range(over)]
        return [self.noisy(k) for k in range(30)] + [shot(60)] * 90 + ramp + [shot(60 + step)] * 90

    def test_r3_1_a_small_step_in_a_slow_fade_does_not_split_the_run(self):
        r = self.assert_gate_above(self.raw("step.mkv", self.drift(0.01)), "4", 6.4)
        self.assertEqual(len(r["frozen_runs"]), 1, r["frozen_runs"])
        self.assertEqual(len(r["still_runs"]), 1, r["still_runs"])

    def test_a_short_dissolve_of_a_large_area_is_not_joined(self):
        r = self.measure(self.raw("dissolve.mkv", self.drift(0.5, step=100)))
        self.assertEqual(len(r["frozen_runs"]), 2, r["frozen_runs"])

    def test_a_hard_change_of_a_small_box_is_not_joined(self):
        r = self.measure(self.raw("pop.mkv", self.drift(0.05, step=150, over=1)))
        self.assertEqual(len(r["frozen_runs"]), 2, r["frozen_runs"])

    def blocks(self, level):
        """Two 1.5 s holds with three small blocks (each under --still) appearing 4 frames apart between them."""
        def shot(count):
            f = bytearray([60]) * (self.W * self.H * 3)
            f[-self.W * 300:] = self.noisy(0)[:self.W * 300]
            for b in range(count):
                for y in range(18):
                    at = ((100 + y) * self.W + 20 + b * 40) * 3
                    f[at:at + 54] = bytes([level]) * 54
            return bytes(f)
        steps = sum(([shot(b)] * 4 for b in (1, 2)), [])
        return [self.noisy(k) for k in range(30)] + [shot(0)] * 45 + steps + [shot(3)] * 45

    def test_small_things_appearing_between_holds_are_not_joined(self):
        # 0.1.1 bridged these (a mouth shape, a highlighted caption word, a check mark) into one long "freeze"
        r = self.measure(self.raw("blocks.mkv", self.blocks(220)))
        self.assertEqual(len(r["frozen_runs"]), 2, r["frozen_runs"])
        self.assertLess(r["longest_frozen"], 2.0)

    def test_the_same_changes_when_faint_are_joined(self):
        r = self.measure(self.raw("faint blocks.mkv", self.blocks(76)))
        self.assertEqual(len(r["frozen_runs"]), 1, r["frozen_runs"])

    def assert_gate_above(self, video, limit, longest):
        code, out, err = self.run_tool("--format", "json", "--fail-above", limit, "--", video)
        self.assertEqual(code, 3, out + err)
        r = json.loads(out)
        self.assertAlmostEqual(r["longest_frozen"], longest, delta=0.12, msg=r["frozen_runs"])
        return r


if __name__ == "__main__":
    unittest.main()
