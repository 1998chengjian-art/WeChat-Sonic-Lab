"""Exercise the Sonic export in order with fake receipts. No device or network."""
import ast
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import call_result
import call_segments
import full_run as full
import message_suite as ms
import paired_check as pair
import roundtrip
import suite_plan


class Flow(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.root=root
        self.rid='510'
        self.logs=[]
        self.cfg=json.loads((ROOT/'cases/sonic.json').read_text())
        stack.enter_context(patch.multiple(ms,P=root,ACTIVE=root/'messages-once',
            idle=Mock(),bindings=lambda:'test-only',db=lambda sql:self.rid))
        stack.enter_context(patch.multiple(full,P=root,confirm_agent=Mock(),
            db=lambda sql:'\n'.join(self.logs)))
        stack.enter_context(patch.object(full.time,'sleep'))
        self.options=dict(sticker_label='TestSticker',gif_label='DemoGIF',
                          public_location='Test Museum',test_card='TestCard')

    def stages(self,case):
        for row in case['steps']:
            steps=self.cfg['public'][row[1]] if row[0]=='publicStep' else [row]
            for kind,body,*_ in steps:
                if kind=='runScript':
                    call=ast.parse(body.splitlines()[-1],mode='eval').body
                    yield call.func.id,[ast.literal_eval(arg) for arg in call.args]

    def replay(self,number,missing=''):
        cases=suite_plan.ordered_cases(self.cfg,self.cfg['suites'][number-1])
        self.logs=[]
        self.rid=str(int(self.rid)+1)
        visited=[]
        with ms.permit({} if number==4 else self.options,number) as d:
            ms.once(d/'report',self.rid)
            for case in cases:
                code=case['name'].split()[0]
                sid='session-'+code
                for stage,args in self.stages(case):
                    if stage in ('search_bar','unique_contact'):continue
                    if stage=='message':
                        self.assertEqual(ms.authorize()[0],d)
                        full.before(d,code,number)
                        action,=args
                        i=ms.cursor(d,action,sid,number)
                        if action=='gate':continue
                        if action=='contact':
                            ms.once(d/f'{i}.contacted')
                        elif action=='panel':
                            self.assertIn(code,('M04','M05','M06','M08','M09','M10'))
                            ms.once(d/f'{i}.panel-ready',sid)
                        elif action.startswith(('preview_','source_')):
                            ms.once(d/f'{i}.{action}.ok',sid)
                        else:
                            self.assertEqual(ms.MESSAGES[code][0],action)
                            ms.once(d/f'{i}.attempt')
                            if code!=missing:ms.once(d/f'{i}.ok')
                            if code=='M01':
                                ms.once(self.root/'latest-paired',d.name)
                                ms.once(d/'round-token','LAB-FF1234')
                                ms.once(d/'round-send')
                                ms.once(d/'round-delivered')
                            if code=='M12':ms.once(d/'forward-confirmed')
                            visited.append(action)
                    elif stage=='finish_photo':
                        self.assertEqual(code,'M04')
                        a,b=Mock(),Mock()
                        with patch.object(ms,'Phone',side_effect=[a,b]),patch.object(ms,'require_clear'), \
                             patch.object(pair,'verify_existing') as verify:
                            ms.finish_photo(Mock(sid=sid),d,number)
                        self.assertEqual((d/'messages-restored').is_file(),number==2)
                        self.assertEqual(verify.call_count,2 if number==2 else 0)
                        for phone in (a,b):
                            self.assertEqual(phone.back.call_count,int(number==2))
                    elif stage=='call_case':
                        self.assertEqual(full.folder_for(code),d)
                        kind,part=args
                        (d/code).mkdir(exist_ok=True)
                        call_segments.claim(d/code,part,sid)
                        ms.once(d/code/('ok-'+part),sid)
                        if part=='dial':visited.append(kind+'_call')
                        if part=='check' and kind=='video':ms.once(d/'calls-restored')
                    else:
                        action={'start_receipt':'start','check_receipt':'checked','restore_pair':'restore'}[stage]
                        with full.receipt_context(action,sid):
                            if action=='checked':visited.append('review')
                self.logs.append(code+'\t1')
            self.assertEqual(visited,ms.allowed(number))
            self.assertEqual(full.completed(self.rid,number),[c['name'].split()[0] for c in cases])
            self.assertEqual((d/'restore').exists(),number==5)
            self.assertEqual((d/'calls-restored').exists(),number in (4,5))
            (self.root/'latest-paired').unlink()

    def test_three_isolated_dry_cycles_and_short_suites(self):
        for number in (2,2,2,4,4,4,5,5,5):self.replay(number)

    def test_missing_last_photo_blocks_first_call(self):
        with self.assertRaisesRegex(RuntimeError,'前序消息'):self.replay(5,missing='M04')
        self.assertEqual(len(self.logs),11)
        d=pair.current_folder(self.root)
        self.assertFalse((d/'L01').exists())
        self.assertFalse((d/'t-start-gate').exists())

    def test_duplicate_photo_cleanup_does_not_navigate_or_create_receipts(self):
        with patch.object(full,'before'),patch.object(ms,'Phone') as phone:
            d=self.root
            for i in range(12):
                ms.once(d/f'{i}.attempt')
                ms.once(d/f'{i}.ok')
            ms.once(d/'forward-confirmed')
            ms.once(d/'11.gate','test-session')
            ms.once(d/'photo-finish-claim','test-session')
            with self.assertRaises(FileExistsError):
                ms.finish_photo(Mock(sid='test-session'),d,2)
            phone.assert_not_called()
            self.assertFalse((d/'messages-restored').exists())

    def test_receiver_mismatch_keeps_both_chats_untouched(self):
        a,b=Mock(),Mock()
        def check(phone,body):
            if phone is b:raise RuntimeError('changed recipient')
        with patch.object(ms,'Phone',side_effect=[a,b]),patch.object(ms,'require_clear'), \
             patch.object(pair,'verify_existing',side_effect=check), \
             patch.object(pair,'review_body',return_value='Reply LAB-123456'),patch.object(full,'before'):
            d=self.root
            for i in range(12):
                ms.once(d/f'{i}.attempt')
                ms.once(d/f'{i}.ok')
            ms.once(d/'forward-confirmed')
            ms.once(d/'11.gate','test-session')
            with self.assertRaisesRegex(RuntimeError,'changed recipient'):
                ms.finish_photo(Mock(sid='test-session'),d,2)
            a.back.assert_not_called()
            b.back.assert_not_called()
            self.assertFalse((d/'messages-restored').exists())

    def test_forward_and_quoted_reply_are_not_duplicates(self):
        d=self.root
        for key in ('send','delivered'):ms.once(d/('round-'+key))
        ms.once(d/'round-token','LAB-FF1234')
        self.assertEqual(pair.review_body(d),'Hello مرحبا 🙂 LAB-FF1234')
        ms.once(d/'forward-confirmed')
        body=pair.review_body(d)
        self.assertEqual(body,'Reply LAB-FF1234')
        b=Mock(role='B',peer='TestSender')
        quote={'label':'TestSender,'+body+',引用,Hello مرحبا 🙂 LAB-FF1234','rect':{'y':120}}
        copy={'label':'TestSender,文字,'+body,'rect':{'y':185,'height':33}}
        b.find.return_value=[copy,quote]
        with patch.object(roundtrip,'P',d):
            self.assertIs(call_result.call_anchor(b),copy)
            self.assertIs(call_result.call_anchor(b,visible=False),copy)
            b.find.return_value=[quote]
            with self.assertRaises(RuntimeError):call_result.call_anchor(b)
            for bad in ([copy,dict(copy)], [dict(copy,label='我,'+body)],
                        [dict(copy,label='TestSender,Reply LAB-FB1234')], [copy,dict(quote,rect={'y':265})]):
                b.find.return_value=bad
                with self.assertRaises(RuntimeError):call_result.call_anchor(b)
        b.click.assert_not_called()
