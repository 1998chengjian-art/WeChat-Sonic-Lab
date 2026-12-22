"""Guard contracts. The transport, notifications and both iPhones are simulated."""
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import run_guard as guard


class Screens(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.locked = {'A': False, 'B': False}
        self.front = {'A': 'com.tencent.xin', 'B': 'com.tencent.xin'}
        self.wake = Mock()
        self.notify = Mock()
        self.gateway = Mock(return_value={'code': 2000})
        self.ready = Mock(return_value=True)
        self.request = Mock(side_effect=self.read)
        stack.enter_context(patch.multiple(
            guard, P=Path(stack.enter_context(tempfile.TemporaryDirectory())),
            get=self.request, ready=self.ready, online=lambda r: True,
            registered=lambda r: True, idle=Mock(), boot=Mock(),
            wake_once=self.wake, notify_unlock=self.notify, gateway=self.gateway))

    def read(self, role, path):
        if path == '/wda/locked':
            return self.locked[role]
        self.assertEqual(path, '/wda/activeAppInfo')
        return {'bundleId': self.front[role]}

    def unlock(self, role):
        self.locked[role] = False

    def test_no_wake_if_already_unlocked(self):
        for number in range(1, 6):
            guard.devices(number, wake=True)
        self.wake.assert_not_called()
        self.notify.assert_not_called()

    def test_settings_only_checks_a(self):
        self.locked.update(A=True, B=True)
        self.wake.side_effect = self.unlock
        guard.devices(1, wake=True)
        self.wake.assert_called_once_with('A')
        self.assertEqual({c.args[0] for c in self.request.call_args_list}, {'A'})

    def test_guard_waits_for_face_id_on_b_and_submits_once(self):
        self.locked['B'] = True
        self.front['B'] = 'com.apple.springboard'
        def accept(_):
            self.assertEqual(self.gateway.call_count, 1)
            if self.locked['B']:
                self.unlock('B')
            else:
                self.front['B'] = 'com.tencent.xin'
        with patch.object(guard.time, 'sleep', side_effect=accept) as sleep:
            guard.launch(3, 'offline')
        self.assertEqual(sleep.call_count, 2)
        self.wake.assert_called_once_with('B')
        self.assertEqual(self.gateway.call_count, 2)
        self.gateway.assert_called_with(guard.ROUTE + '?id=3', 'offline')

    def test_one_attempt_per_bound_device(self):
        self.locked.update(A=True, B=True)
        self.wake.side_effect = self.unlock
        guard.devices(5, wake=True)
        self.assertCountEqual(self.wake.call_args_list, [call('A'), call('B')])
        self.assertEqual(self.ready.call_count, 4)

    def test_timeout_cannot_run_or_submit(self):
        self.locked['B'] = True
        with patch.object(guard, 'SCREEN_WAIT', 0), \
                patch('native_messages.launch_once') as launch, \
                self.assertRaisesRegex(RuntimeError, '12 Pro.*锁屏'):
            guard.launch(5, 'offline')
        self.assertEqual(self.gateway.call_count, 1)
        launch.assert_not_called()
        self.wake.assert_called_once_with('B')

    def test_recheck_does_not_try_again_after_user_confirmation(self):
        self.locked['A'] = True
        with self.assertRaisesRegex(RuntimeError, '已锁屏'):
            guard.devices(4)
        self.wake.assert_not_called()

    def test_disconnected_after_wake_cannot_submit(self):
        self.locked['B'] = True
        self.wake.side_effect = self.unlock
        self.ready.side_effect = [True, True, True, False]
        with self.assertRaisesRegex(RuntimeError, '连接变化'):
            guard.launch(3, 'offline')
        self.assertEqual(self.gateway.call_count, 1)

    def test_missing_device_and_malformed_state_cannot_wake_anyone(self):
        self.locked.update(A=True, B=None)
        with self.assertRaisesRegex(RuntimeError, '无法确认锁屏状态'):
            guard.devices(2, wake=True)
        with patch.object(guard, 'registered', side_effect=lambda r: r != 'B'), \
                self.assertRaisesRegex(RuntimeError, '12 Pro'):
            guard.devices(2, wake=True)
        self.wake.assert_not_called()

    def test_local_no_session_wda_command_has_no_secret_or_key_events(self):
        for role, port in (('A', 19847), ('B', 19848)):
            # Use the real command with a fake loopback connection.
            with patch.object(guard, 'HTTPConnection') as http:
                http.return_value.getresponse.side_effect = TimeoutError()
                wake_command(role)
                http.assert_called_once_with('127.0.0.1', port, timeout=8)
                http.return_value.request.assert_called_once_with(
                    'POST', '/wda/unlock', body=b'{}', headers={'Content-Type': 'application/json'})
                http.return_value.close.assert_called_once()


wake_command = guard.wake_once
