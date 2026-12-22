"""USB interruption after the GIF was sent. No real phone or chat data."""
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import message_actions as actions
from preview import DriverUnavailable


def lost():
    return DriverUnavailable('timeout', transient=True)


class DriverReadTests(unittest.TestCase):
    def test_slow_lookup_gets_one_longer_request_only(self):
        from preview import Phone
        p=object.__new__(Phone)
        p.role,p.prefix,p.url='A','/session/demo','http://127.0.0.1'
        p.http=Mock()
        p.http.open.side_effect=socket.timeout()
        with self.assertRaises(DriverUnavailable):
            p.find("label == 'test'")
        p.http.open.assert_called_once()
        self.assertEqual(p.http.open.call_args.kwargs['timeout'],20)
        p.http.open.reset_mock()
        with self.assertRaises(DriverUnavailable):
            p.req('/wda/tap',{'x':10,'y':10})
        p.http.open.assert_called_once()
        self.assertEqual(p.http.open.call_args.kwargs['timeout'],12)

    def test_read_draft_from_same_field_without_second_lookup(self):
        from roundtrip import value
        p=Mock()
        field={'ELEMENT':'known'}
        p.path.return_value='/element/known'
        p.req.return_value=''
        self.assertEqual(value(p,field),'')
        p.field.assert_not_called()
        p.path.assert_called_once_with(field)
        p.req.assert_called_once_with('/element/known/attribute/value')


class DismissalTests(unittest.TestCase):
    def setUp(self):
        self.p = Mock(role='A', w=393, h=852)
        self.p.find.return_value = [{'rect': {'y': 250, 'height': 148}}]
        self.ui = actions._UI(self.p, {}, Mock(), None)
        for key, value in [('time.sleep', None), ('message_actions.value', ''),
                           ('message_actions.require_clear', None),
                           ('sticker_match.screen', None),
                           ('message_actions.clear_margin', 102)]:
            scope = patch(key, return_value=value)
            scope.start()
            self.addCleanup(scope.stop)

    def fields(self, *edges):
        self.p.field.side_effect = [{'rect': {'y': y}} for y in edges]

    def tearDown(self):
        self.ui.send_once.assert_not_called()

    def test_timeout_between_reads_discards_old_frame(self):
        self.fields(435, 435, 435, 775)
        actions.require_clear.side_effect = [None, lost(), None, None, None]
        with patch('sticker_match.screen', side_effect=['old', 'first', 'second']):
            self.ui.collapse_input()
        actions.clear_margin.assert_called_once_with('first', 'second', 324)
        self.p.req.assert_called_once_with('/wda/tap', {'x': 102, 'y': 324})

    def test_interrupted_read_after_tap_does_not_tap_twice(self):
        self.fields(435, 435, 775)
        actions.require_clear.side_effect = [None, None, lost(), None]
        self.ui.collapse_input()
        self.p.req.assert_called_once()

    def test_uncertain_tap_is_never_retried(self):
        self.fields(435, 435)
        self.p.req.side_effect = lost()
        with self.assertRaises(DriverUnavailable):
            self.ui.collapse_input()
        self.p.req.assert_called_once()

    def test_new_draft_during_recovery_keeps_keyboard_open(self):
        actions.require_clear.side_effect = [lost(), None]
        actions.value.return_value = 'unrelated draft'
        with self.assertRaisesRegex(RuntimeError, '输入内容已变化'):
            self.ui.collapse_input()
        self.p.req.assert_not_called()

    def test_repeated_timeout_or_session_loss_stops(self):
        for errors in ([lost(), lost()], [DriverUnavailable('invalid session')]):
            actions.require_clear.side_effect = errors
            with self.assertRaises(DriverUnavailable):
                self.ui.collapse_input()
        self.p.req.assert_not_called()
