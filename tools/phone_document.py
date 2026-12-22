"""Only the app-owned text fixture, inside iOS Files on the bound sender."""
import time
from paired_check import require_clear
from preview import demand
from sticker_match import screen

# Files runs in a separate view service. On this iOS build WDA exposes no
# children. Vision returns only exact allow-listed names and their centres.
WORDS = ('最近项目','最近使用','共享','浏览','搜索','位置','我的iPhone',
         '我的 iPhone','WX Lab Assets','WXLabAssets','打开')
FOLDER = ('WXLabAssets','WX Lab Assets')
LOCAL = ('我的iPhone','我的 iPhone')


def _one(items, names, area):
    x1, y1, x2, y2 = area
    matches = [(x,y) for t,x,y in items if t in names and x1<x<x2 and y1<y<y2]
    demand(len(matches)==1, '文件选择器没有唯一的目标，请检查本机测试素材。')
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


def _view(p):
    items = p.region(WORDS, (.01,.04,.98,.95))
    titles = {t for t,x,y in items if 76<x<298 and 80<y<134}
    demand(len(titles)==1, '无法确认文件选择器所在目录。')
    return titles.pop(), items


def _tap(p, read):
    first = read()
    require_clear(p)
    x,y = read()
    demand(max(abs(first[0]-x),abs(first[1]-y))<=2, '文件位置已变化。')
    p.req('/wda/tap',dict(x=x,y=y))
    time.sleep(1.05)


def _path_item(p, title):
    current, items = _view(p)
    demand(current==title and not any(t=='打开' for t,x,y in items),'文件选择器已变化或已有选中项。')
    if title in ('最近项目','最近使用'):
        return _one(items,('浏览',),(211,766,365,835))
    if title in ('浏览','位置'):
        return _one(items,LOCAL,(35,141,347,744))
    demand(title in LOCAL,'仅从我的 iPhone 打开文件。')
    return _one(items,FOLDER,(25,188,377,755))


def _file(p):
    title, items = _view(p)
    demand(title in FOLDER and not any(t=='打开' for t,x,y in items),
           '仅接受空选区的 WX Lab Assets。')
    # iOS hides the extension. Confirm the full filename and size again
    # inside WeChat before enabling any outgoing operation.
    names = ('wx-lab','wx-lab.txt')
    x,y = _one(p.region(names,(0,.264,.38,.16)),names,(42,287,117,342))
    return x,y-45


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
    seen=set()
    for _ in range(4):
        title, _items = _view(p)
        if title in FOLDER:
            break
        demand(title not in seen,'文件目录未变化，停止操作。')
        seen.add(title)
        _tap(p,lambda: _path_item(p,title))
    _tap(p,lambda: _file(p))
    _tap(p,lambda: _open(p))


def confirm(ui):
    from prepare_assets import ASSETS
    size = str((ASSETS/'wx-lab.txt').stat().st_size)+'B'
    ui.find(['手机文件'],extra='rect.y < 150')
    ui.find(['已选中1个文件'],extra='rect.y > 260 AND rect.y < 330')
    ui.find(['移除'],extra='rect.y > 330 AND rect.y < 426')
    items = ui.p.region(('wx-lab.txt',size,'已选中1个文件','发送','移除'),(.01,.29,.98,.30))
    _one(items,('wx-lab.txt',),(66,336,235,389))
    _one(items,(size,),(60,373,160,407))
    _one(items,('已选中1个文件',),(103,275,278,323))
    return ui.find(['发送'],extra='rect.y > 260 AND rect.y < 330 AND enabled == 1')
