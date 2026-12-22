"""Report 44 regressions. Synthetic controls, never call a device or send."""
import json
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import acceptance
import message_actions as ui
import message_evidence as ev
import message_suite as ms
import preview


class Recovery(unittest.TestCase):
    @patch.object(preview.time,'sleep')
    def test_only_status_reads_can_retry(self,_):
        p=object.__new__(preview.Phone)
        p.url='http://127.0.0.1:10000'
        p.http=Mock()
        p.role='A'
        for path,expected in (('/wda/activeAppInfo',{'bundleId':'com.tencent.xin'}),('/wda/locked',False)):
            p.http.reset_mock()
            p.http.open.side_effect=[TimeoutError(),io.BytesIO(json.dumps({'value':expected}).encode())]
            self.assertEqual(p.request(path),expected)
            self.assertEqual(p.http.open.call_count,2)
        for path,data in (('/wda/keys',{}),('/wda/tap',{}),('/wda/touchAndHold',{}),
                          ('/wda/activeAppInfo',{}),('/screenshot',None)):
            p.http.reset_mock()
            p.http.open.side_effect=ConnectionResetError()
            with self.assertRaises(preview.DriverUnavailable):p.request(path,data)
            self.assertEqual(p.http.open.call_count,1)

    def test_toolbar_and_peer_must_coexist_in_one_frame(self):
        p=Mock(role='A',peer='LabB')
        header={'type':'XCUIElementTypeOther'}
        toolbar={'type':'XCUIElementTypeButton'}
        p.find.return_value=[toolbar,header]
        preview.Phone.chat(p)
        p.find.assert_called_once()
        for rows in ([header,header],[toolbar,toolbar],[header],[toolbar,header,header],[]):
            p.find.return_value=rows
            with self.assertRaises(RuntimeError):preview.Phone.chat(p)

    def test_forward_share_preview_is_a_button(self):
        text='Reply LAB-1234567890123'
        tree=self.dialog(text)
        for i in (3,4):tree[i].tag='XCUIElementTypeButton'
        ui.share_dialog(tree,'Lab B','forward',{'reply_text':text})
        with self.assertRaises(RuntimeError):
            ui.share_dialog(tree,'Lab B','forward',{'reply_text':text+'9'})

    def test_quoted_id_requires_full_author_and_marker(self):
        name='Reply LAB-1234567890123'
        expected=name,'Hello مرحبا 🙂 LAB-1234567890123'
        for suffix,ok in [('TestA:-1234567890123',True),('TestA：-1234567890123',True),
                          ('TestB:-1234567890123',False),('TestA:-1234567890124',False),
                          ('TestA:-123456789012',False),('TestA:-1234567890123 extra',False)]:
            msg=name+',引用了,'+suffix
            self.assertEqual(ev._matches('reply',expected,msg,source_author='TestA')[0],ok)
            self.assertFalse(ev._matches('forward',(name,''),msg)[0])
        self.assertNotIn('TestA:-1234567890123',ev.quote_labels(expected[1],name+'1','TestA'))

    def test_press_green_bubble_not_link_or_grey_quote(self):
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(393,852),'white')
        r=dict(x=0,y=667,width=393,height=95)
        draw=ImageDraw.Draw(im)
        draw.rectangle((140,716,322,747),'#f0f0f0')
        with self.assertRaises(RuntimeError):ui.reply_point(im,r)
        draw.rectangle((91,671,327,710),'#95ec69')
        x,y=ui.reply_point(im,r)
        self.assertTrue(91<x<115 and 671<y<710)
        draw.rectangle((95,684,101,697),'black')
        with self.assertRaises(RuntimeError):ui.reply_point(im,r)

    @patch.object(ui.time,'sleep')
    def test_only_known_placeholder_in_filtered_forward_search(self,_):
        field=dict(type='XCUIElementTypeTextField',rect=dict(y=102))
        for old,text,kind,ok in [('\u200b','LabB','转发',True),('\u200b','LabA','转发',False),
                              ('\u200b','LabB','名片',False),('搜索旧内容','LabB','转发',False)]:
            p=Mock(peer='LabB')
            p.path.return_value='/element/a'
            p.req.side_effect=[old,None,old+text]
            tool=ui._UI(p,dict(opened=kind),None,None)
            tool.stage='exact search'
            tool.checked=Mock(return_value=field)
            if ok:tool.write(field,text)
            else:
                with self.assertRaises(RuntimeError):tool.write(field,text)
                self.assertEqual(p.req.call_count,1)

    def test_graph(self):
        cfg=json.loads((ROOT/'cases/sonic.json').read_text())
        cases=cfg['suites'][1]['cases']
        search=[c['name'][:3] for c in cases if any(step[0]=='publicStep' and
                step[1].startswith('M ·') for step in c['steps'])]
        self.assertEqual(search,['M01'])
        for i,name in {4:'面板·相册',5:'面板·相册',6:'面板·拍摄',8:'文件',9:'面板·位置',10:'名片'}.items():
            steps=cases[i-1]['steps']
            j=steps.index(['click','','','聊天工具栏'])+1
            self.assertEqual(steps[j][1].splitlines()[-1],"message('panel')")
            self.assertEqual(steps[j+1],['isExistEle','true','',name])

    def test_one_failure_and_eight_blocked(self):
        blocked=['M10','M11','M12','M04','L01','L02','P01','T01']
        data=['M09 43 0 12']+[f'{code} 1 1 0' for code in blocked]
        with patch.object(acceptance,'db',return_value='\n'.join(data)):
            self.assertEqual(acceptance.full_failures('44'),([('M09',43)],blocked))
        with patch.object(acceptance,'db',return_value='M09 1 1 0\nM10 5 1 2\nM11 2 0 0'):
            self.assertEqual(acceptance.full_failures('45'),([('M09',1),('M10',5),('M11',2)],[]))
        with patch.object(acceptance,'db',side_effect=['','0']):
            self.assertEqual(acceptance.runs(2),[])

    def test_panel_receipt_is_bound_to_case_session_and_cannot_repeat(self):
        with tempfile.TemporaryDirectory() as dirname:
            d=Path(dirname)
            i=ms.MESSAGE_ORDER.index('M09')
            for n in range(i):ms.once(d/f'{n}.ok')
            ms.cursor(d,'gate','session-a')
            ms.cursor(d,'contact','session-a')
            ms.once(d/f'{i}.contacted')
            with self.assertRaises(RuntimeError):ms.cursor(d,'location','session-a')
            ms.cursor(d,'panel','session-a')
            with self.assertRaises(FileExistsError):ms.cursor(d,'panel','session-a')
            receipt=d/f'{i}.panel-ready'
            ms.once(receipt,'session-b')
            with self.assertRaises(RuntimeError):ms.cursor(d,'location','session-a')
            receipt.write_text('session-a')
            self.assertEqual(ms.cursor(d,'location','session-a'),i)

    def test_receipt_settings_restored_on_error(self):
        p=Mock()
        p.find.side_effect=preview.DriverUnavailable('USB')
        with self.assertRaises(preview.DriverUnavailable):
            preview.Phone.receipt_elements(p,'demo')
        p.find.assert_called_once_with('demo')
        self.assertEqual([args.args[1]['settings']['elementResponseAttributes']
                          for args in p.req.call_args_list],['type,rect,label','type,rect'])

    @patch.object(ui.time,'sleep')
    @patch.object(ui,'value',return_value='')
    @patch.object(ui,'require_clear')
    def test_panel_checks_before_and_after_swipe(self,*_):
        for start,key,expected in [(2,'位置',1),(1,'文件',1),(1,'相册',0),(2,'名片',0)]:
            p=Mock(role='A',w=393,h=852)
            tool=ui._UI(p,{},None,None)
            tool.drag=Mock()
            pages=[{'照片':24,'位置':305},{'个人名片':117,'文件':211}]
            def find(labels,**kw):
                page=pages[(start-1+tool.drag.call_count)%2]
                if labels[0] in page:return {'rect':dict(x=page[labels[0]],y=594,width=64,height=64)}
            tool.find=Mock(side_effect=find)
            self.assertEqual(tool.prepare_panel(key),bool(expected))
            self.assertEqual(tool.drag.call_count,expected)
            p.click.assert_not_called()
        tool.find=Mock(return_value=None)
        with self.assertRaises(RuntimeError):tool.prepare_panel('位置')
        tool.drag.assert_not_called()
        tool.find=Mock(side_effect=lambda labels,**kw:None if labels==['位置'] else
            {'rect':dict(x={'文件':211,'个人名片':117}[labels[0]],y=594,width=64,height=64)})
        with self.assertRaises(RuntimeError):tool.prepare_panel('位置')
        tool.drag.assert_called_once()
        p.click.assert_not_called()

    def dialog(self,content='我,个人名片,Test Card,,正在发送'):
        root=ET.Element('frame')
        for kind,text,x,y in [('StaticText','发送给',24,478),('Other','Lab B',24,511),
                              ('StaticText','Lab B',84,525),('Other',content,110,568),
                              ('Other',content,110,568),('Button','取消',68,706),('Button','发送',204,706)]:
            ET.SubElement(root,'XCUIElementType'+kind,visible='true',enabled='true',
                          label=text,x=str(x),y=str(y),width='121',height='48')
        return root

    def test_only_one_person_and_exact_card_preview(self):
        opts={'test_card':'Test Card'}
        proof=ui.share_dialog(self.dialog(),'Lab B','card',opts)
        self.assertEqual(proof[-1],(204,706,121,48))
        for idx,key,val in [(2,'label','Other'),(3,'x','125'),(6,'enabled','false'),
                            (3,'label','我,个人名片,Other,,正在发送')]:
            tree=self.dialog()
            tree[idx].set(key,val)
            with self.assertRaises(RuntimeError):ui.share_dialog(tree,'Lab B','card',opts)
        tree=self.dialog()
        tree.insert(3,tree[2])
        with self.assertRaises(RuntimeError):ui.share_dialog(tree,'Lab B','card',opts)
        with self.assertRaises(RuntimeError):ui.share_dialog(self.dialog('Test Card'),'Lab B','card',opts)

    def test_share_sheet_rechecks_before_click_and_restores_depth(self):
        p=Mock(peer='Lab B')
        tool=ui._UI(p,{'test_card':'Test Card'},lambda send:send(),None)
        tool.find=Mock()
        p.req.side_effect=[{'snapshotMaxDepth':12},None,ET.tostring(self.dialog()),
                           ET.tostring(self.dialog('我,个人名片,Other,,正在发送')),None]
        with patch.object(ui,'require_clear'),self.assertRaises(RuntimeError):tool.send_preview('card')
        p.click.assert_not_called()
        self.assertEqual(p.req.call_args.args[1],{'settings':{'snapshotMaxDepth':12}})
