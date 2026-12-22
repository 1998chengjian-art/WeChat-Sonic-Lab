"""Reproduce the M09 map transition with fake WDA replies. No device access."""
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from message_actions import _UI
from preview import DriverUnavailable, Phone

APP = {'bundleId': 'com.tencent.xin'}
OS = {'bundleId': 'com.apple.springboard'}
FIELD = {'type': 'XCUIElementTypeSearchField'}
ALERT = {'type': 'XCUIElementTypeAlert'}


class MapEntry(unittest.TestCase):
    def setUp(self):
        wait = patch('time.sleep')
        wait.start()
        self.addCleanup(wait.stop)
        self.phone = Mock(role='A')
        self.phone.request.side_effect = lambda path: False if path == '/wda/locked' else APP
        self.ui = _UI(self.phone, {'public_location':'Test Museum'}, Mock(), Mock())

    def tearDown(self):
        self.phone.click.assert_not_called()
        self.phone.req.assert_not_called()
        self.ui.send_once.assert_not_called()

    def test_field_already_visible_or_loading(self):
        self.phone.find.side_effect = [[], [], [FIELD]]
        self.assertEqual(self.ui.map_search(), FIELD)
        self.assertIn('搜索地点', self.phone.find.call_args.args[0])
        self.assertIn('XCUIElementTypeAlert', self.phone.find.call_args.args[0])
        self.ui.permit.assert_not_called()

    def test_sheet_wins_over_visible_field(self):
        self.phone.find.side_effect = [[FIELD, ALERT], [FIELD]]
        self.assertEqual(self.ui.map_search(), FIELD)
        self.ui.permit.assert_called_once_with('location')

    def test_springboard_and_return(self):
        self.phone.request.side_effect = [False, OS, False, APP]
        self.phone.find.return_value = [FIELD]
        self.assertEqual(self.ui.map_search(), FIELD)
        self.ui.permit.assert_called_once_with('location')

    def test_persistent_sheet_is_not_accepted_twice(self):
        self.phone.find.return_value = [ALERT]
        with self.assertRaisesRegex(RuntimeError, '不重复授权'):
            self.ui.map_search()
        self.ui.permit.assert_called_once_with('location')

    def test_ambiguous_missing_or_unexpected_field(self):
        for rows in ([], [FIELD, FIELD], [{'type':'XCUIElementTypeButton'}]):
            self.phone.find.return_value = rows
            with self.assertRaises(RuntimeError):
                self.ui.map_search()
        self.ui.permit.assert_not_called()

    def test_one_transient_lookup_can_recover(self):
        lost = DriverUnavailable('offline', transient=True)
        self.phone.find.side_effect = [lost, [FIELD]]
        self.assertEqual(self.ui.map_search(), FIELD)
        self.assertEqual(self.phone.request.call_count, 4)
        self.phone.find.side_effect = [lost, lost, [FIELD]]
        with self.assertRaises(DriverUnavailable):
            self.ui.map_search()
        self.assertEqual(self.phone.find.call_count, 4)

    def test_no_lookup_replay_after_session_loss(self):
        self.phone.find.side_effect = DriverUnavailable('invalid session')
        with self.assertRaises(DriverUnavailable):
            self.ui.map_search()
        self.phone.find.assert_called_once()

    def test_app_change_or_lock_on_recovery(self):
        lost = DriverUnavailable('read interrupted', transient=True)
        for change in ([True], [False, {'bundleId':'other'}]):
            self.phone.request.side_effect = [False, APP] + change
            self.phone.find.side_effect = [lost, [FIELD]]
            with self.assertRaises(RuntimeError):
                self.ui.map_search()
        self.assertEqual(self.phone.find.call_count, 2)
        self.ui.permit.assert_not_called()

    def test_click_lost_is_final(self):
        self.ui.menu = Mock()
        self.ui.find = Mock()
        self.phone.find.return_value = [FIELD]
        self.ui.tap = Mock(side_effect=[None, DriverUnavailable('lost click', transient=True)])
        with self.assertRaises(DriverUnavailable):
            self.ui.location()
        self.assertEqual(self.ui.tap.call_count, 2)
        self.phone.find.assert_called_once()


@patch('time.sleep')
class StatusReads(unittest.TestCase):
    def setUp(self):
        self.p = object.__new__(Phone)
        self.p.url = 'http://127.0.0.1:10000'
        self.p.role = 'A'
        self.p.http = Mock()

    def test_busy_then_recovered(self, _):
        self.p.http.open.side_effect = [TimeoutError(), HTTPError(self.p.url,503,'busy',{},io.BytesIO()),
                                       io.BytesIO(b'{"value":false}')]
        self.assertIs(self.p.request('/wda/locked'), False)
        self.assertEqual(self.p.http.open.call_count, 3)

    def test_hard_limit_and_diagnostics(self, _):
        self.p.http.open.side_effect = TimeoutError()
        with self.assertRaisesRegex(DriverUnavailable, '/wda/locked, TimeoutError, 3'):
            self.p.request('/wda/locked')
        self.assertEqual(self.p.http.open.call_count, 3)

    def test_null_is_not_unlocked(self, _):
        self.p.http.open.return_value = io.BytesIO(b'{"value":null}')
        with self.assertRaises(DriverUnavailable):
            self.p.request('/wda/locked')
        self.p.http.open.assert_called_once()

    def test_never_retry_or_print_session_on_ambiguous_action(self, _):
        self.p.http.open.side_effect = HTTPError(self.p.url,503,'busy',{},io.BytesIO())
        with self.assertRaises(DriverUnavailable) as raised:
            self.p.request('/session/private-id/wda/tap', {'x': 1, 'y': 1})
        self.p.http.open.assert_called_once()
        self.assertNotIn('private-id',str(raised.exception))
