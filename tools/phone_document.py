"""Only the app-owned text fixture, inside iOS Files on the bound sender."""
import time
from paired_check import require_clear
from prepare_assets import ASSETS
from preview import demand
from sticker_match import screen

# Files runs in a separate view service. On this iOS build WDA exposes no
# children. Vision returns only exact allow-listed names and their centres.
WORDS = ('最近项目','最近使用','共享','浏览','搜索','位置','我的iPhone',
         '我的 iPhone','WX Lab Assets','WXLabAssets','打开')
FOLDER = ('WXLabAssets','WX Lab Assets')
LOCAL = ('我的iPhone','我的 iPhone')
PATH = (('最近项目','最近使用'), ('浏览','位置'), LOCAL, FOLDER)
# Vision read "wX-lab" in report 55. Allow only the prefix case variants
# in Files, never a partial name or a change to the final WeChat check.
NAMES = tuple(prefix + suffix for prefix in ('wx','wX','Wx','WX')
              for suffix in ('-lab','-lab.txt'))


class _NotVisible(RuntimeError):
    """A missing navigation label can be read again before any tap."""


def _one(items, names, area):
    x1, y1, x2, y2 = area
    matches = [(x,y) for t,x,y in items if t in names and x1<x<x2 and y1<y<y2]
    if not matches:
        raise _NotVisible('文件选择器未找到指定目标。')
    demand(len(matches)==1, '文件选择器匹配到多个目标，停止操作。')
    return matches[0]


def phone_tab(p):
    """The Chat Files tab may contain thousands of files. Do not query
    its accessibility tree or its list. Only inspect the fixed header."""
    def header():
        items = p.region(['取消','聊天','收藏','选择文件','手机文件'], (0,.034,1,.194))
        _one(items,('选择文件',),(128,50,268,98))
        _one(items,('取消',),(6,50,77,98))
        _one(items,('聊天',),(5,100,67,147))
        return _one(items,('手机文件',),(202,100,337,147))
    demand(p.role=='A' and (p.w,p.h)==(393,852),'请检查发送端设备与屏幕方向。')
    time.sleep(.65)
    a = header()
    x,y = header()
    demand(abs(x-a[0])<3 and abs(y-a[1])<3,'文件页面被遮挡。')
    p.guard()
    p.req('/wda/tap',dict(x=x,y=y))
    time.sleep(1.05)


def _view(p, extra=()):
    items = p.region(WORDS + extra, (.01,.04,.98,.95))
    titles = {t for t,x,y in items if 76<x<298 and 80<y<134}
    demand(len(titles)==1, '无法确认文件选择器所在目录。')
    return titles.pop(), items


def _tap_stable(p, first, second):
    x,y = second
    demand(max(abs(first[0]-x),abs(first[1]-y))<=2, '文件位置已变化。')
    p.guard()
    p.req('/wda/tap',dict(x=x,y=y))
    time.sleep(1.05)


def _tap(p, read):
    first = read()
    require_clear(p)
    _tap_stable(p, first, read())


def _require_empty_selection(items):
    demand(not any(t=='打开' for t,x,y in items),'文件选择器已有选中项，停止。')


def _path_item(title, items):
    if title in ('最近项目','最近使用'):
        return _one(items,('浏览',),(211,766,365,835))
    if title in ('浏览','位置'):
        return _one(items,LOCAL,(35,141,347,744))
    demand(title in LOCAL,'仅从我的 iPhone 打开文件。')
    return _one(items,FOLDER,(25,188,377,755))


def _enter_folder(p):
    # Files may restore the last folder while the initial view is visible.
    # Discard stale coordinates on a transition. Never repeat a navigation tap.
    last_tapped = -1
    pending = None
    for _ in range(10):
        title, items = _view(p)
        _require_empty_selection(items)
        level = next((i for i,names in enumerate(PATH) if title in names), None)
        demand(level is not None and level >= last_tapped, '文件目录异常，停止操作。')
        if title in FOLDER:
            return
        if level == last_tapped:
            pending = None
            time.sleep(.25)
            continue
        try:
            target = _path_item(title,items)
        except _NotVisible:
            pending = None
            time.sleep(.25)
            continue
        if pending is None or pending[0] != title:
            pending = title,target
            require_clear(p)
            continue
        _tap_stable(p,pending[1],target)
        last_tapped, pending = level, None
    raise RuntimeError('文件目录迟迟未稳定，未重复点击。')


def _file(p):
    size = str((ASSETS/'wx-lab.txt').stat().st_size)
    sizes = (size+'字节',size+'B')
    for attempt in range(3):
        # Match the title, name and byte count on the very same frame.
        title, items = _view(p,NAMES + sizes)
        demand(title in FOLDER, '不在 WX Lab Assets 目录中。')
        _require_empty_selection(items)
        names = [(x,y) for t,x,y in items if t in NAMES]
        demand(len(names)<=1, '发现多个同名测试文件，未点选。')
        if names:
            x,y = names[0]
            demand(42<x<117 and 287<y<342, '测试文件位置不在已验证的图标区域。')
            marks = [(a,b) for t,a,b in items if t in sizes and abs(a-x)<20 and 24<b-y<51]
            demand(len(marks)<=1, '文件大小标记不唯一，未点选。')
            if marks:
                return x,y-45
        if attempt < 2:
            time.sleep(.25)
    raise RuntimeError('未识别到 wx-lab 测试文件名。' if not names else
                       f'未核实 wx-lab 同一格的 {size} 字节大小，未点选。')


def _open(p):
    title, items = _view(p)
    demand(title in FOLDER, '不在本机测试目录中。')
    x,y = _one(items,('打开',),(301,73,388,134))
    tile = screen(p).convert('RGB').crop((55,259,84,288))
    greens = sum(1 for r,g,b in tile.getdata() if r<90 and g>140 and b<155)
    demand(greens>110, '未确认测试文件右下角的选中标记。')
    return x,y


def select(p):
    demand(p.role=='A' and (p.w,p.h)==(393,852),'请检查发送端设备与屏幕方向。')
    time.sleep(.65)
    _enter_folder(p)
    _tap(p,lambda: _file(p))
    _tap(p,lambda: _open(p))


def confirm(ui):
    size = str((ASSETS/'wx-lab.txt').stat().st_size)+'B'
    ui.find(['手机文件'],extra='rect.y < 150')
    ui.find(['已选中1个文件'],extra='rect.y > 260 AND rect.y < 330')
    ui.find(['移除'],extra='rect.y > 330 AND rect.y < 426')
    items = ui.p.region(('wx-lab.txt',size,'已选中1个文件','发送','移除'),(.01,.29,.98,.30))
    _one(items,('wx-lab.txt',),(66,336,235,389))
    _one(items,(size,),(60,373,160,407))
    _one(items,('已选中1个文件',),(103,275,278,323))
    return ui.find(['发送'],extra='rect.y > 260 AND rect.y < 330 AND enabled == 1')
