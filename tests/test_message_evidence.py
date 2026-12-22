"""Synthetic WDA responses only. No phone, network or filesystem writes."""
import base64
import contextlib
from io import BytesIO, StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import message_evidence as evidence


FIXTURE = {
    'token': 'Hello مرحبا 🙂 LAB-AB12CD',
    'reply': 'Reply LAB-AB12CD',
    'sticker_label': '测试贴纸',
    'gif_label': '测试动画',
    'card': '联系人案例',
    'location': '公开地标',
}
LABELS = {
    'text': FIXTURE['token'],
    'sticker': '表情,测试贴纸',
    'gif': '动态表情,测试动画',
    'photo': '图片',
    'video': '[视频],00:03',
    'camera': '照片',
    'voice': '语音,2秒',
    'file': 'wx-lab.txt,文件',
    'location': '位置,公开地标',
    'card': '联系人案例，个人名片',
    'reply': FIXTURE['reply'] + ',引用了,名字：' + FIXTURE['token'],
    'forward': FIXTURE['reply'],
}


def element(kind, label, y):
    return {'type': 'XCUIElementType' + kind, 'label': label,
            'rect': {'x': 60, 'y': y, 'width': 200, 'height': 44}}


class FixturePhone:
    def __init__(self, role):
        self.role = role
        self.peer = 'sender' if role == 'B' else 'recipient'
        self.h = 844
        self.w = 390
        self.media = True
        self.history = []
        self.controls = [element('Button', '表情', 765)]
        self.header_ok = True
        self.calls = 0

    def chat(self):
        if not self.header_ok:
            raise RuntimeError('No verified chat')

    def guard(self):
        self.chat()

    def request(self, path):
        assert path == '/screenshot'
        from PIL import Image
        out = BytesIO()
        frame = Image.new('RGB', (self.w, self.h), '#eeeeee')
        fixture = Path(__file__).resolve().parents[1] / 'cases' / 'fixtures' / 'wx-lab.jpg'
        if self.media:
            with Image.open(fixture) as img:
                frame.paste(img.resize((66, 44)), (100, 160+57*(len(self.history)-1)))
        frame.save(out, format='PNG')
        return base64.b64encode(out.getvalue()).decode()

    def append(self, body, reverse=False):
        sender = '我' if (self.role == 'A') != reverse else self.peer
        self.history.append(sender + ',' + body)

    def find(self, predicate):
        assert 'visible == 1' in predicate and 'BEGINSWITH' in predicate
        self.calls += 1
        return [element('Other', label, 160 + i * 57)
                for i, label in enumerate(self.history)] + [dict(c) for c in self.controls]


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        no_wait = patch.object(evidence.time, 'sleep')
        no_wait.start()
        self.addCleanup(no_wait.stop)

    def pair(self, action):
        phones = FixturePhone('A'), FixturePhone('B')
        for phone in phones:
            phone.append('historical')
        before = [evidence.snapshot(p, action, FIXTURE) for p in phones]
        return phones, before

    def delivery(self, phones, action, before):
        # Two attempts, with no dependency on wall clock.
        with patch.object(evidence.time, 'monotonic', side_effect=[0, 1, 2, 46]):
            return evidence.verify_delivery(*phones, action, FIXTURE, *before)

    def test_twelve_types_require_both_chat_screens_twice(self):
        for action, body in LABELS.items():
            with self.subTest(action=action):
                phones, before = self.pair(action)
                for p in phones:
                    p.append(body)
                output = StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertTrue(self.delivery(phones, action, before))
                self.assertEqual([p.calls for p in phones], [4, 4])
                self.assertNotIn('historical', repr(before))
                self.assertNotIn(FIXTURE['token'], output.getvalue())

    def test_ios_voice_duration_with_two_apostrophes_on_both_phones(self):
        phones, before = self.pair('voice')
        phones[0].append("语音,3''")
        phones[1].append("语音,3'',未播放")
        with contextlib.redirect_stdout(StringIO()):
            self.assertTrue(self.delivery(phones, 'voice', before))
        self.assertEqual(evidence._matches('voice', ('', ''), "语音，12''，未播放"), (True, 12))

    def test_ios_voice_still_requires_consistent_duration_and_type(self):
        phones, before = self.pair('voice')
        phones[0].append("语音,3''")
        phones[1].append("语音,2'',未播放")
        with self.assertRaisesRegex(RuntimeError, 'duration mismatch'):
            self.delivery(phones, 'voice', before)
        for body in ("语音,0''", "语音,3'", "语音,3'''", "语音通话,3''", "文字,3''",
                     "语音,3''abc", "语音,1.3''", "语音,3'',4''"):
            with self.subTest(body=body):
                self.assertFalse(evidence._matches('voice', ('', ''), body)[0])

    def test_wrapped_name_read_when_compact_wda_omits_label(self):
        p = FixturePhone('A')
        p.append('old')
        original = p.find
        labels = {}
        def compact(predicate):
            rows = original(predicate)
            for idx, row in enumerate(rows):
                row['ELEMENT'] = str(idx)
                labels['/element/' + str(idx) + '/attribute/label'] = row.pop('label')
            return rows
        p.find = compact
        p.path = lambda row: '/element/' + row['ELEMENT']
        p.req = lambda query: labels[query]
        self.assertEqual(len(evidence.snapshot(p, 'photo', FIXTURE).tail), 1)

    def test_usb_read_loss_requires_two_fresh_observations_on_both_phones(self):
        (a,b),before=self.pair('text')
        for p in (a,b):p.append(FIXTURE['token'])
        original=b.find
        counter=[]
        def intermittent(query):
            counter.append(1)
            if len(counter)==2:raise evidence.DriverUnavailable('lost read')
            return original(query)
        b.find=intermittent
        self.assertTrue(evidence.verify_delivery(a,b,'text',FIXTURE,*before))
        self.assertEqual(len(counter),4)
        self.assertEqual(a.calls,6)

    def test_lost_read_does_not_hide_wechat_failure_or_changed_conversation(self):
        (a,b),before=self.pair('text')
        a.find=lambda q: (_ for _ in ()).throw(evidence.DriverUnavailable('lost read'))
        b.controls.append(element('Button','发送失败',320))
        with self.assertRaisesRegex(RuntimeError,'failed message'):
            evidence.verify_delivery(a,b,'text',FIXTURE,*before)
        screen=before[0]
        changed=evidence._Screen(screen.binding,(b'not the original',),(False,),False,0)
        with patch.object(evidence,'_read',side_effect=[screen,evidence.DriverUnavailable(),changed]):
            with self.assertRaisesRegex(RuntimeError,'Chat changed'):
                evidence.snapshot(b,'voice',FIXTURE)

    def test_unavailable_device_is_bounded_and_never_accepted(self):
        phones,before=self.pair('file')
        with patch.object(evidence,'_read',side_effect=evidence.DriverUnavailable('offline')) as read:
            with self.assertRaises(evidence.DriverUnavailable):
                evidence.verify_delivery(*phones,'file',FIXTURE,*before)
            self.assertLessEqual(read.call_count,4)

    def test_negative_status_and_overlay(self):
        for title in ('重发', '发送失败', '接听', '挂断'):
            p = FixturePhone('A')
            p.controls.append(element('Button', title, 350))
            with self.assertRaises(RuntimeError):
                evidence.snapshot(p, 'text', FIXTURE)
        p = FixturePhone('B')
        p.header_ok = False
        with self.assertRaisesRegex(RuntimeError, 'verified chat'):
            evidence.snapshot(p, 'text', FIXTURE)
        self.assertEqual(p.calls, 0)

    def test_all_uncertain_results_fail_closed(self):
        for reason in ('no B', 'pending', 'loading', 'wrong direction', 'two new',
                       'old only', 'unrelated', 'different screen', 'wrong kind',
                       'changed peer', 'duration mismatch', 'activity'):
            with self.subTest(reason=reason):
                phones, before = self.pair('video')
                a, b = phones
                if reason != 'old only':
                    a.append(LABELS['video'])
                if reason == 'different screen':
                    b.history.clear()
                if reason == 'unrelated':
                    b.append('other text')
                if reason not in ('no B', 'old only'):
                    body = {'duration mismatch': '视频,4秒', 'wrong kind': '语音,3秒',
                            'pending': '视频,3秒,上传中'}.get(reason, LABELS['video'])
                    b.append(body, reverse=reason == 'wrong direction')
                if reason == 'loading':
                    a.controls.append(element('StaticText', '发送中', 500))
                if reason == 'activity':
                    a.controls.append(element('ActivityIndicator', '', 500))
                if reason == 'two new':
                    a.append(LABELS['video'])
                if reason == 'changed peer':
                    b.peer = 'wrong'
                with self.assertRaises(RuntimeError):
                    self.delivery(phones, 'video', before)

    def test_mixed_text_may_start_empty_and_cannot_replay(self):
        phones = FixturePhone('A'), FixturePhone('B')
        before = [evidence.snapshot(p, 'text', FIXTURE) for p in phones]
        for p in phones:
            p.append(LABELS['text'])
            with self.assertRaisesRegex(RuntimeError, 'already present'):
                evidence.snapshot(p, 'text', FIXTURE)
        with contextlib.redirect_stdout(StringIO()):
            self.assertTrue(self.delivery(phones, 'text', before))

    def test_gallery_photo_requires_prepared_chart_on_b(self):
        phones, before = self.pair('photo')
        for p in phones:
            p.append('图片')
        phones[1].media = False
        with self.assertRaises(RuntimeError):
            self.delivery(phones, 'photo', before)

    def test_video_badge_only_in_typed_video_row(self):
        phones, before = self.pair('video')
        def badge(words, rect):
            self.assertIn('00:03', words)
            self.assertGreater(rect[1], 0.1)
            self.assertLess(rect[3], 0.2)
            return [('00:03', 121, 236)]
        for p in phones:
            p.append('视频')
            p.region = badge
        with contextlib.redirect_stdout(StringIO()):
            self.assertTrue(self.delivery(phones, 'video', before))

    def test_untagged_or_wrong_bubbles(self):
        for action, body in [('text', 'prior ' + LABELS['text']),
                             ('reply', FIXTURE['reply'] + ',引用,prior'),
                             ('forward', LABELS['reply']), ('camera', '文件,图片'),
                             ('location', '位置,非公开地标'), ('file', 'other.txt,文件'),
                             ('card', '其他联系人,名片'), ('voice', '语音通话,00:12'),
                             ('video', '视频,0秒'), ('gif', '表情,测试动画'),
                             ('sticker', '动态表情,测试贴纸'), ('photo', '视频,图片')]:
            with self.subTest(action=action):
                expected = evidence._expected(action, FIXTURE)
                self.assertFalse(evidence._matches(action, expected, body)[0])

    def test_keyboard_reflow_preserves_previous_bubble(self):
        p = FixturePhone('A')
        for label in ('first', 'second', 'last'):
            p.append(label)
        before = evidence.snapshot(p, 'video', FIXTURE)
        p.history = p.history[-1:]
        p.append(LABELS['video'])
        self.assertFalse(evidence._problem(before, evidence._read(p, 'video', FIXTURE)))
        p.history = p.history[-1:]
        self.assertTrue(evidence._problem(before, evidence._read(p, 'video', FIXTURE)))

    def test_report49_previous_gif_leaves_window_on_both_phones(self):
        cfg = dict(FIXTURE, sticker_label='WX-S', gif_label='WX-G')
        phones = (FixturePhone('A'), FixturePhone('B'))
        for p in phones:
            for text in ('表情', cfg['token'], '表情'):
                p.append(text)
        def robot(p, rect, bottom, kind):
            return rect['y'] == {'sticker':274,'gif':331}[kind]
        with patch('sticker_match.match_chat', side_effect=robot):
            before = [evidence.snapshot(p, 'gif', cfg) for p in phones]
            for p in phones:
                p.append('表情')
            with patch.object(evidence.time, 'monotonic', side_effect=[0,1,2,46]):
                self.assertTrue(evidence.verify_delivery(*phones,'gif',cfg,*before))
            self.assertEqual([p.calls for p in phones],[4,4])
            self.assertNotIn(cfg['token'],repr(before))

    def test_report49_no_send_with_unrelated_anchor_or_missing_sticker(self):
        cfg = dict(FIXTURE, sticker_label='WX-S', gif_label='WX-G')
        for token, reverse, valid in [('old',False,True),(cfg['token'],True,True),
                                      (cfg['token'],False,False)]:
            p=FixturePhone('A')
            p.append(token)
            p.append('表情', reverse=reverse)
            with patch('sticker_match.match_chat', return_value=valid), \
                 self.assertRaisesRegex(RuntimeError,'No send'):
                evidence.snapshot(p,'gif',cfg)

    def test_busy_sticker_requires_two_later_clean_reads_before_gif(self):
        cfg=dict(FIXTURE,sticker_label='WX-S',gif_label='WX-G')
        p=FixturePhone('A')
        p.append(cfg['token'])
        p.append('表情')
        find=p.find
        def one_busy(query):
            rows=find(query)
            return rows+[element('ActivityIndicator','',460)] if p.calls==1 else rows
        p.find=one_busy
        with patch('sticker_match.match_chat',return_value=True) as match:
            self.assertFalse(evidence.snapshot(p,'gif',cfg).pending)
            self.assertEqual(p.calls,3)
            self.assertEqual(match.call_count,2)
        p.controls.append(element('ActivityIndicator','',460))
        with self.assertRaisesRegex(RuntimeError,'not stable'):
            evidence.snapshot(p,'gif',cfg)

    def test_report49_no_stale_or_duplicate_receipt(self):
        cfg = dict(FIXTURE, sticker_label='WX-S', gif_label='WX-G')
        for bad in ('old','repeated','intervening','incoming','changed ID','static','lost sticker'):
            p=FixturePhone('B')
            p.append('表情')
            p.append(cfg['token'])
            p.append('表情')
            with patch('sticker_match.match_chat', return_value=True):
                before=evidence.snapshot(p,'gif',cfg)
            if bad=='changed ID':p.history[1]='sender,old'
            if bad=='intervening':p.append('other')
            if bad!='old':p.append('表情', reverse=bad=='incoming')
            if bad=='repeated':p.append('表情')
            def visible(phone, rect, bottom, kind):
                return kind != {'static':'gif','lost sticker':'sticker'}.get(bad)
            with self.subTest(bad=bad),patch('sticker_match.match_chat',side_effect=visible):
                after=evidence._read(p,'gif',cfg,after=True)
                self.assertTrue(evidence._problem(before,after))

    def test_repeated_generic_rows_still_fail_without_anchor(self):
        a=evidence._Screen(b'key',(b'E',b'T',b'E'),(False,)*3,False,0)
        b=evidence._Screen(b'key',(b'T',b'E',b'E'),(False,False,True),False,0)
        self.assertEqual(evidence._problem(a,b),'ambiguous repeated bubble')

    def test_m05_extra_emote_before_video_on_either_phone(self):
        cfg = dict(source_text='Hello مرحبا 🙂 LAB-1800000000001',
                   sticker_label='WX-S', gif_label='WX-G')
        for extra_on in 'AB':
            phones = FixturePhone('A'), FixturePhone('B')
            for p in phones:
                for body in ('表情', cfg['source_text'], '表情', '表情'):
                    p.append(body)
            before = [evidence.snapshot(p, 'video', cfg) for p in phones]
            for p in phones:
                if p.role == extra_on:
                    p.append('表情')
                p.append(LABELS['video'])
            with self.subTest(extra_on=extra_on), \
                 patch.object(evidence.time, 'monotonic', side_effect=[0, 1, 2, 46]), \
                 self.assertRaisesRegex(RuntimeError, extra_on+' missing previous row or extra messages'):
                evidence.verify_delivery(*phones, 'video', cfg, *before)

    def test_m05_preserves_old_history_and_keyboard_reflow(self):
        cfg = dict(source_text='Hello مرحبا 🙂 LAB-1800000000001',
                   sticker_label='WX-S', gif_label='WX-G')
        for visible_before, visible_after in ((6, 6), (6, 2), (6, 1), (1, 6)):
            p = FixturePhone('B')
            for body in ('Hello مرحبا 🙂 LAB-1800000000000', '表情', '表情',
                         cfg['source_text'], '表情', '表情'):
                p.append(body)
            history = p.history
            p.history = history[-visible_before:]
            before = evidence.snapshot(p, 'video', cfg)
            p.history = history[-visible_after:]
            p.append(LABELS['video'])
            with self.subTest(before=visible_before, after=visible_after):
                after = evidence._read(p, 'video', cfg, after=True)
                self.assertEqual(evidence._problem(before, after), '')
