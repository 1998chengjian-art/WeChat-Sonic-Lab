"""One local confirmation for the next native Sonic 02 report. No launch API."""
import json
import signal
import subprocess
import sys
import time

import message_suite as suite
from preview import demand, exact


START_WINDOW = 120
FIELDS = (
    ('sticker_label', '专用贴纸的准确标签'),
    ('gif_label', '专用 GIF 的准确标签，须与贴纸不同'),
    ('public_location', '预先约定的公共地标全名，禁止当前位置或私人地址'),
    ('test_card', '已同意分享的专用测试名片备注'),
)


def scope():
    pair = suite.bindings()
    recipient, sender = [(suite.P / name).read_text().strip()
                         for name in ('preview-contact', 'peer-b')]
    exact(recipient)
    exact(sender)
    demand(pair == suite.bindings(), '设备或联系人变化，请重新核对。')
    return pair, recipient, sender


def read_options():
    local=suite.P/'demo-media.json'
    if local.is_file() and not local.is_symlink() and (suite.P/'approved-card.json').is_file():
        return suite.check_config(json.loads(local.read_text()))
    print('请先在微信备好以下四项。标签必须与手机上的名称完全一致。按回车留空即取消。')
    options = {}
    for key, label in FIELDS:
        value = input(label + '　')
        demand(value.strip(), '已取消，没有授权。')
        options[key] = value
    return suite.check_config(options)


def confirm(pair, options):
    _, recipient, sender = pair
    print(f'\nA（15 Pro）只发给「{recipient}」，B（12 Pro）只核对来自「{sender}」的消息。')
    print('确认两机都在微信「我」页并保持亮屏。以下 12 项将在微信真实发送，每项最多一次。')
    print('、'.join(suite.LABELS))
    print('文字含英语、阿拉伯语、表情和编号。相册使用测试色卡和 3 秒视频，文档为 wx-lab.txt。')
    for key, label in FIELDS:
        print(f'  {label}　{options[key]}')
    if 'card_title' in options:print('  名片显示名　'+options['card_title'])
    print('会拍摄并发送相机画面、录制并发送周围声音。请对准测试素材，避免录到他人。')
    print('微信请求相机、麦克风权限时可自动允许，位置只允许一次。照片和通讯录请本人只选测试项。')
    print('仅发送上面指定的公共地点和测试名片。不拨号、不转账、不自动重发。')
    phrase = '确认发给' + recipient
    demand(input(f'双方同意后输入「{phrase}」回车，其他输入取消。　') == phrase,
           '已取消，没有授权。')


def single_device(number=2):
    demand(number in (2,4,5) and suite.db(f'select count(*) from test_suites_devices where test_suites_id={number}') == '1',
           '只允许 A 机作为套件的主执行设备。')


def current_report(before,number=2):
    # Include other suites and older running jobs so a concurrent run fails closed.
    rows = suite.db('select id,project_id,suite_id,suite_name,strike,send_msg_count,status,'
                    f'receive_msg_count from results where id>{before} or status=0 '
                    'order by id limit 2').splitlines()
    if not rows:
        return None
    demand(len(rows) == 1, '发现多个报告，已停止。')
    fields = rows[0].split('\t')
    from suite_plan import ORDER, full_title
    demand(number in ORDER,'未知实发套件。')
    title,size=full_title(number),len(ORDER[number])
    demand(len(fields) == 8 and fields[0].isdecimal() and int(fields[0]) > before
           and fields[1:6] == ['1', str(number), title, 'labdemo', str(size)],
           f'报告不匹配。仅接受 labdemo 手动运行的本项目 {number:02}。')
    return fields[0], fields[6], fields[7]


def watch(folder, pair, options):
    deadline = time.monotonic() + START_WINDOW
    ticket = json.loads(suite.ACTIVE.read_text())
    demand(ticket['folder'] == folder.name and ticket['peer'] == pair[0]
           and ticket['options'] == options and ticket['actions'] == list(suite.TYPES),
           '授权范围已变化。')
    before = int(suite.db('select coalesce(max(id),0) from results'))
    rid = None

    def validate():
        demand(not (folder / 'stopped').exists() and suite.bindings() == pair[0]
               and 0 < ticket['until'] - time.time() <= suite.WINDOW
               and json.loads(suite.ACTIVE.read_text()) == ticket,
               '本轮已停止、过期或绑定变化。')
        if rid is None:
            demand(time.monotonic() < deadline, '120 秒内未绑定新报告，本轮已失效。')
        else:
            demand((folder / 'report').read_text() == rid, '绑定的报告已变化。')

    print('\n请在 120 秒内进入 Sonic → 测试用例管理 → 测试套件，'
          '只点一次「02 · 微信消息」的「运行」。保持本窗口开启，按 Ctrl+C 撤销。', flush=True)
    while True:
        validate()
        report = current_report(before)
        validate()
        if rid is None:
            if report is None:
                time.sleep(min(.3, max(0, deadline - time.monotonic())))
                continue
            demand(report[1:] == ('0', '0'), '报告已结束或已有步骤完成，未授权。')
            # Recheck after the operator switches to Sonic. The Agent's gate waits
            # for this unique file and independently validates the active report.
            suite.check_catalog()
            single_device()
            demand(current_report(before) == report, '报告在绑定前变化。')
            validate()
            suite.once(folder / 'report', report[0])
            rid = report[0]
            print(f'已绑定报告 #{rid}。请在 Sonic 查看步骤，不要再次点运行。', flush=True)
        else:
            demand(report and report[0] == rid, '本轮报告丢失或已被替换。')
            if report[1] != '0':
                demand(report[1:] == ('1', '12') and
                       all((folder / f'{i}.ok').is_file() for i in range(12)),
                       f'报告 #{rid} 未通过或送达证据不全，请核对报告。')
                return rid
        time.sleep(.4)


def main():
    demand(sys.stdin.isatty(), '仅接受本机终端人工确认。')
    pair = scope()
    options = read_options()
    print('正在检查 Sonic 套件和 A 机的固定测试素材。此命令不会启动套件。', flush=True)
    suite.preflight(options)
    single_device()
    demand(scope() == pair, '设备或联系人已变化。')
    confirm(pair, options)
    demand(scope() == pair, '确认期间设备或联系人已变化。')
    with suite.permit(options) as folder:
        try:
            rid = watch(folder, pair, options)
        except BaseException:
            (folder / 'stopped').touch()
            raise
    print(f'报告 #{rid} 已结束，12 项均有双端送达记录。本轮授权已关闭。')


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == '__main__':
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGTSTP):
        signal.signal(sig, interrupt)
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit('\n已取消。若已启动，请核对两机和报告，已发出的内容不会被撤回。')
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError) as err:
        reason = str(err) if isinstance(err, RuntimeError) else '检查本机服务、两台设备和授权文件。'
        raise SystemExit('已停止。' + reason + ' 若已启动，请先核对报告和两机，勿重复运行。')
