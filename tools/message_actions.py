"""Chinese WeChat iOS composers for one authorized 02 step.

No standalone entrypoint. The caller owns consent, session binding, the durable
one-shot send marker and the two independent post-action assertions.
"""
import base64
import io
import json
from pathlib import Path
import re
import time
from xml.etree import ElementTree as ET

from paired_check import require_clear
from preview import demand, DriverUnavailable
from roundtrip import value, sendkey


ACTIONS = ('sticker', 'gif', 'photo', 'video', 'camera', 'voice', 'file',
           'location', 'card', 'reply', 'forward')
PANEL_TARGETS = {'photo':'相册', 'video':'相册', 'camera':'拍摄',
                 'file':'文件', 'location':'位置', 'card':'名片'}
LIBRARY = json.loads((Path(__file__).resolve().parents[1] / 'cases' /
                      'sonic.json').read_text())['elements']
BUTTON = ('Button',)
MENU = ('Button', 'MenuItem')
ITEM = ('Cell', 'StaticText', 'Button', 'Other')
SINGLE = ('发送', '发送(1)', '发送（1）', '发送 (1)')
UNSAFE = {'共享实时位置', '实时位置', '我的位置', '当前位置', '转账', '红包',
          '语音通话', '视频通话', '发送', '取消', '删除', '付款', '收款', '接听'}


def clear_margin(first, second, y):
    """Find a stationary empty patch on the left of an outgoing row."""
    from PIL import ImageStat
    demand(first.size==second.size==(393,852),'请检查发送机屏幕方向。')
    for x in (102,70,54,119):
        area=(x-25,y-17,x+26,y+18)
        def blank(frame):
            return all(231<=lo<=hi<=244 and hi-lo<=4 for lo,hi in
                       ImageStat.Stat(frame.crop(area)).extrema)
        if blank(first):
            demand(blank(second),'聊天画面变化，停止操作。')
            return x
    raise RuntimeError('聊天留白处有遮挡，停止操作。')


def _safe(text):
    demand(isinstance(text, str) and 0 < len(text) <= 144 and text.strip() == text
           and text.isprintable() and not set("'\\%").intersection(text),
           'Missing or unsafe fixture label')
    return text


def _pred(words, types, extra=''):
    # Visibility is expensive on a long chat. Filter by type and label first.
    parts = []
    if types:
        parts.append('(' + ' OR '.join("type == 'XCUIElementType%s'" % k for k in types) + ')')
    if words:
        parts.append('(' + ' OR '.join("(label == '%s' OR name == '%s')" %
                                       (_safe(w), w) for w in words) + ')')
    if extra:
        parts.append('(' + extra + ')')
    parts.append('visible == 1')
    return ' AND '.join(parts)


def _check_config(action, cfg):
    demand(action in ACTIONS, 'Unsupported composer')
    fields = {'sticker': 'sticker_label', 'gif': 'gif_label',
              'location': 'public_location', 'card': 'test_card'}
    if action in fields:
        word = _safe(cfg.get(fields[action]))
        demand(word not in UNSAFE, 'An exact, dedicated fixture is required')
        if action in ('sticker', 'gif'):
            demand(cfg.get('sticker_label') != cfg.get('gif_label'), 'Sticker and GIF must differ')
        if action == 'location':
            demand(len(word) >= 3 and not any(k in word for k in ('我的位置', '当前位置', '实时位置')),
                   'Only a named public landmark may be shared')
    if action in ('camera', 'voice'):
        flag = 'camera_ready' if action == 'camera' else 'microphone_ready'
        demand(cfg.get(flag) is True, 'Prepare the dedicated camera or voice fixture first')
    if action in ('reply', 'forward'):
        source, reply = _safe(cfg.get('source_text')), _safe(cfg.get('reply_text'))
        demand(all(t in source for t in ('Hello', 'مرحبا', '🙂')) and
               len(reply) >= 5 and reply not in source and source not in reply,
               'Use distinct, unique source and reply messages')


def _target_pair(items, kind):
    """Match only the two controlled chart thumbnails, never gallery position."""
    photos = [e for e, video in items if not video]
    videos = [e for e, video in items if video]
    demand(len(photos) == len(videos) == 1 and len(items) == 2,
           'Need one test chart photo and one test chart video with a 00:03 badge')
    return (videos if kind == 'video' else photos)[0]


