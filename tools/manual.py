"""Supervised local commands. Only an interactive operator can start a fresh outbound round."""
import os, sys, time, tempfile, fcntl
import roundtrip, calls
from preview import demand, idle, Phone, P
from pair import check

def run(live):
    idle()
    demand(all([check('A'),check('B')]),'请先让两台手机解锁并停在微信「我」，保持亮屏。')
    a=Phone('A',True)
    b=Phone('B',True)
    for p in (a,b):
        print('正在查找',p.role,'端的唯一测试联系人。',flush=True)
        p.enter()
        p.field()
        print(p.role,'已核对单聊和输入栏。',flush=True)
    if not live:
        a.panel()
        a.click(a.more())
        time.sleep(.65)
        a.chat()
        b.chat()
        print('双机定位预演通过。没有发消息或拨号。两台手机停留在对应单聊。')
        return
    demand(sys.stdin.isatty(),'须本人在终端里确认本轮')
    print('已定位 A 端联系人「'+a.peer+'」，B 端联系人「'+b.peer+'」。')
    print('本轮会真实发送一条文字，依次拨一次语音和视频。B 尝试自动接听，A 在确认接通 15 秒后挂断。')
    print('请先把两台手机的悬浮球拖到左侧中间，避开来电和挂断控件。')
    print('请确认双方同意、周围适合开启麦克风和摄像头。若未能挂断，请手动挂断。无付款。')
    begin=time.monotonic()
    if input('要开始新一轮，请输入「实测」回车，其他输入均取消。 ').strip()!='实测':
        print('已取消')
        return
    demand(time.monotonic()-begin<90,'确认超时，未发送')
    path=P/'manual-rounds'
    path.mkdir(mode=0o700,exist_ok=True)
    d=tempfile.mkdtemp(dir=path)
    roundtrip.P=calls.P=type(P)(d)
    roundtrip.prepare()
    roundtrip.send()
    calls.run('voice')
    calls.run('video')
    print('本轮完成，请复核两端通话记录。')

if __name__=='__main__':
    with (P/'duo.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(sys.argv[1:]==['--live'])
        except (RuntimeError,OSError) as exc:
            print('已停止，不会自动重试。',str(exc))
            print('如果手机仍在通话中，请立即手动挂断。')
            raise SystemExit(2)
