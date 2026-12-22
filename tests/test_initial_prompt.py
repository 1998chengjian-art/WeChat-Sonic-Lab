"""Replay first-run iOS permission sequences without changing device privacy settings."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,call,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import initial_prompt as initial
import message_permissions as perm

class FakeWDA:
    def __init__(self,*prompts):
        self.queue=list(prompts)
        self.accepted=[]
    def cmd(self,path,data=None,session=True):
        if path=='/wda/locked':return False
        if path=='/wda/activeAppInfo':return {'bundleId':initial.OS if self.queue else initial.APP}
        if path=='/wda/alert/buttons':return self.queue[0][1]
        if path=='/alert/text':return self.queue[0][0]
        if path=='/alert/accept':
            self.accepted.append(data['name'])
            self.queue.pop(0)
            return
        raise AssertionError('unexpected command '+path)
class PermissionFlow(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(perm.time,'sleep'),patch.object(initial,'sleep'),patch.object(perm,'show')):
            p.start()
            self.addCleanup(p.stop)
    def test_camera_and_mic_either_order(self):
        camera=('“微信”想访问相机\n用于拍摄照片和视频',['不允许','允许'])
        mic=('WeChat Would Like to Access the Microphone',['Don’t Allow','OK'])
        for prompts,choices in [((camera,mic),['允许','OK']),((mic,camera),['OK','允许'])]:
            driver=FakeWDA(*prompts)
            auth=Mock()
            initial.resolve(driver,'camera',auth)
            self.assertEqual(driver.accepted,choices)
            self.assertTrue(auth.called)
    def test_no_prompt_never_grants(self):
        driver=FakeWDA()
        auth=Mock()
        initial.resolve(driver,'voice',auth)
        self.assertEqual(driver.accepted,[])
        auth.assert_not_called()
    def test_location_sheet_does_not_grant_persistent_access(self):
        driver=FakeWDA(('允许“微信”使用你的位置？',['允许一次','使用期间允许','不允许']))
        initial.resolve(driver,'location',Mock())
        self.assertEqual(driver.accepted,['允许一次'])
    def test_card_waits_for_limited_contact_selection(self):
        driver=FakeWDA(('“微信”想访问通讯录',['选择联系人','允许完全访问']))
        def finish(_):
            if driver.queue:driver.queue.pop()
        with patch.object(perm.time,'sleep',side_effect=lambda n:finish(n) if n==1 else None), \
                patch.object(perm,'present',side_effect=[driver.queue[0],None]):
            initial.resolve(driver,'card',Mock())
        self.assertEqual(driver.accepted,[])
    def test_no_duplicate_prompt(self):
        sheet=('微信想使用相机',['不允许','好'])
        driver=FakeWDA(sheet,sheet)
        with self.assertRaises(RuntimeError):initial.resolve(driver,'camera',Mock())
        self.assertEqual(driver.accepted,['好'])
    def test_unrelated_sheet_never_accepted(self):
        driver=FakeWDA(('其他应用想使用麦克风\n微信',['不允许','允许']))
        with self.assertRaises(RuntimeError):initial.resolve(driver,'voice',Mock())
        self.assertEqual(driver.accepted,[])
    def test_incomplete_operator_scope_cannot_proceed(self):
        for kind,name in [('contacts','通讯录'),('photos','照片')]:
            p=Mock(role='A')
            with patch.object(perm,'present',return_value=('微信想访问'+name,['允许完全访问'])),self.assertRaises(RuntimeError):
                perm.handle(p,kind,Mock(),timeout=0)
            p.req.assert_not_called()
    def test_limited_contact_selection_handoff(self):
        p=Mock(role='A')
        with patch.object(perm,'present',side_effect=[('微信想访问联系人',['选择联系人','允许完全访问']),None]):
            self.assertEqual(perm.handle(p,'contacts',Mock()),'contacts')
        p.req.assert_not_called()
        p.guard.assert_called_once()
    def test_location_one_time_only(self):
        p=Mock(role='A')
        alert=('允许“微信”使用你的位置？',['允许一次','使用期间允许','不允许'])
        with patch.object(perm,'present',return_value=alert):
            self.assertEqual(perm.handle(p,'location',Mock()),'location')
        p.req.assert_called_once_with('/alert/accept',{'name':'允许一次'})
