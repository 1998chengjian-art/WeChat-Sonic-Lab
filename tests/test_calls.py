"""Masked replay of the invitation layout and both possible call outcomes."""
import pathlib,sys,unittest
from types import SimpleNamespace
from unittest.mock import MagicMock,Mock,patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'tools'))
import calls,call_result

def node(label,x,y,w=42,typ='Button'):
    return (label,dict(type='XCUIElementType'+typ,rect=dict(x=x,y=y,width=w,height=40)))
def caption(label,x,y):
    return node(label,x,y,48,'StaticText')

A=SimpleNamespace(w=393,h=852,peer='Lab_B')
B=SimpleNamespace(w=390,h=844,peer='Lab_A')
banner=[caption('Lab_A',92,81),caption('邀请你进行视频通话',145,81),node('拒绝',254,131),node('接听',314,131)]
outgoing=[node('Lab_B',165,225),node('麦克风已开',48,617),node('扬声器已开',164,617),
          node('摄像头已开',281,617),node('取消',164,725,64)]
answered=[caption('00:02',174,155),node('挂断',164,725,64),node('麦克风已开',48,617)]

class Calls(unittest.TestCase):
    def test_small_banner_is_reported_but_unconnected(self):
        self.assertTrue(calls.invited(banner,B,'视频'))
        self.assertEqual(calls.describe(banner,B)['answer'],1)
        self.assertFalse(calls.connected(A,outgoing,B,banner))
    def test_cancel_and_media_still_ringing(self):
        self.assertFalse(calls.connected(A,outgoing,B,answered))
        self.assertFalse(calls.connected(A,answered,B,banner))
        self.assertFalse(calls.connected(A,answered,B,[]))
    def test_only_both_active(self):
        self.assertTrue(calls.connected(A,answered,B,answered))
        self.assertFalse(calls.connected(A,answered,B,[node('13:22',133,442)]))
    def test_call_specific_cancel(self):
        a=SimpleNamespace(w=A.w,h=A.h,peer=A.peer,find=Mock(return_value=[]),click=Mock())
        self.assertFalse(calls.cancel_waiting(a,[outgoing[-1]]))
        self.assertFalse(calls.cancel_waiting(a,outgoing+[answered[1]]))
        self.assertFalse(calls.cancel_waiting(a,answered))
        self.assertTrue(calls.cancel_waiting(a,outgoing))
        a.click.assert_called_once_with(outgoing[-1][1])
    def test_uncertain_dial_response_never_replays_and_runs_cleanup(self):
        a,b=Mock(),Mock()
        a.click.side_effect=RuntimeError('connection reset')
        b.find.return_value=[{}]
        folder=MagicMock()
        (folder/'flag').exists.side_effect=[True,False]
        with patch.object(calls,'P',folder),patch.object(calls,'mark') as mark,patch.object(calls,'call_anchor'),patch.object(calls,'sheet',return_value='target'),patch.object(calls,'stop_call',return_value='cancelled') as cleanup:
            with self.assertRaisesRegex(RuntimeError,'connection reset'):
                calls.run('voice',menu_open=True,phones=(a,b))
        mark.assert_called_once_with('voice')
        a.click.assert_called_once_with('target')
        cleanup.assert_called_once_with(a,b,[],allow_cancel=True)
    def test_cancel_blocked_by_alert(self):
        a=SimpleNamespace(w=A.w,h=A.h,peer=A.peer,find=Mock(return_value=[1]),click=Mock())
        self.assertFalse(calls.cancel_waiting(a,outgoing))
        a.click.assert_not_called()
    def test_no_answer_on_both(self):
        a=call_result.parse_receipt('视频通话 对方无应答','video')
        b=call_result.parse_receipt('视频通话 未应答','video')
        self.assertEqual(call_result.verdict(a,b,'A',15.0),'not-connected')
    def test_wrong_kind_unknown(self):
        self.assertEqual(call_result.parse_receipt('语音通话 通话时长 00:15','video'),('unknown',None))
        self.assertEqual(call_result.parse_receipt('视频通话 13:22','video'),('unknown',None))
    def test_hangup_needs_local_proof(self):
        ok=call_result.parse_receipt('视频通话 通话时长 00:15','video')
        self.assertEqual(ok,('connected',15))
        self.assertEqual(call_result.verdict(ok,ok,'B',15.2),'hangup-unverified')
        self.assertEqual(call_result.verdict(ok,ok,None,None),'hangup-unverified')
        self.assertEqual(call_result.verdict(ok,ok,'A',14.99),'timing-outside-target')
        self.assertEqual(call_result.verdict(ok,ok,'A',15.2),'passed')
        self.assertEqual(call_result.verdict(ok,('missing',None),'A',15.1),'unconfirmed')
        self.assertEqual(call_result.verdict(ok,('connected',19),'A',15.1),'duration-mismatch')
        self.assertEqual(call_result.verdict(ok,ok,'A',17.2),'passed')

    def test_report_46_and_timing_boundaries(self):
        def record(seconds):return 'connected',seconds
        for first,second,elapsed,expected in (
                (17,17,17.58,'passed'),(17,18,18,'passed'),(16,16,15.68,'passed'),
                (14,15,15,'timing-outside-target'),(18,19,18,'timing-outside-target'),
                (18,18,18.01,'timing-outside-target'),(16,18,17,'duration-mismatch')):
            pair=record(first),record(second)
            self.assertEqual(call_result.verdict(*pair,'A',elapsed),expected)
            self.assertEqual(call_result.matching_receipts(*pair),expected=='passed' or elapsed>18)

    def test_diagnostic_needs_exactly_one_new_row_after_the_old_call(self):
        p=Mock()
        def row(y,seconds=17):
            return dict(rect=dict(y=y,height=42),label='视频通话 通话时长 00:%02d'%seconds)
        with patch.object(call_result,'call_anchor',return_value=row(100)):
            for rows,expected in (([],('missing',None)),([row(200)],('missing',None)),
                ([row(200),row(201)],('ambiguous',None)),([row(200,16),row(300)],('ambiguous',None)),
                ([row(200),row(300),row(400)],('ambiguous',None)),([row(300),row(200)],('connected',17)),
                ([row(300,15),row(200)],('connected',15))):
                p.find.return_value=rows
                self.assertEqual(call_result.read_receipt(p,'video',('connected',17)),expected)
            self.assertEqual(call_result.read_receipt(p,'video'),('ambiguous',None))
    def test_only_missing_records_are_polled_again(self):
        ok=('connected',15)
        with patch.object(call_result,'read_receipt',side_effect=[ok,('missing',None),ok]) as read,patch.object(call_result.time,'sleep'):
            self.assertEqual(call_result.report(A,B,'video','A',15.1),'passed')
            self.assertEqual([item.args[0] for item in read.call_args_list],[A,B,B])
        with patch.object(call_result,'read_receipt',side_effect=[ok,('ambiguous',None)]):
            self.assertEqual(call_result.report(A,B,'video','A',15.1),'unconfirmed')

    def test_expand_verified_small_invite(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        expanded=[caption('Lab_A',151,169),caption('邀请你进行视频通话',124,213),
                  node('拒绝',66,628),node('接听',283,628)]
        with patch.object(calls,'read_both',side_effect=[[outgoing,banner],[outgoing,expanded]]),patch.object(calls,'read',return_value=expanded),patch.object(calls.time,'sleep'):
            self.assertIs(calls.verified_answer(A,target,'视频'),expanded[-1][1])
        target.click.assert_called_once_with(banner[1][1])
    def test_no_banner_action_if_sender_idle(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        with patch.object(calls,'read_both',return_value=[[],banner]):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_not_called()
    def test_compact_answer_waits_for_a_clear_stable_pair(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        visual=Mock(side_effect=[False,True,True])
        with patch.object(calls,'read_both',return_value=[outgoing,banner]),patch.object(calls.time,'sleep'):
            self.assertIs(calls.verified_answer(A,target,'视频',visual),banner[-1][1])
        self.assertEqual(visual.call_count,3)
        target.click.assert_not_called()
    def test_compact_answer_drops_stale_caller_before_expansion(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),find=Mock(return_value=[]))
        for new in ([outgoing,banner[1:]],[outgoing+banner,banner],[answered,banner]):
            with patch.object(calls,'read_both',side_effect=[[outgoing,banner],new]),patch.object(calls.time,'sleep'):
                self.assertIsNone(calls.verified_answer(A,target,'视频',lambda *args:False))
        target.click.assert_not_called()
    def test_revalidate_identity_after_expanding(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        with patch.object(calls,'read_both',return_value=[outgoing,banner]),patch.object(calls,'read',return_value=banner[1:]),patch.object(calls.time,'sleep'):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_called_once_with(banner[1][1])
    def test_permission_dialog_blocks_taps(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[1]))
        with patch.object(calls,'read_both',return_value=[outgoing,banner]):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_not_called()
    def test_occluded_compact_answer_is_never_clicked(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        with patch.object(calls,'read_both',return_value=[outgoing,banner]),patch.object(calls,'read',return_value=banner),patch.object(calls.time,'sleep'):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_called_once_with(banner[1][1])
    def test_not_hittable_does_not_click(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=False),find=Mock(return_value=[]))
        with patch.object(calls,'read_both',return_value=[outgoing,banner]):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_not_called()
    def test_window_collapses_before_answer(self):
        target=SimpleNamespace(w=B.w,h=B.h,peer=B.peer,click=Mock(),hittable=Mock(return_value=True),find=Mock(return_value=[]))
        expanded=[caption('Lab_A',151,169),caption('邀请你进行视频通话',124,213),
                  node('拒绝',66,628),node('接听',283,628)]
        with patch.object(calls,'read_both',side_effect=[[outgoing,expanded],[outgoing,banner]]):
            self.assertIsNone(calls.verified_answer(A,target,'视频'))
        target.click.assert_not_called()

class TimedEnd(unittest.TestCase):
    def phone(self):
        return SimpleNamespace(role='A',w=A.w,h=A.h,peer=A.peer,click=Mock(),
            find=Mock(side_effect=lambda q: [answered[1][1]] if "BEGINSWITH '挂断'" in q else []),
            guard=Mock(),req=Mock(),hittable=Mock(return_value=True))

    def test_video_confirmation_latency_does_not_move_hangup_deadline(self):
        # Report 43. The full read has no timer and took 5.06 seconds.
        p=self.phone()
        now=[100.]
        def wait(t):
            now[0]+=t
        def sample(_):
            wait(5.06)
            return answered[1:]
        def query(q):
            if ' OR (type ==' in q:
                self.assertNotIn(p.peer,q)
                wait(.42)
            return [answered[1][1]] if "BEGINSWITH '挂断'" in q else []
        p.find.side_effect=query
        with patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                patch.object(calls.time,'sleep',side_effect=wait), \
                patch.object(calls,'observe',side_effect=sample):
            started=calls.sender_connection(p,'video',100.)
            self.assertAlmostEqual(started,100.42)
            p.click.assert_not_called()
            who,elapsed=calls.hangup_at_deadline(p,B,started,[],kind='video')
        self.assertEqual(who,'A')
        self.assertAlmostEqual(elapsed,15.)
        self.assertAlmostEqual(now[0],115.42)
        p.click.assert_called_once()

    def test_video_probe_cannot_confirm_a_call_or_survive_ringing(self):
        p=self.phone()
        chat=[caption(p.peer,150,76),node('表情',275,720)]
        with patch.object(calls,'observe',return_value=chat):
            self.assertIsNone(calls.sender_connection(p,'video',calls.time.monotonic()))
        for first in (outgoing, banner):
            now=[100.]
            def sample(_):
                now[0]+=1
                return first if now[0]==101. else answered[1:]
            with patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                    patch.object(calls.time,'sleep'),patch.object(calls,'observe',side_effect=sample):
                self.assertGreaterEqual(calls.sender_connection(p,'video',100.),101.)
        p.click.assert_not_called()

    def test_video_probe_rejects_alert_duplicate_and_lost_read(self):
        p=self.phone()
        end=answered[1][1]
        alert={'type':'XCUIElementTypeAlert'}
        for hits in ([alert],[end,alert],[end,end]):
            p.find=Mock(return_value=hits)
            self.assertIsNone(calls.video_end_seen(p))
        p.find=Mock(side_effect=RuntimeError('A driver unavailable'))
        self.assertIsNone(calls.video_end_seen(p))
        p.click.assert_not_called()

    def test_video_moved_control_discards_early_time(self):
        p=self.phone()
        p.find=Mock(return_value=[node('挂断',100,630)[1]])
        now=[100.]
        def sample(_):
            now[0]+=2
            return answered[1:]
        with patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                patch.object(calls,'observe',side_effect=sample):
            self.assertGreater(calls.sender_connection(p,'video',100.),100.)
        p.click.assert_not_called()

    def test_clocks_and_overlay(self):
        self.assertIsNone(calls.seconds([caption('00:73',70,70)]))
        self.assertIsNone(calls.seconds([caption('00:01',70,70),caption('00:05',70,90)]))
        shifted=[caption('00:08',174,155)]+answered[1:]
        self.assertFalse(calls.connected(A,answered,B,shifted))
        overlap=[caption('Lab_A',151,169),caption('邀请你进行视频通话',124,213),
                 node('拒绝',262,628),node('接听',283,628)]
        self.assertIsNone(calls.invitation(overlap,B,'视频'))

    def test_hangup_blockers(self):
        p=self.phone()
        p.find.side_effect=None
        p.find.return_value=[{}]
        self.assertIsNone(calls.hangup_target(p,answered))
        p.find.return_value=[]
        p.hittable.return_value=False
        self.assertIsNone(calls.hangup_target(p,answered))
        p.hittable.return_value=True
        self.assertIsNone(calls.hangup_target(p,answered+banner))
        self.assertIsNone(calls.hangup_target(p,answered+[answered[1]]))
        p.click.assert_not_called()

    def test_deadline_refresh(self):
        p=self.phone()
        newnode=node('挂断',166,730,60)
        fresh=[newnode,answered[2]]
        p.find.side_effect=lambda q: [newnode[1]] if "BEGINSWITH '挂断'" in q else []
        attempt=[]
        now=[100.0]
        def wait(t):now[0]+=t
        with patch.object(calls.time,'sleep',side_effect=wait),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]),patch.object(calls,'read_both',return_value=[answered,answered]),patch.object(calls,'read',return_value=fresh):
            self.assertEqual(calls.hangup_at_deadline(p,B,100.,attempt),('A',15.0))
        self.assertEqual(attempt,['A'])
        p.click.assert_called_once_with(newnode[1])

    def test_no_stale_button_if_call_ends_in_last_second(self):
        p=self.phone()
        now=[100.]
        def wait(t):now[0]+=t
        p.hittable.side_effect=lambda _: now[0]<114
        def state(_):
            if now[0]<114:return answered
            return [caption(A.peer,150,76),node('表情',275,720)]
        with patch.object(calls.time,'sleep',side_effect=wait),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]),patch.object(calls,'read',side_effect=state):
            self.assertEqual(calls.hangup_at_deadline(p,B,100.,[]),(None,None))
        p.click.assert_not_called()

    def test_slow_video_toolbar_is_prepared_while_timer_runs(self):
        a=self.phone()
        now=[100.0]
        def wait(t):now[0]+=t
        def sample(_):
            wait(1.45)
            return []
        def wake(*_):
            wait(2.4)
            return answered
        def lookup(pred):
            wait(.42)
            return [] if 'Alert' in pred else [answered[1][1]]
        a.find.side_effect=lookup
        def click(_):
            self.assertAlmostEqual(now[0],115.0)
            wait(.38)
        a.click.side_effect=click
        with patch.object(calls.time,'sleep',side_effect=wait),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                patch.object(calls,'observe',side_effect=sample),patch.object(calls,'wake_video',side_effect=wake) as reveal:
            who,elapsed=calls.hangup_at_deadline(a,B,100.,[],kind='video')
        self.assertEqual(who,'A')
        self.assertAlmostEqual(elapsed,15.38)
        reveal.assert_called_once_with(a,[])
        a.click.assert_called_once()

    def test_report46_retry_does_not_delay_revealing_toolbar(self):
        p=self.phone()
        now=[100.]
        def advance(seconds):now[0]+=seconds
        def sample(_):
            advance(3.25)
            return []
        def reveal(*_):
            self.assertAlmostEqual(now[0],109.2)
            advance(3.84)
            return answered
        def query(q):
            advance(.22)
            return [] if 'Alert' in q else [answered[1][1]]
        def click(_):
            self.assertAlmostEqual(now[0],115.)
            advance(.61)
        p.find.side_effect=query
        p.click.side_effect=click
        with patch.object(calls.time,'sleep',side_effect=advance),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                patch.object(calls,'observe',side_effect=sample),patch.object(calls,'wake_video',side_effect=reveal):
            who,elapsed=calls.hangup_at_deadline(p,B,100.,[],kind='video')
        self.assertEqual(who,'A')
        self.assertAlmostEqual(elapsed,15.61)
        p.click.assert_called_once()

    def test_video_controls_disappear_between_9_and_13_seconds(self):
        p=self.phone()
        now=[100.]
        woke=[]
        def wait(t):now[0]+=t
        def controls(q):
            wait(.26)
            if "BEGINSWITH '挂断'" in q:
                return [answered[1][1]] if now[0]<110 or woke else []
            if 'Alert' in q:return []
            return [dict(rect=dict(x=286,y=114,width=99,height=213))]
        def tap(route,payload):
            self.assertEqual(route,'/wda/tap')
            self.assertTrue(110<=now[0]<113)
            woke.append(now[0])
            wait(.59)
        p.find.side_effect=controls
        p.req.side_effect=tap
        with patch.object(calls.time,'sleep',side_effect=wait),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]), \
                patch.object(calls,'observe',return_value=answered):
            who,elapsed=calls.hangup_at_deadline(p,B,100.,[],kind='video')
        self.assertEqual(who,'A')
        self.assertAlmostEqual(elapsed,15.)
        p.req.assert_called_once()
        p.click.assert_called_once()

    def test_watch_does_not_wake_over_an_alert(self):
        p=self.phone()
        p.find.side_effect=lambda q:[{'type':'XCUIElementTypeAlert'}]
        with patch.object(calls.time,'sleep'),patch.object(calls.time,'monotonic',return_value=109):
            self.assertFalse(calls.watch_video_end(p,answered,115.))
        p.req.assert_not_called()
        p.click.assert_not_called()

    def test_moved_button_or_new_popup_cannot_be_used(self):
        for rows,alert in [([node('挂断',184,725)[1]],[]),([answered[1][1]],[{}]),([],[])]:
            p=self.phone()
            p.find.side_effect=lambda q:alert if 'Alert' in q else rows
            with patch.object(calls.time,'sleep'),patch.object(calls,'observe',return_value=answered):
                self.assertEqual(calls.hangup_at_deadline(p,B,0.,[]),(None,None))
            p.click.assert_not_called()

    def test_driver_latency_is_included_and_no_success_event_before_click(self):
        p=self.phone()
        now=[100.]
        def wait(t):now[0]+=t
        event=Mock()
        def click(_):
            event.assert_not_called()
            self.assertGreaterEqual(now[0],115.)
            wait(.5)
        p.click.side_effect=click
        with patch.object(calls.time,'sleep',side_effect=wait),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]),patch.object(calls,'read',return_value=answered):
            self.assertEqual(calls.hangup_at_deadline(p,B,100.,[],event),('A',15.5))
        event.assert_called_once_with('end',15.5)

    def test_short_budget_is_local_to_read_only_snapshot(self):
        p=object.__new__(calls.Phone)
        p.role='B'
        p.url='http://127.0.0.1'
        http=p.http=Mock()
        http.open.side_effect=TimeoutError()
        with self.assertRaisesRegex(RuntimeError,'driver unavailable'):
            calls.read(p)
        self.assertLessEqual(http.open.call_args.kwargs['timeout'],2.5)
        self.assertIs(p.http,http)

    def test_no_blind_wake(self):
        p=self.phone()
        with patch.object(calls.time,'sleep'),patch.object(calls,'read_both',return_value=[[],[]]),patch.object(calls,'read',return_value=[]):
            self.assertEqual(calls.hangup_at_deadline(p,B,0.,[]),(None,None))
        p.click.assert_not_called()
        p.req.assert_not_called()

    def test_no_duplicate_end_after_reset(self):
        p=self.phone()
        p.click.side_effect=RuntimeError('connection reset')
        attempts=[]
        with patch.object(calls.time,'sleep'),patch.object(calls,'read_both',return_value=[answered,answered]),patch.object(calls,'read',return_value=answered):
            with self.assertRaises(RuntimeError):calls.hangup_at_deadline(p,B,0.,attempts)
            self.assertIsNone(calls.stop_call(p,B,attempts))
        p.click.assert_called_once()

