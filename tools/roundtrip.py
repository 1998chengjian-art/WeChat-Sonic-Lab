"""One supervised A-to-B text. Mark intent before sending and never replay it."""
from preview import Phone, idle, demand, ready, P, time, DriverUnavailable
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os, re, secrets

def read_pair(a,b,read):
    """Independent bound WDA sessions. Only overlap observations, never sends."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        return tuple(pool.map(read,(a,b)))

def mark(name):
    with (P/('round-'+name)).open('x') as out:
        out.write(str(time.time()))
        out.flush()
        os.fsync(out.fileno())

def pair():
    idle()
    a,b=Phone('A'),Phone('B')
    a.chat()
    b.chat()
    return a,b

def text():
    f=P/'round-token'
    if not f.exists():
        with f.open('x') as out:out.write('LAB-'+secrets.token_hex(3).upper())
    token=f.read_text()
    demand(re.fullmatch(r'LAB-(?:[0-9A-F]{6}|[0-9]{13})',token),'Invalid token')
    return 'Hello مرحبا 🙂 '+token

def bubbles(p,body):
    return p.find("type == 'XCUIElementTypeOther' AND (label CONTAINS '"+body+"' OR name CONTAINS '"+body+"') AND rect.y > 92 AND visible == 1")

def value(a, field=None):
    return a.req(a.path(a.field() if field is None else field)+'/attribute/value')

def native_draft(a,b):
    """Validate a fresh native input. Repair only the observed UTF-16 split before sending."""
    read_pair(a,b,lambda p:p.chat())
    body=value(a) or ''
    match=re.fullmatch(r'Hello مرحبا (?:🙂|\?\?) LAB-([0-9]{13})',body)
    demand(match and -2<=time.time()-int(match[1])/1000<45,'Unexpected or expired Sonic draft')
    expected='Hello مرحبا 🙂 LAB-'+match[1]
    demand(not value(b) and not any(read_pair(a,b,lambda p:bubbles(p,expected))),'Draft or duplicate on screen')
    demand(not (P/'round-send').exists() and not (P/'round-draft').exists(),'No draft replay')
    with (P/'round-token').open('x') as out:out.write('LAB-'+match[1])
    mark('draft')
    if body!=expected:
        # Report 31. Some Java drivers send the two halves of a surrogate pair separately.
        from paired_check import require_clear
        def check_corrupted(p):
            require_clear(p)
            p.chat()
            demand(not bubbles(p,body),'Corrupted text already present')
        read_pair(a,b,check_corrupted)
        a.one("type == 'XCUIElementTypeKeyboard'")
        field=a.path(a.field())
        demand(a.req(field+'/attribute/value')==body and not value(b),'Draft changed before repair')
        a.req(field+'/clear',{})
        time.sleep(.4)
        a.chat()
        demand(not value(a),'Draft field did not clear')
        a.click(a.field())
        time.sleep(.4)
        require_clear(a)
        a.chat()
        a.one("type == 'XCUIElementTypeKeyboard'")
        demand(not value(a),'New input detected')
        a.req('/wda/keys',{'value':list(expected)})
        time.sleep(.7)
        a.chat()
        body=value(a)
        demand(body==expected,'Emoji not preserved. No send.')
        print('已修复本轮测试草稿中被拆分的表情，完整文字校验通过。')
    demand(text()==body,'Sonic draft changed')

def prepare(phones=None):
    a,b=phones or pair()
    body=text()
    demand(not (P/'round-send').exists() and not (P/'round-draft').exists(),'No draft replay')
    demand(not bubbles(a,body) and not bubbles(b,body),'Token already on screen')
    demand(not value(a),'Existing draft, stop')
    a.click(a.field())
    time.sleep(.8)
    a.chat()
    a.one("type == 'XCUIElementTypeKeyboard'")
    demand(not value(a),'Draft already present')
    mark('draft')
    a.req('/wda/keys',{'value':list(body)})
    time.sleep(.8)
    demand(value(a)==body,'Check draft, no send attempted')
    print('Draft verified. Nothing sent.')

def sendkey(a):
    from message_actions import LIBRARY
    kind,selector=LIBRARY['键盘·发送']
    demand(kind=='nsPredicate','Unexpected keyboard locator')
    a.one("type == 'XCUIElementTypeKeyboard'")
    return a.one(selector)

def receipt(a,b):
    body=text()
    end=time.monotonic()+12
    misses=0
    while time.monotonic()<end:
        try:
            def inspect(p):
                p.chat()
                return bubbles(p,body)
            out,inc=read_pair(a,b,inspect)
            demand(max(len(out),len(inc))<=1,'Multiple matching messages. Never resend.')
            confirmed=len(out)==len(inc)==1 and not value(a)
        except DriverUnavailable:
            misses+=1
            if misses>2:raise
            confirmed=False
        if confirmed:
            if not (P/'round-delivered').exists():mark('delivered')
            print('Unique mixed text on both devices, sender field empty.')
            return True
        time.sleep(.4)
    raise RuntimeError('No matching new text on both screens. Never resend.')

def send(phones=None,precommit=None):
    a,b=phones or pair()
    body=text()
    demand((P/'round-draft').exists() and not (P/'round-send').exists(),'No send permission or already attempted')
    def inspect(p):
        p.chat()
        demand(not bubbles(p,body),'Token already visible')
    read_pair(a,b,inspect)
    a.one("type == 'XCUIElementTypeKeyboard'")
    demand(value(a)==body,'Draft mismatch')
    a.chat()
    if precommit:precommit()
    read_pair(a,b,lambda p:p.chat())
    demand(value(a)==body,'Draft changed')
    key=sendkey(a)
    demand(a.hittable(key),'Send control blocked')
    mark('send')
    a.click(key)
    time.sleep(1)
    return receipt(a,b)
