import unittest, sys, os, pathlib, xml.etree.ElementTree as ET, tempfile
from unittest.mock import patch
src=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(src/'tools'))
import calls, roundtrip, preview

def cell(items,height):
    node=ET.Element('XCUIElementTypeCell',height=str(height))
    for title in items:
        ET.SubElement(node,'XCUIElementTypeStaticText',label=title)
    return node

def button(title,y=635,kind='XCUIElementTypeButton'):
    return title,dict(type=kind,rect=dict(x=155,y=y))

class Duo(unittest.TestCase):
    def test_group_scope(self):
        r=ET.Element('a')
        r.extend([cell(['联系人'],37),cell(['Lab_Peer'],64),cell(['群聊'],37),cell(['Lab_Peer'],64)])
        self.assertIs(preview.contact_rows(r,'Lab_Peer'),r[1])
        r.insert(1,cell(['Lab_Peer'],64))
        with self.assertRaises(RuntimeError):preview.contact_rows(r,'Lab_Peer')
    def test_joint_cell(self):
        r=ET.Element('a')
        r.extend([cell(['联系人','Lab_Peer'],122),cell(['聊天记录','Lab_Peer'],63)])
        self.assertIs(preview.contact_rows(r,'Lab_Peer'),r[0])
    def test_wrong_recipient(self):
        r=ET.Element('a')
        r.extend([cell(['联系人'],37),cell(['Other'],65),cell(['聊天记录'],37),cell(['Lab_Peer'],65)])
        with self.assertRaises(RuntimeError):preview.contact_rows(r,'Lab_Peer')
    def test_caller_and_type(self):
        peer=type('Example',(),dict(peer='Lab_Peer',h=844))()
        incoming=[button('Lab_Peer',150,'XCUIElementTypeStaticText'),button('邀请你进行视频通话',200,'XCUIElementTypeStaticText'),button('接听'),button('拒绝')]
        self.assertTrue(calls.invited(incoming,peer,'视频'))
        self.assertFalse(calls.invited(incoming,peer,'语音'))
        self.assertFalse(calls.invited(incoming[1:],peer,'视频'))
        self.assertFalse(calls.invited(incoming+[button('接听')],peer,'视频'))
        self.assertFalse(calls.invited(incoming[:-1],peer,'视频'))
    def test_inline_call(self):
        peer=type('Example',(),dict(peer='Lab_Peer',h=844,w=390))()
        incoming=[button('Lab_Peer',81,'XCUIElementTypeStaticText'),button('邀请你进行视频通话',81,'XCUIElementTypeStaticText'),button('拒绝',131),button('接听',131)]
        for (_,e),x in zip(incoming,(92,145,254,314)):e['rect']['x']=x
        self.assertTrue(calls.invited(incoming,peer,'视频'))
        self.assertFalse(calls.invited(incoming,peer,'语音'))
        self.assertFalse(calls.invited(incoming[1:],peer,'视频'))
        self.assertFalse(calls.invited(incoming[:-1],peer,'视频'))
        self.assertFalse(calls.invited(incoming[:2]+incoming[3:],peer,'视频'))
        incoming[0][1]['rect']['y']=64
        self.assertFalse(calls.invited(incoming,peer,'视频'))
    def test_banner_ignored(self):
        self.assertFalse(calls.matches([button('接听',50)],calls.PICK))
        self.assertFalse(calls.matches([button('挂断',88)],calls.END))
    def test_duration(self):
        self.assertIsNone(calls.seconds([button('等待对方接受邀请')]))
        self.assertEqual(calls.seconds([button('00:15',200,'XCUIElementTypeStaticText')]),15)
        self.assertEqual(calls.DURATION,15)
    def test_single_attempt(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(roundtrip,'P',pathlib.Path(tmp)):
            for action in ('send','voice','video'):
                roundtrip.mark(action)
                with self.assertRaises(FileExistsError):roundtrip.mark(action)