def reply_point(image, row):
    """Find the green outgoing bubble above the grey quote within one signed row."""
    w,h=image.size
    top=int(row['y'])
    end=top+int(row['height'])
    demand(100<top<end<h and 64<=end-top<=175,'Quoted reply clipped or resized')
    def green(x,y):
        r,g,b=image.getpixel((x,y))
        return g>=128 and g-r>=46 and g-b>=58 and r>b-26
    # Exclude avatars on the right. Blank strips and the grey quote cannot qualify.
    lines=[]
    for y in range(top,end):
        xs=[x for x in range(int(w*.12),w-58) if green(x,y)]
        if len(xs)>w*.27 and xs[-1]>=w-82:
            lines.append((y,xs[0],xs[-1]))
    demand(len(lines)>=23 and lines[-1][0]-lines[0][0]+1<=len(lines)+4 and
           lines[-1][0]<end-18,'No unique outgoing reply above the quote')
    y=(lines[0][0]+lines[-1][0])//2
    # Stay inside the left padding, away from the tappable numeric test ID.
    x=min(line[1] for line in lines)+7
    demand(all(green(i,j) for i in range(x-2,x+3) for j in range(y-3,y+4)),
           'Reply bubble is covered')
    return x,y


def share_dialog(tree, peer, action, options):
    """One recipient and one exact fixture on the foreground WeChat share sheet."""
    demand(action in ('card','forward'), 'Unknown share operation')
    visible = [v for v in tree.iter() if v.get('visible') == 'true']
    def kind(v):
        return v.tag.replace('XCUIElementType','')
    def rect(v):
        return tuple(int(v.get(k,'-1')) for k in ('x','y','width','height'))
    def single(kind_name, label):
        found = [v for v in visible if kind(v)==kind_name and v.get('label')==label]
        demand(len(found)==1,'Missing or ambiguous sharing control')
        return found[0]
    demand(not any(kind(v)=='Alert' for v in visible),'Alert above confirmation')
    header = single('StaticText','发送给')
    cancel, send = single('Button','取消'), single('Button','发送')
    top = rect(header)[1]
    bottom = rect(send)[1]
    demand(122 < top < bottom and rect(cancel)[1]==bottom and rect(cancel)[0]<rect(send)[0]
           and send.get('enabled')=='true','Unexpected sharing dialog layout')
    # The avatar is an Other with the same label as the recipient's StaticText.
    # Count names, not the avatar. Reject even a second copy of the same name.
    names=[v for v in visible if kind(v)=='StaticText' and top<rect(v)[1]<bottom
           and v.get('label')]
    demand(names and names[0].get('label')==peer,'Wrong sharing recipient')
    if action=='card':
        allowed={options['test_card'],options.get('card_title',options['test_card'])}
        labels={f'我,个人名片,{name},,正在发送' for name in allowed}
        labels.update(prefix+name for name in allowed for prefix in ('[个人名片] ','[名片] ','个人名片：'))
    else:
        msg=options['reply_text']
        labels={msg, '我,'+msg+',正在发送', '我,'+msg+',,正在发送'}
    # VoiceOver exposes the same preview twice at exactly the same rectangle.
    # An additional rectangle or a different signed preview is ambiguous.
    preview_types=('Other','StaticText','Button') if action=='forward' else ('Other','StaticText')
    previews={(rect(v),v.get('label')) for v in visible
              if kind(v) in preview_types and top<rect(v)[1]<bottom
              and (v.get('label') in labels or v.get('label','').startswith('我,'))}
    demand(len(previews)==1,'Expected one share preview')
    box, label=next(iter(previews))
    demand(label in labels and box[1] > rect(names[0])[1] and
           all(v.get('label')==label and rect(v)==box for v in names[1:]),
           'Recipient count or share content changed')
    return rect(header),rect(names[0]),box,rect(send)


