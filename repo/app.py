"""TradeFlow local, single-operator classroom prototype, Python 3.10+."""
from pathlib import Path
import base64, os, sys, webbrowser, threading, time, sqlite3, json, re, secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import timedelta
import mailbox163 as mail
from mailbox163 import stamp,now,ME
import flow
from decisions import review
from analysis_engine import local,valid_date,DEPTS
ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ.get('TF_HOME') or Path(os.getenv('LOCALAPPDATA') or Path.home())/'TradeFlowWorkspace')
HOME.mkdir(exist_ok=True,parents=True)
# v0.5 uses an independent, non-destructive copy of the most recent old DB.
target=HOME/'desk-v5.sqlite'
if not target.exists():
    for src in (HOME/'desk-v4.sqlite',HOME/'desk-v3.sqlite',HOME/'desk-v2.sqlite',HOME/'desk.sqlite'):
        if not src.is_file(): continue
        tmp=HOME/'migrate-v5.tmp'
        older=sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)
        new=sqlite3.connect(tmp)
        try: older.backup(new)
        finally: older.close(); new.close()
        os.replace(tmp,target)
        break
db=sqlite3.connect(target,check_same_thread=False)
db.execute('CREATE TABLE IF NOT EXISTS store(k TEXT PRIMARY KEY,val TEXT)')
mutex=threading.RLock(); net=threading.Lock()
D=json.loads((db.execute('select val from store where k="desk"').fetchone() or ['{"rows":{},"known":[],"tokens":0}'])[0])
rows=D['rows']
D.setdefault('calls',[])
def newer(m,prev):
    if prev:
        m['previous_id']=prev['id']

        if not prev['closed']:
            m['carry']={**prev.get('carry',{}),**prev['tasks']}
            if prev.get('follow'): m['follow']=prev['follow']

def save():
    db.execute('insert or replace into store values(?,?)',('desk',json.dumps(D,ensure_ascii=False)));db.commit()
secret=''
status={'info':'尚未连接','last':'','busy':False,'smtp':False,'sent':''}
TOKEN=secrets.token_urlsafe(32)
class Issue(Exception): pass
def need(x,why='状态已变化，请刷新后重试'):
    if not x: raise Issue(why)
def event(x,msg):
    x['rev']+=1;x['log'].insert(0,stamp()[:16]+'  '+msg)
def order_numbers(m):
    order=re.findall(r'(?i)(?<![a-z0-9])P\.?\s*O\.?[–—‑－\s#:：-]*(\d{3,12})(?!\d)',m['subject'])
    if not order and re.fullmatch(r'(?i)(?:re:\s*)*\d{3,12}',m['subject']):
        order=[m['subject'].split(':')[-1].strip()]
    return order

def insert(m,demo=False):
    if not m: return
    m['demo']=demo
    if not demo:flow.identify(m)
    if m['id'] in rows and not demo:
        prior=rows[m['id']]
        if prior['demo'] or prior['sent']!=m['sent'] or not flow.related(m,prior):
            m['id']=mail.hashlib.sha256((m['id']+'|'+str(m['sent'])+'|'+m['contact']).encode()).hexdigest()[:24]
    if m['id'] in rows:
        x=rows[m['id']]
        if not x['demo'] and m.get('source')=='imap' and flow.related(m,x) and x['sent']==m['sent'] and (x.get('source')!='imap' or m['body']!=x['body']):
            for key in ('source','body','sender','recipient','format','att','external','subject'):
                x[key]=m[key]
            nums=order_numbers(m)
            if not x.get('po') and len(set(nums))==1:
                x['po']='PO-'+nums[0]
            x['rev']+=1
        return
    order=order_numbers(m)
    related=next((x for x in rows.values() if x['mid'] and x['mid']==m['ref'] and (x['demo'] if demo else flow.related(x,m))),None)
    po='PO-'+order[0] if len(set(order))==1 else (related['po'] if related and not order else '')
    m['match_info']=('主题有多个单号，请在邮箱核对' if len(set(order))>1 else '按邮件主题关联' if po and order else '沿用所回复邮件的单号' if po else '主题中未找到 PO 单号')
    m['po']=po
    flow.identify(m)
    prev=[x for x in rows.values() if flow.related(x,m) and (po and po==x['po'] or not po and x is related)]
    m.update(po=po,demo=demo,rev=0,log=[],history='',answers={},approved=False,closed=False,old=False,ack=False,final=False,draft='',pending='',seen_reply=False,plan=False,submitted=False,hold=False)
    m['mail_only']=not demo and not po
    if m['sent']:
        for x in prev:
            if not x['sent'] and x['mid'] and x['mid']==m['ref']:
                x['seen_reply']=True; event(x,'在已发送中发现对应回复，请核对内容')
    else:
        m.update(local(m))
        if m['external'] or len(set(order))>1: m['hold']=True
        older=[x for x in prev if not x['sent'] and x['date']<=m['date']]
        newer(m,max(reversed(older),key=lambda x:x['date']) if older else None)
        for x in sorted(prev,key=lambda x:x['date'],reverse=True):
            if x['sent']: continue
            if x['date']>m['date']: m['old']=True; continue
            if not x['old'] and not x['closed']:
                x['old']=True; x['approved']=False; event(x,'收到同一订单的新邮件，之前的审批已暂停')
                m['hold']=True
                if not m['due'] and x.get('due'):
                    m.update(due=x['due'],evidence='沿用上版待核实，不能视为新承诺')
        event(m,'收到来信，检查任务及日期')
    rows[m['id']]=m
    return m
