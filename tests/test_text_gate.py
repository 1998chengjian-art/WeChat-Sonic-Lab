"""Simulate M01 with disposable metadata and zero WDA or network connections."""
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import message_debug as md
import roundtrip as rt

class SingleText(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.file=self.root/'m01-active'
        stack.enter_context(patch.object(md,'P',self.root))
        stack.enter_context(patch.object(md,'ACTIVE',self.file))
        stack.enter_context(patch.object(md,'bindings',return_value='binding'))
        stack.enter_context(patch.object(md,'idle'))
        stack.enter_context(patch.object(md.sys.stdin,'isatty',return_value=True))
        stack.enter_context(patch.object(rt,'P',self.root))
        for name in ('preview-contact','peer-b'):(self.root/name).write_text('test-only')

    def test_denial_creates_no_permit(self):
        with patch('builtins.input',return_value=''),self.assertRaises(RuntimeError):
            with md.permit():self.fail('No operator confirmation')
        self.assertFalse(self.file.exists())

    def test_action_and_replay(self):
        with patch('builtins.input',return_value='仅发一条文字'),md.permit() as d:
            sid='test-session'
            for step in ('contact','text','voice','video','photo','forward'):
                with self.assertRaises(RuntimeError):md.check_ticket(sid,step,True)
            self.assertEqual(md.check_ticket(sid,'gate',True),d)
            with self.assertRaises(RuntimeError):md.check_ticket('wrong-session','contact',True)
            for s in ('contact','text'):self.assertEqual(md.check_ticket(sid,s,True),d)
            self.assertEqual(md.check_ticket(sid,'text',False),d)
            with self.assertRaises(RuntimeError):md.check_ticket(sid,'text',True)
        self.assertFalse(self.file.exists())

    def test_no_operator_or_timeout(self):
        self.file.write_text('{}')
        with self.assertRaisesRegex(RuntimeError,'No operator'):md.check_ticket('test-session','gate',True)
        data=dict(limit=1,action='text',bindings='binding',until=120)
        for override in ({'until':99},{'until':801},{'limit':2},{'bindings':'changed'},{'action':'call'}):
            with self.assertRaises(RuntimeError):md.validate({**data,**override},'test-session','gate',[],100)

    def test_draft_or_blocker_never_clicks(self):
        (self.root/'round-draft').touch()
        a,b=Mock(),Mock()
        with patch.object(rt,'bubbles',return_value=[]),patch.object(rt,'value',return_value='different'):
            with self.assertRaises(RuntimeError):rt.send((a,b))
        with patch.object(rt,'bubbles',return_value=[]),patch.object(rt,'value',return_value=rt.text()):
            with self.assertRaises(RuntimeError):rt.send((a,b),precommit=Mock(side_effect=RuntimeError('alert')))
        a.click.assert_not_called()
        self.assertFalse((self.root/'round-send').exists())

    def test_connection_lost_no_resend(self):
        (self.root/'round-draft').touch()
        a,b=Mock(),Mock()
        a.hittable.return_value=True
        a.click.side_effect=RuntimeError('transport')
        with patch.object(rt,'bubbles',return_value=[]),patch.object(rt,'value',return_value=rt.text()):
            for _ in range(2):
                with self.assertRaises(RuntimeError):rt.send((a,b))
        a.click.assert_called_once()
        self.assertTrue((self.root/'round-send').exists())
        self.assertFalse((self.root/'round-delivered').exists())

    def test_reject_duplicate_fixture_before_draft(self):
        a,b=Mock(),Mock()
        with patch.object(rt,'bubbles',return_value=[{}]):
            with self.assertRaises(RuntimeError):rt.prepare((a,b))
        a.click.assert_not_called()
