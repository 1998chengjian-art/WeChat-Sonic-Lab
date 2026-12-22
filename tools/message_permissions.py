"""Only for the operator-confirmed message run. No blanket iOS Allow."""
import time
from display_event import show
from preview import demand

KINDS = {
    'camera': ('相机', '摄像头', 'camera'),
    'microphone': ('麦克风', '话筒', 'microphone'),
    'location': ('位置', '定位', 'location'),
    'photos': ('照片', '相册', 'photo library', 'photos'),
    'contacts': ('通讯录', '联系人', 'contacts'),
}

def classify(title, buttons, allowed):
    text = title.lower()
    demand(('微信' in text or 'wechat' in text) and
           not any(x in text for x in ('支付', '付款', '购买', '蓝牙', 'tracking', '跟踪')),
           'Unexpected prompt. No action.')
    # iOS headings name the requested permission. The explanatory paragraph
    # can also mention a different feature (e.g. calls in the camera prompt).
    heading=text.splitlines()[0] if text else ''
    demand('微信' in heading or 'wechat' in heading,'权限标题没有明确指向微信。')
    found = [k for k, labels in KINDS.items() if any(v in heading for v in labels)]
    demand(len(found) == 1 and found[0] in allowed, 'Prompt does not match the current action')
    kind = found[0]
    # The operator grants only the two fixtures or the one test card. Never
    # select full-library or address-book access, even if it is the only option.
    if kind in ('photos','contacts'):
        return kind, None
    names = ('允许一次','仅允许一次','Allow Once') if kind=='location' else ('好','允许','OK','Allow')
    matches = [b for b in buttons if b in names]
    return kind, matches[0] if len(matches)==1 else None

def present(phone):
    # WDA returns a non-success status when no alert exists. Avoid inferring
    # permission from an exception, and never retry a mutating command.
    try:
        labels=phone.req('/wda/alert/buttons')
    except RuntimeError:
        phone.guard()
        demand(not phone.find("type == 'XCUIElementTypeAlert' AND visible == 1"),
               'Alert is present but its choices are unavailable')
        return None
    demand(isinstance(labels,list) and labels, 'Unexpected alert response')
    return phone.req('/alert/text'),labels

def handle(phone, requested, authorize, *, timeout=60, permitted=None):
    demand(requested in KINDS and phone.role=='A', 'Permission request outside test scope')
    allowed={requested}
    if requested=='camera':allowed.add('microphone')
    if permitted is not None:allowed.intersection_update(permitted)
    time.sleep(.45)
    alert=present(phone)
    if not alert:return
    kind, button=classify(*alert,allowed)
    authorize()
    if button:
        demand(present(phone)==alert,'Prompt changed before confirmation')
        phone.req('/alert/accept',{'name':button})
        print('已核对微信权限类型并点击指定选项',kind,button,flush=True)
        time.sleep(.5)
        return kind
    print('等待本人限定微信权限范围',kind,'仅选择本次测试项。',flush=True)
    show('请在 A 机确认本次权限','Only select the test items. Never grant unrestricted library access.')
    stop=time.monotonic()+timeout
    while time.monotonic()<stop:
        time.sleep(1)
        if not present(phone):
            authorize()
            phone.guard()
            print('Operator closed permission prompt:',kind,flush=True)
            return kind
    raise RuntimeError('No permission confirmation. Check A. No automatic retry.')
