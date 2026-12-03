# -*- coding: utf-8 -*-
"""Tests on small videos generated with ffmpeg (H.264 encoded, so compression noise is included)."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "still_check.py")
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
        self.assertEqual(self.run_tool("--fail-above", "2", "--", v)[0], 2)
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
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 2)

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

    def test_sd8_ffmpeg_below_home_runs_from_home(self):
        # a per-user install (winget, scoop) sits below the home folder; running from there must work
        video = self.make("home.mp4", BASE.format(d=1))
        home = os.path.dirname(os.path.dirname(os.path.abspath(FF)))
        env = dict(os.environ, HOME=home, USERPROFILE=home)
        for cwd in (home, os.path.dirname(home)):
            p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--", video], cwd=cwd, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=180)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_sd8_planted_ffmpeg_still_refused(self):
        # dummy files only: a refused program is never started
        home = os.path.join(self.dir, "fake home")
        name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        in_project = os.path.join(home, "project", "bin")
        in_home = os.path.join(home, "tools")
        for folder in (in_project, in_home):
            os.makedirs(folder)
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(b"x")
            os.chmod(os.path.join(folder, name), 0o755)
        video = os.path.join(home, "v.mp4")
        open(video, "wb").close()
        # (PATH entry, current folder): below a project folder; and the current folder itself
        for entry, cwd in ((in_project, os.path.dirname(in_project)), (in_home, in_home), (home, home)):
            if entry == home:
                shutil.copy(os.path.join(in_home, name), os.path.join(home, name))
            env = dict(os.environ, PATH=entry, HOME=home, USERPROFILE=home)
            p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--", video], cwd=cwd, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(p.returncode, 1, (entry, p.stderr))
            self.assertIn(b"current folder", p.stderr)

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
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 2)

    def test_sd2_faint_dark_freeze_fails_the_gate(self):
        g = ("color=c=0x101418:s=540x960:r=30:d=6,drawbox=x=60:y=120:w=200:h=300:color=0x181c20:t=fill,"
             "drawbox=x=300:y=500:w=180:h=260:color=0x0c1014:t=fill")
        v = self.make("dark.mp4", g)
        r = self.measure(v)
        self.assertEqual(r["seconds"]["flat"], 6, r)
        self.assertEqual(r["longest_flat"], 6.0, r)
        self.assertEqual(self.run_tool("--fail-above", "3", "--", v)[0], 2)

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
        self.assertEqual(code, 2, err)
        self.assertIn("still_check: longest still run", err)   # the line the docs tell a gate to require

    def test_r2_7_ffreport_writes_nothing(self):
        v = self.make("rep.mp4", BASE.format(d=1))
        cwd = os.path.join(self.dir, "report cwd")
        os.makedirs(cwd)
        p = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, "--", v], cwd=cwd, env=dict(os.environ, FFREPORT="1"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=180)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertEqual(os.listdir(cwd), [])

    def test_r2_8_timeout_message_names_the_measurement(self):
        v = os.path.join(self.dir, "long.mp4")
        subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x568:r=30:d=120",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", v],
                       check=True, stdin=subprocess.DEVNULL)
        code, _, err = self.run_tool("--timeout", "1", "--", v)
        self.assertEqual(code, 1, err)
        self.assertIn("measurement took longer than --timeout", err)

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


class JoinedRuns(Base):
    """Still and flat samples of one unbroken freeze count as one run (R2-1, R2-2). Lossless, exact grey levels."""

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
        self.assertEqual(code, 2, out + err)
        self.assertIn("still_check: longest %s run" % kind, err)
        r = json.loads(out)
        self.assertAlmostEqual(r["longest_frozen"], longest, delta=0.12, msg=r["frozen_runs"])
        return r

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


if __name__ == "__main__":
    unittest.main()
