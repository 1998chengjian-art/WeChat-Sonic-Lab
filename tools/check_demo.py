"""Check the local export, native UI and fixture files without issuing a Run or touching iOS."""
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from native_window import ORIGIN, login, target, sync_playwright
from lab import db
from sonic_catalog import verify
from suite_plan import ordered_cases
from prepare_assets import validate_assets
from sticker_fixtures import validate as validate_stickers
from three_messages import settings
from catalog import render

ROOT = Path(__file__).resolve().parents[1]


def allowed(url, method):
    part = urlsplit(url)
    return (method == 'GET' and part.scheme + '://' + part.netloc == ORIGIN
            and 'runsuite' not in url.lower() and '%' not in part.path
            and '..' not in part.path and '\\' not in part.path)


def check_page(page, groups, titles):
    # Public steps are read-only popovers. Never click a Run control.
    home = ORIGIN + '/Home/1/'
    for name in groups:
        page.goto(home + 'PublicStep', wait_until='domcontentloaded')
        row = page.locator('tr').filter(has_text=name).first
        row.get_by_role('button', name='查看步骤').first.click()
        panel = page.locator('.public-step-popover:visible').first
        panel.get_by_text('解锁屏幕').first.wait_for()
        panel.get_by_text('打开应用').first.wait_for()
        text = panel.inner_text()
        if text.index('解锁屏幕') > text.index('打开应用'):
            raise RuntimeError('请核对公共步骤的解锁顺序。')
    page.goto(home + 'TestSuites', wait_until='domcontentloaded')
    page.get_by_text('添加测试套件').first.wait_for()
    for title in titles:
        keys = page.locator('tr').filter(has_text=title).get_by_role('button', name='运行', exact=True)
        # Element UI duplicates the action column on small screens.
        keys.last.wait_for()
        visible = [button for button in keys.all() if button.is_visible()]
        if len(visible) != 1 or not visible[0].is_enabled():
            raise RuntimeError(title[:2] + ' 运行按钮不唯一或不可用。')
        visible[0].click(trial=True)


def main():
    cfg = json.loads((ROOT/'cases/sonic.json').read_text())
    if (ROOT/'docs/三语用例步骤.md').read_text() != render(cfg):
        raise RuntimeError('三语步骤表与导出文件不一致。')
    validate_assets()
    validate_stickers()
    print('Mac 上 5 份素材及三语步骤表已验证。', flush=True)
    if target() != '1' or db('select count(*) from users') == '0':
        raise RuntimeError('请先完成专用 Sonic 的本机安装。')
    before = db('select count(*),coalesce(max(id),0) from results')
    installed = db("select id from test_suites where project_id=1 order by id").splitlines()
    if installed not in (['5'],['1','2','3','4','5']):
        raise RuntimeError('套件列表与完整安装或仅保留 05 的演示配置不符。')
    titles = []
    for number, suite in enumerate(cfg['suites'], 1):
        if str(number) not in installed:
            continue
        verify(number)
        cases = ordered_cases(cfg, suite)
        label = suite['name'].split(' | ')[0]
        print(f"{label}  {len(cases)} 条  顺序、元素、参数和步骤一致", flush=True)
        titles.append(suite['name'])
    settings()
    print('本机测试名片配置与接收人匹配。未查询手机。', flush=True)
    groups = [name for name in cfg['public'] if name.startswith(('S ·', 'M ·'))]
    if len(groups) != 2:
        raise RuntimeError('缺少启动公共步骤。')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            context = browser.new_context(storage_state=login(), locale='zh-CN', service_workers='block')
            context.route('**/*', lambda route: route.continue_() if
                          allowed(route.request.url, route.request.method) else route.abort())
            page = context.new_page()
            page.set_default_timeout(10000)
            for width in (800, 1440):
                page.set_viewport_size({'width': width, 'height': 960})
                check_page(page, groups, titles)
                print(f'原生页面 {width}px  解锁顺序和 {len(titles)} 个运行按钮可用。', flush=True)
        finally:
            browser.close()
    if before != db('select count(*),coalesce(max(id),0) from results'):
        raise RuntimeError('自检期间报告变化，请先查看 Sonic。')
    print('本机检查通过，没有运行套件。双机结果以真实报告为准。')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('自检未完成。请检查本机 Sonic 是否已启动、用例是否已导入、名片是否已配置。')
        print(str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
        sys.exit(1)
