import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import paired_check as pc
from registered import observed,registrations
import gzip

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