def example(po=5826,extra=False):
    due=(now()+timedelta(days=2 if po==1036 else 1)).strftime('%Y-%m-%d')
    if extra: body=f'Please revise PO-1036 to 8,000 units instead of 5,000. Is the previous price still valid? Please reply by {due}.'
    elif po in (1036,5826): body=f'Dear Jing,\nPlease increase our order from 3,000 to 5,000 units. Can we ship ten days earlier? Would a 20% deposit instead of 30% work? Please update your quotation by {due}.\nBest, Michael'
    else: body=f'Could you confirm the new packaging design? Please reply by {due}.'
    return dict(subject=f'PO-{po} / '+('Quantity revised again' if extra else 'Order change and shipment' if po in (1036,5826) else 'Sample packaging'),body=body)
def sample_terms(m):
    if m['id'] not in ('demo10360','demo10361','demo10420') or m.get('items') or '预置' not in m.get('engine',''): return
    terms={'demo10360':[('数量','3,000 台','5,000 台','提议','Please increase our order from 3,000 to 5,000 units.'),('出运','原船期','提前 10 天','询问','Can we ship ten days earlier?'),('付款','预付 30%','预付 20%','询问','Would a 20% deposit instead of 30% work?')],
           'demo10361':[('数量','5,000 台','8,000 台','提议','Please revise PO-1036 to 8,000 units instead of 5,000.'),('单价','未注明','询问原价是否有效','询问','Is the previous price still valid?')],
           'demo10420':[('包装','未注明','确认新版设计','询问','Could you confirm the new packaging design?')]}
    m['items']=[dict(field=f,before=b,after=a,status=s,quote=q) for f,b,a,s,q in terms[m['id']] if q in m['body']]

def seed(po=1036,extra=False):
    k='demo'+str(po)+str(int(extra))
    m=insert(dict(**example(po,extra),id=k,mid='<'+k+'@example.org>',ref='',date=stamp(),external=False,sent=False),True)
    if m:
        m.update(engine='演示样本 · 预置解析',action='重新核价并核实 8,000 台产能' if extra else '确认增量、提前出运和预付款调整' if po==1036 else '打样前确认新版包装',
        changes='客户提议 5,000 → 8,000 台。旧审批已暂停，请重新确认。' if extra else '客户提议 3,000 → 5,000 台，提前 10 天出运，预付款从 30% 调至 20%。等待内部确认。' if po==1036 else '客户询问新版包装能否实施，需确认是否已投产。')
        m['tasks']={k:{'生产':'核实可生产数量及最早完工日' if po==1036 else '确认包装是否已投产，可否变更','物流':'核实提前出运的船期','财务':'评估 20% 预付款及备选条件','销售':'核对新数量下的单价与有效期'}[k] for k in m['tasks']}
        if extra:
            m['tasks']={'生产':'确认能否生产 8,000 台及最早完工日','销售':'确认 8,000 台能否沿用原报价'}
        sample_terms(m)
