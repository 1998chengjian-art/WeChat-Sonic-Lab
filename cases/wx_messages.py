"""Message checks. Real sends require an active local operator and a matching run."""
import json, hashlib, sys
from wx_steps import Driver,LOCAL,require

TYPES=('text','sticker','gif','photo','video','camera','voice','file','location','card','reply','forward')
def validate_assets(folder):
    expected=json.loads((folder/'manifest.json').read_text())
    require(set(expected)=={'wx-lab.jpg','wx-lab.mp4','wx-lab.txt'},'Unexpected media manifest')
    for f,sha in expected.items():
        require(hashlib.sha256((folder/f).read_bytes()).hexdigest()==sha,'Wrong test asset')
def verify(action,before,after,token):
    """Pure check over *normalized*, UI-derived outgoing bubbles. No delivery claim from a tap."""
    require(action in TYPES,'Unsupported message')
    old={b['id'] for b in before}
    new=[b for b in after if b['id'] not in old and b.get('outgoing')]
    require(len(new)==1,'Expected exactly one new outgoing bubble')
    b=new[0]
    expected={'camera':'photo','forward':'text','reply':'text'}.get(action,action)
    require(b.get('kind')==expected,'Wrong message type')
    require(b.get('state')=='sent' and not b.get('retry') and not b.get('pending'),'No positive sent evidence')
    if action in ('text','reply','forward'):require(token in b['text'],'Wrong test text')
    if action=='text':require(all(x in b['text'] for x in ('Hello','مرحبا','🙂')),'Mixed text changed')
    if action in ('voice','video'):require(b.get('seconds',0)>0,'No duration')
    if action=='reply':require(token in b.get('quote',''),'Missing quote')
    if action=='file':require(b.get('filename')=='wx-lab.txt','Wrong document')
    if action in ('card','location','gif','sticker','photo','camera','video'):require(b.get('fixture')==token,'Unmatched test material')
    return True

def dispatch(action):
    suite=(LOCAL/'messages-once').is_file()
    debug=(LOCAL/'m01-active').is_file()
    require(suite != debug,'02 请先运行 15 确认下一轮消息套件。只读演示请选择 03。')
    sys.path.insert(0,str(LOCAL.parent/'submission/tools'))
    if suite:
        from message_suite import dispatch as execute
        return execute(action,Driver())
    require(action in ('gate','contact','text'),'M01 debug only')
    from message_debug import step
    return step(action,Driver())
