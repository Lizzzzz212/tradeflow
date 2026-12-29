import re
from datetime import datetime
from decisions import latest, supported
DEPTS=['生产','物流','财务','销售']
def valid_date(v):
    try: return datetime.strptime(v,'%Y-%m-%d').strftime('%Y-%m-%d')==v
    except Exception: return False
def local(m):
    # Conservative offline fallback: no inferred promises, only verbatim excerpts.
    t=latest(m['body'])
    rules={'生产':r'\b(units?|pieces?|pcs|quantity|packaging|production)\b|数量|包装|生产','物流':r'ship|deliver|freight|logistic|出运|船期|交货|发货','财务':r'deposit|payment|credit|预付|付款','销售':r'quot|price|discount|报价|价格'}
    lines=re.split(r'(?<=[.!?。？！])\s+|\n+',t)
    tasks={k:next((s[:165] for s in lines if re.search(v,s,re.I)),'') for k,v in rules.items()}
    tasks={k:v for k,v in tasks.items() if v}
    e=re.search(r'(?i)(?:reply|respond|confirm|quotation|答复|回复|报价)[^\n.!?。]{0,35}?(?:by|before|于|在)\s*(\d{4}-\d\d-\d\d)',t)
    due=e[1] if e and supported(e[1],e[0],t) else ''
    first=next(iter(tasks.values()),t[:160])
    return dict(action=('请核实'+'、'.join(tasks)+'条件' if tasks else '核对来信与已有承诺'),changes='关键词命中，需核对是否为新要求。未自动判断成交或授权。',quote=first,tasks=tasks,due=due,evidence=e[0] if due else '',engine='本地规则 · 未调用 AI',tokens=0)