def add_examples():
    # Additional role-play records have a separate domain and no transport path.
    samples=[
      (1028,'Alice Chen','Aster Goods','Revise deposit terms','Can we lower the deposit from 30% to 20%?',0,'付款','30%','20%',{'财务':'可接受 25%，余款安排不变。','销售':'仅建议调整预付款至 25%。'},'请审批 25% 预付款替代方案','Dear Alice,\n\nWe can offer a deposit of 25% with the balance terms unchanged. Would that work for you?\n\nBest regards,\nJing','review'),
      (1032,'Macko Lee','Lumen Home','Earlier shipment','Can you move the shipment forward by five days?',3,'出运','原计划','提前 5 天',{'生产':'已排期，最早可提前 3 天。','物流':''},'确认提前出运的可用船期','','wait'),
      (1058,'Elena Ruiz','Alba Studio','Trial batch','Could we reduce the trial batch to 600 units?',6,'数量','原批量','600 台',{'生产':'600 台可安排试产。','销售':'允许按 600 台试单。'},'试单数量已核准，待回复','Dear Elena,\n\nWe can accommodate a trial batch of 600 units. Please confirm whether to proceed.\n\nRegards,\nJing','approved'),
      (1061,'Tom Reed','Reed Supply','Packaging proof','Could you add our mark to the outer carton?',-1,'包装','普通外箱','加印标识',{'生产':'','销售':''},'核实外箱印刷文件和加印费用','','wait'),
      (1019,'Mia Park','Field Market','Sample received','We have received the sample. Thank you.',-4,'其他','样品在途','已签收',{},'客户确认签收样品','','closed'),
      (1008,'Leo May','Bright Co.','Quotation received','We received the revised quotation.',-2,'其他','等待报价','已收到',{},'客户确认已收到报价','','closed'),
    ]
    for po,name,co,subject,question,offset,k,b,c,answers,action,draft,mode in samples:
        d=now()+timedelta(days=offset)
        when=(now()-timedelta(days=1+max(0,-offset),hours=po%6)).strftime('%Y-%m-%d %H:%M:%S')
        due=str(d.date())
        key='sample'+str(po)
        body='Dear Jing,\n'+question+(' Please reply by '+due+'.' if mode!='closed' else '')+'\nRegards,\n'+name
        m=insert(dict(id=key,mid='<'+key+'@example.org>',ref='',subject=f'PO-{po} / '+subject,body=body,date=when,external=False,sent=False),True)
        if not m: continue
        tasks={j:{'生产':'核查产能、规格与可行时间','财务':'确认预付款下限','物流':'核对可选船期及最早出运日','销售':'核对价格与授权范围'}[j] for j in answers}
        m.update(customer=name,company=co,engine='演示样本 · 预置解析',action=action,changes=action,
                 items=[dict(field=k,before=b,after=c,status='询问' if mode!='closed' else '客户确认',quote=question)],tasks=tasks,
                 answers={j:v for j,v in answers.items() if v},plan=bool(tasks),submitted=mode=='review',approved=mode=='approved',closed=mode=='closed',
                 draft=draft,due=due if tasks else '',follow=str((d-timedelta(days=2)).date()) if mode=='wait' else '',
                 log=[when[:16]+'  收到演示邮件'])
        if tasks:m['log'].insert(0,when[:16]+'  已分派至'+'、'.join(tasks))
        if mode=='closed':m['log'].insert(0,(now()-timedelta(hours=1)).strftime('%Y-%m-%d %H:%M')+'  已核实客户反馈，结束本次跟进')
        if mode=='approved':m['log'].insert(0,when[:16]+'  已批准试单回复，等待发送')
        if mode=='review':m['log'].insert(0,when[:16]+'  财务与销售已反馈，请主管审核')

def seed_finance():
    due=str((now()+timedelta(days=2)).date())
    topic='PO-5827 / Deposit request'
    text=f'Dear Jing,\n\nCould we reduce the deposit from 30% to 20%? All other terms remain unchanged.\nPlease reply by {due}.\n\nBest regards,\nMia'
    m=insert(dict(id='trial5827',mid='<trial5827@example.org>',ref='',subject=topic,body=text,date=stamp(),external=False,sent=False),True)
    if m:m.update(customer='Mia',company='Harbor Studio',action='确认能否降低预付款',changes='客户请求调整预付款，其他条件保持不变。')
ROSTER={'跟单员':'业务员 · T01','生产':'李工 · P01','物流':'陈璐 · L01','财务':'周岚 · F01','销售':'林悦 · S01','主管':'王经理 · M01'}
def seed_limits():
    """Fictional customer with two POs, a previous message and four different constraints."""
    def past(n):return (now()-timedelta(hours=n)).strftime('%Y-%m-%d %H:%M:%S')
    def add(key,subject,body,hours):
        return insert(dict(id=key,mid='<'+key+'@example.org>',ref='',subject=subject,body=body,date=past(hours),
            customer='Nora Bell',company='Northbay Home',demo_client='northbay',external=False,sent=False),True)
    older=add('trial7602','PO-7602 / Goods received',
        'Dear Jing,\n\nWe received all 2,500 desk lamps in good condition. Please keep the same packaging for our next order.\n\nRegards,\nNora',720)
    if older:older.update(closed=True,action='客户确认收货')
    first=add('trial7816a','PO-7816 / Desk lamps',
        'Dear Jing,\n\nWe confirm 3,000 desk lamps at USD 12.50 per unit with a 30% deposit. Please keep the packaging from PO-7602.\n\nRegards,\nNora',72)
    if first:first.update(closed=True,action='确认原订单规格与价格')
    due=str((now()+timedelta(days=2)).date())
    x=add('trial7816b','PO-7816 / Revised quantity, shipment and deposit',
        f'Dear Jing,\n\nCould you increase our order from 3,000 to 5,000 desk lamps and keep the unit price at USD 12.50?\nCan you ship ten days earlier? Would you accept a 20% deposit instead of 30%?\n\nPlease reply by {due}.\n\nBest regards,\nNora',4)
    if not x:return
    tasks={'生产':'原定交期可生产多少台？加量需延长几天？','物流':'能否提前十天装运？请核对信用证进度','财务':'能否接受 20% 预付款？','销售':'增量后能否保持单价 12.50 美元？'}
    x.update(tasks=tasks,plan=True,hold=False,action='核实增量、装运日与预付款',due=due,follow=str(now().date()),notes={})
    event(x,'演示样本 · 已分派至生产、物流、财务、销售')
    for dept,status,text in [('生产','有条件','原交期可生产 3,000 台，增加数量需要延长工期。'),('物流','无法满足','装运日不可更改，信用证已提交审核。'),('财务','有条件','最低接受 25% 预付款。'),('销售','待核实','请确认增量后的单价是否仍为 12.50 美元。')]:
        x['notes'][dept]=dict(verdict=status,text=text,who=ROSTER[dept],time=stamp())
        if status!='待核实':x['answers'][dept]=status+' · '+text
        event(x,dept+'反馈 · '+status+' · '+text)

