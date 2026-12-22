"""USB registration and recorded frame continuity are separate checks."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import paired_check as pair
import wda_session

class PairRecovery(unittest.TestCase):
    def setUp(self):
        self.status=Mock(return_value='ONLINE')
        self.reg=Mock(return_value=True)
        self.health=Mock(return_value=True)
        self.ids=Mock(side_effect=lambda role:role)
        self.wait=Mock()
        for context in (patch.multiple(pair,db=self.status,bound=self.ids,registered=self.reg),
                        patch.object(wda_session,'ready',self.health),
                        patch.object(pair.time,'sleep',self.wait)):
            context.start()
            self.addCleanup(context.stop)

    def test_stable_receiver_no_delay(self):
        pair.await_review_pair()
        self.wait.assert_not_called()
        self.health.assert_called_once_with('B')

    def test_transient_registration_rechecks_only_status(self):
        self.status.side_effect=['DISCONNECTED','ONLINE','ONLINE','ONLINE']
        self.reg.side_effect=[False,True,True]
        self.health.side_effect=[False,True]
        pair.await_review_pair()
        self.assertEqual(self.wait.call_count,3)

    def test_no_fallback_for_missing_busy_or_rebound_receiver(self):
        for s in ('DEBUGGING','OCCUPY','TESTING','', 'ONLINE\nONLINE'):
            self.status.return_value=s
            with self.assertRaisesRegex(RuntimeError,'missing or busy'):pair.await_review_pair()
        self.ids.side_effect=['A','B','A','C']
        with self.assertRaisesRegex(RuntimeError,'binding changed'):pair.await_review_pair()
        self.wait.assert_not_called()

    def test_long_outage_fails(self):
        self.reg.return_value=False
        with self.assertRaisesRegex(RuntimeError,'pair unavailable'):pair.await_review_pair(0)
        self.health.assert_not_called()
        self.wait.assert_not_called()

    def test_recording_detects_missing_and_stale_usb_frames(self):
        from record_pair import check_streams
        check_streams([320,8000])
        for invalid in [None,[],[True,30],[20,None],[0,-1],[8001,50],[300,140000]]:
            with self.assertRaises(RuntimeError):check_streams(invalid)
