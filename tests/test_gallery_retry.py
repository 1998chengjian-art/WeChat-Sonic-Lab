"""M05/M04 picker regression tests. All frames and phone calls are simulated."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import gallery

PEER = [('Lab B', 195, 65)]
EMPTY = [(s, 100, 200) for s in ('最近项目', '预览', '原图', '发送')]
PHOTO = ((10, 170, 90), 'photo')
VIDEO = ((110, 170, 90), 'video')
PAIR = [PHOTO, VIDEO]


class GalleryRetryTests(unittest.TestCase):
    def setUp(self):
        self.ui = Mock()
        self.p = self.ui.p = Mock(role='A', peer='Lab B', w=393, h=852)
        self.p.region.side_effect = lambda labels, area: PEER if labels == ['Lab B'] else EMPTY
        for stub in (patch('gallery.time.sleep'),
                     patch('gallery.tiles', side_effect=lambda frame, w, h: frame),
                     patch('gallery.duration', side_effect=lambda tile: tile == 'video')):
            stub.start()
            self.addCleanup(stub.stop)

    def test_slow_initial_load_one_tap_on_verified_type(self):
        for kind, x in [('video', 155), ('photo', 55)]:
            with self.subTest(kind=kind):
                self.p.req.reset_mock()
                self.ui.shot.side_effect = [[], [PHOTO], PAIR, PAIR, PAIR]
                gallery.open_preview(self.ui, kind)
                self.p.req.assert_called_once_with('/wda/tap', {'x': x, 'y': 207})

    def test_missing_stops_after_three_reads(self):
        self.ui.shot.return_value = [VIDEO]
        with self.assertRaisesRegex(RuntimeError, '1/2'):
            gallery.open_preview(self.ui, 'video')
        self.assertEqual(self.ui.shot.call_count, 3)
        self.p.req.assert_not_called()

    def test_wrong_picker_or_existing_selection_never_retried(self):
        self.ui.shot.return_value = []
        for anchors in ([], EMPTY + [('发送(1)', 22, 400)]):
            self.ui.shot.reset_mock()
            self.p.region.side_effect = [PEER, anchors]
            with self.assertRaisesRegex(RuntimeError, '已有勾选'):
                gallery.open_preview(self.ui, 'video')
            self.assertEqual(self.ui.shot.call_count, 1)
        self.p.req.assert_not_called()

    def test_peer_checked_again_after_wait_and_before_confirmation(self):
        for frame in ([], PAIR):
            self.ui.shot.return_value = frame
            self.p.region.side_effect = [PEER, EMPTY, []]
            with self.assertRaisesRegex(RuntimeError, '单聊'):
                gallery.open_preview(self.ui, 'photo')
        self.p.req.assert_not_called()

    def test_ambiguity_or_any_later_change_stops_immediately(self):
        switched = [(PHOTO[0], 'video'), (VIDEO[0], 'photo')]
        for frames in ([PAIR + [PHOTO]], [[PHOTO, PHOTO]], [PAIR, [VIDEO]],
                       [PAIR, switched], [PAIR, PAIR, PAIR + [VIDEO]]):
            with self.subTest(frames=frames):
                self.ui.shot.side_effect = frames
                with self.assertRaises(RuntimeError):
                    gallery.open_preview(self.ui, 'video')
        self.p.req.assert_not_called()

    def test_tap_failure_never_replayed(self):
        self.ui.shot.return_value = PAIR
        self.p.req.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            gallery.open_preview(self.ui, 'video')
        self.p.req.assert_called_once()
