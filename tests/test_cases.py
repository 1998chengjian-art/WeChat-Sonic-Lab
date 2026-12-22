import unittest,sys,json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1]/'cases'
sys.path.insert(0,str(root))
import wx_steps,wx_messages
class Contract(unittest.TestCase):
    def test_assets(self):
        wx_messages.validate_assets(root/'fixtures')
    def test_catalog(self):
        data=json.loads((root/'sonic.json').read_text())
        a,b,preview,live,full=data['suites']
        self.assertEqual(full['cases'],[])
        self.assertEqual(full['caseOrder'][-1],'P01')
        self.assertEqual(len(full['caseOrder']),15)
        self.assertNotRegex(str(data),r'T01|transfer\(|转账页|面板·转账')
        self.assertEqual(live['caseOrder'],['M01','M04','L01','L02'])
        for case,kind in zip(live['cases'],['voice','video']):
            self.assertEqual([s[1].splitlines()[-1] for s in case['steps'] if s[0]=='runScript'],
                             [f"call_case('{kind}', '{stage}')" for stage in ('gate','dial','check')])
        self.assertIn('check_receipt()',str(preview['cases'][0]['steps']))
        self.assertNotIn("message('text')",str(preview))
        self.assertGreaterEqual(len(a['cases']),8)
        self.assertEqual(len(b['cases']),12)
        for group in data['suites']:
            for case in group['cases']:
                steps=case['steps']
                self.assertTrue(any(s[0]=='publicStep' and s[1] in data['public'] for s in steps))
                for key in ('name','description'):
                    zh,en,ar=case[key].split(' / ')
                    self.assertRegex(zh,'[一-龥]')
                    self.assertRegex(en,'[a-zA-Z]')
                    self.assertRegex(ar,'[ء-ي]')
                for s in steps:
                    for e in s[3:]:self.assertIn(e,data['elements'])
                self.assertIn('isExistEle',[s[0] for s in steps])
                if group is a:self.assertNotIn('runScript',[s[0] for s in steps])
        self.assertEqual(set(data['elementNames']),set(data['elements']))
        for title,steps in data['public'].items():
            for s in steps:
                for e in s[3:]:
                    if not isinstance(e,dict):self.assertIn(e,data['elements'])
            if title.startswith('S '):self.assertNotIn('runScript',[s[0] for s in steps])
        for kind in wx_messages.TYPES:self.assertIn("'"+kind+"'",str(json.dumps(b,ensure_ascii=False)))
    def test_fresh_outgoing(self):
        msg=dict(id='b',outgoing=True,kind='text',state='sent',text='Hello مرحبا 🙂 WX_LAB')
        self.assertTrue(wx_messages.verify('text',[],[msg],'WX_LAB'))
        for change in ({'state':'unknown'},{'retry':True},{'pending':True},{'outgoing':False},{'kind':'file'},{'text':'WX_LAB'}):
            with self.assertRaises(RuntimeError):wx_messages.verify('text',[],[{**msg,**change}],'WX_LAB')
        with self.assertRaises(RuntimeError):wx_messages.verify('text',[msg],[msg],'WX_LAB')
    def test_typed_oracles(self):
        for action in wx_messages.TYPES:
            kind={'reply':'text','forward':'text','camera':'photo'}.get(action,action)
            row=dict(id='n',outgoing=True,kind=kind,state='sent',seconds=3,filename='wx-lab.txt',fixture='test',quote='test',text='test Hello مرحبا 🙂')
            self.assertTrue(wx_messages.verify(action,[],[row],'test'))
            with self.assertRaises(RuntimeError):wx_messages.verify(action,[],[{**row,'kind':'wrong'}],'test')
    def test_no_outbound(self):
        # A separate live Sonic run may legitimately hold a permit on this Mac.
        # Exercise the no-permit and conflicting-permits cases in isolation.
        with TemporaryDirectory() as tmp, patch.object(wx_messages, 'LOCAL', Path(tmp)), \
                patch.object(wx_messages, 'Driver') as driver:
            for permit_names in ((), ('messages-once', 'm01-active')):
                for name in permit_names:
                    (Path(tmp) / name).touch()
                for action in ('gate', 'contact') + wx_messages.TYPES:
                    with self.subTest(action=action, permits=permit_names):
                        with self.assertRaises(RuntimeError):
                            wx_steps.run(action)
            driver.assert_not_called()
    def test_rating_dialog(self):
        class Fake(wx_steps.Driver):
            def __init__(self):self.actions=[]
            def front(self):pass
            def cmd(self,path,data=None):
                if path=='/alert/accept':self.actions.append(data);return
                if self.actions:return '<a/>'
                return '<a><XCUIElementTypeAlert label="评分" visible="true" y="350" height="120"><XCUIElementTypeButton visible="true" y="410" height="32" label="以后再说"/></XCUIElementTypeAlert></a>'
        d=Fake();d.tree()
        self.assertEqual(d.actions,[{'name':'以后再说'}])
