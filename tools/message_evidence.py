"""Read-only, two-phone receipt checks for Chinese WeChat on iOS.

The sender's empty input is never sufficient. Require a new, typed, ordered
bubble on A and a corresponding incoming bubble on B. No UI actions or replay.
"""
import base64
import hashlib
import io
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from preview import demand, exact, DriverUnavailable


_KEY = os.urandom(24)
_ACTIONS = ('text', 'sticker', 'gif', 'photo', 'video', 'camera', 'voice',
            'file', 'location', 'card', 'reply', 'forward')
_FAILED = ('重发', '重新发送', '发送失败', '消息发送失败', '未发送', '已撤回')
_PENDING = ('发送中', '正在发送', '等待发送', '上传中')
_FIELDS = {
    'text': ('source_text', 'token'), 'sticker': ('sticker_label',),
    'gif': ('gif_label',), 'location': ('public_location', 'location'),
    'card': ('test_card', 'card'), 'reply': ('reply_text', 'reply'),
    'forward': ('reply_text', 'reply'),
}


def _digest(*parts):
    # Keep neither chat text nor stable cross-run fingerprints in snapshots.
    return hashlib.blake2b(repr(parts).encode(), key=_KEY, digest_size=16).digest()


def _clean(text):
    return re.sub(r'[\u200e\u200f\u2066-\u2069]', '', text).strip()


def _expected(action, config):
    demand(action in _ACTIONS, 'Unknown message type')
    if action == 'file':
        return config.get('file', 'wx-lab.txt'), ''
    if action not in _FIELDS:
        return '', ''
    values = [config[k] for k in _FIELDS[action] if k in config]
    demand(values and isinstance(values[0], str) and values[0].strip()
           and all(val == values[0] for val in values), 'Missing or conflicting fixture')
    name = _clean(values[0])
    if action == 'text':
        demand(all(t in name for t in ('Hello', 'مرحبا', '🙂')), 'Missing mixed text')
    if action == 'reply':
        return name, _expected('text', config)[0]
    return name, ''


def _seconds(body):
    m = re.search(r'(?<![\d:])(\d{1,2}):([0-5]\d)(?![\d:])', body)
    if m:
        return int(m[1]) * 60 + int(m[2])
    m = re.search(r'(?<!\d)(\d{1,3})\s*(?:秒|″|”|"|s\b)', body)
    return int(m[1]) if m else 0


def quote_labels(source, reply, author):
    """The iOS quote strip can expose just the author and a signed timestamp."""
    labels=[source]
    if author:
        exact(author)
        token=re.fullmatch(r'Hello مرحبا 🙂 LAB-([0-9]{13})',source)
        for sep in (':','：'):
            labels.append(author+sep+source)
            if token and reply=='Reply LAB-'+token[1]:
                labels.append(author+sep+'-'+token[1])
    return labels


def _matches(action, expected, body, *, source_author=None):
    """Return (matches, duration). Chinese media labels vary by WeChat build."""
    name, quote = expected
    fields = [v.strip(' []【】') for v in re.split(r'[,，:：\n]', body) if v.strip()]
    tags = set(fields)
    if action in ('text', 'forward'):
        markers = {'文字', '文本', '文字消息'}
        if action == 'forward':
            markers.add('转发')
        # Forwarding M11 should add a standalone copy, never count the quote itself.
        return [v for v in fields if v not in markers] == [name], 0
    if action == 'reply':
        if source_author:
            # Keep the author, complete test ID and exact quote marker bound
            # together. Matching a trailing number or a body substring is unsafe.
            return any(body == name+sep+'引用了'+sep+q
                       for q in quote_labels(quote,name,source_author)
                       for sep in (',','，')), 0
        cited = any(('引用' in f or f.startswith('回复')) and f not in (name, quote)
                    for f in fields)
        return bool(cited and name in fields and quote in fields and name != quote), 0
    if action in ('sticker', 'gif'):
        animated = bool(re.search(r'\bGIF\b|动图|动态表情', body, re.I))
        sticker = bool(tags & {'贴纸', '表情', '表情包', '动画表情', '自定义表情'})
        return name in tags and (animated if action == 'gif' else sticker and not animated), 0
    if action in ('photo', 'camera'):
        return bool(tags & {'图片', '照片', '图片消息'}) and not tags & {
            '视频', '文件', '表情', '动图', 'GIF', '动态表情'}, 0
    if action in ('voice', 'video'):
        kinds = {'语音', '语音消息', '语音信息'} if action == 'voice' else {'视频', '视频消息', '小视频'}
        duration = _seconds(body)
        if action == 'voice' and "''" in body:
            # WeChat iOS exposes 语音,3'' on A and 语音,3'',未播放 on B.
            # Only accept one complete duration field, never part of another label.
            parts = [field for field in fields if "''" in field]
            if duration or len(parts) != 1 or not re.fullmatch(r"[0-9]{1,3}''", parts[0]):
                return False, 0
            duration = int(parts[0][:-2])
        valid = duration == 3 if action == 'video' else duration > 0
        return bool(tags & kinds and valid and '通话' not in body), duration
    kinds = {'file': {'文件', '文档'}, 'location': {'位置', '地理位置', '位置消息'},
             'card': {'名片', '个人名片', '联系人名片'}}[action]
    return bool(tags & kinds and name in tags), 0


