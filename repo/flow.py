"""Order identity and decision rules shared by the staff views and workflow."""
import re
from mailbox163 import single

def identify(m):
    if m.get('demo'):
        m['contact']='sample:'+str(m.get('demo_client') or m.get('po') or m.get('id'))
        return
    a=m.get('peer') if 'peer' in m else single(m.get('recipient' if m['sent'] else 'sender'))
    m['peer']=a or ''
    m['contact']=a or 'isolated:'+m['id']
    if not m.get('customer'):m['customer']=a or '地址待核实'
    if not a:m['external']=True

def related(x,y):
    return x['demo']==y['demo'] and x.get('contact')==y.get('contact')

def classify(verdict,text):
    if verdict in ('待核实','无法满足'):return verdict
    flat=re.sub(r'\s+','',text).lower()
    if not flat or re.fullmatch(r'[\W_]+',flat) or re.search(r'何意味|什么意思|不明白|没看懂|不清楚|看不懂|请解释|待确认|尚未确认|待核实|无法判断|不确定|没理解|whatdoyoumean',flat):
        return '待核实'
    if re.search(r'无法满足|不可更改|不能更改|不能提前|不可提前|无法提前|不接受|无法安排|不同意|不可行|无法执行|不能满足|^不行$|^拒绝$',flat):return '无法满足'
    if verdict=='有条件' or re.search(r'最低接受|最低可接受|至少需要|需要延长|需延长|必须延期|前提是|但需|仅能|只能|最多可|除非',flat):
        return '有条件'
    return verdict

def opinions(x):
    out={}
    for k in x.get('tasks',{}):
        f=x.get('notes',{}).get(k,{})
        a=x.get('answers',{}).get(k,'')
        text=f.get('text') or a
        raw=f.get('verdict') or (a.split(' · ')[0] if a else '待反馈')
        if raw not in ('可执行','有条件','无法满足','待核实','待反馈'):raw='已反馈'
        v=classify(raw,text) if text else '待反馈'
        out[k]={'verdict':v,'text':text,'who':f.get('who',''),'time':f.get('time',''),'raw':raw}
    return out

def risks(x):
    return [k for k,v in opinions(x).items() if v['verdict'] in ('无法满足','有条件')]

def unresolved(x):
    return bool(risks(x) and not x.get('resolution'))

def ready(x):
    return x.get('plan') and not unresolved(x) and all(v['verdict'] not in ('待核实','待反馈') for v in opinions(x).values())

def view(x):
    return dict(x,opinions=opinions(x),issues=risks(x),blocked=unresolved(x))
