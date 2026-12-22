"""The 05 helper distinguishes a first failure from cases blocked by the guard."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import report05


class ReportSummary(unittest.TestCase):
    def test_pair_registration_diagnostic(self):
        with patch.object(report05,'db',return_value='23:26:44 0 0 0 0 0 0 0 0 0 0 0 0 1'):
            reason=report05.first_problem('50','P01')[1]
            self.assertIn('双机注册',reason)
            self.assertIn('无需重发',reason)

    def test_gif_keyboard_and_receipt_failures_are_distinct(self):
        rows=['22:32:39 0 0 1 0 0 0 0 0 0 1 0 0 0',
              '22:54:36 0 0 0 0 0 0 0 0 0 0 1 0 0',
              '22:54:37 0 0 0 0 0 0 0 0 0 0 0 1 0']
        with patch.object(report05, 'db', side_effect=rows):
            self.assertIn('收起键盘',report05.first_problem('48','M03')[1])
            self.assertIn('表情',report05.first_problem('49','M03')[1])
            self.assertIn('发送 GIF 前',report05.first_problem('50','M03')[1])

    def test_panel_failure_and_driver_failure_have_different_actions(self):
        with patch.object(report05, 'db', side_effect=['22:35:01 1 0 0 0 1 0 0 0 0 0 0 0 0',
                                                       '23:52:57 0 1 1 1 0 0 0 0 0 0 0 0 0']):
            self.assertIn('附件面板', report05.first_problem('44', 'M09')[1])
            self.assertIn('读取锁屏状态失败', report05.first_problem('45', 'M09')[1])

    def test_checking_a_lock_is_not_a_lock(self):
        with patch.object(report05, 'db', return_value='23:52:57 0 1 0 1 0 1 1 0 0 0 0 0 0'):
            message = report05.first_problem('46', 'M09')[1]
            self.assertIn('设备报告已锁屏', message)
            self.assertIn('已识别搜索框', message)

    def test_contacts_and_duration_have_different_remedies(self):
        with patch.object(report05, 'db', side_effect=['01:24:03 0 0 0 0 0 0 0 1 0 0 0 0 0',
                                                       '00:30:41 0 0 0 0 0 0 0 0 1 0 0 0 0']):
            self.assertIn('通讯录', report05.first_problem('47', 'M01')[1])
            self.assertIn('时长', report05.first_problem('46', 'L02')[1])

    def test_reject_unknown_ids_before_query(self):
        with patch.object(report05, 'db') as db:
            for rid, case in [('not-a-number', 'M09'), ('45', 'OTHER')]:
                with self.assertRaises(ValueError):
                    report05.first_problem(rid, case)
            db.assert_not_called()

    def test_running_report_never_gets_a_final_verdict(self):
        stream = io.StringIO()
        with patch.object(report05, 'db', side_effect=['46 0 7 15','M09']), \
                patch.object(report05, 'paired_history') as history, contextlib.redirect_stdout(stream):
            report05.latest()
            history.assert_not_called()
        self.assertIn('正在运行', stream.getvalue())
        self.assertNotIn('通过', stream.getvalue())

    def test_no_mixing_evidence_from_multiple_runs(self):
        stream = io.StringIO()
        success = set(report05.FULL_ORDER[:7])
        history = {5:{'44': ('3', set(report05.FULL_ORDER)), '45': ('3', success)}}
        with patch.object(report05, 'db', return_value='45 3 15 15'), \
                patch.object(report05, 'paired_history', return_value=(history, {})), \
                patch.object(report05, 'full_failures', return_value=([('M09',39)],report05.FULL_ORDER[8:])), \
                patch.object(report05, 'first_problem', return_value=('23:52:57','driver')), \
                contextlib.redirect_stdout(stream):
            report05.latest()
        summary = stream.getvalue()
        self.assertIn('7/15', summary)
        self.assertIn('先查 M09', summary)
        self.assertIn('被前置检查拦截 M10', summary)
        self.assertNotIn('缺少完整证据', summary)