if not D.get('trial4'):
    seed_finance();D['trial4']=True;save()
if not D.get('mail_v031'):
    D['known']=[]
    D['mail_v031']=True
    D['v3']=True
    save()
if not D.get('demo_v2'):
    for key in [k for k,v in rows.items() if v['demo']]:del rows[key]
    seed();seed(1042);add_examples();seed_finance();D['demo_v2']=True;save()
if not D.get('limits5'):
    seed_limits();D['limits5']=True
for x in rows.values():
    sample_terms(x)
    x.setdefault('submitted', x.get('id')=='sample1028' and x.get('plan') and bool(x.get('draft')) and not x.get('approved'))
    if x.get('pending'): x['pending']='待核对'
    flow.identify(x)
    # Keep original responses in notes and logs. Expose the same effective verdict to AI and staff.
    if not x['sent'] and x.get('plan'):
        for k,v in flow.opinions(x).items():
            if v['verdict'] in ('有条件','无法满足') and v['raw']!=v['verdict']:
                x.setdefault('notes',{}).setdefault(k,dict(text=v['text'],verdict=v['raw']))
                x['answers'][k]=v['verdict']+' · '+v['text']
    if not x['sent'] and x.get('plan') and not x.get('old') and not x.get('closed') and not flow.ready(x):
        if x.get('submitted') or x.get('approved'):
            x.update(submitted=False,approved=False)
            event(x,'存在未核实的反馈，原审批已暂停')
        for k,v in flow.opinions(x).items():
            if v['verdict']=='待核实':
                x.setdefault('notes',{}).setdefault(k,dict(text=v['text'],verdict='待核实'))
                x['answers'].pop(k,None)
if not D.get('v5'):
    D.update(v5=True,known=[])
save()
def sync(check=False,reload=False,needle=""):
    global secret
    need(net.acquire(False),'正在同步或发送，请稍后重试')
    status['busy']=True
    try:
        need(secret,'先连接邮箱')
        if check:
            try:
                with mail.outbound(secret):status['smtp']=True
            except Exception:
                status['smtp']=False
        report={}
        known=[] if reload else D['known']
        with mail.connect(secret) as box:
            items,skips=mail.fetch(box,'INBOX',False,known,report,needle,reload)
            try: folder=mail.sent_folder(box)
            except Exception: folder=None
            note='未识别已发送文件夹'
            if folder:
                try:
                    other,n=mail.fetch(box,folder,True,known);items+=other;skips+=n;note='已检查已发送'
                except Exception: note='已发送读取失败'
        with mutex:
            fresh=[]
            for key,m in sorted(items,key=lambda z:z[1]['date'] if z[1] else ''):
                try: r=insert(m)
                except (ValueError,TypeError,UnicodeError,KeyError):
                    report['invalid']+=1;skips+=1;continue
                if r and not r['sent']: fresh.append(r)
                if key not in D['known']: D['known'].append(key)
            save()
            total=report['total'] if report['total'] is not None else '未知'
            n=report['matched']
            status.update(info=f'收件箱可见 {total} 封 · 本次读取 {report["read"]} 封 · 新增 {len(fresh)} 封'+(f' · 跳过 {skips} 封' if skips else ''),last=stamp(),sent=note,report=report)
            return report
    except Issue: raise
    except Exception as exc:
        what='IMAP'
        if 'unsafe' in str(exc).lower(): reason='网易提示登录不安全，请在网页版完成验证，确认已开启 IMAP。'
        elif isinstance(exc,(mail.imaplib.IMAP4.error,mail.smtplib.SMTPAuthenticationError)): reason='请核对客户端授权码、IMAP/SMTP 服务和网页安全提示。'
        elif isinstance(exc,ValueError): reason='请在网易网页检查客户端权限与收信范围。'
        else: reason='请检查网络、系统时间和邮箱服务后重试。'
        status['info']=what+' 连接或同步失败。'+reason
        if check: secret=''
        raise Issue(status['info'])
    finally: status['busy']=False;net.release()