def _chart_in_row(image):
    """Some iOS rows include the avatar and white space. Check only this row.

    Both prepared gallery items contain four consecutive colored bands. Check
    several horizontal lines away from a possible play icon in the center.
    """
    from prepare_assets import CHART_COLORS
    if min(image.size) < 32:
        return False
    scan = image.convert('RGB').resize((min(240, image.width), 20))
    hits = 0
    for y in (4, 5, 6, 12, 13, 14):
        i = run = gap = 0
        for x in range(scan.width):
            pixel = scan.getpixel((x, y))
            if max(abs(a - b) for a, b in zip(pixel, CHART_COLORS[i])) <= 45:
                run += 1
                gap = 0
                if run >= 4:
                    run = 0
                    i += 1
                    if i == 4:
                        hits += 1
                        break
            else:
                run = 0
                if i and max(abs(a - b) for a, b in zip(pixel, CHART_COLORS[i-1])) > 45:
                    gap += 1
                    if gap > 8:
                        i = gap = 0
    return hits >= 2


def _gallery(phone, row, action, body, bottom):
    from PIL import Image
    r = row['rect']
    left, top = max(0, r['x']), r['y']
    right, end = min(phone.w, r['x'] + r['width']), min(bottom, top + r['height'])
    if right - left < 32 or end - top < 32:
        return False, 0
    phone.guard()
    with Image.open(io.BytesIO(base64.b64decode(phone.request('/screenshot')))) as image:
        sx, sy = image.width / phone.w, image.height / phone.h
        crop = image.crop((round(left*sx), round(top*sy), round(right*sx), round(end*sy)))
        if not _chart_in_row(crop):
            return False, 0
    # A gallery video may expose the duration only as a rendered badge.
    if action == 'video' and not _seconds(body):
        rect = (left/phone.w, top/phone.h, (right-left)/phone.w, (end-top)/phone.h)
        if not phone.region(['00:03', '0:03'], rect):
            return False, 0
        body += ',00:03'
    return _matches(action, ('', ''), body)


@dataclass(frozen=True)
class _Screen:
    binding: bytes
    tail: tuple
    matches: tuple
    pending: bool
    seconds: int