class RealDeviceLayout(unittest.TestCase):
    def phone(self,p=A):
        def find(q):
            if "BEGINSWITH '挂断'" in q:return [answered[1][1]]
            return [] if 'Alert' in q else [{'rect':dict(x=286,y=114,width=99,height=213)}]
        return SimpleNamespace(role='A',w=p.w,h=p.h,peer=p.peer,find=find,click=Mock(),req=Mock(),guard=Mock(),hittable=Mock(return_value=True))
    def test_only_exact_miniview(self):
        a=self.phone()
        self.assertTrue(calls.tile_visible(a,[]))
        self.assertFalse(calls.tile_visible(a,banner))
        a.find=Mock(return_value=[])
        self.assertFalse(calls.tile_visible(a,[]))
        a.find=Mock(return_value=[{}])
        self.assertFalse(calls.tile_visible(a,[]))
    def test_camera_switch_then_both_minimized(self):
        a,b=self.phone(),self.phone(B)
        with patch.object(calls,'read_both',side_effect=[RuntimeError('B driver unavailable'),[[],[]]]),patch.object(calls,'read',return_value=answered),patch.object(calls.time,'sleep'):
            self.assertIsNotNone(calls.recover_connection(a,b,'video',calls.time.monotonic()))
        for p in (a,b):
            p.req.assert_called_once()
            p.click.assert_not_called()
    def test_video_controls_disappear_independently(self):
        for side in (0,1):
            with self.subTest(side=side):
                phones=[self.phone(),self.phone(B)]
                snapshots=[answered,answered]
                snapshots[side]=[]
                with patch.object(calls,'read_both',return_value=snapshots),patch.object(calls,'read',return_value=answered),patch.object(calls.time,'sleep'):
                    self.assertIsNotNone(calls.recover_connection(*phones,'video',calls.time.monotonic()))
                phones[side].req.assert_called_once()
                phones[1-side].req.assert_not_called()
    def test_hidden_side_never_woken_during_invitation_or_chat(self):
        a,b=self.phone(),self.phone(B)
        for rows in (banner,[caption(B.peer,150,76),node('表情',275,720)]):
            with patch.object(calls,'read_both',return_value=[[],rows]),patch.object(calls.time,'sleep'):
                self.assertIsNone(calls.recover_connection(a,b,'video',calls.time.monotonic()))
        a.req.assert_not_called()
        b.req.assert_not_called()
    def test_pending_usb_read_does_not_count_as_connected_time(self):
        now=[100.]
        def snapshot(*_):
            now[0]+=1.5
            return [answered[1:],answered[1:]]
        with patch.object(calls,'read_both',side_effect=snapshot),patch.object(calls.time,'monotonic',side_effect=lambda:now[0]):
            self.assertEqual(calls.recover_connection(A,B,'video',100.),101.5)
    def test_a_ends_despite_b_disconnect(self):
        a=self.phone()
        with patch.object(calls,'read',side_effect=[[],answered,answered]),patch.object(calls.time,'sleep'),patch.object(calls,'read_both',side_effect=AssertionError):
            role,_=calls.hangup_at_deadline(a,B,0,[],kind='video')
        self.assertEqual(role,'A')
        a.click.assert_called_once()
        a.req.assert_called_once()