ACK='Hello,\n\nThank you for your message. I have received your request and will review the details with our team. No changes have been confirmed yet.\n\nBest regards,\nJing'
def send(m,p):
    ack=p.get('kind')=='ack'; flag='ack' if ack else 'final'
    body=ACK if ack else m['draft'].strip()
    need(not m['old'] and not m['closed'] and not m['external'] and not m['pending'] and not m[flag] and not m['hold'],'此版本已暂停、已发或需先核对')
    need(not m['final'] and (ack or m['approved'] and body),'必须先通过主管审批')
    need(p.get('confirm')==body,'内容已变化，重新核对')
    if not ack:need(flow.ready(m),'存在未处理的部门反馈，禁止发送')
    if not m['demo']:
        try:target=mail.target(m)
        except ValueError:raise Issue('无法确认回信地址，请在原邮箱核对')
        need(p.get('recipient')==target,'收件人变化，请重新预览')
        need(secret and status['smtp'],'请先连接 163 邮箱')
        need(net.acquire(False),'正在同步，请稍后再发')
        try:
            reply=mail.make_reply(m,body)
            with mail.outbound(secret) as smtp:
                m['pending']=flag;event(m,'已开始提交，等待 SMTP 响应'); save()
                smtp.send_message(reply,from_addr=ME,to_addrs=[target])
        except Exception:
            if m['pending']:
                m['pending']='待核对';event(m,'提交状态不明，禁止自动重发。先检查邮箱。');save()
            raise Issue('发送未确认，请先核对发件记录和对方收件箱。')
        finally: net.release()
    m[flag]=True;m['pending']='';m['closed']=not ack
    # Retain exactly the approved body, even when the provider stores no Sent copy.
    if m['demo']:
        mid='<'+secrets.token_hex(10)+'@example.org>'
    else:
        mid=str(reply['Message-ID'])
    oid=mail.hashlib.sha256(mid.encode()).hexdigest()[:24]
    rows[oid]=dict(id=oid,sent=True,source='local',format='text/plain',ref=m['mid'],mid=mid,
        po=m['po'],demo_client=m.get('demo_client'),subject='Re: '+re.sub(r'^(?:re:\s*)+','',m['subject'],flags=re.I),date=stamp(),
        body=body,demo=m['demo'],pending='',rev=0,customer=m.get('customer'),company=m.get('company'),
        sender='Jing' if m['demo'] else ME,recipient='演示客户' if m['demo'] else target)
    flow.identify(rows[oid])

    event(m,('本地模拟完成 · ' if m['demo'] else 'SMTP 已受理 · ')+('收悉通知' if ack else '正式回复'));save()
import intelligence as ai,copy
api_key=''
ai_lock=threading.Lock()
def allowed(p):
    role=p.get('role','跟单员')
    need(role in ROSTER,'请重新确认岗位')
    op=p['op']
    if op not in ('state','correspondence'):
        if role in DEPTS:need(op=='feedback' and p.get('dept')==role,'仅能反馈本部门任务')
        elif role=='主管':need(op in ('approve','return','audit'),'主管只能审查已提交的回复')
        else:need(op not in ('approve','return','feedback'),'请先切换至负责该操作的岗位')
    return role

def role_rows(role):
    if role=='跟单员':return [flow.view(x) for x in rows.values()]
    out=[]
    for x in rows.values():
        if x['sent'] or not x['plan']:continue
        if role=='主管':
            if x.get('submitted') and not x['approved'] and not x['closed'] and not x['old']:
                out.append({k:v for k,v in flow.view(x).items() if k in ('id','rev','demo','po','subject','date','due','draft','tasks','answers','analysis','body','evidence','ai','opinions','issues','resolution','peer','customer','contact')})
        elif role in x['tasks']:
            out.append(dict(id=x['id'],demo=x['demo'],po=x['po'],rev=x['rev'],due=x['due'],follow=x.get('follow',''),
                task=x['tasks'][role],answer=x['answers'].get(role,''),date=x['date'],customer=x.get('customer'),subject=x['subject'],
                feedback=flow.opinions(x)[role],urge=x.get('urged',{}).get(role,''),peer=x.get('peer',''),archived=x['old'] or x['closed'],
                quote=x.get('ai',{}).get('quotes',{}).get(role,'')))
    return out

def correspondence(role,p):
    with mutex:
        x=rows.get(p.get('id'))
        need(x and not x['sent'] and x['plan'] and (role in x['tasks'] or role=='主管' and x.get('submitted')),'仅可查看已分派的客户往来')
        def row(y):
            return {k:y[k] for k in ('id','po','subject','date','sender','recipient','sent','body','format','att','customer','source','demo','peer') if k in y}
        same=[];previous=[]
        for y in rows.values():
            if not flow.related(x,y):continue
            if y['id']==x['id'] or x['po'] and y['po']==x['po'] or not x['po'] and y.get('ref') and y['ref']==x['mid']:
                same.append(row(y))
            elif y['po'] and y['date']<=x['date'] and (x.get('demo_client') or not x['demo'] and y.get('peer')):
                previous.append(row(y))
        for group in (same,previous):group.sort(key=lambda y:y['date'],reverse=True)
        return dict(same=same,previous=previous)

