"""Offline tests only. All Lab, DB, device, timer and permit boundaries are fake."""
from contextlib import contextmanager, ExitStack, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import authorize_messages as cli


OPTIONS = ['Demo sticker', 'Demo GIF', 'Test Museum', 'Test Card']


def row(rid=21, project=1, suite=2, title=cli.suite.TITLE, actor='labdemo',
        size=12, status=0, received=0):
    return '\t'.join(map(str, (rid, project, suite, title, actor, size, status, received)))


class NativeMessages(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (tmp / 'preview-contact').write_text('Demo-B')
        (tmp / 'peer-b').write_text('Demo-A')
        self.folder = tmp / 'messages-test'
        self.ticket = tmp / 'fake-ticket'
        self.output = stack.enter_context(redirect_stdout(StringIO()))
        self.answer = stack.enter_context(patch('builtins.input', side_effect=OPTIONS + ['确认发给Demo-B']))
        self.tty = stack.enter_context(patch.object(cli.sys, 'stdin'))
        self.tty.isatty.return_value = True
        self.now = 100.
        clock = stack.enter_context(patch.object(cli, 'time'))
        clock.time.side_effect = clock.monotonic.side_effect = lambda: self.now
        clock.sleep.side_effect = self.advance
        self.poll = Mock()
        self.started = False
        stack.enter_context(patch.multiple(cli.suite, P=tmp, ACTIVE=self.ticket,
            preflight=Mock(), check_catalog=Mock(), bindings=Mock(return_value='AB'),
            permit=self.fake_permit, db=self.db))

    def advance(self, seconds):
        self.now += seconds

    @contextmanager
    def fake_permit(self, options):
        self.assertFalse(self.started)
        self.started = True
        self.folder.mkdir()
        self.ticket.write_text(json.dumps(dict(folder=self.folder.name, peer='AB',
            actions=list(cli.suite.TYPES), options=options, until=self.now + 1800)))
        try:
            yield self.folder
        finally:
            self.ticket.unlink(missing_ok=True)

    def db(self, sql):
        self.assertTrue(sql.startswith('select '))
        if 'test_suites_devices' in sql:
            return '1'
        self.assertTrue(self.ticket.is_file())
        if 'max(id)' in sql:
            return '20'
        self.assertIn('where id>20 or status=0', sql)
        return self.poll()

    def test_scoped_report_remains_live_past_start_deadline(self):
        calls = 0
        def result():
            nonlocal calls
            calls += 1
            if calls == 1:
                self.advance(115)
                return ''
            if calls <= 3:
                self.assertFalse((self.folder / 'report').exists())
                return row()
            self.assertEqual((self.folder / 'report').read_text(), '21')
            self.advance(40)
            if calls == 4:
                return row(received=3)
            for i in range(12):
                (self.folder / f'{i}.ok').touch()
            return row(status=1, received=12)
        self.poll.side_effect = result
        cli.main()
        cli.suite.preflight.assert_called_once_with(dict(zip(cli.suite.FIELDS, OPTIONS)))
        cli.suite.check_catalog.assert_called_once()
        self.assertFalse(self.ticket.exists())
        self.assertFalse((self.folder / 'stopped').exists())
        for label in (*cli.suite.LABELS, 'Demo-A', 'Demo-B', '相机', '麦克风', '通讯录', '位置', '#21'):
            self.assertIn(label, self.output.getvalue())

    def test_requires_interactive_approval(self):
        self.tty.isatty.return_value = False
        with self.assertRaises(RuntimeError):
            cli.main()
        self.answer.assert_not_called()
        self.tty.isatty.return_value = True
        self.answer.side_effect = OPTIONS + ['确认发给Other']
        with self.assertRaises(RuntimeError):
            cli.main()
        self.assertFalse(self.started)

    def test_unsafe_inputs_stop_before_preflight(self):
        for field, value in ((0, ''), (1, OPTIONS[0]), (2, '当前位置'), (3, '文件传输助手')):
            options = OPTIONS[:]
            options[field] = value
            self.answer.side_effect = options
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                cli.main()
        cli.suite.preflight.assert_not_called()
        self.assertFalse(self.started)

    def test_ambiguous_stale_wrong_suite_or_nonmanual_report(self):
        self.ticket.touch()
        for invalid in [row(rid=20), row(rid=21) + '\n' + row(rid=22), row(project=3),
                        row(suite=4), row(actor='SYSTEM'), row(title='other'), row(size=1)]:
            self.poll.return_value = invalid
            with self.subTest(invalid=invalid), self.assertRaises(RuntimeError):
                cli.current_report(20)

    def stopped(self):
        self.assertFalse(self.ticket.exists())
        self.assertTrue((self.folder / 'stopped').is_file())

    def test_expired_before_first_binding(self):
        self.poll.return_value = ''
        with self.assertRaisesRegex(RuntimeError, '120 秒'):
            cli.main()
        self.stopped()
        self.assertAlmostEqual(self.now, 220.)
        self.assertFalse((self.folder / 'report').exists())

    def test_late_query_result_is_not_bound(self):
        def late():
            self.advance(120)
            return row()
        self.poll.side_effect = late
        with self.assertRaisesRegex(RuntimeError, '120 秒'):
            cli.main()
        self.stopped()
        self.assertFalse((self.folder / 'report').exists())

    def test_ended_report_cannot_be_bound(self):
        self.poll.return_value = row(status=1, received=12)
        with self.assertRaises(RuntimeError):
            cli.main()
        self.stopped()
        self.assertFalse((self.folder / 'report').exists())

    def test_status_without_evidence_is_not_a_pass(self):
        self.poll.side_effect = [row(), row(), row(status=1, received=12)]
        with self.assertRaisesRegex(RuntimeError, '证据不全'):
            cli.main()
        self.stopped()

    def test_another_report_cannot_take_over(self):
        self.poll.side_effect = [row(), row(), row(rid=22)]
        with self.assertRaises(RuntimeError):
            cli.main()
        self.stopped()
        self.assertEqual((self.folder / 'report').read_text(), '21')

    def test_identity_change_during_recheck(self):
        cli.suite.check_catalog.side_effect = lambda: setattr(cli.suite.bindings, 'return_value', 'changed')
        self.poll.return_value = row()
        with self.assertRaises(RuntimeError):
            cli.main()
        self.stopped()
        self.assertFalse((self.folder / 'report').exists())

    def test_agent_stops_mid_report(self):
        def end():
            if (self.folder / 'report').exists():
                (self.folder / 'stopped').touch()
            return row()
        self.poll.side_effect = end
        with self.assertRaises(RuntimeError):
            cli.main()
        self.stopped()

    def test_interrupt_revokes_approval(self):
        self.poll.side_effect = [row(), row(), KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            cli.main()
        self.stopped()
