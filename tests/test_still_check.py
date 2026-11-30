# -*- coding: utf-8 -*-
"""Tests on small videos generated with ffmpeg (H.264 encoded, so compression noise is included)."""
import json
import os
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
        self.assertEqual(r["still_runs"], [[0, 3]], r["per_second"])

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


if __name__ == "__main__":
    unittest.main()