def do_ai(p):
    draft=p['op']=='compose'
    with mutex:
        m=rows.get(p.get('id'))
        need(m and not (m['sent'] or m['old'] or m['closed'] or m['approved'] or m.get('submitted')) and m['rev']==p.get('rev'),'任务已变化，请重新打开')
        need(not m['plan'] if not draft else flow.ready(m),'请先确认任务阶段，收齐反馈后才能拟信')
        prev=rows.get(m.get('previous_id'))
        if prev and not flow.related(m,prev):prev=None
        try:data=ai.payload(m,prev,draft)
        except ai.AIError as e:raise Issue(str(e))
        if p.get('preview'):return data
        key=api_key
        need(key and p.get('confirm') is True,'请先在 AI 设置中填写密钥并确认本次调用')
        need(ai_lock.acquire(False),'已有模型请求正在处理，请稍后再试')
        rev=m['rev']
    meter=dict(when=stamp(),model=ai.MODEL,operation='拟信' if draft else '拆解',scope='演示' if m['demo'] else '邮箱',po=m['po'],ok=False)
    start=time.monotonic()
    try:
        obj=ai.request(key,data,draft,meter)
        result=ai.validate(obj,data,draft)
        with mutex:
            need(rows.get(m['id']) is m and rev==m['rev'] and key==api_key,'记录或密钥已变化，模型结果未写入。')
            if draft:
                m.update(draft=result['body'],analysis=result)
                event(m,'DeepSeek 根据部门反馈生成草稿，待跟单员核对')
            else:
                m.setdefault('original',dict(tasks=m['tasks'].copy(),due=m['due'],action=m['action']))
                # Do not silently discard an existing deadline when the model has no evidence.
                if not result['due'] and m['due']:
                    result['warnings'].append('已有回复日暂保留，请人工核对是否仍有效。')
                m.update(ai=result,mail_only=False,tasks=result['tasks'].copy(),action=result['action'])
                if result['due']:m.update(due=result['due'],evidence=result['evidence'])
                event(m,'DeepSeek 拆解来信，建议部门 · '+('、'.join(result['tasks']) or '无'))
            meter['ok']=True
        return '已生成草稿，请核实后送审' if draft else '已生成跟进建议，请核对后分派'
    except ai.AIError as e:raise Issue(str(e))
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError) as e:raise Issue('返回结果格式不符，原内容保留。') from e
    finally:
        try:
            with mutex:
                meter['elapsed']=round(time.monotonic()-start,1)
                D.setdefault('runs4',[]).append(meter);save()
        finally:ai_lock.release()

