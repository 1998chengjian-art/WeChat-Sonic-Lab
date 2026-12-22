"""Replays of the two WeChat tabs in report 47. No device I/O."""
import io
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from preview import Phone,DriverUnavailable

@patch('time.sleep')
class ContactsTests(unittest.TestCase):
    def setUp(self):
        p=self.p=object.__new__(Phone)
        p.role='B'
        p.w,p.h=390,844
        p.guard=Mock()
        p.req=Mock()
        p.one=Mock(return_value={'rect':dict(x=97,y=754,width=98,height=90)})
        p.hittable=Mock(return_value=True)
        p.find=Mock(side_effect=lambda pred:[{}] if 'selected == 1' in pred else [])
        self.tabs=list(zip(('微信','通讯录','发现','我'),(48,146,245,342),(798,)*4))
        self.search=[('搜索',197,117)]
        self.contacts=[('通讯录',195,70),*self.search]

    def test_move_from_chats_and_require_two_new_headers(self,_):
        p=self.p
        p.region=Mock(side_effect=[self.search,self.tabs,self.contacts,self.contacts])
        self.assertEqual(p.stable_search_bar(),(197,117))
        p.req.assert_called_once_with('/wda/tap',{'x':146,'y':798})

    def test_covered_header_or_moving_bar_is_not_tappable(self,_):
        for frames in ([self.contacts,[]]*3,[self.contacts,[('通讯录',195,70),('搜索',182,118)]]*3):
            self.p.region=Mock(side_effect=frames)
            with self.assertRaises(RuntimeError):self.p.stable_search_bar()
            self.p.req.assert_not_called()

    def test_no_blind_repeat_even_if_switch_fails(self,_):
        self.p.region=Mock(side_effect=[self.search,self.tabs]+[self.search]*5)
        with self.assertRaises(RuntimeError):self.p.stable_search_bar()
        self.p.req.assert_called_once_with('/wda/tap',{'x':146,'y':798})

    def test_overlay_blocks_switch(self,_):
        self.p.region=Mock(return_value=self.tabs)
        self.p.find=Mock(return_value=[{}])
        self.assertFalse(self.p.from_chats_tab())
        self.p.req.assert_not_called()

    def test_legacy_macos_socket_timeouts_only_retry_status(self,_):
        p=self.p
        p.url='http://127.0.0.1:10000'
        p.http=Mock()
        p.http.open.side_effect=[socket.timeout(),io.BytesIO(b'{"value":{"bundleId":"com.tencent.xin"}}')]
        self.assertEqual(p.request('/wda/activeAppInfo')['bundleId'],'com.tencent.xin')
        self.assertEqual(p.http.open.call_count,2)
        p.http.open.reset_mock()
        p.http.open.side_effect=socket.timeout()
        with self.assertRaises(DriverUnavailable):p.request('/wda/tap',{'x':1,'y':1})
        p.http.open.assert_called_once()
