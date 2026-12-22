"""Check only this round's call receipts. Never log the body or a phone identifier."""
import re,time
from roundtrip import text, demand, P
from preview import Phone, idle

KINDS={'voice':'语音通话','video':'视频通话'}
TARGET_SECONDS=15
LATE_TOLERANCE_SECONDS=3

def within_target(duration):
    return duration is not None and TARGET_SECONDS<=duration<=TARGET_SECONDS+LATE_TOLERANCE_SECONDS

def matching_receipts(first,second):
    return (all(status=='connected' and within_target(duration) for status,duration in (first,second))
            and abs(first[1]-second[1])<=1)

NOT_CONNECTED=('无应答','未应答','未接听','已拒绝','已取消','已挂断','未接通','无人接听','忙线中')
def parse_receipt(label,kind):
    if KINDS[kind] not in label:return 'unknown',None
    if any(k in label for k in NOT_CONNECTED):return 'not-connected',None
    match=re.search(r'通话时长[ ：:，,]*([0-9]{1,2}):([0-5][0-9])(?![0-9:])',label)
    if not match:return 'unknown',None
    return 'connected',int(match[1])*60+int(match[2])

def call_anchor(phone,visible=True):
    import roundtrip
    if (roundtrip.P/'forward-confirmed').is_file():
        from paired_check import forwarded_row,review_body
        row=forwarded_row(phone,review_body(roundtrip.P),visible)
        demand(row is not None,'缺少与本轮编号一致的转发。')
        return row
    query="type == 'XCUIElementTypeOther' AND label CONTAINS '"+text()+"' AND rect.y > 92"
    return phone.one(query+(" AND visible == 1" if visible else ""))

def read_receipt(phone,kind,previous=None):
    phone.chat()
    anchor=call_anchor(phone)
    top=anchor['rect']['y']+anchor['rect']['height']-1
    query=("type == 'XCUIElementTypeOther' AND rect.y > "+str(top)+
           " AND label CONTAINS '"+KINDS[kind]+"' AND visible == 1")
    rows=phone.find(query)
    # A separately authorized diagnostic can have one known receipt above
    # the new one. Never use that earlier row to prove the diagnostic.
    if previous is not None:
        if len(rows)>2:return 'ambiguous',None
        if not rows:return 'missing',None
        rows=sorted(rows,key=lambda row:row['rect']['y'])
        first=rows[0]
        prior=first.get('label') or phone.req(phone.path(first)+'/attribute/label')
        if parse_receipt(prior or '',kind)!=previous:return 'ambiguous',None
        if len(rows)==1:return 'missing',None
        if rows[1]['rect']['y']<first['rect']['y']+first['rect']['height']:return 'ambiguous',None
        rows=rows[1:]
    if len(rows)!=1:return 'missing' if not rows else 'ambiguous',None
    label=rows[0].get('label') or phone.req(phone.path(rows[0])+'/attribute/label')
    return parse_receipt(label or '',kind)

def verdict(first,second,initiator,elapsed):
    if 'not-connected' in (first[0],second[0]):return 'not-connected'
    if any(status!='connected' or not duration for status,duration in (first,second)):return 'unconfirmed'
    if initiator!='A' or elapsed is None:return 'hangup-unverified'
    if abs(first[1]-second[1])>1:return 'duration-mismatch'
    # Durations in the app have whole-second resolution. Check WDA acknowledgement separately.
    if not (within_target(elapsed) and matching_receipts(first,second)):
        return 'timing-outside-target'
    return 'passed'

def report(a,b,kind,initiator=None,elapsed=None,previous=None):
    def check(p):
        if previous is None:return read_receipt(p,kind)
        return read_receipt(p,kind,previous[p.role])
    results=[check(p) for p in (a,b)]
    # Chat controls can reappear before the new call record. Retry only absent
    # records. An ambiguous row or a negative result must never become a pass.
    for delay in (.3,.6,1.0):
        if not any(status=='missing' for status,_ in results):break
        time.sleep(delay)
        for i,p in enumerate((a,b)):
            if results[i][0]=='missing':results[i]=check(p)
    status=verdict(*results,initiator,elapsed)
    print(kind,'receipts',*results,'result',status,flush=True)
    return status

if __name__=='__main__':
    idle()
    demand((P/'round-token').is_file() and (P/'round-delivered').is_file(),'No confirmed message for this round')
    a,b=Phone('A'),Phone('B')
    statuses=[report(a,b,kind) for kind in KINDS if (P/('round-'+kind)).exists()]
    if not statuses or any(s!='passed' for s in statuses):raise SystemExit(2)