def act(p):
    global secret,api_key
    op=p['op'];role=allowed(p)
    if op=='correspondence':return correspondence(role,p)
    if op=='state':
        with mutex:
            result=dict(rows=copy.deepcopy(role_rows(role)),today=str(now().date()),roster=ROSTER,role=role)
            if role=='跟单员':result.update(me=ME,connected=bool(secret),status=status.copy(),example=example(),ack=ACK,
                ai=bool(api_key),model=ai.MODEL,runs=D.get('runs4',[])[-100:])
            return result
    if op=='setAI':
        value=p.get('key','').strip()
        need(not value or (12<=len(value)<=240 and value.isascii() and value.isprintable() and not any(c.isspace() for c in value)),'请检查密钥长度和空格')
        api_key=value
        return '密钥已临时保存，实际调用时校验' if value else '已清除临时密钥'
    if op in ('extract','compose'):return do_ai(p)
    if op=='connect':
        need(not net.locked(),'请等待本轮同步结束')
        value=p['secret'].strip(); need(value and value.isascii() and value.isprintable(),'请输入客户端授权码'); secret=value
        status.update(smtp=False,last='',sent='',report={});sync(True);return '连接成功' if status['smtp'] else '收信已连接，SMTP 未连接，暂不能发信'
    if op=='disconnect':
        need(not net.locked(),'请等待本轮同步结束')
        secret='';status.update(info='已断开，凭证已清除',smtp=False,last='',sent='',report={});return '已断开'

    if op=='locate':
        needle=mail.normalize(str(p.get('q','')))
        need(0<len(needle)<=100,'请输入订单号或邮件主题')
        report=sync(reload=True,needle=needle)
        with mutex:
            matches=[m for m in rows.values() if not m['demo'] and not m['sent'] and
                    any(needle in mail.normalize(m.get(k) or '') for k in ('subject','po','body'))]
        if matches:
            reason=f'找到 {len(matches)} 封匹配的来信，已列在下方。'
        elif report['total']==0:
            reason='163 通过 IMAP 返回了空收件箱。请核对邮件所在文件夹和客户端收信范围。'
        elif report['failed'] or report['oversize'] or report['invalid'] or report['excluded']:
            reason='有来信未成功导入，请查看下方的跳过原因。'
        elif not report['checked']:
            reason='未能读取收件箱邮件头。请确认客户端可访问收件箱，或尝试导入原信。'
        else:
            reason='已读取收件箱，但没有匹配该关键词。请核对主题或导入原信。'
        return dict(reason=reason,report=report,count=len(matches))
    if op=='importMail':
        try:
            raw=base64.b64decode(p.get('eml',''),validate=True)
            need(0<len(raw)<=mail.LIMIT,'原信须小于或等于 2 MB')
            m=mail.parse(raw)
        except Issue:raise
        except Exception:raise Issue('无法读取原信，请使用从 163 导出的 .eml 文件')
        need(m,'无法解析来信，请确认文件格式')
        m['demo']=False;flow.identify(m)
        m['source']='eml'
        with mutex:
            old=rows.get(m['id'])
            need(not old or (not old['demo'] and not old['sent'] and old['subject']==m['subject'] and flow.related(old,m)),'邮件标识有冲突，未导入')
            if not old:
                insert(m)
            elif not old.get('source'):
                for k in ('body','format','sender','recipient','external','att','source'):old[k]=m[k]
                old['rev']+=1
            save()
            return dict(id=m['id'],text='此邮件已有记录，已打开' if old else '已导入并打开原信')
    if op=='sync': sync();return status['info']
    if op=='reload': sync(reload=True);return '已重新读取最近的往来。'+status['info']
    if op=='send' and not rows[p['id']]['demo']:
        need(secret,'请先连接邮箱')
        # Refresh before mailing. Newer/customer changes invalidate the approval.
        sync()
    if op=='audit':
        m=rows[p['id']]
        need(p['rev']==m['rev'] and p['body'].strip(),'正文为空或记录已变化')
        return review(p['body'],m['answers'])
    with mutex:
        if op=='extra':
            need('demo10361' not in rows,'已收到第二次变更');seed(1036,True);save();return '模拟新邮件已到达，原审批停止生效'
        if op=='reset':
            for k in [k for k,x in rows.items() if x['demo']]: del rows[k]
            seed();seed(1042);add_examples();seed_finance();seed_limits();save();return '已重置演示'
        m=rows[p['id']]
        need(not m['sent'] and not m['old'] and not m['closed'] and m['rev']==p['rev'])
        if op=='send': send(m,p);return '模拟成功，未发信' if m['demo'] else 'SMTP 已受理，请核对发件记录'
        if op=='resolve':
            risks=flow.risks(m)
            need(risks and not m.get('submitted') and not m.get('approved'),'没有可处理的限制，或已送审')
            need(all(f['verdict'] not in ('待核实','待反馈') for f in flow.opinions(m).values()),'请先等其他部门补齐反馈')
            choices=p.get('choices',{})
            need(set(choices)==set(risks),'请逐项确认处理方式')
            for k in risks:
                c=choices[k]
                need(c.get('kind') in ('维持原条件','提出替代方案','暂不承诺') and 3<=len(c.get('note','').strip())<=400,'请为每项限制填写具体回复口径')
            m.update(resolution=choices,draft='',analysis=None)
            event(m,'确认回复口径 · '+' / '.join(k+' '+c['kind']+' '+c['note'] for k,c in choices.items()))
        elif op=='reopen':
            k=p['dept']
            need(k in m['tasks'] and m['plan'] and not m.get('submitted') and not m.get('approved'),'请先撤回审批')
            m['answers'].pop(k,None)
            m.setdefault('notes',{})[k]=dict(verdict='待核实',text='跟单员要求补充 · '+p['reason'][:300],time=stamp(),who=ROSTER[role])
            m.update(resolution={},draft='',analysis=None);event(m,k+'重新核实 · '+p['reason'][:300])
        elif op=='withdraw':
            need(m.get('submitted') or m['approved'],'当前未送审')
            m.update(submitted=False,approved=False);event(m,'跟单员撤回审批，等待修改')
        elif op in ('saveDraft','submit'):
            need(not m.get('submitted'),'已送审，请先撤回')
            need(flow.ready(m) and not m['approved'],'请先核实未完成事项与部门限制')
            need(0<len(p['body'].strip())<=5000,'请填写 1 至 5000 字的草稿')
            m['draft']=p['body'].strip()
            if op=='submit' and m.get('analysis'):
                edits='手动修改后提交' if m['draft']!=m['analysis']['body'] else '保留 AI 初稿'
                event(m,'拟信复核 · '+edits)
            if op=='submit':
                m.update(submitted=True,reason='');event(m,'跟单员提交主管审核')
            else:event(m,'保存回复草稿')
        elif op=='urge':
            dep=p.get('dept')
            need(m['plan'] and dep in m['tasks'] and dep not in m['answers'],'该任务无需催办')
            m.setdefault('urged',{})[dep]=stamp()
            event(m,'已提醒 · '+dep+'，已标记在部门待办')
        elif op=='date':
            need(all(not p.get(k) or valid_date(p[k]) for k in ('due','follow')),'日期格式不正确')
            m.update(due=p['due'],follow=p['follow'],evidence='业务员手动调整，原出处见原信')
            event(m,'调整提醒 · 对外 '+(m['due'] or '未定')+' / 内部 '+(m['follow'] or '未定'))
        elif op=='check':
            need(m['pending']=='待核对')
            m['pending']='';event(m,'用户已核实未发送，解除发送锁定')
        elif op=='close':
            m['closed']=True;event(m,'已标记处理完成，不再提醒')
        elif op=='plan':
            need(not m['plan'] and (not p['due'] or valid_date(p['due'])),'日期错误或已分派')
            tasks={k:str(v).strip()[:320] for k,v in p['tasks'].items() if k in DEPTS and str(v).strip()}
            if m.get('carry'):
                need(p.get('carryOK'),'请先确认哪些旧任务还需要继续')
                m['carry']={}
            if p.get('follow'):need(valid_date(p['follow']),'检查内部催办日期')
            if p['due']!=m['due']:m['evidence']='业务员手动调整，原出处见原信'
            if m['hold'] and m.get('previous_id'):event(m,'已按新来信重新确认任务')
            if m.get('ai'):
                diffs=[k for k in DEPTS if m['ai']['tasks'].get(k)!=tasks.get(k)]
                if p['due']!=m['ai']['due']:diffs.append('回复日期')
                event(m,'复核 AI 建议 · '+('调整了'+'、'.join(diffs) if diffs else '保留部门任务与回复日期'))
            m.update(mail_only=False,tasks=tasks,reason='',plan=True,due=p['due'],follow=p.get('follow',''),hold=False);event(m,'业务员核对并分派至 '+('、'.join(tasks) or '主管'))
        elif op=='feedback':
            k=p['dept'];v=p['value'].strip()
            need(m['plan'] and k in m['tasks'] and v,'请选择任务并填写实际可行条件')
            verdict=p.get('verdict','可执行')
            need(verdict in ('可执行','有条件','无法满足','待核实') and len(v)<=600,'请选择可行性并填写具体条件')
            verdict=flow.classify(verdict,v)
            m['resolution']={}
            had_lock=m.get('submitted') or m['approved'] or m['draft']
            m.setdefault('notes',{})[k]=dict(verdict=verdict,text=v,who=ROSTER[role],time=stamp())
            if verdict=='待核实':m['answers'].pop(k,None)
            else:m['answers'][k]=verdict+' · '+v
            m.update(approved=False,submitted=False,draft='',analysis=None)
            event(m,k+'反馈 · '+ROSTER[role]+' · '+verdict+' · '+v+('（原草稿及审批失效）' if had_lock else ''))
        elif op=='approve':
            need(m.get('submitted') and flow.ready(m) and p['body'].strip()==m['draft'] and m['draft'],'仅可批准已提交的原文')
            text=p['body'].strip()
            need(len(text)<=5000,'回复过长，请将正文控制在 5000 字内')
            flags=review(text,m['answers'])
            need(not flags or p.get('explain','').strip(),'以下数字未在部门反馈中出现，请核实并记录依据：'+'、'.join(flags))
            if flags:event(m,'数字例外核验（'+'、'.join(flags)+'） '+p['explain'][:400])
            m.update(approved=True,submitted=False,draft=text);event(m,'主管批准 · '+ROSTER[role]+' · 锁定当前回复')
        elif op=='return':
            need(m.get('submitted') and p['reason'].strip(),'请输入退回理由')
            m.update(approved=False,submitted=False,reason=p['reason'][:300]);event(m,'主管退回修改 · '+p['reason'][:300])
        else: raise Issue('未知操作')
        save();return '已更新'
