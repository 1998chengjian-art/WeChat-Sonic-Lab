"""Offline contracts for the native Sonic steps. No browser, camera or device is used."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import catalog
import call_segments as segments
import message_evidence as evidence
import message_suite
import native_messages
import run_guard
import roundtrip

class Catalog(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'cases/sonic.json').read_text())
    def test_docs_and_form(self):
        self.assertEqual((ROOT/'docs/三语用例步骤.md').read_text(),catalog.render(self.cfg))
        for steps in list(self.cfg['public'].values())+[c['steps'] for s in self.cfg['suites'] for c in s['cases']]:
            for kind,body,text,*args in steps:
                self.assertIn(kind,catalog.LABELS)
                if kind=='runScript':
                    self.assertEqual(text,'Python')
                    compile(body,'Sonic','exec')
                    self.assertNotIn('wx_steps.run(',body)
                elif kind=='publicStep':
                    self.assertIn(body,self.cfg['public'])
                elif kind in ('click','isExistEle','sendKeys'):
                    self.assertIn(args[0],self.cfg['elementNames'])
                    if len(args)>1:
                        self.assertEqual(args[1],{'optional':True})
                        self.assertEqual(kind,'click')
    def test_settings_and_search(self):
        public=list(self.cfg['public'].values())
        self.assertEqual(self.cfg['params'],{'wxBundle':'com.tencent.xin'})
        self.assertEqual(public[0][:2],[['unLock','',''],['openApp','','{{wxBundle}}']])
        self.assertEqual(public[1][:2],[['unLock','',''],['openApp','','com.tencent.xin']])
        self.assertIn(['sendKeys','{{wxPeer}}','','联系人搜索框'],public[1])
        for c in self.cfg['suites'][0]['cases']:
            self.assertEqual([s[3] for s in c['steps'][-3:]],['左上返回','我页·服务','我页·设置'])
    def test_read_only_surface(self):
        case=self.cfg['suites'][2]['cases'][0]
        self.assertEqual([a[3] for a in case['steps'] if a[0]=='click'],['聊天工具栏']*2)
        self.assertEqual([a[1].splitlines()[-1] for a in case['steps'] if a[0]=='runScript'],
                         ['start_receipt()','check_receipt()','restore_pair()'])
        self.assertNotIn('sendKeys',[a[0] for a in case['steps']])
    def test_message_actions(self):
        cases=self.cfg['suites'][1]['cases']
        for code,t in zip(message_suite.MESSAGE_ORDER,message_suite.TYPES):
            c=cases[int(code[1:])-1]
            scripts=[s[1].splitlines()[-1] for s in c['steps'] if s[0]=='runScript']
            if code=='M04':
                self.assertEqual(scripts.pop(),'finish_photo()')
                self.assertEqual(c['steps'][-2],['isExistEle','true','','单聊·已发图片'])
            self.assertEqual(scripts[-1],'message('+repr(t)+')')
        for i,k in {2:'输入栏·表情',3:'输入栏·表情',4:'面板·相册',5:'面板·相册',6:'面板·拍摄',
                    7:'输入栏·语音',8:'聊天工具栏',9:'面板·位置',10:'聊天工具栏',11:'长按菜单·引用',12:'长按菜单·转发'}.items():
            self.assertIn(['click','','',k],cases[i-1]['steps'])
        for c in cases:
            self.assertNotIn(['click','','','发送'],c['steps'])

class Guard(unittest.TestCase):
    def test_unplugged_receiver_cannot_wake_sender(self):
        with patch.multiple(run_guard,ready=lambda r:False,registered=lambda r:True,
                            online=lambda r:r=='A',P=Path('never-exists')),patch.object(run_guard,'boot') as boot:
            with self.assertRaisesRegex(RuntimeError,'12 Pro'):run_guard.devices(5)
            boot.assert_not_called()

    def test_wrong_start_page_blocks_submission(self):
        for number in (2,4,5):
            submit=Mock()
            with patch.object(native_messages,'review',return_value=('bound',{})), \
                    patch('three_messages.at_me',side_effect=lambda role:role=='A'), \
                    self.assertRaisesRegex(RuntimeError,'B 未确认'):
                native_messages.launch_once(submit,Mock(),number)
            submit.assert_not_called()

    def test_busy_or_unavailable(self):
        with patch.object(run_guard,'gateway',return_value={'code':2000}) as proxy, \
             patch.object(run_guard,'db',return_value='39'), \
             patch.object(run_guard,'devices') as boot:
            with self.assertRaisesRegex(RuntimeError,'39'):
                run_guard.launch(3,'dummy')
            boot.assert_not_called()
            self.assertEqual(proxy.call_count,1)
    def test_locked_b_and_wrong_app(self):
        with patch.multiple(run_guard,ready=lambda r:True,registered=lambda r:True,online=lambda r:True), \
             patch.object(run_guard,'P',Path('never-exists')):
            with patch.object(run_guard,'get',side_effect=[False,True]):
                with self.assertRaisesRegex(RuntimeError,'已锁屏'):run_guard.devices(3)
            with patch.object(run_guard,'get',side_effect=[False,False,{'bundleId':'elsewhere'}]):
                with self.assertRaisesRegex(RuntimeError,'切回微信'):run_guard.devices(3)
    def test_no_retry_after_disconnect(self):
        with patch.multiple(run_guard,idle=Mock(),devices=Mock()), \
             patch.object(run_guard,'gateway',side_effect=[{'code':2000},ConnectionResetError()]) as proxy:
            with self.assertRaises(ConnectionResetError):run_guard.launch(3,'dummy')
            self.assertEqual(proxy.call_count,2)
    def test_no_permit_on_cancel(self):
        submit=Mock()
        with patch.object(native_messages,'review',side_effect=RuntimeError('cancel')):
            with self.assertRaises(RuntimeError):native_messages.launch_once(submit,Mock())
            submit.assert_not_called()
    def test_confirmation_must_be_explicit(self):
        for rc,output in ((1,'approved'),(0,'')):
            with patch.object(native_messages.subprocess,'run',return_value=SimpleNamespace(returncode=rc,stdout=output)):
                with self.assertRaises(RuntimeError):native_messages.ask('test','approve')
    def test_no_out_of_order_segments(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            with self.assertRaises(RuntimeError):segments.claim(d,'voice','sid')
            segments.claim(d,'gate','sid')
            with self.assertRaises(FileExistsError):segments.claim(d,'gate','sid')
            (d/'ok-gate').write_text('sid')
            with self.assertRaises(RuntimeError):segments.claim(d,'dial','wrong-session')
            segments.claim(d,'dial','sid')
            (d/'stopped').touch()
            with self.assertRaises(RuntimeError):segments.claim(d,'contact','sid')
    def test_round_bound_draft(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(roundtrip,'P',Path(tmp)), \
             patch.object(roundtrip,'bubbles',return_value=[]), patch.object(roundtrip.time,'time',return_value=1700000000):
            a,b=Mock(),Mock()
            body='Hello مرحبا 🙂 LAB-1700000000000'
            for v in ['unrelated','Hello مرحبا 🙂 LAB-1699900000000']:
                with patch.object(roundtrip,'value',return_value=v):
                    with self.assertRaises(RuntimeError):roundtrip.native_draft(a,b)
            with patch.object(roundtrip,'value',side_effect=lambda p:body if p is a else ''):
                roundtrip.native_draft(a,b)
                self.assertEqual(roundtrip.text(),body)
                with self.assertRaises(RuntimeError):roundtrip.native_draft(a,b)
            a.click.assert_not_called()
    def test_ephemeral_digest_round_trip(self):
        first=evidence._Screen(b'x',(b'y',),(False,),False,0)
        second=evidence._Screen(b'a',(b'b',),(True,),False,3)
        with tempfile.TemporaryDirectory() as tmp, patch.object(evidence,'_KEY',b'q'*24):
            file=Path(tmp)/'baseline'
            message_suite.baseline(file,[first,second])
            evidence._KEY=b'd'*24
            self.assertEqual(message_suite.baseline(file),(first,second))
            self.assertEqual(evidence._KEY,b'q'*24)
            self.assertFalse(file.exists())
