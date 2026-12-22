"""Verify the exact graph the local Sonic controller will execute, including public steps."""
import json
from lab import B, P, R, db
from wda_session import bound
from suite_plan import ordered_cases

def require(test, why):
    if not test:
        raise RuntimeError(why)

def pack(s):
    return str(s).encode().hex().upper() or '-'

def verify(number):
    require(number in (1,2,3,4,5), 'Unknown suite')
    root = B/'submission/cases'
    for f in [root/'sonic.json', *root.glob('*.py')]:
        require(f.read_bytes()==(R/'agent'/f.name).read_bytes(), 'Sync the Agent catalog first')
    cfg=json.loads((root/'sonic.json').read_text())
    require(cfg['params']=={'wxBundle':'com.tencent.xin'} and
            db("select params_value from global_params where project_id=1 and params_key='wxBundle'")=='com.tencent.xin',
            'Check the WeChat bundle parameter')
    suite=cfg['suites'][number-1]
    require(db("select project_name from projects where id=1")=='WeChat iOS Lab','Wrong lab')
    require(db(f"select name from test_suites where id={number} and project_id=1")==suite['name'],'Unexpected suite title')
    require(db(f"select lower(replace(ud_id,'-','')) from devices join test_suites_devices on id=devices_id where test_suites_id={number} and agent_id=1")==bound('A'),'Only A should be scheduled')
    rowset=db(f"""select c.id,c.name from test_cases c join test_suites_test_cases t on c.id=t.test_cases_id
                 where t.test_suites_id={number} and c.project_id=1 and c.platform=2 order by t.sort""")
    cases=[row.split('\t',1) for row in rowset.splitlines()]
    plan=ordered_cases(cfg,suite)
    require([title for cid,title in cases]==[c['name'] for c in plan],'Check case names and order')
    entries={int(cid):c['steps'] for (cid,_),c in zip(cases,plan)}
    pub={n:int(pid) for pid,n in (s.split('\t',1) for s in db('select id,name from public_steps where project_id=1 and platform=2').splitlines())}
    used={s[1] for actions in entries.values() for s in actions if s[0]=='publicStep'}
    for n in used:
        entries[-pub[n]]=cfg['public'][n]
    if any('{{wxPeer}}' in str(cfg['public'][k]) for k in used):
        require(db("select params_value from global_params where project_id=1 and params_key='wxPeer'")==
                (P/'preview-contact').read_text().strip(),'Check local wxPeer')
    query="""select if(s.case_id=0,-p.public_steps_id,s.case_id) block_id,s.step_type,
          coalesce(nullif(hex(s.content),''),'-'),coalesce(nullif(hex(s.text),''),'-'),s.error,
          s.disabled,s.condition_type,s.parent_id,ifnull(hex(e.ele_name),'-'),
          ifnull(hex(e.ele_type),'-'),ifnull(hex(e.ele_value),'-')
          from steps s left join public_steps_steps p on s.id=p.steps_id
          left join steps_elements x on s.id=x.steps_id left join elements e on e.id=x.elements_id
          where s.project_id=1 and s.platform=2 order by block_id,s.sort,s.id"""
    actual={bid:[] for bid in entries}
    for line in db(query).splitlines():
        ident,*data=line.split('\t')
        if ident!='NULL' and int(ident) in entries:actual[int(ident)].append(data)
    for bid,actions in entries.items():
        expected=[]
        for kind,body,text,*names in actions:
            if kind=='publicStep':text=pub[body]
            opts=names.pop() if names and isinstance(names[-1],dict) else {}
            locator=['-']*3
            if names:
                key,=names
                locator=[pack(cfg['elementNames'][key]),*map(pack,cfg['elements'][key])]
            expected.append([kind,pack(body),pack(text),'1' if opts.get('optional') else '3','0','0','0',*locator])
        require(expected==actual[bid],f'Check Sonic steps and locators for block {bid}')
    return True

if __name__=='__main__':
    import sys
    for i in map(int,sys.argv[1:] or (1,2,3,4,5)):
        print(i,verify(i))