def loop():
    while True:
        time.sleep(120)
        if secret:
            try: sync()
            except Exception: pass
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,code,data,mime='application/json; charset=utf-8'):
        self.send_response(code);self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'")
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host') not in HOSTS or self.path not in ('/session.js','/','/desk.js','/desk.css','/route.svg'): return self.reply(404,b'')
        file,mime={'/session.js':('session.js','text/javascript'),'/route.svg':('route.svg','image/svg+xml'),'/':('private.html','text/html'),'/desk.js':('desk.js','text/javascript'),'/desk.css':('desk.css','text/css')}[self.path]
        self.reply(200,(ROOT/file).read_bytes(),mime+'; charset=utf-8')
    def do_POST(self):
        if self.path!='/api' or self.headers.get('Host') not in HOSTS or self.headers.get('Origin')!=ORIGIN or not secrets.compare_digest(self.headers.get('X-Token','').encode(),TOKEN.encode()): return self.reply(403,b'{}')
        try:
            n=int(self.headers.get('Content-Length',0));need(0<n<2_700_000,'内容过长')
            result={'result':act(json.loads(self.rfile.read(n)))}
        except Issue as e: result={'error':str(e)}
        except Exception: result={'error':'操作失败，请刷新并核对状态。'}
        self.reply(200,json.dumps(result).encode())
if __name__=='__main__':
    try: http=ThreadingHTTPServer(('127.0.0.1',18765),Handler)
    except OSError: sys.exit('Port 18765 busy. Close the other TradeFlow window first.')
    HOST='127.0.0.1:18765'
    ORIGIN='http://'+HOST;HOSTS={HOST}
    url='http://'+HOST+'/#'+TOKEN
    threading.Thread(target=loop,daemon=True).start()
    print('TradeFlow | Private session. Do not share this link. Ctrl+C to stop.\n'+url,flush=True)
    if '--test' not in sys.argv: webbrowser.open(url)
    try: http.serve_forever()
    except KeyboardInterrupt: pass
