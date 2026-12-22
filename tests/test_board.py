"""No device, no external process or live recipient needed."""
from pathlib import Path
import tempfile,sys,unittest,io,base64
from types import SimpleNamespace
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import paired_live,paired_check,invite
from video_feed import Stream

class Dispatch(unittest.TestCase):
    def test_no_consent_or_unlocked_file(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'ticket'
            with patch.object(paired_live,'TICKET',path),patch.object(paired_live,'db') as db:
                with self.assertRaises(RuntimeError):paired_live.authorize()
                path.write_text('{}')
                with self.assertRaises(RuntimeError):paired_live.authorize()
                db.assert_not_called()

    def test_permit_expires_and_is_report_specific(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            folder=root/'manual-rounds'/'pair-unit'
            folder.mkdir(parents=True)
            ticket=root/'paired-once'
            def result(sql):
                return paired_live.TITLE if 'select name' in sql else '27'
            with patch.multiple(paired_live,P=root,TICKET=ticket,idle=lambda:None,bindings=lambda:'lab',db=result):
                with paired_live.permit(folder):
                    (folder/'report').write_text('26')
                    with self.assertRaises(RuntimeError):paired_live.authorize()
                    (folder/'report').write_text('27')
                    self.assertEqual(paired_live.authorize(),folder)
                    with patch.object(paired_live,'bindings',return_value='other'):
                        with self.assertRaises(RuntimeError):paired_live.authorize()
                    with patch.object(paired_live.time,'time',return_value=paired_live.time.time()+370):
                        with self.assertRaises(RuntimeError):paired_live.authorize()
                self.assertFalse(ticket.exists())

    def test_last_known_delivery_must_be_verified(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            target=root/'manual-rounds'/'pair-latest'
            target.mkdir(parents=True)
            pointer=root/'latest-paired'
            pointer.write_text('../x')
            with self.assertRaises(RuntimeError):paired_check.current_body(root)
            pointer.write_text('pair-latest')
            (target/'round-token').write_text('LAB-ABC123')
            (target/'round-send').touch()
            with self.assertRaises(RuntimeError):paired_check.current_body(root)
            (target/'round-delivered').touch()
            self.assertTrue(paired_check.current_body(root).endswith('ABC123'))

    def test_stale_frames_expire(self):
        feed=object.__new__(Stream)
        feed.last=3.0
        with patch('video_feed.time.monotonic',side_effect=[3.5,5.1]):
            self.assertTrue(feed.fresh())
            self.assertFalse(feed.fresh())

    def test_visibility_filter(self):
        try:from PIL import Image,ImageDraw
        except ImportError:self.skipTest('Pillow needed for pixel filter')
        a,d=[dict(rect=dict(x=x,y=121,width=40,height=40)) for x in (318,258)]
        p=SimpleNamespace(w=390,h=844,guard=Mock(),request=Mock())
        def check(color):
            im=Image.new('RGB',(390,844),'white')
            draw=ImageDraw.Draw(im)
            draw.rectangle((258,121,298,161),fill=(234,65,57))
            draw.rectangle((318,121,358,161),fill=color)
            data=io.BytesIO()
            im.save(data,format='PNG')
            p.request.return_value=base64.b64encode(data.getvalue())
            return invite.clear_buttons(p,a,d)
        self.assertTrue(check((20,190,102)))
        self.assertFalse(check((94,94,94)))



class WeChatGate(unittest.TestCase):
    def test_waits_until_both_return_to_wechat(self):
        import await_wechat as gate
        seq=[False,dict(bundleId='com.tencent.xin'),False,dict(bundleId='other'),
             False,dict(bundleId='com.tencent.xin'),False,dict(bundleId='com.tencent.xin')]
        with patch.object(gate,'get',side_effect=seq),patch.object(gate.time,'sleep') as sleep:
            gate.wait_for_wechat()
            sleep.assert_called_once()
    def test_locks_prevent_preview(self):
        import await_wechat as gate
        with patch.object(gate,'get',return_value=True) as calls:
            with self.assertRaises(SystemExit):gate.wait_for_wechat(0)
            self.assertTrue(all(c.args[1]=='/wda/locked' for c in calls.call_args_list))

if __name__=='__main__':unittest.main()