class _UI:
    def __init__(self, phone, config, send_once, permission):
        self.p = phone
        self.stage = 'verify initial screen'
        self.cfg = config
        self.permit = permission
        self.send_once = send_once
        self.sent = False
        self.lib = config.get('library', LIBRARY)

    def label(self, key):
        kind, text = self.lib[key]
        demand(kind == 'accessibilityId' and text == LIBRARY[key][1], 'Changed action locator')
        return text

    def find(self, words=(), types=BUTTON, extra='', *, optional=False, scope=None,
             prefer_button=False):
        """Read again on slow transitions only. Never replay a tap or long press."""
        pred = _pred(words, types, extra)
        for delay in ([0] if optional else [0, .28, .5, .8, 1.1]):
            if delay:
                time.sleep(delay)
            self.p.guard()
            if scope is None:
                rows = self.p.find(pred)
            else:
                rows = self.p.req(self.p.path(scope) + '/elements',
                                  {'using': 'predicate string', 'value': pred})
            # Some versions expose a single wide press-to-talk button and its
            # accessibility wrapper. Only collapse a coincident duplicate.
            if prefer_button and len(rows)==2:
                button=[el for el in rows if el.get('type')=='XCUIElementTypeButton']
                wrapper=[el for el in rows if el.get('type')=='XCUIElementTypeOther']
                if len(button)==len(wrapper)==1 and button[0]['rect']==wrapper[0]['rect']:
                    rows=button
            demand(len(rows) <= 1, 'Multiple controls in ' + '/'.join(types))
            if rows:
                return rows[0]
        if optional:
            return None
        raise RuntimeError('Missing ' + '/'.join(types) + ' at ' + self.stage)

    def checked(self, node):
        require_clear(self.p)
        r = node['rect']
        demand(r['width'] > 0 and r['height'] > 0 and 0 <= r['x'] < self.p.w
               and 0 < r['y'] < self.p.h and self.p.hittable(node),
               'Target not visible or blocked at ' + self.stage)
        return node

    def tap(self, node):
        self.p.click(self.checked(node))
        time.sleep(.42)

    def once(self, operation):
        def attempt():
            demand(not self.sent, 'A send may never be repeated')
            self.sent = True
            return operation()
        self.send_once(attempt)
        demand(self.sent, 'Missing send callback')

    def send(self, words=('发送',), extra=''):
        self.once(lambda: self.tap(self.find(words, extra='enabled == 1' +
                                             (' AND ' + extra if extra else ''))))

    def hold(self, node, seconds):
        self.p.req('/wda' + self.p.path(self.checked(node)) + '/touchAndHold',
                   {'duration': seconds})
        time.sleep(.45)

    def drag(self, x, y, x2, y2):
        require_clear(self.p)
        self.p.req('/wda/dragfromtoforduration', dict(fromX=int(x), fromY=int(y),
                   toX=int(x2), toY=int(y2), duration=.08))
        time.sleep(.7)

    def prepare_panel(self, key):
        """Sonic already opened More. A page turn is allowed only between verified rows."""
        p = self.p
        demand(key in PANEL_TARGETS.values() and p.role == 'A', 'Unexpected attachment panel')
        self.stage = 'attachment page / ' + key
        require_clear(p)
        p.chat()
        demand(not value(p), 'Existing draft before choosing attachment')
        bounds = f'rect.y > 470 AND rect.y < {p.h-40} AND rect.x >= 0 AND rect.x < {p.w-45} AND rect.width < 145'
        target = self.label(key)
        def button(text):
            return self.find([text], extra=bounds, optional=True)
        def on_page():
            el = button(target)
            if not el:
                return False
            self.checked(el)
            return True
        # A remembered second page after Files or Contact Card is normal on WeChat.
        # Require both landmarks on the opposite page before swiping, never tap a dot.
        to_second = key in ('文件', '名片')
        anchors = (('照片',24),('位置',305)) if to_second else (('个人名片',117),('文件',211))
        for delay in (0, .18, .35):
            if delay: time.sleep(delay)
            if on_page():
                return False
            markers = [(button(label), x) for label, x in anchors]
            if all(el for el, _ in markers):
                break
        else:
            raise RuntimeError('未识别微信附件页，未滑动或点击。')
        demand((p.w,p.h) == (393,852), 'Check sender orientation and scale')
        for el, x in markers:
            r = el['rect']
            demand(all(abs(r[k]-v) < 4 for k,v in
                       [('x',x),('y',594),('width',64),('height',64)]),
                   '附件面板布局变化，停止翻页。')
        p.chat()
        demand(not value(p), 'Input changed before swiping')
        start,end = (.89,.12) if to_second else (.12,.89)
        self.drag(start*p.w,685,end*p.w,685)
        for delay in (0, .18, .4):
            if delay: time.sleep(delay)
            if on_page():
                p.chat()
                return True
        raise RuntimeError('翻页后未找到目标控件，不重复滑动。')

    def menu(self, key):
        p = self.p
        if self.cfg.get('opened')==key:
            return
        if self.cfg.get('opened')!='更多':
            p.panel()
        self.stage = 'chat tools / ' + key
        args = ([self.label(key)], BUTTON, 'rect.y > 470')
        if key in PANEL_TARGETS.values() and not self.cfg.get('panel_checked'):
            self.prepare_panel(key)
        p.chat()
        self.tap(self.find(*args))

    def write(self, entry, text):
        attr = self.p.path(entry) + '/attribute/value'
        old = self.p.req(attr)
        # A focused, empty WeChat forward picker returns one zero-width space.
        # Never interpret it as empty in a draft or in another person's search.
        forward=(self.cfg.get('opened')=='转发' and self.stage=='exact search'
                 and text==self.p.peer and entry.get('type')=='XCUIElementTypeTextField'
                 and entry['rect']['y']<155)
        demand(old in ('', None,'搜索','搜索地点','搜索联系人') or
               (forward and old=='\u200b'), 'Field already contains text')
        self.p.req(self.p.path(self.checked(entry)) + '/value', {'value': list(_safe(text))})
        time.sleep(.7)
        actual=self.p.req(attr)
        demand(actual==text or (forward and actual=='\u200b'+text), 'Input mismatch')

    def search(self, text):
        self.stage = 'exact search'
        fields = ('SearchField', 'TextField', 'TextView')
        top = 'rect.y < 190'
        entry = self.find([], fields, top, optional=True)
        if not entry:
            self.tap(self.find(['搜索'], BUTTON + ('StaticText',), top))
        self.write(self.find([], fields, top), text)

    def select_contact(self, alias, *, typed=False):
        if not typed:
            self.search(alias)
        # Match the exact name within a single filtered contacts cell.
        # Neither the search field nor a chat history/group row is eligible.
        self.stage = 'filtered contact'
        last = None
        for _ in range(2):
            node = self.find([alias], ('StaticText',), 'rect.y > 100')
            r = node['rect']
            cells = self.p.find(_pred([], ('Cell',), 'rect.height > 36'))
            rows = [c for c in cells if c['rect']['y'] <= r['y'] and
                    c['rect']['y'] + c['rect']['height'] >= r['y'] + r['height']]
            demand(len(rows) == 1, 'Expected one filtered contact row')
            cell = rows[0]
            demand(not self.find(['群聊', '聊天记录', '公众号'], ITEM, scope=cell, optional=True),
                   'Non-contact result')
            child = self.find([alias], ('StaticText',), scope=cell)
            demand(last is None or last == child['rect'], 'Contact layout changed')
            last = child['rect']
            time.sleep(.2)
        self.tap(child)

    def picker_search_header(self, *, forward=False):
        # Both Contacts and Choose Chat can hang XCTest on an unfiltered
        # list. Read only the title and Search until filtering is active.
        p=self.p
        titles=('选择一个聊天','选择聊天','选择联系人') if forward else ('选择朋友',)
        def locate():
            hits=p.region([*titles,'搜索'],(0,.044,1,.16))
            found=[t for t,x,y in hits if t in titles and 55<y<94 and abs(x-p.w/2)<20]
            demand(len(found)==1,'无法确认选择页面或标题被遮挡。')
            points=[(x,y) for t,x,y in hits if t=='搜索' and 106<y<152 and abs(x-p.w/2)<36]
            demand(len(points)==1,'无法确认唯一搜索框。')
            return found[0],points[0]
        title,a=locate()
        second,(x,y)=locate()
        demand(title==second and abs(x-a[0])<3 and abs(y-a[1])<3,'选择页面已变化。')
        p.guard()
        p.req('/wda/tap',dict(x=x,y=y))
        time.sleep(.9)
        # The forward picker keeps its title and exposes a TextField at y=102.
        # The contact-card picker switches to a system SearchField.
        fields=('SearchField','TextField') if forward else ('SearchField',)
        self.find([],fields,'rect.y < 155 AND rect.width > 140')
        self.find([],('Keyboard',))

    def sticker(self, kind):
        if self.cfg.get('opened')!='表情':
            self.tap(self.find([self.label('表情入口')], extra='rect.y > 320'))
        self.stage = 'known sticker panel'
        from sticker_match import choose,LABELS
        if self.cfg[kind + '_label']==LABELS[kind]:
            return choose(self,kind)
        # Only the named fixture, never a numbered item in Recents.
        tab = self.cfg.get(kind + '_tab')
        if tab:
            demand(tab in ('收藏的表情', '我的表情', '收藏', 'GIF', '自定义表情'),
                   'Unexpected sticker tab')
            self.tap(self.find([tab], extra='rect.y > 410'))
        def pick():
            self.p.one("type == 'XCUIElementTypeOther' AND label == '%s' AND rect.y < 110 "
                       "AND visible == 1" % _safe(self.p.peer))
            self.tap(self.find([self.cfg[kind + '_label']], ('Button', 'Image', 'Cell'),
                               'rect.y > 450 AND rect.height > 35 AND rect.width > 35'))
        self.once(pick)  # This tap sends immediately.

    def shot(self):
        from PIL import Image
        self.p.guard()
        return Image.open(io.BytesIO(base64.b64decode(self.p.request('/screenshot')))).convert('RGB')

    def chart(self, kind):
        from prepare_assets import is_chart
        p = self.p
        grid = p.find(_pred([], ('Cell', 'Image', 'Button', 'Other'),
                      'rect.width > 67 AND rect.width < 155 AND rect.height > 67 '
                      'AND rect.height < 155 AND rect.y > 75'))
        durations = p.find(_pred(['00:03', '0:03', '00:03.0', '3秒'], ()))
        frame = self.shot()
        xscale, yscale = frame.width/p.w, frame.height/p.h
        found = []
        for tile in grid:
            r = tile['rect']
            x, y = r['x'], r['y']
            end_x, end_y = x + r['width'], y + r['height']
            if x < 0 or end_x > p.w or end_y > p.h:
                continue
            crop = frame.crop((round(x*xscale), round(y*yscale),
                               round(end_x*xscale), round(end_y*yscale)))
            if not is_chart(crop):
                continue
            if any(abs(el['rect']['x']-x) < 6 and abs(el['rect']['y']-y) < 6
                   for el, _ in found):
                continue
            video = any(x <= badge['rect']['x'] < end_x and y <= badge['rect']['y'] < end_y
                        for badge in durations)
            if not video:
                # Some pickers draw duration as a bitmap with no accessibility label.
                video = bool(p.region(['00:03', '0:03'], (x/p.w, y/p.h,
                                   r['width']/p.w, r['height']/p.h)))
            found.append((tile, video))
        return _target_pair(found, kind)

    def gallery(self, kind):
        if self.cfg.get('preview_checked'):
            from gallery import verify_preview
            verify_preview(self,kind)
            self.stage='pre-verified media'
            self.send(SINGLE,'rect.y > 450')
            return
        self.menu('相册')
        self.permit('photos')
        self.stage = 'test chart in gallery'
        demand(not self.p.find(_pred(SINGLE[1:], BUTTON)), 'Unexpected media selection')
        first = self.chart(kind)
        second = self.chart(kind)
        demand(first['rect'] == second['rect'], 'Gallery changed')
        self.tap(second)
        self.stage = 'single chart preview'
        from prepare_assets import is_chart
        # A tap must open the full preview. Refuse thumbnail-only selection.
        shot = self.shot()
        w, h = shot.size
        demand(is_chart(shot.crop((0, (h - w*2//3)//2, w, (h + w*2//3)//2))),
               'Wrong full-size preview, no send')
        self.send(SINGLE, 'rect.y > 450')

    def camera(self):
        self.menu('拍摄')
        first=self.permit('camera')
        # iOS may prompt for the mic first when capture is activated.
        self.permit('camera' if first=='microphone' else 'microphone')
        self.stage = 'camera shutter'
        self.tap(self.find(['拍照', '快门', '轻触拍照，长按摄像', '轻触拍照，长按拍摄'],
                           extra='rect.y > 460 AND rect.width > 48'))
        self.stage = 'captured image review'
        done = self.find(['发送', '完成', '使用照片'], extra='rect.y > 450')
        demand(self.p.find(_pred(['重拍', '重新拍摄', '编辑', '涂鸦', '裁剪'], BUTTON)),
               'Missing camera review controls')
        self.once(lambda: self.tap(done))

    def voice(self):
        if self.cfg.get('opened')!='语音':
            self.tap(self.find([self.label('切换到语音')], extra='rect.y > 320'))
        self.permit('microphone')
        self.stage = 'press to speak'
        def record():
            self.p.chat()
            self.hold(self.find([self.label('语音录制'), '按住说话'], ('Button','Other'),
                                extra='rect.y > 320 AND rect.width > 145',prefer_button=True), 2.7)
        self.once(record)  # Release sends the note; never press a second time.
        self.permit('microphone')
        self.p.text_mode()  # Includes A's 文本 button. Never press the recorder again.

    def file(self):
        import phone_document
        self.menu('文件')
        self.stage = 'device file provider'
        phone_document.phone_tab(self.p)
        self.tap(self.find(['选取'],extra='rect.y > 260 AND rect.y < 545'))
        self.stage = 'local document folder'
        phone_document.select(self.p)
        self.stage = 'confirm exact file'
        def commit():
            self.tap(phone_document.confirm(self))
            time.sleep(.65)
            # Some builds ask for confirmation again. Do not retry the
            # first button or a send on an unrelated screen.
            if self.find(['取消'], MENU, 'rect.y > 325', optional=True):
                self.confirm_peer()
                self.find(['wx-lab.txt','[文件] wx-lab.txt','[文件]wx-lab.txt'], ITEM,
                          'rect.y > 158 AND rect.y < 652')
                self.tap(self.find(['发送'],extra='rect.y > 325 AND enabled == 1'))
        self.once(commit)

    def selected_place(self, text):
        # WeChat exposes selected on the enclosing cell. The child label
        # and nearby map pins carry the place name but are never selected.
        row = self.find([text], ('StaticText',), 'rect.y > 260 AND rect.y < 755')
        y = int(row['rect']['y'])
        cells = self.p.find(_pred([], ('Cell',),
                            'rect.y <= %d AND rect.y > %d AND rect.height > 45 '
                            'AND rect.height < 132' % (y, y-39)))
        demand(len(cells)==1 and
               self.p.req(self.p.path(cells[0])+'/attribute/selected') is True,
               'Cannot verify selected public place, current position will not be sent')
        label = self.find([text],('StaticText',),scope=cells[0])
        demand(label['rect']==row['rect'],'Selected place has changed')
        return row['rect']

    def map_search(self):
        """Resolve one field or a permission sheet. This loop never taps the map."""
        self.stage = 'M09 搜索地点'
        field = _pred(['搜索地点'], ('SearchField',), 'rect.y > 248')
        query = f"({field}) OR (type == 'XCUIElementTypeAlert' AND visible == 1)"
        prompted = False
        retried = False
        for pause in (0, .25, .55, .9, 1.2):
            if pause:
                time.sleep(pause)
            demand(self.p.request('/wda/locked') is False, 'M09 请先解锁 A 机。')
            app = self.p.request('/wda/activeAppInfo').get('bundleId')
            demand(app in ('com.tencent.xin', 'com.apple.springboard'), 'M09 微信不在前台。')
            if app == 'com.tencent.xin':
                try:
                    hits = self.p.find(query)
                except DriverUnavailable as exc:
                    # Only this exact, read-only predicate can be repeated here.
                    if retried or not exc.transient:
                        raise
                    retried = True
                    print('M09 暂时无法查询搜索框，重新检查前台和控件一次。',flush=True)
                    continue
                if not hits:
                    continue
                if not any(x.get('type') == 'XCUIElementTypeAlert' for x in hits):
                    demand(len(hits) == 1 and hits[0].get('type') == 'XCUIElementTypeSearchField',
                           'M09 搜索地点控件不唯一或类型不符，停止。')
                    print('M09 地图已就绪，找到唯一搜索框。',flush=True)
                    return hits[0]
            # A permission sheet takes precedence, even when the field behind it
            # is still visible. Keep the permission action out of all retries.
            demand(not prompted, 'M09 权限弹窗未消失，不重复授权。')
            prompted = True
            self.permit('location')
        raise RuntimeError('M09 未确认搜索地点入口，未发送位置。')

    def location(self):
        self.menu('位置')
        self.tap(self.find(['发送位置'], MENU))
        print('M09 已打开位置选择器，检查权限和搜索框。',flush=True)
        text = self.cfg['public_location']
        self.tap(self.map_search())
        self.search(text)
        self.stage = 'public place'
        row = self.find([text], ('StaticText',), 'rect.y > 178')
        self.tap(row)
        time.sleep(1.05)
        selected = self.selected_place(text)
        def commit():
            demand(selected==self.selected_place(text),'Public place changed before send')
            self.tap(self.find(['发送'],extra='rect.y < 140 AND enabled == 1'))
        self.once(commit)

    def confirm_peer(self):
        self.stage = 'recipient confirmation'
        self.find(['取消'], MENU)
        # Never accept a recipient from a chat row still visible behind the dialog.
        self.find([self.p.peer, '发送给' + self.p.peer, '发送给：' + self.p.peer],
                  ('StaticText', 'Other'), 'rect.y > 122 AND rect.y < %d' % (self.p.h-130))

    def send_preview(self, action):
        p=self.p
        self.stage='recipient and preview'
        def read():
            require_clear(p)
            tree=ET.fromstring(p.req('/source?excluded_attributes=name,value,accessible,focused,index'))
            return share_dialog(tree,p.peer,action,self.cfg)
        # Only the filtered confirmation sheet needs depth 17 on iOS. Never take
        # a deep snapshot of the unfiltered address book or change later lookups.
        old=p.req('/appium/settings')['snapshotMaxDepth']
        try:
            p.req('/appium/settings',{'settings':{'snapshotMaxDepth':24}})
            self.find(['发送给'],('StaticText',),'rect.y > 122')
            first=read()
            def commit():
                demand(first==read(),'Share preview moved')
                x,y,w,h=first[-1]
                self.tap(self.find(['发送'],extra=f'enabled == 1 AND rect.x == {x} AND rect.y == {y} AND rect.width == {w} AND rect.height == {h}'))
            self.once(commit)
        finally:
            p.req('/appium/settings',{'settings':{'snapshotMaxDepth':old}})

    def card(self):
        self.menu('名片')
        self.permit('contacts')
        name = self.cfg['test_card']
        self.picker_search_header()
        self.select_contact(name)
        self.send_preview('card')

    def source(self, text):
        self.stage = 'current round bubble'
        p = self.p
        # The original marker can be several screens above a video, photo,
        # location and card. Stop when the same view repeats.
        last_view=None
        for n in range(12):
            require_clear(p)
            p.chat()
            matches = p.find("type == 'XCUIElementTypeOther' AND label BEGINSWITH '我' "
                             "AND label CONTAINS '%s' AND rect.y > 100 AND visible == 1" %
                             _safe(text))
            demand(len(matches) <= 1, 'Multiple source messages')
            if matches:
                node = matches[0]
                label = p.req(p.path(node) + '/attribute/label') or ''
                parts = [s.strip(' []【】') for s in re.split(r'[,，:：\n]', label)]
                demand(parts[0] == '我' and text in parts, 'Wrong source sender or message')
                if text == self.cfg['reply_text']:
                    from message_evidence import _matches
                    signed=re.split(r'[,，:：]',label,maxsplit=1)
                    demand(len(signed)==2 and _matches('reply',(text,self.cfg['source_text']),
                           signed[1].strip(),source_author=self.cfg.get('source_author'))[0],
                           'Expected this round’s quoted reply')
                r = node['rect']
                demand(r['y'] + r['height'] < p.field()['rect']['y'], 'Clipped source bubble')
                if text == self.cfg['reply_text']:
                    # A full-width accessibility row includes both the reply and
                    # the quote. Its centre can fall exactly between the two.
                    from sticker_match import screen
                    first=reply_point(screen(p),r)
                    self.checked(node)
                    p.chat()
                    demand(first==reply_point(screen(p),r),'Reply changed before long press')
                    p.req('/wda/touchAndHold',dict(x=first[0],y=first[1],duration=.78))
                    time.sleep(.45)
                else:
                    self.hold(node, .78)
                return
            if n < 11:
                field_y=p.field()['rect']['y']
                demand(not value(p) and field_y>p.h*.76,'输入面板未收起，停止查找引用。')
                visible=p.find("type == 'XCUIElementTypeOther' AND label BEGINSWITH '我' "
                               "AND rect.y > 100 AND visible == 1")
                view=tuple((p.path(el),el['rect']['y']) for el in visible)
                if view and view==last_view:break
                last_view=view
                self.drag(.5*p.w, .28*p.h, .5*p.w, min(.76*p.h,field_y-45))
        raise RuntimeError('Current round bubble not located')

    def reply(self):
        body = self.cfg['source_text']
        if self.cfg.get('opened')!='引用':
            self.source(body)
            self.tap(self.find([self.label('引用')], MENU))
        self.stage = 'quoted source'
        self.p.chat()
        self.find([], ('Keyboard',))
        field = self.p.field()
        demand(not value(self.p), 'Existing draft')
        self.check_quote(field)
        self.write(field, self.cfg['reply_text'])
        def reply_once():
            self.p.chat()
            demand(value(self.p) == self.cfg['reply_text'], 'Reply draft changed')
            self.check_quote(self.p.field())
            self.tap(sendkey(self.p))
        self.once(reply_once)

    def check_quote(self, field):
        # source() has already verified the complete, outgoing M01 bubble. On
        # this WeChat build the small quote strip only shows "author:-<13 digits>".
        from message_evidence import quote_labels
        y = int(field['rect']['y'])
        tests = ["label == '%s'" % _safe(s) for s in quote_labels(
            self.cfg['source_text'], self.cfg['reply_text'], self.cfg.get('source_author'))]
        matches = self.p.find("type == 'XCUIElementTypeStaticText' AND (" + ' OR '.join(tests) +
                              f") AND rect.y > {y-74} AND rect.y < {y+115} AND visible == 1")
        demand(len(matches)==1,'Cannot verify quoted source')

    def forward(self):
        if self.cfg.get('opened')!='转发':
            self.source(self.cfg['reply_text'])
            self.tap(self.find([self.label('转发')], MENU))
        self.stage = 'one forward recipient'
        self.picker_search_header(forward=True)
        self.select_contact(self.p.peer)
        self.send_preview('forward')

    def collapse_input(self):
        """Toggling More twice returns to the keyboard on this iOS build.

        Restrict a dismissal to a verified empty area opposite the freshly
        outgoing bubble. Never tap a bubble, a banner, the keyboard or Send.
        """
        from sticker_match import screen
        p=self.p
        demand(p.role=='A','请本人检查输入框。')
        def position():
            require_clear(p)
            p.chat()
            field=p.field()
            demand(not value(p,field),'输入内容已变化。')
            edge=field['rect']['y']
            if edge>p.h*.76:return None
            demand(edge>p.h*.43,'输入栏位置不明确。')
            rows=p.find("type == 'XCUIElementTypeOther' AND (label BEGINSWITH '我,' OR "
                        "label BEGINSWITH '我，' OR label BEGINSWITH '我:' OR "
                        "label BEGINSWITH '我：') AND rect.y>110 AND visible==1")
            demand(rows,'没有可核对的新发出气泡。')
            r=max((e['rect'] for e in rows),key=lambda q:q['y'])
            return edge,r['y'],r['height']
        # A late WDA snapshot invalidates BOTH samples. Repeat only reads, and
        # reacquire the chat, draft, geometry and clear margin before tapping.
        recovered=False
        for _ in range(3):
            try:
                pos=position()
                if pos is None:return
                edge,top,height=pos
                first=screen(p)
                time.sleep(.16)
                if pos!=position():continue
                y=int(top+height*.5)
                demand(185<y<edge-25,'气泡未完整显示。')
                x=clear_margin(first,screen(p),y)
            except DriverUnavailable as exc:
                if recovered or not exc.transient:raise
                recovered=True
                print('收起键盘前读取超时，重新核对单聊与空白区域。未重发。',flush=True)
                time.sleep(.45)
                continue
            break
        else:
            raise RuntimeError('聊天布局仍在变化，不收起键盘。')
        # Never retry the tap, even on a timeout or a lost response.
        p.req('/wda/tap',{'x':x,'y':y})
        for delay in (.4,.35,.55,.8):
            time.sleep(delay)
            try:
                if position() is None:return
            except DriverUnavailable as exc:
                if recovered or not exc.transient:raise
                recovered=True
                print('已点击收起键盘，仅复查输入栏，不再点击。',flush=True)
        raise RuntimeError('输入面板未收起，停止。')

    def finish(self, action):
        p = self.p
        require_clear(p)
        if action in ('sticker', 'gif'):
            keyboard = self.find(['键盘', '切换到键盘'],
                                 extra='rect.y > 320 AND rect.x > 210', optional=True)
            if keyboard:
                self.tap(keyboard)
        if action == 'forward':
            back = self.find(['留在微信', '留在当前聊天', '完成'], optional=True)
            if back and self.find(['已发送'], (), optional=True):
                self.tap(back)
        self.stage = 'return to original chat'
        self.find([p.peer], ('Other',), 'rect.y < 110 AND rect.y > 18')
        p.chat()
        demand(not value(p), 'Draft remained after action, never retry')
        # After some sends the keyboard or attachment panel remains open.
        if self.find([], ('Keyboard',), optional=True):
            self.collapse_input()
        if p.find(_pred(['照片', '文件'], BUTTON, 'rect.y > 470')):
            self.tap(p.more())
            self.collapse_input()
        p.chat()
        demand(not value(p), 'Unexpected draft during cleanup')


def hold_source(action,phone,config):
    demand(phone.role=='A' and action in ('reply','forward'),'Unexpected source request')
    _check_config(action,config)
    ui=_UI(phone,config,None,None)
    ui.source(config['source_text' if action=='reply' else 'reply_text'])

OPENED={'reply':'引用','forward':'转发','photo':'相册','video':'相册','camera':'拍摄','voice':'语音','card':'更多',
        'file':'更多','location':'位置','sticker':'表情','gif':'表情'}

def compose(action, phone, config, send_once, handle_permission):
    """Prepare and send one non-text item. Do not equate return with delivery."""
    _check_config(action, config)
    demand(phone.role == 'A' and callable(send_once) and callable(handle_permission),
           'Only the authorized sender may compose')
    if config.get('opened'):
        demand(config['opened']==OPENED.get(action),'Unexpected picker')
        phone.guard()
    else:
        require_clear(phone)
        phone.chat()
        demand(not value(phone), 'Preserve existing draft')
    ui = _UI(phone, config, send_once, handle_permission)
    ui.stage = action
    if action in ('sticker', 'gif'):
        ui.sticker(action)
    elif action in ('photo', 'video'):
        ui.gallery(action)
    else:
        getattr(ui, action)()
    demand(ui.sent, 'Terminal action was not authorized')
    ui.finish(action)
