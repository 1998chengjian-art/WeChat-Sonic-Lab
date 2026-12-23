"""Pre-send regression for the receiving phone. All tests are offline."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import message_suite as ms
from preview import Phone, WeChatNotForeground, DriverUnavailable


class ForegroundTest(unittest.TestCase):
    def setUp(self):
        self.b=Mock(role='B')
        self.live=Mock()
        self.wait=Mock()
        self.clear=Mock()
        self.value=Mock(return_value='')
        for context in (patch.object(ms.time,'sleep',self.wait),
                        patch.object(ms,'require_clear',self.clear),
                        patch.object(ms.roundtrip,'value',self.value)):
            context.start()
            self.addCleanup(context.stop)

    def test_guard_does_not_confuse_lock_with_foreground(self):
        p=Phone.__new__(Phone)
        p.role='B'
        p.request=Mock(side_effect=[False,dict(bundleId='other'),True])
        with self.assertRaises(WeChatNotForeground): p.guard()
        with self.assertRaisesRegex(RuntimeError,'unlock first'): p.guard()

    def test_normal_has_no_extra_wait(self):
        ms.ready_to_receive(self.b,self.live)
        self.wait.assert_not_called()
        self.b.chat.assert_called_once()
        self.clear.assert_called_once_with(self.b)

    def test_transient_change_on_second_read_rechecks_chat(self):
        self.b.chat.side_effect=[WeChatNotForeground('B'),None,None]
        ms.ready_to_receive(self.b,self.live)
        self.assertEqual(self.b.chat.call_count,3)
        self.assertEqual(self.clear.call_count,3)
        self.assertEqual(self.live.call_count,2)
        self.value.assert_called_once_with(self.b)
        self.b.click.assert_not_called()

    def test_continuous_loss_is_bounded(self):
        self.clear.side_effect=WeChatNotForeground('B')
        with self.assertRaises(WeChatNotForeground):
            ms.ready_to_receive(self.b,self.live)
        self.assertEqual(self.wait.call_count,5)
        self.b.chat.assert_not_called()

    def test_draft_after_recovery_blocks_send(self):
        self.clear.side_effect=[WeChatNotForeground('B'),None]
        self.value.return_value='draft'
        with self.assertRaisesRegex(RuntimeError,'Draft'):
            ms.ready_to_receive(self.b,self.live)

    def test_changed_authorization_or_chat_stops_immediately(self):
        self.clear.side_effect=WeChatNotForeground('B')
        self.live.side_effect=RuntimeError('expired')
        with self.assertRaisesRegex(RuntimeError,'expired'):
            ms.ready_to_receive(self.b,self.live)
        self.b.chat.assert_not_called()
        self.wait.assert_called_once()

    def test_no_retry_for_wrong_chat_lock_or_transport(self):
        for error in (RuntimeError('wrong chat'),RuntimeError('locked'),RuntimeError('alert'),
                      DriverUnavailable(),WeChatNotForeground('A')):
            self.b.chat.side_effect=error
            with self.assertRaises(type(error)):
                ms.ready_to_receive(self.b,self.live)
            self.wait.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,'Only B'):
            ms.ready_to_receive(Mock(role='A'),self.live)

    def test_recovered_but_deadline_exceeded(self):
        self.b.chat.side_effect=[WeChatNotForeground('B'),None,None]
        with patch.object(ms.time,'monotonic',side_effect=[0,.1,8]):
            with self.assertRaisesRegex(RuntimeError,'timed out'):
                ms.ready_to_receive(self.b,self.live)
        self.b.click.assert_not_called()
