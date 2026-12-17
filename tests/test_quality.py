import unittest
from quality import AUDIO, CUES, review, technical


class Quality(unittest.TestCase):
    def setUp(self):
        self.video = dict(codec_type="video", width=1920, height=1080,
                          avg_frame_rate="24/1", duration="60")
        self.audio = dict(codec_type="audio", duration="60.01")
        self.scores = dict.fromkeys([*CUES, *AUDIO], "equal")

    def test_format_alone_is_not_enough(self):
        problems = technical([self.video, self.audio])
        self.assertEqual(problems, [])
        self.assertEqual(review(problems, {}), "PENDING_REVIEW")

    def test_short_video_and_no_audio(self):
        self.video.update(duration="57.5", avg_frame_rate="0/0", height=720)
        self.assertEqual(technical([self.video]),
                         ["resolution", "fps", "video_duration", "audio_duration"])

    def test_one_bad_cut_blocks_pass(self):
        self.scores["portrait"] = "worse"
        self.assertEqual(review([], self.scores), "REVISE")

    def test_technical_failure_overrides_ratings(self):
        self.assertEqual(review(["fps"], self.scores), "REVISE")

    def test_all_fields_required(self):
        self.assertEqual(review([], self.scores), "REVIEWED_PASS")
        del self.scores["voice"]
        self.assertEqual(review([], self.scores), "PENDING_REVIEW")
