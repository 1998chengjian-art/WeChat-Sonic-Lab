import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import paired_check as pc
from registered import observed,registrations
import gzip

class ExpiredStartup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.current=root/'agent/logs/sonic-agent.log'
        self.stdout=root/'logs/agent.log'
        for path in (self.current,self.stdout):
            path.parent.mkdir(parents=True)
        self.start='2026-12-20 09:00:00.001 INFO 1234 --- Starting AgentApplication\n'
        self.a='2026-12-20 09:00:01.100 INFO 1234 --- iOS devices: 1111-2222 ONLINE!\n'
        self.b='2026-12-23 09:00:01.200 INFO 1234 --- iOS devices: 3333 ONLINE!\n'
        self.off='2026-12-24 09:00:01.300 INFO 1234 --- iOS devices: 3333 OFFLINE!\n'
        self.stdout.write_text(self.start+self.a+self.b)
        self.current.write_text(self.b.replace(' 09:', 'T09:').replace(' INFO','+08:00 INFO'))

    def confirmed(self):
        return registrations(self.current,'1234',['11112222','3333'])

    def test_exact_same_process_tail_recovers_expired_start(self):
        self.assertTrue(self.confirmed())
        self.assertFalse(registrations(self.current,'1234',['4444']))
        self.assertFalse(registrations(self.current,'234',['3333']))
        with gzip.open(str(self.current)+'.2026-12-23.0.gz','wt') as archive:
            archive.write(self.current.read_text())
        self.current.write_text(self.off)
        self.assertFalse(self.confirmed())  # stdout lagging an OFFLINE
        self.stdout.write_text(self.start+self.a+self.b+self.off)
        self.assertFalse(self.confirmed())
        self.assertTrue(registrations(self.current,'1234',['11112222']))

    def test_primary_start_and_disconnect_always_take_precedence(self):
        for lines in (self.start+self.b,self.start+self.a+self.b+self.off):
            self.current.write_text(lines)
            with patch('registered._stdout_registration',side_effect=AssertionError):
                self.assertFalse(self.confirmed())

    def test_missing_start_restart_or_divergent_tail_fails_closed(self):
        for lines in (self.a+self.b,self.start+self.a+self.start+self.b,
                      self.start+self.a+self.b+self.start.replace('1234','4567'),
                      self.start+self.a+self.b+self.off,
                      self.start+self.a+self.b.replace('.200','.201')):
            self.stdout.write_text(lines)
            self.assertFalse(self.confirmed())
        self.stdout.unlink()
        self.assertFalse(self.confirmed())
        target=self.stdout.with_suffix('.copy')
        target.write_text(self.start+self.a+self.b)
        self.stdout.symlink_to(target)
        self.assertFalse(self.confirmed())

    def test_no_primary_evidence(self):
        self.current.write_text('')
        self.assertFalse(self.confirmed())

class Checks(unittest.TestCase):
    def test_midnight_and_later_disconnect(self):
        with tempfile.TemporaryDirectory() as root:
            current=Path(root)/'sonic-agent.log'
            current.write_text(' INFO 1234 --- running step\n')
            def rotate(index,lines):
                with gzip.open(str(current)+'.2026-12-20.'+str(index)+'.gz','wt') as f:
                    f.write(''.join(' INFO 1234 --- '+text+'\n' for text in lines))
            rotate(0,['Starting AgentApplication','iOS Devices: 1111-2222 ONLINE!'])
            rotate(2,['iOS devices: 3333 OFFLINE!'])
            rotate(10,['iOS Devices: 3333 ONLINE!'])
            self.assertTrue(registrations(current,'1234',['11112222','3333']))
            self.assertFalse(registrations(current,'234',['3333']))
            current.write_text(' INFO 1234 --- iOS devices: 3333 OFFLINE!\n')
            self.assertFalse(registrations(current,'1234',['11112222','3333']))
            current.write_text(' INFO 1234 --- Starting AgentApplication\n')
            self.assertFalse(registrations(current,'1234',['11112222','3333']))

    def test_old_heartbeat_not_enough(self):
        log=[' INFO 1234 --- iOS Devices: 1111-2222 ONLINE!']
        self.assertFalse(observed(log,'234',['11112222']))
        self.assertFalse(observed(log,'1234',['11112222','3333']))
        log.append(' INFO 1234 --- iOS Devices: 3333 ONLINE!')
        self.assertTrue(observed(log,'1234',['11112222','3333']))
        log.append(' INFO 1234 --- iOS devices: 3333 OFFLINE!')
        self.assertFalse(observed(log,'1234',['11112222','3333']))
        log.append(' INFO 1234 --- Starting AgentApplication')
        self.assertFalse(observed(log,'1234',['11112222']))

    def test_never_create_receipts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(RuntimeError):pc.current_body(root)
            self.assertFalse(list(root.iterdir()))
            for name in ('token','send','delivered'):(root/('round-'+name)).touch()
            with self.assertRaises(RuntimeError):pc.current_body(root)
            (root/'round-token').write_text('LAB-ABC123')
            self.assertEqual(pc.current_body(root),'Hello مرحبا 🙂 LAB-ABC123')

    def test_flaky_initial_load(self):
        p=Mock(role='A')
        with patch.object(pc,'value',return_value=''),patch.object(pc,'bubbles',side_effect=[[],[1],[],[1],[1]]) as find,patch.object(pc.time,'sleep'):
            pc.verify_existing(p,'fixture')
        self.assertEqual(find.call_count,5)
        p.click.assert_not_called()

    def test_duplicate_or_draft_stops(self):
        for draft,hits in [('',[1,2]),('untouched',[1])]:
            p=Mock(role='B')
            with patch.object(pc,'value',return_value=draft),patch.object(pc,'bubbles',return_value=hits):
                with self.assertRaises(RuntimeError):pc.verify_existing(p,'fixture')
            p.click.assert_not_called()

    def test_unknown_alert_no_action(self):
        p=Mock(role='A')
        p.find.return_value=[{}]
        with self.assertRaises(RuntimeError):pc.inspect_menu(p,{})
        p.panel.assert_not_called()
        p.click.assert_not_called()

    def test_cleanup_only_more(self):
        p=Mock(role='A')
        p.find.side_effect=[[],[1],[]]
        with patch.object(pc,'value',return_value=''),patch.object(pc,'require_clear'),patch.object(pc,'entry',side_effect=[1,1,1,RuntimeError('moved')]),patch.object(pc.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'moved'):pc.inspect_menu(p,{})
        p.click.assert_called_once_with(p.more.return_value)

    def test_preopened_panel_unchanged(self):
        p=Mock(role='A')
        p.find.return_value=[1]
        with patch.object(pc,'value',return_value=''),patch.object(pc,'require_clear'),patch.object(pc,'entry'):
            pc.inspect_menu(p,{})
        p.panel.assert_not_called()
        p.click.assert_not_called()
