"""Simulated reports only. No UI, device, server or contact access."""
from pathlib import Path
import tempfile,sys,unittest
from contextlib import ExitStack,nullcontext
from unittest.mock import patch,call
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import three_messages as batch
import acceptance

class Three(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.pair=('scope','TestB','TestA')
        self.options=dict(sticker_label='WX-S',gif_label='WX-G',public_location='Test Museum',test_card='TestB')
        stack.enter_context(patch.object(batch.guard,'idle'))
        stack.enter_context(patch.object(batch,'settings',return_value=(self.pair,self.options)))
        stack.enter_context(patch.object(batch,'db',return_value='60'))
        stack.enter_context(patch('builtins.print'))
        self.ask=stack.enter_context(patch('builtins.input',return_value='RUN 3'))
        self.results=stack.enter_context(patch.object(acceptance,'runs',return_value=[(str(i),12,True) for i in range(61,64)]))

    def test_batch_is_bounded(self):
        with patch.object(batch,'one',side_effect=[61,62,63]) as one:
            batch.batch()
            self.assertEqual(one.call_args_list,[call(self.pair,self.options,i) for i in (60,61,62)])
        self.results.assert_called_once_with(2)

    def test_batch_only_verifies_restoration_and_never_repeats_back(self):
        with tempfile.TemporaryDirectory() as work,patch.object(batch,'at_me',return_value=True) as at_me:
            root=Path(work)
            with self.assertRaisesRegex(RuntimeError,'双机收尾'):
                batch.restore(root)
            at_me.assert_not_called()
            (root/'messages-restored').touch()
            batch.restore(root)
            self.assertCountEqual(at_me.call_args_list,[call('A'),call('B')])
            at_me.side_effect=lambda r:r=='A'
            with self.assertRaisesRegex(RuntimeError,'停止下一轮'):
                batch.restore(root)

    def test_never_retry_after_failure(self):
        with patch.object(batch,'one',side_effect=[61,RuntimeError('stop')]) as one:
            with self.assertRaises(RuntimeError):batch.batch()
            self.assertEqual(one.call_count,2)
        self.results.assert_not_called()

    def test_missing_approval_does_nothing(self):
        self.ask.return_value=''
        with patch.object(batch,'one') as one,self.assertRaises(RuntimeError):batch.batch()
        one.assert_not_called()

    def test_unrelated_ids_cannot_pass(self):
        self.results.return_value=[('61',12,True),('63',12,True),('64',12,True)]
        with patch.object(batch,'one',side_effect=[61,62,63]),self.assertRaises(RuntimeError):batch.batch()

    def test_report_changed_before_start(self):
        with patch.object(batch.guard,'devices'),patch.object(batch.ticket,'single_device'), \
             patch.object(batch.ms,'preflight'),patch.object(batch.ms,'dual',return_value=[True,True]), \
             patch.object(batch.svc,'connect'),patch.object(batch.guard,'gateway') as run:
            with self.assertRaises(RuntimeError):batch.one(self.pair,self.options,59)
        run.assert_not_called()

    def test_no_retry_after_ambiguous_request(self):
        with tempfile.TemporaryDirectory() as d,patch.object(batch.guard,'devices'),patch.object(batch.ticket,'single_device'), \
             patch.object(batch.ms,'preflight'),patch.object(batch.ms,'dual',return_value=[True,True]), \
             patch.object(batch.ms,'permit',return_value=nullcontext(Path(d))), \
             patch.object(batch.svc,'connect'),patch.object(batch.svc,'token','dummy',create=True), \
             patch.object(batch.guard,'gateway',side_effect=TimeoutError()) as run:
            with self.assertRaises(TimeoutError):batch.one(self.pair,self.options,60)
        run.assert_called_once_with(batch.guard.ROUTE+'?id=2','dummy')

    def test_matrix_requires_terminal_case_and_receipt(self):
        rows='51 3 10 1 0 14 M01 0\n51 3 11 1 0 13 M02 0\n51 3 12 0 2 10 M03 0\n52 0 10 0 0 11 M01 0'
        markers=acceptance.Counter({('51','10','M01'):1,('51','12','M03'):1,('52','10','M01'):1})
        with patch.object(acceptance,'db',return_value=rows),patch.object(acceptance,'message_markers',return_value=markers):
            self.assertEqual(acceptance.delivery_matrix(),{'51':dict(M01='通过',M02='缺证据',M03='失败'),'52':dict(M01='运行中')})

    def test_failed_registration_and_prevented_send_are_not_delivery(self):
        rows='37 3 12 0 1 12 M03 0\n37 3 14 0 2 4 M05 2\n36 3 11 0 2 3 M02 1'
        with patch.object(acceptance,'db',return_value=rows),patch.object(acceptance,'message_markers',return_value=acceptance.Counter()):
            self.assertEqual(acceptance.delivery_matrix(),
                {'37':dict(M03='失败',M05='已拦截'),'36':dict(M02='设备未就绪')})
