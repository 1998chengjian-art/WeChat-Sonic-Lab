"""Sonic 05 contracts. Test doubles only, no phones, launch requests or actual payments."""
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch, Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import authorize_messages as auth
import full_run as full
import message_suite as ms
import run_guard
import suite_plan as plan
import roundtrip as rt

class Plan(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((ROOT/'cases/sonic.json').read_text())
        self.suite=self.data['suites'][4]
    def test_graph(self):
        cases=plan.ordered_cases(self.data,self.suite)
        self.assertEqual(len(cases),15)
        self.assertEqual([x['name'].split()[0] for x in cases],
                         'M01 M02 M03 M05 M06 M07 M08 M09 M10 M11 M12 M04 L01 L02 P01'.split())
        self.assertEqual(ms.allowed(5),'text sticker gif video camera voice file location card reply forward photo voice_call video_call review'.split())
        self.assertEqual(ms.allowed(4),['text','photo','voice_call','video_call'])
        self.assertEqual(ms.allowed(2),ms.allowed(5)[:12])
        self.assertEqual(cases[-1]['steps'][1],cases[0]['steps'][1])
        self.assertTrue(cases[-1]['steps'][1][1].startswith('M ·'))
        self.assertEqual(len({id(c) for c in cases}),15)
        self.assertEqual({id(c) for c in cases},{id(c) for s in self.data['suites'][1:] for c in s['cases']})
        self.assertTrue(all(not c['name'].startswith('S') for c in cases))
        self.assertEqual(len(self.data['suites'][0]['cases']),9)
        for case in cases:
            self.assertLessEqual(len(case['description']),255)
        self.assertIn('restore_pair()',str(cases[-1]['steps']))
        self.assertNotIn('transfer',str(cases))
    def test_no_shadow_or_reorder(self):
        order=self.suite['caseOrder']
        order[-1],order[-2]=order[-2],order[-1]
        with self.assertRaises(ValueError):plan.ordered_cases(self.data,self.suite)
    def test_manual_run_only(self):
        row='32\t1\t5\t'+plan.full_title()+'\tlabdemo\t15\t0\t0'
        with patch.object(ms,'db',return_value=row):
            self.assertEqual(auth.current_report(31,5),('32','0','0'))
            with self.assertRaises(RuntimeError):auth.current_report(31,2)
        for wrong in (row.replace('labdemo','cron'),row.replace('15\t0','25\t0'),row+'\n'+row):
            with patch.object(ms,'db',return_value=wrong),self.assertRaises(RuntimeError):
                auth.current_report(31,5)
    def test_no_shortcut(self):
        with patch.object(run_guard,'gateway',return_value={'code':2000}) as proxy, \
             patch.object(run_guard,'devices'), patch.object(run_guard,'idle'), \
             patch.object(run_guard,'P',Path('never-exists')), \
             patch('native_messages.review',side_effect=RuntimeError('cancel')):
            with self.assertRaises(RuntimeError):run_guard.launch(5,'test')
            self.assertEqual(proxy.call_count,1)
        self.assertNotEqual(ms.allowed(5),ms.allowed(2))
    def test_progress(self):
        for result in ('S01\t1','M04\t1','M01\t1\nM01\t1','M01\t3','M01\t4'):
            with patch.object(full,'db',return_value=result), self.assertRaises(RuntimeError):
                full.completed('42')
        with patch.object(full,'db',return_value='M01\t1\nM02\t1'):
            self.assertEqual(full.completed('42'),['M01','M02'])

    def test_each_pair_step_accepts_only_its_own_exact_prefix(self):
        for number,order in plan.ORDER.items():
            with tempfile.TemporaryDirectory() as tmp,patch.object(full.time,'sleep') as pause:
                folder=Path(tmp)
                ms.once(folder/'report','42')
                rows=[]
                for code in order:
                    with patch.object(full,'db',return_value='\n'.join(rows)):
                        full.before(folder,code,number)
                    rows.append(code+'\t1')
                pause.assert_not_called()
                with patch.object(full,'db',return_value='\n'.join(rows)),self.assertRaises(RuntimeError):
                    full.before(folder,order[-1],number)
                self.assertTrue((folder/'stopped').is_file())

    def test_previous_native_assertion_must_pass_before_more_sends(self):
        for number in (2,4,5):
            with tempfile.TemporaryDirectory() as tmp,patch.object(full.time,'sleep') as pause:
                f=Path(tmp)
                ms.once(f/'report','42')
                with patch.object(full,'db',side_effect=['','M01\t1']):
                    full.before(f,plan.ORDER[number][1],number)
                pause.assert_called_once()
                with patch.object(full,'db',return_value='M01\t4'),self.assertRaises(RuntimeError):
                    full.before(f,plan.ORDER[number][1],number)
                self.assertTrue((f/'stopped').is_file())
    def test_sender_timing_never_waits_for_b_after_answer(self):
        import calls
        p=Mock(role='A',peer='Lab',h=852)
        p.find.return_value=[dict(type='XCUIElementTypeButton',rect={'y':620})]
        rows=[('00:03',dict(type='XCUIElementTypeStaticText',rect={'y':150})),
              ('挂断',dict(type='XCUIElementTypeButton',rect={'y':620}))]
        with patch.object(calls,'observe',return_value=rows),patch.object(calls.time,'monotonic',return_value=105), \
             patch.object(calls,'read_both',side_effect=AssertionError):
            self.assertEqual(calls.sender_connection(p,'video',100),102)
        p.click.assert_not_called()
    def test_usb_transition_retries_only_read(self):
        import calls
        p=Mock(role='B')
        with patch.object(calls,'read',side_effect=[RuntimeError('B driver unavailable'),['ok']]) as read:
            self.assertEqual(calls.observe(p),['ok'])
            self.assertEqual(read.call_count,2)
        p.click.assert_not_called()
    def test_draft_repaired_only_when_exact(self):
        old='Hello مرحبا ?? LAB-1700000000000'
        new=old.replace('??','🙂')
        a,b=Mock(),Mock()
        a.path.return_value='/element/input'
        a.req.return_value=old
        with tempfile.TemporaryDirectory() as tmp,patch.object(rt,'P',Path(tmp)), \
             patch.object(rt,'bubbles',return_value=[]), patch.object(rt.time,'sleep'), \
             patch.object(rt.time,'time',return_value=1700000000), patch('paired_check.require_clear'):
            with patch.object(rt,'value',return_value=old+'x'),self.assertRaises(RuntimeError):rt.native_draft(a,b)
            a.req.assert_not_called()
            with patch.object(rt,'value',side_effect=[old,'','','','',new]):
                rt.native_draft(a,b)
            self.assertTrue((Path(tmp)/'round-draft').exists())
            self.assertFalse((Path(tmp)/'round-send').exists())
            a.req.assert_any_call('/wda/keys',{'value':list(new)})

    def test_native_send_key_uses_one_shared_limited_selector(self):
        from message_actions import LIBRARY
        p=Mock()
        rt.sendkey(p)
        selector=p.one.call_args.args[0]
        self.assertEqual(selector,LIBRARY['键盘·发送'][1])
        for token in ("'发送'", "'send'", "'Send'", 'visible == 1','enabled == 1',
                      'rect.x > 260','rect.y > 400', 'XCUIElementTypeButton'):
            self.assertIn(token,selector)
        for token in ('return','换行','确定','CONTAINS'):
            self.assertNotIn(token,selector)
        p.click.assert_not_called()
