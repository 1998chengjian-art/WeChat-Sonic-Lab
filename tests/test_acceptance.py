import sys
import unittest
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import acceptance

class Acceptance(unittest.TestCase):
    def test_split_stdout_is_joined_only_inside_one_case_and_report(self):
        def chunk(rid,case,part):
            return f'{rid}\t{case}\tx{part.encode().hex()}'
        tail=" gif PASS fresh outgoing + incoming\n"
        raw='\n'.join([
            chunk(42,12,'M03'),chunk(42,12,tail),
            chunk(43,12,'M03'),chunk(43,13,tail),
            chunk(44,12,'M03'),chunk(45,12,tail),
            chunk(46,12,'M03'),'46\t12\t-',chunk(46,12,tail),
            chunk(47,12,'bad M03'+tail),
            chunk(48,12,'first line\nM03'+tail+'M03'+tail),
        ])
        self.assertEqual(acceptance._markers(raw),{('42','12','M03'):1,('48','12','M03'):2})

    def test_history_requires_the_exact_suite_size_success_and_evidence(self):
        rows=['28 5 1 25 1 S01 1 0','30 3 1 1 22 P01 1 0',
              '35 4 1 4 13 M04 1 0','37 2 3 12 13 M04 1 0',
              '40 5 1 16 23 P01 1 0','41 5 3 15 24 L02 1 1',
              '41 5 3 15 10 M01 1 0','42 5 0 15 23 L01 1 0']
        receipts=acceptance.Counter({('30','22','P01'):1,('35','13','M04'):1,
                  ('37','13','M04'):1,('40','23','P01'):1,('41','24','L02'):1,
                  ('41','10','M01'):2,('42','23','L01'):1})
        with patch.object(acceptance,'db',return_value='\n'.join(rows)), \
                patch.object(acceptance,'message_markers',return_value=receipts):
            history,last=acceptance.paired_history()
        self.assertEqual(last,{'P01':'30','M04':'37'})
        self.assertEqual(history[5],{'41':('3',set())})

    def test_complete_legacy_connected_receipt_only(self):
        for status,ok in [('connected',True),('not-connected',False),('missing',False)]:
            line=f"L01 B 自动接听，A 主动挂断。两端记录 17 ('{status}', 17) 秒。\n"
            hits=acceptance._markers('34\t23\tx'+line.encode().hex())
            self.assertEqual(hits['34','23','L01'],int(ok))

    def test_calls_and_review_use_complete_stdout_lines_even_across_utf8_chunks(self):
        cases={'22':'L01','23':'L02','24':'P01'}
        rows='\n'.join(f'50 5 1 15 {case} {code} 1 0' for case,code in cases.items())
        chunks=[]
        for case,code in cases.items():
            marker=('已核对 A、B 均回到微信「我」页。' if code=='P01' else
                    f'{code} B 自动接听，A 主动挂断。两端记录 15 16 秒。')
            data=('previous line\n'+marker+'\r\n').encode()
            cut=data.index('，'.encode())+1 if code!='P01' else data.index('核'.encode())+1
            for part in (data[:cut],data[cut:]):
                chunks.append(f'50\t{case}\tx{part.hex()}')
        with patch.object(acceptance,'db',side_effect=[rows,'\n'.join(chunks)]) as db:
            history,last=acceptance.paired_history()
        self.assertEqual(history[5]['50'],('1',set(cases.values())))
        self.assertEqual(last,{code:'50' for code in cases.values()})
        sql=db.call_args_list[-1].args[0]
        self.assertIn('hex(d.log)',sql)
        self.assertIn('d.status=1',sql)
        self.assertIn('order by d.result_id,d.id',sql)
        self.assertNotIn("left(c.name,1)='M'",sql)

    def test_calls_and_review_reject_partial_duplicate_or_misplaced_evidence(self):
        voice='L01 B 自动接听，A 主动挂断。两端记录 15 15 秒。\n'
        video=voice.replace('L01','L02')
        review='已核对 A、B 均回到微信「我」页。\n'
        def chunk(report,case,part):
            return f'{report}\t{case}\tx{part.encode().hex()}'
        rows='\n'.join(f'{rid} 5 1 15 {case} {code} 1 0'
                       for rid in (50,51) for case,code in enumerate(('L01','L02','P01'),22))
        chunks='\n'.join([
            chunk(50,22,voice+voice),chunk(50,23,voice),
            chunk(50,24,review[:8]),chunk(51,24,review[8:]),
            chunk(51,22,'prefix '+voice+voice[:-3]),
            chunk(51,23,video[:15]),'51\t23\t-',chunk(51,23,video[15:]),
        ])
        with patch.object(acceptance,'db',side_effect=[rows,chunks]):
            history,last=acceptance.paired_history()
        self.assertEqual(last,{})
        self.assertEqual(history[5],{'50':('1',set()),'51':('1',set())})

    def test_offline_asset_check_does_not_touch_a_phone(self):
        import prepare_assets
        with patch.object(prepare_assets,'validate_assets'), \
                patch.object(prepare_assets,'check_device_assets') as read, \
                patch.object(prepare_assets,'check_stickers') as stickers,redirect_stdout(io.StringIO()):
            acceptance.assets(set())
        read.assert_not_called()
        stickers.assert_not_called()

    def test_device_timeout_is_not_reported_as_a_successful_driver(self):
        import pair, three_messages
        out=io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'driver.log'
            log.write_text('private log content\nTimed out while enabling automation mode.')
            with patch.object(pair,'check',side_effect=[False,True]), \
                    patch.object(pair,'online',return_value=True), \
                    patch.object(pair,'paths',return_value=(0,None,None,log)), \
                    patch.object(pair,'ready',return_value=False), \
                    patch.object(three_messages,'settings',side_effect=RuntimeError('sensitive alias')), \
                    redirect_stdout(out):
                acceptance.readiness()
        text=out.getvalue()
        self.assertIn('A 上次启动时启用 UI 自动化超时',text)
        self.assertNotIn('B 上次启动',text)
        self.assertIn('20 配置',text)
        self.assertNotIn('private log',text)
        self.assertNotIn('sensitive alias',text)

    def test_precheck_only_confirms_the_local_binding(self):
        import pair, three_messages
        out=io.StringIO()
        with patch.object(pair,'check',return_value=True),patch.object(pair,'online',return_value=True), \
                patch.object(three_messages,'settings',return_value=((),{})),redirect_stdout(out):
            acceptance.readiness()
        self.assertIn('仍需在用例中验证',out.getvalue())

    def results(self,number=12,status='1',duplicate=False,finished=12,restored=1):
        def db(sql):
            if 'from test_suites_test_cases' in sql:return '\n'.join(str(10+i) for i in range(12))
            if 'from results' in sql:return '93\t'+status+'\n92\t1\n91\t1'
            if 'group by case_id having' in sql:return '\n'.join(str(10+i) for i in range(finished))
            self.assertIn('hex(d.log)',sql)
            lines=[]
            for rid in (91,92,93):
                for i,name in enumerate(acceptance.TYPES[:number]):
                    message=f'{acceptance.MESSAGE_ORDER[i]} {name} PASS fresh outgoing + incoming\n'
                    lines.append(f'{rid}\t{i+10}\tx{message.encode().hex()}')
                    if i==0 and duplicate:lines.append(lines[-1])
                marker='M04 02 双机已回到微信「我」页\n'.encode().hex()
                lines.extend([f'{rid}\t21\tx{marker}']*restored)
            return '\n'.join(lines)
        with patch.object(acceptance,'db',db):return acceptance.runs(2)

    def test_require_complete_receipt_for_every_case(self):
        self.assertTrue(acceptance.accepted(self.results()))
        self.assertFalse(acceptance.accepted(self.results(11)))
        self.assertFalse(acceptance.accepted(self.results(finished=11)))
        self.assertFalse(acceptance.accepted(self.results(restored=0)))
        self.assertFalse(acceptance.accepted(self.results(restored=2)))
        self.assertFalse(acceptance.accepted(self.results(duplicate=True)))
        self.assertFalse(acceptance.accepted(self.results(status='3')))
        self.assertFalse(acceptance.accepted(self.results()[:2]))

    def test_never_count_existing_or_extension(self):
        for suite in (3,4):
            with self.assertRaises(ValueError):acceptance.runs(suite)
