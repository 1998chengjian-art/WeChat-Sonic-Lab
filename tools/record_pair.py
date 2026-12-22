"""Record the native Sonic click, both real phones and the live report."""
import sys
import time

from preview import idle, demand
from studio import Studio
from authorize_messages import scope, single_device
from native_messages import review
from three_messages import at_me
import message_suite as ms


def chapter_index(entries):
    """Only per-run UI timestamps and frame counts. No chat text or device identifiers."""
    from suite_plan import FULL_ORDER
    from acceptance import NAMES
    names={**NAMES,'RUN':'Sonic 点击运行','REPORT':'查看报告'}
    demand(tuple(x[0] for x in entries)==('RUN',*FULL_ORDER,'REPORT'),
           '录制时未观察到全部 15 条用例标题，请核对原片。')
    lines=['原速时间（分:秒）\t编号\t内容\tA 新画面数\tB 新画面数']
    for (code,start,a,b),(_,end,na,nb) in zip(entries,entries[1:]):
        demand(end>start and na>a and nb>b,code+' 未确认两路画面都在更新，请核对原片。')
        lines.append(f'{int(start)//60:02}:{int(start)%60:02}\t{code}\t{names[code]}\t{na-a}\t{nb-b}')
    end=int(entries[-1][1])
    lines.append(f'{end//60:02}:{end%60:02}\tREPORT\t查看报告\t—\t—')
    return '\n'.join(lines)+'\n'


def check_streams(gaps):
    """Screen delivery is independent of the verdict in Sonic."""
    demand(isinstance(gaps,list) and len(gaps)==2,'缺少双机画面间隔记录，请人工复核原片。')
    for role,gap in zip('AB',gaps):
        demand(type(gap) is int and 0 <= gap <= 8000,
               f'{role} 机画面更新中断或间隔未知（{gap} ms）。原片已保存，请检查该路投屏。')


def capture(number, pair, options, *, visible=True):
    """The operator or the caller has confirmed one specific round and its scope."""
    demand(number in (2,4,5),'Only verified message and call suites.')
    idle()
    demand(pair==scope(),'设备或联系人变化。')
    single_device(number)
    ms.preflight(options,number)
    demand(all(ms.dual('A','B',at_me)),'两台都需要从微信「我」开始。')
    with Studio(number,True,visible,full_view=True).open() as view:
        demand(view.page.evaluate('window.rawUSB===true && ticks.A>3 && ticks.B>3'),
               '未确认双机实时画面。')
        frames=view.page.evaluate('[ticks.A,ticks.B]')
        view.page.wait_for_function('f=>ticks.A>f[0] && ticks.B>f[1]',arg=frames,timeout=5000)
        with ms.permit(options,number) as folder:
            if number in (4,5):
                ms.once(folder/'confirmed-recording')
            view.folder=folder
            view.pair=pair
            demand(scope()==pair,'核对本轮设备与联系人。')
            passed=view.run()
            if number==5:
                gaps=view.page.evaluate('window.feedGaps()')
                print('两机最长画面更新间隔 ms',gaps,flush=True)
            print('报告',view.rid,'双机画面帧数',view.page.evaluate('[ticks.A,ticks.B]'),flush=True)
    if passed and number==5:
        from fit_video import binaries, export, inspect
        from join_recordings import native_format
        index=chapter_index(view.chapters)
        # Preserve validated timestamps even if the local encoder is interrupted.
        view.recording_path.with_suffix('.tsv').write_text(index,encoding='utf-8-sig')
        check_streams(gaps)
        print('已保存无声原片。正在导出同一报告的原速完整版。',flush=True)
        try:
            with binaries() as (fm,probe):
                native_format(probe,view.recording_path)
                demand(float(inspect(probe,view.recording_path))>view.chapters[-1][1],
                       '视频结束时间早于报告，请检查原片。')
                movie=export(view.recording_path,fm,probe,full_length=True)
                movie.with_suffix('.tsv').write_text(index,encoding='utf-8-sig')
        except Exception as exc:
            raise RuntimeError(f'原片已保存，请只重试导出，勿重跑套件。{view.recording_path}') from exc
    return passed


if __name__=='__main__':
    demand(sys.stdin.isatty(),'Operator confirmation is required')
    argument=sys.argv[1:] or ['04']
    demand(argument in (['02'],['04'],['05']),'仅支持 02、04 或 05。')
    number=int(argument[0])
    print('将录制原生 Sonic 和两台 iPhone 全部画面，存到本机，无声。双方请先确认，隐藏无关通知。')
    print('02 含相机及录音，04 含文字、图片及两通电话。05 为 12 类消息、两通电话和双机复核，无付款。两台停在微信「我」，镜头对准测试画面。')
    start=time.monotonic()
    if input('双方同意录制本轮，请输入「录制一轮」回车，其他输入均取消。')!='录制一轮' or time.monotonic()-start>90:
        raise SystemExit('已取消')
    binding,_options=review(number)
    if not capture(number,(binding,*scope()[1:]),_options):
        raise SystemExit('请核对记录，如仍在通话请本人挂断。未自动重试。')
