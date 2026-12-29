"""TradeFlow v0.3 — evidence and routing rules. No network or send permissions."""
import re, datetime, decimal
KINDS=['数量','单价','出运','付款','包装','其他']
STATES=['询问','提议','客户确认','撤回','待核实']
def latest(body):
    body=re.split(r'(?im)^\s*(?:-{2,}\s*(?:Original|原始|Forwarded)|On .+wrote:|From:|发件人[:：]|在.+写道[:：])',body)[0]
    return '\n'.join(line for line in body.splitlines() if not line.lstrip().startswith('>')).strip()

def dates(s):
    found=set()
    for v in re.findall(r'\b\d{4}-\d\d-\d\d\b',s):
        try: found.add(datetime.date.fromisoformat(v).isoformat())
        except ValueError: pass
    import calendar
    for i in range(1,13):
        for name in (calendar.month_name[i],calendar.month_abbr[i]):
            for pat in (rf'\b{name}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b',rf'\b(\d{{1,2}})\s+{name}\.?\s+(\d{{4}})\b'):
                for day,year in re.findall(pat,s,re.I):
                    try: found.add(datetime.date(int(year),i,int(day)).isoformat())
                    except ValueError: pass
    return found

def supported(due,evidence,body):
    if not evidence or evidence not in body or not due or dates(evidence)!={due}: return False
    return bool(re.search(r'(?i)reply|respond|response|revert|quot|let us know|答复|回复|报价',evidence)) and not re.search(r'(?i)ship|deliver|dispatch|出运|交货|装运|发货|before\b|之前',evidence)

def validated(obj,body):
    items=[]; warnings=[]
    def field(d,k,n=120): return str(d.get(k) or '').strip()[:n]
    for f in (obj.get('items') or [])[:12]:
        if not isinstance(f,dict):continue
        q=field(f,'quote',420)
        if not q or q not in body:
            warnings.append('有未找到原文依据的建议，已隐藏该项。');continue
        items.append(dict(field=f['field'] if f.get('field') in KINDS else '其他',before=field(f,'before'),after=field(f,'after'),status=f['status'] if f.get('status') in STATES else '待核实',quote=q))
    if not items: warnings.append('未定位可对照的变更条款，请核对原信。')
    if obj.get('due') and not supported(field(obj,'due'),field(obj,'evidence',350),body):
        warnings.append('回复期限缺少明确依据，需手动核对日期与时区。')
    qs=obj.get('questions')
    if isinstance(qs,list): warnings.extend([s[:180] for s in qs[:4] if isinstance(s,str) and s])
    return items,list(dict.fromkeys(warnings))

def numbers(t):
    t=re.sub(r'(?i)\bPO[- #:]*(\d{3,12})\b','',t)
    out=set()
    for n,p in re.findall(r'(?<![\d.])(\d+(?:,\d{3})*(?:\.\d+)?)(?:[ \t]*([%％]))?',t):
        if len(n)>30: continue
        x=format(decimal.Decimal(n.replace(',','')),'f')
        if '.' in x:x=x.rstrip('0').rstrip('.')
        out.add(x+('%' if p else ''))
    return out
def review(text,answers):
    unsupported=numbers(text)-numbers('\n'.join(answers.values()))
    return sorted(unsupported)
