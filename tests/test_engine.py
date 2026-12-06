import unittest
from pathlib import Path
from resolve_media.engine import Media, plan, command, progress_fraction, explain_error

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.video = {"index": 0, "width": 1280, "height": 720,
                      "avg_frame_rate": "24/1", "codec_name": "h264"}
        self.audio = ({"sample_rate": "48000", "channels": 2},)
        self.media = Media(Path("/tmp/input.mp4"), 10, self.video,
                           self.audio, False, "mov,mp4")

    def test_default(self):
        p = plan(self.media, "/tmp/output")
        self.assertIn("dnxhr_hq", p.options)
        self.assertEqual(p.output.name, "input_resolve.mov")
        self.assertGreater(p.estimated_bytes, 0)
        self.assertIn("-n", command(p, "/tmp/temporary.mov"))

    def test_alpha(self):
        m = Media(self.media.path, 10, self.video, (), True, "mov")
        self.assertIn("yuva444p10le", plan(m, "/tmp/output").options)

    def test_audio(self):
        p = plan(self.media, "/tmp/output", "audio")
        self.assertEqual(p.output.suffix, ".wav")
        self.assertIn("pcm_s24le", p.options)

    def test_no_audio(self):
        m = Media(self.media.path, 10, self.video, (), False, "mov")
        with self.assertRaises(ValueError):
            plan(m, "/tmp/output", "audio")

    def test_proxy(self):
        self.assertIn("dnxhr_lb", plan(self.media, "/tmp/output", "proxy").options)

    def test_input_safety(self):
        p = plan(self.media, "/tmp/output")
        with self.assertRaises(ValueError):
            command(p, self.media.path)

    def test_progress(self):
        self.assertEqual(progress_fraction("out_time_us=5000000", 10), .5)
        self.assertIsNone(progress_fraction("speed=1x", 10))
        self.assertEqual(progress_fraction("out_time_us=11000000", 10), .99)

    def test_error(self):
        self.assertIn("space", explain_error("No space left on device"))

if __name__ == "__main__":
    unittest.main()
