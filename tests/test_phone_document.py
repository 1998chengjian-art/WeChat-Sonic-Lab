import sys
import unittest
from unittest.mock import Mock, call, patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phone_document as fd


class DocumentTests(unittest.TestCase):
    def setUp(self):
        delay = patch('phone_document.time.sleep')
        delay.start()
        self.addCleanup(delay.stop)
        self.p = Mock(role='A',w=393,h=852)
        self.p.find.return_value = []
        self.bar = [('最近项目',111,813),('共享',196,813),('浏览',282,814)]
        self.root = [('我的iPhone',197,109),('WXLabAssets',196,511)]+self.bar
        self.folder = [('WXLabAssets',132,109)]+self.bar
        self.file = self.folder+[('wX-lab',69,314),('53字节',69,351)]

    def test_recents_with_other_names_are_never_selected(self):
        self.p.region.return_value = [('最近项目',196,108),('我的iPhone',323,351),
                                      ('WXLabAssets',197,417)]+self.bar
        self.assertEqual(fd._path_item(*fd._view(self.p)),(282,814))
        self.p.region.return_value = self.root
        self.assertEqual(fd._path_item(*fd._view(self.p)),(196,511))

    def test_duplicate_provider_wrong_folder_or_already_selected(self):
        for rows in (self.root+[('WXLabAssets',107,341)],
                     [('iCloud 云盘',196,109)]+self.bar,
                     self.root+[('打开',343,108)]):
            self.p.region.return_value = rows
            with self.assertRaises(RuntimeError):
                fd._enter_folder(self.p)
        self.p.req.assert_not_called()

    def test_restored_folder_discards_previous_target_report54(self):
        old = [('浏览',195,109),('我的iPhone',162,330)]+self.bar
        self.p.region.side_effect = [old,self.root,self.root,self.root,self.folder]
        fd._enter_folder(self.p)
        self.p.req.assert_called_once_with('/wda/tap',dict(x=196,y=511))

    def test_slow_navigation_does_not_repeat_taps(self):
        recents = [('最近项目',196,108)]+self.bar
        browse = [('浏览',195,109),('我的iPhone',162,330)]+self.bar
        self.p.region.side_effect = [recents,recents,recents,browse,browse,self.root,
                                     self.root,self.root,self.folder]
        fd._enter_folder(self.p)
        self.assertEqual(self.p.req.call_args_list,[
            call('/wda/tap',dict(x=282,y=814)),call('/wda/tap',dict(x=162,y=330)),
            call('/wda/tap',dict(x=196,y=511))])

    def test_stalled_path_and_tap_timeout_are_never_replayed(self):
        self.p.region.return_value = self.root
        with self.assertRaisesRegex(RuntimeError,'未稳定'):
            fd._enter_folder(self.p)
        self.p.req.assert_called_once()
        self.p.req.reset_mock()
        self.p.req.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            fd._enter_folder(self.p)
        self.p.req.assert_called_once()

    def test_report55_prefix_is_allowlisted_in_files_only(self):
        def locate(allowed,scope):
            return [row for row in self.file if row[0] in allowed]
        self.p.region.side_effect = locate
        fd._tap(self.p,lambda:fd._file(self.p))
        self.assertEqual(self.p.region.call_count,2)
        self.p.req.assert_called_once_with('/wda/tap',dict(x=69,y=269))

    def test_verified_folder_then_whitelisted_file(self):
        for name in ('wx-lab','wx-lab.txt','WX-lab.txt','Wx-lab'):
            self.p.region.return_value = self.folder+[(name,70,313),('53B',71,351)]
            self.assertEqual(fd._file(self.p),(70,268))
        for bad in ([], [('wx-lab',228,313)], [('other',70,313)],
                    [('wx-lab-copy',69,314),('53字节',69,351)],
                    [('wx-lab',69,314),('53字节',201,351)],
                    [('wx-lab',69,314),('53字节',69,495)],
                    [('wx-lab',69,314),('35字节',69,351)]):
            self.p.region.return_value = self.folder+bad
            with self.assertRaises(RuntimeError):
                fd._file(self.p)
        self.p.req.assert_not_called()

    def test_delayed_size_must_be_on_same_frame(self):
        self.p.region.side_effect = [self.folder+[('wx-lab',69,314)],
                                     self.folder+[('53字节',69,351)],self.file]
        self.assertEqual(fd._file(self.p),(69,269))
        self.assertEqual(self.p.region.call_count,3)

    def test_block_duplicate_or_changed_selection_before_tap(self):
        for unsafe in (self.file+[('wx-lab.txt',203,313)],self.file+[('打开',343,108)],
                       self.file+[('53B',70,351)],self.root):
            self.p.region.side_effect = [self.file,unsafe]
            with self.assertRaises(RuntimeError):
                fd._tap(self.p,lambda:fd._file(self.p))
        self.p.req.assert_not_called()

    @patch('phone_document.screen')
    def test_green_selection_required_before_open(self,screen):
        self.p.region.return_value = self.folder+[('打开',343,108)]
        screen.return_value.convert.return_value.crop.return_value.getdata.return_value = []
        with self.assertRaisesRegex(RuntimeError,'选中标记'):
            fd._open(self.p)
        self.p.req.assert_not_called()

    def test_single_file_name_and_size_both_required(self):
        ui = Mock()
        base = [('已选中1个文件',197,304),('wx-lab.txt',107,367),('53B',86,385)]
        ui.p.region.return_value=base
        self.assertEqual(fd.confirm(ui),ui.find.return_value)
        for i in range(len(base)):
            ui.p.region.return_value=base[:i]+base[i+1:]
            with self.assertRaises(RuntimeError):
                fd.confirm(ui)
        ui.p.region.return_value=[base[0],('wX-lab.txt',107,367),base[2]]
        with self.assertRaises(RuntimeError):
            fd.confirm(ui)
        ui.tap.assert_not_called()

    @patch('phone_document.require_clear')
    def test_moving_target_no_action(self,clear):
        with self.assertRaises(RuntimeError):
            fd._tap(self.p,Mock(side_effect=[(105,302),(105,316)]))
        self.p.req.assert_not_called()
