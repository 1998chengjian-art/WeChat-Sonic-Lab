"""Mac confirmation for the native Sonic 04 suite. No start endpoint or browser hooks."""
import json
import subprocess
import tempfile
from pathlib import Path

from lab import B, P, R, db
from message_debug import bindings
from paired_check import confirm_agent
import paired_live
from preview import demand, exact
from wda_session import bound


def catalog():
    from sonic_catalog import verify
    return verify(4)


def current():
    confirm_agent()
    catalog()
    row = db("select id,project_id,suite_id,suite_name,strike from results where status=0")
    rid, sep, fields = row.partition('\t')
    demand(rid.isdecimal() and sep and fields == '1\t4\t'+paired_live.TITLE+'\tlabdemo',
           'Run 04 manually from the local Sonic suite list, outside debug mode')
    demand(db("select status from devices where agent_id=1 and lower(replace(ud_id,'-',''))='"
              +bound('A')+"'") == 'TESTING', 'A is not running a suite')
    demand(not any((P/name).exists() for name in ('paired-once','messages-once','m01-active')),
           'Another operator is active')
    names = [(P/file).read_text().strip() for file in ('preview-contact','peer-b')]
    for name in names:
        exact(name)
    return rid, bindings(), *names


DIALOG = """
on run argv
    set msg to item 1 of argv
    set response to display dialog msg with title "Sonic 04 · 双机实发实拨" buttons {"取消", "双方同意，仅本轮"} default button 1 cancel button 1 giving up after 60
    if gave up of response then return "stop"
    if button returned of response is "双方同意，仅本轮" then return "approved"
    return "stop"
end run
"""


def ask(rid, recipient, caller):
    message = (f'报告 #{rid}　请核对两台微信账号和联系人。\n\n'
               f'A（15 Pro） → {recipient}　B（12 Pro）只接 {caller}\n\n'
               '真实发送 1 条混合文字，语音、视频各拨 1 次。B 自动接听，A 在确认接通 15 秒后尝试挂断。'
               '不会重拨、转账或自动录制。请保持两台手机亮屏、微信在「我」页，移开悬浮球。'
               '如通话未结束请手动挂断。\n\n双方同意后再继续。60 秒未确认即取消。')
    result = subprocess.run(['/usr/bin/osascript','-e',DIALOG,message],
                            capture_output=True,text=True,timeout=67)
    return result.returncode == 0 and result.stdout.strip() == 'approved'


def execute(driver):
    snapshot = current()
    rid, bound_pair, recipient, caller = snapshot
    root = P/'manual-rounds'
    root.mkdir(mode=0o700,exist_ok=True)
    # A reset, timeout or repeated script step must not prompt again for this report.
    with (root/('native04-'+rid)).open('x') as out:
        out.write('claimed')
    print('04 waiting for confirmation on this Mac, report #'+rid,flush=True)
    demand(ask(rid,recipient,caller), '本轮已取消或超时，未发消息、未拨号。')
    demand(snapshot == current(), '04 report, device or contact changed')
    folder = Path(tempfile.mkdtemp(dir=root,prefix='pair-'))
    (folder/'report').write_text(rid)
    with paired_live.permit(folder, active=(rid,bound_pair)):
        return paired_live.run(driver)
