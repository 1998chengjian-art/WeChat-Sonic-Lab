"""Only files and temporary test tickets. No real device or recording."""
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import tempfile
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import message_suite as ms
import run_guard
import join_recordings as join


class RecordingScope(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.multiple(ms,P=self.root,ACTIVE=self.root/'messages-once',
                                          idle=lambda:None,bindings=lambda:'two-phones'))
        stack.enter_context(patch.object(run_guard,'P',self.root))

    def test_recording_is_bound_to_exact_suite_and_single_report(self):
        with ms.permit({},4) as folder:
            self.assertFalse(run_guard.confirmed(4))
            ms.once(folder/'confirmed-recording')
            self.assertTrue(run_guard.confirmed(4))
            for n in (1,2,3,5):
                self.assertFalse(run_guard.confirmed(n))
            ms.once(folder/'report','43')
            self.assertFalse(run_guard.confirmed(4))
        self.assertFalse(run_guard.confirmed(4))

    def test_fifteen_case_recording_is_bound_to_a_fresh_05_only(self):
        with patch.object(ms,'check_config',return_value={}),ms.permit({},5) as folder:
            self.assertFalse(run_guard.confirmed(5))
            ms.once(folder/'confirmed-recording')
            self.assertTrue(run_guard.confirmed(5))
            self.assertFalse(run_guard.confirmed(4))
            self.assertEqual(len(ms.allowed(5)),15)
            self.assertEqual(ms.allowed(5)[-1],'review')
            ms.once(folder/'report','47')
            self.assertFalse(run_guard.confirmed(5))
        self.assertFalse(run_guard.confirmed(5))

    def test_stopped_or_changed_recording_may_not_start(self):
        with ms.permit({},4) as folder:
            ms.once(folder/'confirmed-recording')
            with patch.object(ms,'bindings',return_value='other-pair'):
                self.assertFalse(run_guard.confirmed(4))
            ms.once(folder/'stopped')
            self.assertFalse(run_guard.confirmed(4))

    def test_private_export_input_is_exact_report(self):
        video=self.root/'studio-1-38.webm'
        video.write_bytes(b'local test')
        self.assertEqual(join.recording('1-38',self.root),video)
        for key in ('1-39','2-38','5-38','1-38/../1-38','1-38.webm','0-0'):
            with self.assertRaises(ValueError):join.recording(key,self.root)
        (self.root/'studio-1-42.webm').symlink_to(video)
        with self.assertRaises(ValueError):join.recording('1-42',self.root)
        with self.assertRaises(ValueError):join.combine(['1-38','1-38'])

    def test_native_studio_sizes_and_silent_track_only(self):
        for width,height,extra,ok in [(1500,864,[],True),(1920,1080,[],True),
                (1500,860,[],False),(1500,864,[dict(codec_type='audio')],False)]:
            video=dict(codec_type='video',width=width,height=height)
            raw=json.dumps(dict(streams=[video]+extra))
            with self.subTest(width=width,height=height,audio=bool(extra)), \
                    patch.object(join.subprocess,'check_output',return_value=raw):
                if ok:
                    self.assertEqual(join.native_format('probe','recording'),video)
                else:
                    with self.assertRaises(ValueError):join.native_format('probe','recording')

    def test_chapters_require_order_and_motion_on_both_feeds(self):
        from record_pair import chapter_index
        from suite_plan import FULL_ORDER
        rows=[(code,i*60.5,i*101,i*120)
              for i,code in enumerate(('RUN',*FULL_ORDER,'REPORT'))]
        index=chapter_index(rows)
        self.assertIn('15:07\tP01',index)
        self.assertIn('16:08\tREPORT',index)
        for invalid in [rows[:-2]+rows[-1:],rows[:2]+rows[3:4]+rows[2:3]+rows[4:],
                        [(*r[:3],0) for r in rows],[(*r[:2],0,r[3]) for r in rows]]:
            with self.assertRaises(RuntimeError):chapter_index(invalid)
