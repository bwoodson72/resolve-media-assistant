import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from resolve_media.engine import inspect, plan, command
from resolve_media.history import History

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *map(str,args)],
                       check=True, capture_output=True, timeout=90)

    def convert(self, source, purpose="auto"):
        before = source.read_bytes()
        p = plan(inspect(source), self.root, purpose)
        target = self.root / ("temporary" + p.output.suffix)
        result = subprocess.run(command(p, target), capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(source.read_bytes(), before)
        return inspect(target)

    def test_video_and_audio(self):
        source = self.root / "source.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "1", "-c:v", "mpeg4", "-c:a", "aac", source)
        out = self.convert(source)
        self.assertEqual(out.video["codec_name"], "dnxhd")
        self.assertEqual(out.video["width"], 640)
        self.assertEqual(out.video["height"], 360)
        self.assertEqual(out.video["avg_frame_rate"], "24/1")
        self.assertEqual(out.audio[0]["codec_name"], "pcm_s24le")

    def test_audio(self):
        source = self.root / "source.wav"
        self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "1", source)
        out = self.convert(source)
        self.assertEqual(out.audio[0]["codec_name"], "pcm_s24le")
        self.assertIsNone(out.video)

    def test_alpha(self):
        source = self.root / "alpha.mkv"
        self.ffmpeg("-f", "lavfi", "-i", "color=red@0.5:size=320x240:rate=24,format=rgba",
                    "-t", "1", "-c:v", "ffv1", "-pix_fmt", "bgra", source)
        self.assertTrue(inspect(source).alpha)
        out = self.convert(source)
        self.assertTrue(out.alpha)
        self.assertEqual(out.video["codec_name"], "prores")
        result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out.path),
            "-vf", "alphaextract", "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
            capture_output=True, check=True, timeout=30)
        self.assertTrue(result.stdout)
        self.assertTrue(100 < result.stdout[0] < 155)

    def test_corrupt(self):
        source = self.root / "broken.mp4"
        source.write_bytes(b"not a video")
        with self.assertRaises(ValueError):
            inspect(source)

class HistoryTests(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.db"
            History(path).add("source", "output", "Failed", "details")
            self.assertEqual(History(path).recent()[0][1:], ("source", "output", "Failed", "details"))

class GuiTests(unittest.TestCase):
    def test_startup(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("Qt not installed")
        from resolve_media.main import Window
        app = QApplication.instance() or QApplication([])
        window = Window()
        self.assertEqual(window.tabs.count(), 3)
        self.assertFalse(window.start_button.isEnabled())
        window.purpose.setCurrentIndex(window.purpose.findData("alpha"))
        self.assertIn("transparency", window.help.text())
        window.close()
