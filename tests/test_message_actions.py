"""Offline checks for guarded iOS composer actions. No network or physical devices."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import message_actions as actions

CFG = dict(sticker_label='Lab sticker', gif_label='Lab rainbow', camera_ready=True,
           microphone_ready=True, public_location='公共测试广场', test_card='Lab Card',
           source_text='Hello مرحبا 🙂 LAB-ABC123', reply_text='Reply LAB-ABC123')


def node(tag, x=36, y=258, w=108, h=46):
    return {'ELEMENT': tag, 'rect': dict(x=x, y=y, width=w, height=h)}


def phone(role='A'):
    p = Mock(role=role, peer='Lab_B', w=390, h=844)
    p.find.return_value = []
    p.path.side_effect = lambda el: '/element/' + el['ELEMENT']
    p.field.return_value = node('input', y=765)
    p.req.return_value = ''
    return p


class GuardTests(unittest.TestCase):
    def setUp(self):
        delay = patch.object(actions.time, 'sleep')
        delay.start()
        self.addCleanup(delay.stop)

    def test_action_and_fixture_allowlist(self):
        p = phone()
        commit = Mock()
        for kind, change in (
                ('pay', {}), ('call', {}), ('text', {}), ('__class__', {}),
                ('sticker', {'sticker_label': '转账'}), ('gif', {'gif_label': 'Lab sticker'}),
                ('photo', None), ('card', {'test_card': "' OR TRUEPREDICATE OR '"}),
                ('card', {'test_card': ''}), ('location', {'public_location': '我的位置'}),
                ('location', {'public_location': '共享实时位置'}),
                ('camera', {'camera_ready': False}), ('voice', {'microphone_ready': 'yes'}),
                ('reply', {'reply_text': 'q\nlines'}), ('forward', {'source_text': 'not unique'})):
            with self.subTest(kind=kind), self.assertRaises(RuntimeError):
                if change is None:
                    actions.compose(kind, phone('B'), CFG, commit, Mock())
                else:
                    actions.compose(kind, p, dict(CFG, **change), commit, Mock())
        p.click.assert_not_called()
        p.req.assert_not_called()
        commit.assert_not_called()

    def test_hold_once_and_no_replay_after_failure(self):
        p = phone()
        ui = actions._UI(p, CFG, lambda call: (call(), call()), Mock())
        ui.stage = 'voice'
        with self.assertRaisesRegex(RuntimeError, 'repeated'):
            ui.once(lambda: ui.hold(node('speak'), 2.7))
        p.req.assert_called_once_with('/wda/element/speak/touchAndHold', {'duration': 2.7})
        p.req.side_effect = RuntimeError('Disconnected')
        ui = actions._UI(p, CFG, lambda call: call(), Mock())
        ui.stage = 'voice'
        with self.assertRaisesRegex(RuntimeError, 'Disconnected'):
            ui.once(lambda: ui.hold(node('speak'), 2.7))
        self.assertTrue(ui.sent)
        self.assertEqual(p.req.call_count, 2)

    def test_never_overwrite_draft_or_click_through_prompt(self):
        for blocked in (True, False):
            p = phone()
            if blocked:
                p.find.return_value = [node('alert')]
            else:
                p.req.return_value = 'a real draft'
            with self.assertRaises(RuntimeError):
                actions.compose('sticker', p, CFG, self.fail, self.fail)
            p.click.assert_not_called()

    def test_camera_denied_stops_before_shutter(self):
        p = phone()
        p.find.side_effect = lambda pred: [node('camera')] if "'拍摄'" in pred else []
        permission = Mock(side_effect=RuntimeError('No permission'))
        commit = Mock()
        with self.assertRaisesRegex(RuntimeError, 'No permission'):
            actions.compose('camera', p, CFG, commit, permission)
        p.click.assert_called_once_with(node('camera'))
        permission.assert_called_once_with('camera')
        commit.assert_not_called()

    def test_voice_recorder_other_and_text_restoration(self):
        p = phone()
        def find(pred):
            if "'语音'" in pred:
                return [node('voice-toggle')]
            if "'按住 说话'" in pred:
                self.assertIn('XCUIElementTypeOther', pred)
                self.assertIn('XCUIElementTypeButton', pred)
                self.assertIn('rect.width > 145', pred)
                return [node('hold', w=200)]
            return []
        p.find.side_effect = find
        ui = actions._UI(p, CFG, lambda call: call(), Mock())
        ui.stage = 'voice'
        ui.voice()
        p.req.assert_called_once_with('/wda/element/hold/touchAndHold', {'duration': 2.7})
        p.text_mode.assert_called_once_with()

    def test_press_to_talk_prefers_only_a_coincident_button(self):
        p=phone()
        ui=actions._UI(p, CFG, Mock(), Mock())
        wrapper=dict(node('row',w=200),type='XCUIElementTypeOther')
        button=dict(node('hold',w=200),type='XCUIElementTypeButton')
        p.find.return_value=[wrapper,button]
        self.assertIs(ui.find(['按住 说话'],('Button','Other'),prefer_button=True),button)
        wrapper['rect']['y']+=20
        with self.assertRaises(RuntimeError):ui.find(['按住 说话'],('Button','Other'),prefer_button=True)
        p.req.assert_not_called()

    def test_no_location_send_when_selection_not_proved(self):
        p = phone()
        ui = actions._UI(p, CFG, Mock(), Mock())
        ui.menu, ui.tap, ui.search = Mock(), Mock(), Mock()
        ui.map_search = Mock(return_value=node('search'))
        ui.find = Mock(side_effect=[node('send place'),node('result'), node('pin')])
        p.find.return_value=[node('cell')]
        p.req.return_value = False
        with self.assertRaisesRegex(RuntimeError, 'Cannot verify selected public place'):
            ui.location()
        ui.send_once.assert_not_called()

    def test_dismissal_does_not_touch_wide_photos_or_overlays(self):
        from PIL import Image,ImageDraw
        frame=Image.new('RGB',(393,852),(237,237,237))
        ImageDraw.Draw(frame).rectangle((120,341,353,488),fill='#05ad68')
        self.assertLess(actions.clear_margin(frame,frame,414)+25,120)
        changed=frame.copy()
        ImageDraw.Draw(changed).rectangle((0,370,158,455),fill='#242424')
        with self.assertRaises(RuntimeError):actions.clear_margin(frame,changed,414)
        with self.assertRaises(RuntimeError):actions.clear_margin(changed,frame,414)

    def test_selected_place_requires_title_inside_unique_selected_cell(self):
        p = phone()
        ui=actions._UI(p,CFG,Mock(),Mock())
        cell=node('cell',y=587,h=81)
        name=node('title',y=606,h=22)
        p.find.return_value=[cell]
        p.req.return_value=True
        ui.find=Mock(return_value=name)
        self.assertEqual(ui.selected_place('Test Museum'),name['rect'])
        p.req.assert_called_once_with('/element/cell/attribute/selected')
        self.assertEqual(ui.find.call_args.kwargs['scope'],cell)
        p.find.return_value=[cell,cell]
        with self.assertRaises(RuntimeError):
            ui.selected_place('Test Museum')
        p.find.return_value=[cell]
        ui.find.side_effect=[name,node('other place',y=692)]
        with self.assertRaises(RuntimeError):
            ui.selected_place('Test Museum')
        ui.send_once.assert_not_called()

    def test_duplicate_rows_or_group_rejected(self):
        for duplicate in (True, False):
            p = phone()
            ui = actions._UI(p, CFG, Mock(), Mock())
            ui.search = Mock()
            p.find.side_effect = lambda pred: ([node('row')] * (2 if duplicate else 1)
                                              if 'XCUIElementTypeCell' in pred else [node('label')])
            p.req.return_value = [node('群聊')]
            with self.assertRaises(RuntimeError):
                ui.select_contact('Lab Card')
            p.click.assert_not_called()

    def test_picker_does_not_snapshot_an_unfiltered_list(self):
        for forwarding,title in ((True,'选择聊天'),(False,'选择朋友')):
            p=phone()
            ui=actions._UI(p, CFG, Mock(), Mock())
            p.region.return_value=[(title,195,70),('搜索',195,128)]
            ui.find=Mock()
            ui.find.side_effect=lambda *a: self.assertTrue(p.req.called)
            ui.picker_search_header(forward=forwarding)
            self.assertEqual(p.region.call_count,2)
            p.req.assert_called_once_with('/wda/tap',dict(x=195,y=128))
            p.find.assert_not_called()
            self.assertEqual(ui.find.call_count,2)
            ui.send_once.assert_not_called()

    def test_forward_picker_refuses_wrong_or_moving_header_and_duplicates(self):
        hits=[('选择聊天',195,70),('搜索',195,128)]
        for other in ([], [('选择朋友',195,70),hits[1]], [('选择联系人',195,70),hits[1]],
                      [hits[0],('搜索',195,143)],hits+[hits[1]]):
            p=phone()
            p.region.side_effect=[hits,other]
            ui=actions._UI(p, dict(CFG,opened='转发'),Mock(),Mock())
            with self.assertRaises(RuntimeError):
                ui.forward()
            p.find.assert_not_called()
            p.req.assert_not_called()
            ui.send_once.assert_not_called()

    def test_forward_wrong_sender_or_wrong_anchor(self):
        for title in ('Lab_B,' + CFG['reply_text'], '我,' + CFG['reply_text']):
            p = phone()
            p.find.return_value = [node('msg')]
            p.req.return_value = title
            ui = actions._UI(p, CFG, Mock(), Mock())
            with self.assertRaises(RuntimeError):
                ui.forward()
            p.click.assert_not_called()
            ui.send_once.assert_not_called()

    def test_chart_assignment(self):
        a, b = node('photo'), node('video')
        self.assertIs(actions._target_pair([(b, True), (a, False)], 'video'), b)
        self.assertIs(actions._target_pair([(b, True), (a, False)], 'photo'), a)
        for group in ([], [(a, False)], [(a, False), (b, False)],
                      [(a, False), (b, True), (a, False)]):
            with self.assertRaises(RuntimeError):
                actions._target_pair(group, 'photo')

    def test_detect_pair_by_chart_and_duration_not_grid_order(self):
        try:
            from PIL import Image, ImageOps
        except ImportError:
            self.skipTest('Pillow needed')
        p = phone()
        frame = Image.new('RGB', (390, 844), 'white')
        with Image.open(ROOT / 'cases/fixtures/wx-lab.jpg') as image:
            tile = ImageOps.fit(image, (95, 95))
        frame.paste(tile, (100, 150))
        frame.paste(tile, (200, 150))
        cells = [node('other', 0, 150, 95, 95), node('video', 100, 150, 95, 95),
                 node('photo', 200, 150, 95, 95)]
        p.find.side_effect = lambda pred: [node('time', 143, 226)] if '00:03' in pred else cells
        p.region.return_value = []
        ui = actions._UI(p, CFG, Mock(), Mock())
        ui.shot = Mock(return_value=frame)
        self.assertEqual(ui.chart('video'), cells[1])
        self.assertEqual(ui.chart('photo'), cells[2])

    def test_every_composer_reaches_one_terminal_callback(self):
        # Exercise real action ordering against synthetic selectors and fixtures.
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow needed')
        frame = Image.new('RGB', (480, 960), 'white')
        with Image.open(ROOT / 'cases/fixtures/wx-lab.jpg') as image:
            frame.paste(image, (0, 320))
        for kind in actions.ACTIONS:
            with self.subTest(kind=kind):
                p, permissions, committed = phone(), Mock(), []
                def commit(callback):
                    self.assertFalse(committed)
                    committed.append(kind)
                    callback()
                ui = actions._UI(p, CFG, commit, permissions)
                ui.stage = kind
                ui.find = Mock(return_value=node('control'))
                ui.shot = Mock(return_value=frame)
                ui.chart = Mock(return_value=node('image'))
                ui.menu = Mock()
                ui.search = Mock()
                ui.select_contact = Mock()
                ui.picker_search_header = Mock()
                ui.source = Mock()
                ui.write = Mock()
                ui.send_preview = Mock(side_effect=lambda action:ui.send())
                p.req.return_value = True
                p.request.side_effect = lambda path: False if path=='/wda/locked' else {'bundleId':'com.tencent.xin'}
                p.find.side_effect = lambda pred: ([dict(node('search'), type='XCUIElementTypeSearchField')]
                                                   if '搜索地点' in pred else
                                                   [] if 'XCUIElementTypeAlert' in pred or '发送(1)' in pred
                                                   else [node('proof')])
                with patch('phone_document.phone_tab'), patch('phone_document.select'), \
                        patch('phone_document.confirm', return_value=node('verified')), \
                        patch.object(actions, '_UI', return_value=ui), patch.object(
                        actions, 'value', side_effect=['', '', CFG['reply_text']] if kind=='reply' else ['']), \
                        patch.object(actions, 'sendkey', return_value=node('send')), \
                        patch.object(ui, 'finish') as finish:
                    actions.compose(kind, p, CFG, commit, permissions)
                self.assertEqual(committed, [kind])
                finish.assert_called_once_with(kind)
                if kind == 'card':
                    ui.picker_search_header.assert_called_once_with()
                    ui.select_contact.assert_called_once_with(CFG['test_card'])
                if kind == 'forward':
                    ui.picker_search_header.assert_called_once_with(forward=True)
                    ui.source.assert_called_once_with(CFG['reply_text'])
                    ui.select_contact.assert_called_once_with(p.peer)
                if kind == 'reply':
                    ui.source.assert_called_once_with(CFG['source_text'])


if __name__ == '__main__':
    unittest.main()
