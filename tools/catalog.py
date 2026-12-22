"""Generate a study sheet from the portable export, without contacting any device."""
import json
from pathlib import Path
from suite_plan import ordered_cases
C=Path(__file__).resolve().parents[1]
LABELS={
    'click':'点击控件 / Tap / اضغط',
    'isExistEle':'判断存在 / Check presence / تحقق من الوجود',
    'sendKeys':'输入内容 / Enter text / أدخل النص',
    'findElementInterval':'查找策略 / Find policy / سياسة البحث',
    'unLock':'解锁屏幕 / Unlock screen / فتح قفل الشاشة',
    'openApp':'打开应用 / Launch / افتح التطبيق',
    'pause':'等待 / Wait / انتظر',
    'publicStep':'公共步骤 / Shared steps / خطوات مشتركة',
    'runScript':'辅助脚本 / Script / برنامج مساعد',
}

def row(cfg,step):
    kind,content,text,*items=step
    meta=items.pop() if items and isinstance(items[-1],dict) else {}
    label=LABELS[kind]
    value=' '.join(cfg['elementNames'][key] for key in items)
    if kind=='isExistEle' and content=='false':
        label='判断不存在 / Check absence / تحقق من الغياب'
    if kind=='sendKeys':value+=' → '+chr(96)+content+chr(96)
    if kind=='findElementInterval':value=f'{content} × {text} ms'
    if kind=='openApp':value=chr(96)+text+chr(96)
    if kind=='unLock':value='A · iPhone 15 Pro'
    if kind=='pause':value=content+' ms'
    if kind=='publicStep':value=content
    if kind=='runScript':value=content.splitlines()[0].lstrip('# ')
    if meta.get('optional'):label+=' · 可选 / Optional / اختياري'
    return label,value

def render(cfg):
    lines=['# Sonic 用例步骤 / Sonic test steps / خطوات اختبار سونيك','',
           '在 Sonic 中打开用例的「步骤详情」。公共步骤右侧的「查看步骤」可展开复用的动作。01 只查设置，03 核对已有消息。02、04、05 经本机确认后会真实联系测试好友。05 在视频通话后以 P01 双机复核收尾。','',
           '双机演示共 15 条独立用例。05 从 M01 混合文字开始，01 单独留作原题备查。名称和说明按中文、英文、阿拉伯文排列，手机上的元素以中文版微信为准。','',
           '点击运行时，先检查所需手机。01 只检查 A，02～05 同时检查 A、B。已锁屏时每台尝试唤醒一次，若 iOS 要求验证请本人操作。公共步骤 S、M 的第一步是 Sonic 原生「解锁屏幕」，由执行端 A 运行。B 由本机在下发前单独核对。','']
    def table(steps):
        lines.extend(['| # | 操作 / Action / الإجراء | 控件或内容 / Target / الهدف |',
                      '| --- | --- | --- |'])
        for i,s in enumerate(steps,1):
            action,target=row(cfg,s)
            lines.append(f'| {i} | {action} | {target} |')
        lines.append('')
    for name,steps in cfg['public'].items():
        lines.extend(['## '+name,''])
        table(steps)
    for suite in cfg['suites'][1:]+cfg['suites'][:1]:
        lines.extend(['## '+suite['name'],''])
        if 'caseOrder' in suite:
            lines.extend(['以下按原生套件执行顺序排列。同一编号复用相同的用例。',''])
            for i,c in enumerate(ordered_cases(cfg,suite),1):
                lines.append(f"{i}. {c['name']}")
            lines.append('')
        for case in suite['cases']:
            lines.extend(['### '+case['name'],'',case['description'],''])
            table(case['steps'])
    return '\n'.join(lines)

if __name__=='__main__':
    data=json.loads((C/'cases/sonic.json').read_text())
    (C/'docs/三语用例步骤.md').write_text(render(data))
