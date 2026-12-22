import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import configure_card as card
import message_suite as ms
import authorize_messages as tickets


class ApprovedFixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.fixture=self.root/'demo-media.json'
        self.fixture.write_text(json.dumps(dict(sticker_label='WX-S',gif_label='WX-G',
                                              test_card='Receiver',public_location='Test Museum')))
        self.pair=('verified-pair','Receiver','Sender')
        for p in (patch.multiple(ms,P=self.root,ACTIVE=self.root/'active'),
                  patch.object(card,'scope',return_value=self.pair),patch.object(card,'idle')):
            p.start()
            self.addCleanup(p.stop)

    def test_only_approved_display_name_and_chat(self):
        card.configure(self.pair,'LabTest','Lab Display')
        opts=tickets.read_options()
        self.assertEqual(opts['card_title'],'Lab Display')
        ms.approved_card(opts,'Receiver')
        self.assertEqual(self.fixture.stat().st_mode & 0o077,0)
        with self.assertRaises(RuntimeError):ms.approved_card(opts,'Other')
        with self.assertRaises(RuntimeError):ms.approved_card(dict(opts,test_card='Other'),'Receiver')

    def test_block_known_empty_search_before_sending(self):
        previous=self.fixture.read_bytes()
        for alias in ('Receiver','文件传输助手','Unknown/Group'):
            with self.assertRaises(RuntimeError):card.configure(self.pair,alias,'Name')
        ms.ACTIVE.touch()
        with self.assertRaises(RuntimeError):card.configure(self.pair,'LabTest','Name')
        self.assertEqual(self.fixture.read_bytes(),previous)
        self.assertFalse((self.root/'approved-card.json').exists())
