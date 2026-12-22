"""Store the exact approved M10 fixture outside the submission. Never contact anyone."""
import json
import os
import sys
import tempfile

import message_suite as ms
from authorize_messages import scope
from preview import demand, idle, exact


def save(path, data):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8',
                                     delete=False) as fh:
        json.dump(data,fh,ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(fh.name,path)


def configure(pair, alias, title, *, landmark=None):
    idle()
    demand(pair==scope(),'手机或联系人已变化。')
    demand(alias and alias.strip()==alias and title and title.strip()==title,'请核对备注与昵称。')
    exact(alias)
    exact(title)
    demand(alias!=pair[1],'当前微信名片搜索未找到收件人本人，请选择已获同意的专用名片。')
    local=ms.P/'demo-media.json'
    demand(not local.is_symlink(),'配置路径异常。')
    if local.is_file():
        raw=json.loads(local.read_text())
    else:
        from sticker_fixtures import LABELS
        raw=dict(sticker_label=LABELS['sticker'],gif_label=LABELS['gif'],public_location=landmark)
    raw.update(test_card=alias,card_title=title)
    opts=ms.check_config(raw)
    demand(pair==scope() and not ms.ACTIVE.exists(),'存在其他任务或绑定变化。')
    save(ms.P/'approved-card.json',dict(alias=alias,title=title,recipient=pair[1]))
    ms.approved_card(opts,pair[1])
    save(local,opts)


if __name__=='__main__':
    demand(sys.stdin.isatty(),'请本人确认测试名片。')
    pair=scope()
    print('M10 只给微信单聊「'+pair[1]+'」发送名片。这里仅保存本机信息，不会发消息。')
    name=input('已同意分享名片的测试账号在 A 机上的准确备注　').strip()
    title=input('微信名片显示的昵称，相同可直接回车　').strip() or name
    landmark=None
    if not (ms.P/'demo-media.json').is_file():
        landmark=input('首次配置，请输入双方同意分享的公共地标全名　').strip()
    print('名片备注',name,'名片昵称',title,'唯一收件人',pair[1])
    demand(input('确认以上信息及名片授权，请输入「保存」　')=='保存','未保存')
    configure(pair,name,title,landmark=landmark)
    print('保存在 private 目录。运行前还会核对单聊和名片。')
