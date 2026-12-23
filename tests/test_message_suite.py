"""Isolated round-trip tests. No USB, external app, network or real send."""
from pathlib import Path
import tempfile
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch, Mock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import message_suite as ms
import message_permissions as perm
import message_actions as actions
import message_evidence as oracle
import roundtrip

OPTIONS=dict(sticker_label='TestSticker',gif_label='DemoGIF',public_location='Test Museum',test_card='TestCard')

class Suite(TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.ticket=self.root/'messages-once'
        self.rid='24'
        self.report=lambda sql:self.rid
        stack.enter_context(patch.multiple(ms,P=self.root,ACTIVE=self.ticket,idle=lambda:None,
            bindings=lambda:'test-peer',db=self.report,confirm_agent=lambda:None,show=Mock()))
        stack.enter_context(patch.object(roundtrip,'P',self.root))
        self.permit=ms.permit(OPTIONS)
        self.dir=stack.enter_context(self.permit)
        ms.once(self.dir/'report',self.rid)

    def test_expired_wrong_report_closed(self):
        self.assertEqual(ms.authorize(),(self.dir,OPTIONS))
        self.rid='33'
        with self.assertRaises(RuntimeError):ms.authorize()
        self.rid='24'
        with patch.object(ms,'bindings',return_value='altered'), self.assertRaises(RuntimeError):ms.authorize()
        with patch.object(ms.time,'time',return_value=ms.time.time()+1900),self.assertRaises(RuntimeError):ms.authorize()
        (self.dir/'stopped').touch()
        with self.assertRaises(RuntimeError):ms.authorize()

    def test_case_order_and_replays(self):
        d=self.dir
        with self.assertRaises(RuntimeError):ms.cursor(d,'text','session-a')
        ms.cursor(d,'gate','session-a')
        with self.assertRaises(FileExistsError):ms.cursor(d,'gate','session-a')
        with self.assertRaises(RuntimeError):ms.cursor(d,'contact','session-b')
        ms.cursor(d,'contact','session-a')
        with self.assertRaises(RuntimeError):ms.cursor(d,'text','session-a')
        ms.once(d/'0.contacted')
        with self.assertRaises(RuntimeError):ms.cursor(d,'photo','session-a')
        ms.cursor(d,'text','session-a')
        with self.assertRaises(FileExistsError):ms.cursor(d,'text','session-a')

    def test_safe_configuration(self):
        for name,val in [('test_card',''),('public_location','当前位置'),('test_card','file/path'),
                         ('gif_label','TestSticker'),('sticker_label','转账')]:
            with self.subTest(name=name),self.assertRaises(RuntimeError):ms.check_config({**OPTIONS,name:val})
        with self.assertRaises(RuntimeError):ms.check_config(dict(**OPTIONS,extra=1))

    def test_separate_test_card_is_pinned_to_recipient_and_title(self):
        opts = ms.check_config(dict(OPTIONS,card_title='LabName'))
        with self.assertRaises(RuntimeError):ms.approved_card(opts,'TestB')
        (self.root/'approved-card.json').write_text(
            '{"recipient":"TestB","alias":"TestCard","title":"LabName"}')
        ms.approved_card(opts,'TestB')
        with self.assertRaises(RuntimeError):ms.approved_card(opts,'TestC')
        with self.assertRaises(RuntimeError):ms.approved_card(dict(opts,test_card='TestD'),'TestB')
        with self.assertRaises(RuntimeError):ms.approved_card(dict(opts,card_title='Other'),'TestB')
        with self.assertRaises(RuntimeError):ms.check_config(dict(opts,card_title='支付/危险'))

    def exercise(self,failed=None,camera_focus=None):
        d=self.dir
        driver=SimpleNamespace(sid='session-ab',front=Mock(),cmd=Mock(),library={},host='http://127.0.0.1:1234')
        devices={r:Mock(role=r) for r in 'AB'}
        attempts=[]
        def deliver(action):
            attempts.append(action)
            if action==failed:raise RuntimeError('interrupted after attempt')
        def compose(action,p,cfg,claim,handle):
            self.assertEqual(p,devices['A'])
            self.assertEqual(cfg['source_text'],roundtrip.text())
            self.assertNotEqual(cfg['reply_text'],cfg['source_text'])
            if action=='camera' and camera_focus is not None:
                devices['B'].chat.side_effect=camera_focus
            claim(lambda:deliver(action))
            devices['B'].chat.side_effect=None
        def text(pair,precommit):
            precommit()
            deliver('text')
        def completed(sql):
            return '\n'.join(code+'\t1' for k,code in enumerate(ms.MESSAGE_ORDER)
                             if (d/f'{k}.ok').exists())
        with patch('full_run.db',side_effect=completed), \
             patch.multiple(ms,Phone=lambda r,**kw:devices[r],require_clear=Mock()), \
             patch.object(actions._UI,'prepare_panel',return_value=False),patch('paired_check.verify_existing'), \
             patch('message_permissions.handle'),patch('gallery.open_preview'),patch('gallery.verify_preview'), \
             patch.object(ms.time,'sleep'), \
             patch.multiple(roundtrip,native_draft=Mock(),send=text,value=lambda p:''), \
             patch.multiple(actions,compose=compose,hold_source=Mock()), \
             patch.multiple(oracle,snapshot=Mock(return_value=oracle._Screen(b'a',(b'b',),(False,),False,0)),
                            verify_delivery=Mock(return_value=True)):
            for i,action in enumerate(ms.TYPES):
                driver.sid='session-'+str(i)
                ms.dispatch('gate',driver)
                driver.cmd.assert_called_once_with('/appium/settings',{'settings':{
                    'waitForIdleTimeout': .75,'animationCoolOffTimeout': .2}})
                ms.dispatch('contact',driver)
                if action in actions.PANEL_TARGETS:ms.dispatch('panel',driver)
                if action in ('photo','video'):ms.dispatch('preview_'+action,driver)
                if action in ('reply','forward'):ms.dispatch('source_'+action,driver)
                if action==failed:
                    with self.assertRaises(RuntimeError):ms.dispatch(action,driver)
                    with self.assertRaises(RuntimeError):ms.dispatch(action,driver)
                    with self.assertRaises(RuntimeError):ms.dispatch('gate',driver)
                    self.assertTrue((d/'stopped').exists())
                    break
                ms.dispatch(action,driver)
                self.assertTrue((d/f'{i}.ok').exists())
        return attempts

    def test_twelve_once(self):
        self.assertEqual(self.exercise(),list(ms.TYPES))
        self.assertEqual(len(list(self.dir.glob('*.attempt'))),12)

    def test_camera_waits_without_replaying_after_foreground_change(self):
        lost=ms.WeChatNotForeground('B')
        sends=self.exercise(camera_focus=[lost,None,None])
        self.assertEqual(sends,list(ms.TYPES))
        self.assertEqual(sends.count('camera'),1)
        self.assertTrue((self.dir/'4.attempt').is_file())
        self.assertTrue((self.dir/'4.ok').is_file())

    def test_camera_aborts_before_commit_if_receiver_does_not_return(self):
        sends=self.exercise('camera',camera_focus=ms.WeChatNotForeground('B'))
        self.assertEqual(sends,list(ms.TYPES[:4]))
        self.assertFalse((self.dir/'4.attempt').exists())
        self.assertFalse((self.dir/'4.ok').exists())

    def test_transport_never_replays_or_advances(self):
        self.assertEqual(self.exercise('photo'),list(ms.TYPES))
        self.assertEqual(ms.TYPES[-1],'photo')
        self.assertFalse((self.dir/'11.ok').exists())

class Permissions(TestCase):
    def test_named_scoped_buttons(self):
        self.assertEqual(perm.classify('“微信”想访问相机',['不允许','允许'],{'camera'}),('camera','允许'))
        self.assertEqual(perm.classify('微信申请麦克风权限',['好'],{'microphone'}),('microphone','好'))
        self.assertEqual(perm.classify('微信使用位置',['使用期间允许','允许一次'],{'location'}),('location','允许一次'))
        self.assertEqual(perm.classify('微信使用位置',['始终允许'],{'location'}),('location',None))
        for kind,name in [('photos','照片'),('contacts','通讯录')]:
            self.assertEqual(perm.classify('微信申请'+name,['允许','全部允许'],{kind}),(kind,None))

    def test_unrelated_or_changed_prompt(self):
        for text in ['其他 App 访问相机','微信访问通讯录','微信支付使用相机']:
            with self.assertRaises(RuntimeError):perm.classify(text,['允许'],{'camera'})
        p=Mock(role='A')
        with patch.object(perm,'present',side_effect=[('微信访问相机',['允许']),('其它弹窗',['允许'])]), \
             patch.object(perm.time,'sleep'),self.assertRaises(RuntimeError):
            perm.handle(p,'camera',Mock())
        p.req.assert_not_called()

    def test_named_once(self):
        p=Mock(role='A')
        with patch.object(perm,'present',return_value=('微信申请相机',['取消','好'])),patch.object(perm.time,'sleep'):
            perm.handle(p,'camera',Mock())
        p.req.assert_called_once_with('/alert/accept',{'name':'好'})

class VoiceToolbar(TestCase):
    def test_existing_draft_untouched(self):
        from preview import Phone
        p=Mock()
        p.find.return_value=[{}]
        p.path.return_value='/element/input'
        p.req.return_value='existing'
        with self.assertRaises(RuntimeError):Phone.text_mode(p)
        p.click.assert_not_called()

    def test_text_button_no_hold(self):
        from preview import Phone
        p=Mock()
        p.find.return_value=[]
        p.path.return_value='/element/input'
        p.req.return_value=''
        with patch('preview.time.sleep'):Phone.text_mode(p)
        p.click.assert_called_once()
        self.assertIn('文本',p.one.call_args.args[0])
        p.req.assert_called_once_with('/element/input/attribute/value')