def _read(phone, action, config, after=False):
    if action=='card' and phone.role=='B' and 'card_title' in config:
        config=dict(config,test_card=config['card_title'])
    expected = _expected(action, config)
    demand(phone.role in ('A', 'B') and phone.peer != '我', 'Ambiguous device or peer')
    exact(phone.peer)  # Restricts the interpolated peer to a safe alias.
    phone.chat()  # Exact header, known toolbar, unlocked and WeChat in front.
    prefixes = ['label BEGINSWITH ' + repr(who + sep)
                for who in ('我', phone.peer) for sep in (',', '，', ':', '：')]
    # Only signed chat rows and relevant status controls. Do not fetch /source.
    # XCTest evaluates predicates left to right. Avoid visibility snapshots for
    # unrelated controls, and return matched labels in the same USB response.
    query = ("((type == 'XCUIElementTypeOther' AND (" + ' OR '.join(prefixes) +
             ")) OR type == 'XCUIElementTypeActivityIndicator' OR "
             "type == 'XCUIElementTypeAlert' OR label IN {" +
             ','.join(map(repr, _PENDING + _FAILED + ('表情', '接听', '挂断'))) + "})" +
             " AND rect.y > 92 AND rect.y < " + str(phone.h) + " AND visible == 1")
    elements = getattr(phone,'receipt_elements',phone.find)(query)
    # preview.Phone normally returns type and rect. Only ask WDA for individual
    # labels in the last three rows if the session omits label in its responses.
    def label(el):
        return _clean(el.get('label') or phone.req(phone.path(el) + '/attribute/label') or '')

    pending = False
    bottom = None
    rows = []
    for el in elements:
        kind = el['type']
        if kind == 'XCUIElementTypeOther':
            rows.append(el)
        elif kind == 'XCUIElementTypeActivityIndicator':
            pending = True
        else:
            title = label(el)
            demand(kind != 'XCUIElementTypeAlert' and title not in ('接听', '挂断'),
                   'Prompt or call interrupted delivery verification')
            demand(title not in _FAILED, 'WeChat reports a failed message. No retry.')
            pending |= title in _PENDING
            if title == '表情' and kind == 'XCUIElementTypeButton' and el['rect']['y'] > 320:
                bottom = el['rect']['y']
    demand(bottom is not None, 'Missing chat toolbar')
    rows = [r for r in rows if r['rect']['y'] < bottom and r['rect']['height'] > 0]
    rows.sort(key=lambda r: r['rect']['y'])
    marker = config.get('source_text', config.get('token'))
    generated_pair = False
    if action == 'gif':
        from sticker_match import LABELS
        generated_pair = (expected[0] == LABELS['gif'] and
                          config.get('sticker_label') == LABELS['sticker'])
    # M03 immediately follows the numbered M01 and the generated M02 sticker.
    # iOS can expose the old GIF, this sticker and the new GIF all as "表情".
    # Bound both windows to the exact M01 row and check the sticker on screen.
    # Otherwise a previous run sliding off screen cancels out the new GIF.
    window = 3 if after or not generated_pair else 2
    if action == 'video' and after and marker:
        # M05 follows M01, M02 and M03. Preserve the full three-row baseline
        # when visible: two "表情" labels alone can hide a third before the video.
        # _problem still compares only the overlap after keyboard reflow.
        window = 4
    recent = rows[-window:]
    round_rows = []
    tail, matches, seconds = [], [], 0
    for row in recent:
        parts = re.split(r'[,，:：]', label(row), maxsplit=1)
        demand(len(parts) == 2 and parts[0] in ('我', phone.peer), 'Chat row changed')
        outgoing = parts[0] == '我'
        body = _clean(parts[1])
        demand(not any(s in body for s in _FAILED), 'Failed chat bubble. No retry.')
        pending |= any(s in body for s in _PENDING)
        tail.append(_digest(outgoing, body))
        match, seconds = _matches(action, expected, body, source_author=config.get('source_author'))
        if action in ('sticker','gif'):
            from sticker_match import LABELS,match_chat
            if expected[0]==LABELS[action]:
                # WeChat may label both custom rows simply as "表情". Prove
                # the type with the distinctive robot, and check GIF motion.
                is_emote=bool(re.search(r'表情|贴纸|动图|GIF',body,re.I))
                if generated_pair:
                    directed = outgoing == (phone.role=='A')
                    round_rows.append((directed and _matches('text',(marker,''),body)[0],
                                       directed and is_emote))
                match=bool(is_emote and after and row is rows[-1] and not pending and
                           outgoing==(phone.role=='A') and match_chat(phone,row['rect'],bottom,action))
        if after and row is rows[-1] and action in ('photo', 'video') and not pending:
            if match or (action == 'video' and not seconds and '视频' in body and '通话' not in body):
                match, seconds = _gallery(phone, row, action, body, bottom)
        matches.append(bool(match and outgoing == (phone.role == 'A')))
    if generated_pair:
        aligned = len(round_rows)==window and round_rows[0][0] and round_rows[1][1]
        anchored = aligned and not pending and match_chat(phone,recent[1]['rect'],bottom,'sticker')
        if not after:
            # A temporary busy indicator is not a verdict. snapshot() will
            # require two fresh non-pending reads of this same sequence.
            demand(anchored or (aligned and pending),
                   'M03 missing current round text or verified M02 sticker. No send.')
        elif not anchored and matches:
            matches[-1] = False
    session = getattr(phone, 'prefix', '')
    return _Screen(_digest(phone.role, phone.peer, session, action, expected, marker), tuple(tail),
                   tuple(matches), pending, seconds)


