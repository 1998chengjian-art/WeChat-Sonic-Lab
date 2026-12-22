"""No real device, dialog, database or messaging in this file."""
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import native_calls as native
import paired_live as live


class NativeCallGate(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.ticket=self.root/'paired-once'
        self.info=('64','bound','target','caller')
        self.current=Mock(return_value=self.info)
        self.ask=Mock(return_value=False)
        self.run=Mock()
        stack.enter_context(patch.multiple(native,P=self.root,current=self.current,ask=self.ask))
        stack.enter_context(patch.multiple(live,P=self.root,TICKET=self.ticket,run=self.run,
                                          db=lambda q: live.TITLE if 'select name' in q else '64',
                                          bindings=lambda:'bound'))

    def test_declined_is_final(self):
        with self.assertRaises(RuntimeError):native.execute(object())
        with self.assertRaises(FileExistsError):native.execute(object())
        self.ask.assert_called_once_with('64','target','caller')
        self.run.assert_not_called()
        self.assertFalse(self.ticket.exists())

    def test_switched_report_or_peer(self):
        self.current.side_effect=[self.info,('65','bound','target','caller')]
        self.ask.return_value=True
        with self.assertRaises(RuntimeError):native.execute(object())
        self.run.assert_not_called()

    def test_only_while_confirmed_for_this_report(self):
        self.ask.return_value=True
        def inside(driver):
            self.assertEqual((live.authorize()/'report').read_text(),'64')
        self.run.side_effect=inside
        native.execute(object())
        self.assertFalse(self.ticket.exists())
        with self.assertRaises(FileExistsError):native.execute(object())
        self.run.assert_called_once()

    def test_error_always_closes_permission(self):
        self.ask.return_value=True
        self.run.side_effect=ConnectionResetError()
        with self.assertRaises(ConnectionResetError):native.execute(object())
        self.assertFalse(self.ticket.exists())

    def test_changed_while_taking_lock(self):
        self.current.side_effect=[self.info,self.info,('64','changed','target','caller')]
        self.ask.return_value=True
        with self.assertRaises(RuntimeError):native.execute(object())
        self.run.assert_not_called()

    def test_not_a_suite(self):
        self.current.side_effect=RuntimeError('not a running report')
        with self.assertRaises(RuntimeError):native.execute(object())
        self.ask.assert_not_called()


class ReportScope(unittest.TestCase):
    def test_debug_scheduled_and_mixed_rejected(self):
        valid='71\t1\t4\t'+live.TITLE+'\tlabdemo'
        for row,status in [('', 'TESTING'), (valid,'DEBUGGING'), (valid+'\n'+valid,'TESTING'),
                           (valid.replace('labdemo','cron'),'TESTING'),
                           (valid.replace('\t4\t','\t2\t'),'TESTING')]:
            with patch.multiple(native,confirm_agent=Mock(),catalog=Mock(),
                                db=Mock(side_effect=[row,status]),bound=Mock(return_value='A')):
                with self.assertRaises(RuntimeError):native.current()

    def test_macos_approval_is_positive_only(self):
        for rc,text,accepted in [(1,'approved',False),(0,'stop',False),(0,'approved',True)]:
            proc=SimpleNamespace(returncode=rc,stdout=text)
            with patch.object(native.subprocess,'run',return_value=proc) as call:
                self.assertEqual(native.ask('85','target','caller'),accepted)
                self.assertEqual(call.call_args.args[0][0],'/usr/bin/osascript')
                self.assertIn('default button 1 cancel button 1',native.DIALOG)
