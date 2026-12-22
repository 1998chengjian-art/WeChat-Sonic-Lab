import sys
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phone_document as fd


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.p = Mock(role='A',w=393,h=852)
        self.bar = [('最近项目',111,813),('共享',196,813),('浏览',282,814)]
        self.root = [('我的iPhone',197,109),('WXLabAssets',196,511)]+self.bar
        self.folder = [('WXLabAssets',132,109)]+self.bar

    def test_recents_with_other_names_are_never_selected(self):
        self.p.region.return_value = [('最近项目',196,108),('我的iPhone',323,351),
                                      ('WXLabAssets',197,417)]+self.bar
        self.assertEqual(fd._path_item(self.p,'最近项目'),(282,814))
        self.p.region.return_value = self.root
        self.assertEqual(fd._path_item(self.p,'我的iPhone'),(196,511))

    def test_duplicate_provider_wrong_folder_or_already_selected(self):
        for rows in (self.root+[('WXLabAssets',107,341)],
                     [('iCloud 云盘',196,109)]+self.bar,
                     self.root+[('打开',343,108)]):
            self.p.region.return_value = rows
            with self.assertRaises(RuntimeError):
                fd._path_item(self.p,'我的iPhone')
        self.p.req.assert_not_called()

    def test_verified_folder_then_whitelisted_file(self):
        self.p.region.side_effect = [self.folder,[('wx-lab',70,313)]]
        self.assertEqual(fd._file(self.p),(70,268))
        for bad in ([], [('wx-lab',228,313)], [('other',70,313)]):
            self.p.region.side_effect = [self.folder,bad]
            with self.assertRaises(RuntimeError):
                fd._file(self.p)

    def test_single_file_name_and_size_both_required(self):
        ui = Mock()
        base = [('已选中1个文件',197,304),('wx-lab.txt',107,367),('53B',86,385)]
        ui.p.region.return_value=base
        self.assertEqual(fd.confirm(ui),ui.find.return_value)
        for i in range(len(base)):
            ui.p.region.return_value=base[:i]+base[i+1:]
            with self.assertRaises(RuntimeError):
                fd.confirm(ui)
        ui.tap.assert_not_called()

    @patch('phone_document.require_clear')
    def test_moving_target_no_action(self,clear):
        with self.assertRaises(RuntimeError):
            fd._tap(self.p,Mock(side_effect=[(105,302),(105,316)]))
        self.p.req.assert_not_called()