def snapshot(phone, action, config):
    """Take a stable baseline. Preserve this run's digest key until verification."""
    first = anchor = None
    for _ in range(5):
        try:
            second = _read(phone, action, config)
        except DriverUnavailable:
            first = None
        else:
            # Reject a duplicate marker even if it disappears as the page settles.
            if action in ('text', 'reply', 'forward'):
                demand(not any(second.matches), 'Round text already present. No replay.')
            if anchor is None:
                anchor = second
            demand(anchor.binding == second.binding, 'Device or session changed before send')
            demand(anchor.tail == second.tail, 'Chat changed before send')
            if first == second and not second.pending:
                break
            first = second
        time.sleep(.25)
    else:
        raise RuntimeError('Chat not stable before send')
    if action != 'text':
        demand(second.tail, 'Missing previous test bubble for delivery comparison')
    return second


def _problem(before, after):
    demand(before.binding == after.binding, 'Device, peer or expected test data changed')
    if after.pending:
        return 'pending'
    if not after.tail or before.tail == after.tail:
        return 'no new row'
    if not after.matches[-1]:
        return 'direction, type or fixture mismatch'
    if not before.tail:
        return 'multiple new rows' if len(after.tail) != 1 else ''
    # The keyboard may push some rows off screen. The previous last bubble
    # must still appear immediately above exactly one newly appended row.
    overlap = min(len(before.tail), len(after.tail) - 1)
    if not overlap or before.tail[-overlap:] != after.tail[-1-overlap:-1]:
        return 'missing previous row or extra messages'
    # Repeated identical rows plus scrolling cannot prove a new delivery.
    if before.tail[-1] == after.tail[-1]:
        if after.tail.count(after.tail[-1]) != before.tail.count(after.tail[-1]) + 1:
            return 'ambiguous repeated bubble'
    return ''


def verify_delivery(a, b, action, config, before_a, before_b):
    """Read both devices until two stable positive receipts. Never send or tap."""
    demand((a.role, b.role) == ('A', 'B'), 'Expected sender A and receiver B')
    previous = None
    reason = 'unstable views'
    # A GIF observation requires multiple screenshots per phone. Allow two
    # complete observations under USB latency without ever resending.
    deadline = time.monotonic() + (45 if action in ('sticker','gif','video') else 25)
    losses=0
    with ThreadPoolExecutor(max_workers=2) as pool:
        while time.monotonic() < deadline:
            reads = [pool.submit(_read, phone, action, config, True) for phone in (a, b)]
            # A failed connection to one phone must not hide a negative
            # assertion on the other. Discard both samples on a lost read.
            samples=[]
            for job in reads:
                try:
                    samples.append(job.result())
                except DriverUnavailable:
                    losses+=1
                    if losses>2:raise
            if len(samples)!=2:
                previous=None
                reason='USB read interrupted'
                time.sleep(.4)
                continue
            left, right = samples
            errors = [_problem(before_a, left), _problem(before_b, right)]
            if not any(errors) and left.seconds == right.seconds:
                if previous == (left, right):
                    print('A new outgoing and B new incoming bubble confirmed:', action, flush=True)
                    if action in ('video','voice'):
                        print('时长已核对，A 和 B 均为',left.seconds,'秒。',flush=True)
                    return True
                reason = 'second stable read needed'
                previous = (left, right)
            else:
                previous = None
                reason = ', '.join(role+' '+msg for role,msg in zip('AB', errors)
                                   if msg) or 'duration mismatch'
            time.sleep(.4)
    raise RuntimeError('Unconfirmed ' + action + ' receipt. ' + reason + '. No replay.')
