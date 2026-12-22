"""The operator check must never run a suite or talk to a phone."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import check_demo
import studio


class Rehearsal(unittest.TestCase):
    def test_ui_inspection_has_no_run_or_external_destination(self):
        origin=check_demo.ORIGIN
        self.assertTrue(check_demo.allowed(origin+'/Home/1/TestSuites','GET'))
        for path in ('runSuite?id=2','RUNSUITE?id=5','%72unSuite?id=1'):
            self.assertFalse(check_demo.allowed(origin+'/server/api/controller/testSuites/'+path,'GET'))
        for dest in (origin+'@example.invalid/', 'http://127.0.0.1:19847/wda/locked',
                     'http://127.0.0.1:19848/wda/unlock', 'https://example.invalid/'):
            self.assertFalse(check_demo.allowed(dest,'GET'))
        for method in ('POST','DELETE','PUT'):
            self.assertFalse(check_demo.allowed(origin+'/',method))

    def test_buttons_only_checked_in_trial_mode(self):
        page,button=Mock(),Mock()
        page.locator().filter().get_by_role().all.return_value=[button]
        check_demo.check_page(page,[],['02'])
        button.click.assert_called_once_with(trial=True)

    def test_delayed_report_waits_without_a_second_click(self):
        page=Mock()
        with patch.object(studio,'db',side_effect=['']*36+['55']):
            self.assertEqual(studio.wait_for_report(page,2,54),'55')
        self.assertEqual(page.wait_for_timeout.call_count,37)
        page.click.assert_not_called()

    def test_multiple_reports_and_timeout_are_not_a_pass(self):
        with patch.object(studio,'db',return_value='55\n56'), self.assertRaises(RuntimeError):
            studio.wait_for_report(Mock(),2,54)
        with patch.object(studio.time,'monotonic',side_effect=[0,120]), self.assertRaises(RuntimeError):
            studio.wait_for_report(Mock(),2,54)

    def test_pycharm_entry_runs_the_same_algorithm(self):
        out=StringIO()
        with redirect_stdout(out):
            runpy.run_path(str(ROOT/'demo_bubble_sort.py'),run_name='__main__')
        text=out.getvalue()
        for line in (
            'Pass 1  [2, 3, 1, 4]  comparisons=3  swaps=3',
            'Pass 2  [2, 1, 3, 4]  comparisons=2  swaps=1',
            'Pass 3  [1, 2, 3, 4]  comparisons=1  swaps=1',
            'Total  comparisons=6 swaps=5',
            'Result [1, 2, 3, 4]',
            'Total  comparisons=5 swaps=1',
            'Result [4, 3, 2, 1]',
            'Total  comparisons=3 swaps=0',
            "Result [('B', 1), ('A', 3), ('C', 3)]",
        ):
            self.assertIn(line, text.splitlines())
