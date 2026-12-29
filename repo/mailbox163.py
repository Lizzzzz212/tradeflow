"""Transport for the connected 163 account. No credentials on disk."""
import email, imaplib, re, smtplib, ssl, hashlib, base64
from html.parser import HTMLParser
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr, getaddresses, parsedate_to_datetime, make_msgid, formatdate
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager

import os
ME=os.environ.get('TF_ADDRESS') or 'demo@example.org'
def single(value):
    try:
        pairs=getaddresses([value]) if value else []
        if len(pairs)!=1:return ''
        a=pairs[0][1].strip()
        if not re.fullmatch(r"[^\s<>@,;]+@[^\s<>@,;]+",a):return ''
        return a.lower()
    except (ValueError,TypeError):return ''

def target(src):
    address=single(src.get('sender'))
    if not address or address!=src.get('peer') or src.get('external') or not address.isascii() or address==ME:
        raise ValueError('请通过原邮箱核实回信地址')
    return address

CN=timezone(timedelta(hours=8))
def now(): return datetime.now(CN)
def stamp(): return now().strftime('%Y-%m-%d %H:%M:%S')
class Plain(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','head'): self.hidden+=1
        if tag in ('p','br','div','li','tr'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('style','script','head'): self.hidden=max(0,self.hidden-1)
    def handle_data(self,d):
        if not self.hidden: self.parts.append(d)
def parse(raw, sent=False):
    m=email.message_from_bytes(raw,policy=policy.default)
    def addresses(k): return [a.lower() for _,a in getaddresses([str(x) for x in m.get_all(k,[])])]
    if sent and addresses('From')!=[ME]:return
    header=', '.join(str(x) for x in m.get_all('To' if sent else 'From',[]))
    peer=single(header)
    label=parseaddr(header)[0] if peer else ''
    unsafe=not peer or not peer.isascii() or peer==ME or bool(m.get('Reply-To') and addresses('Reply-To')!=[peer])
    if sent and m.get('Cc'):peer=''

    part=m.get_body(preferencelist=('plain','html'))
    body=''
    if part:
        try: body=part.get_content()
        except (LookupError,UnicodeError): body=part.get_payload(decode=True).decode('gb18030','replace')
        if part.get_content_type()=='text/html':
            p=Plain(); p.feed(body); body=''.join(p.parts)
    try: date=parsedate_to_datetime(str(m['Date'])).astimezone(CN).strftime('%Y-%m-%d %H:%M:%S')
    except Exception: date=stamp()
    mid=str(m.get('Message-ID','')).strip()
    if not re.fullmatch(r'<[^<>\s]+>',mid): mid=''
    subject=' '.join(str(m.get('Subject','')).split()) or '（无主题）'
    refs=re.findall(r'<[^<>\s]+>',str(m.get('In-Reply-To','')))
    return dict(mid=mid,ref=refs[-1] if refs else '',subject=subject,body=body.replace('\r\n','\n').replace('\r','\n'),
                format=part.get_content_type() if part else 'none',
                source='imap', sender=str(m.get('From','')), recipient=str(m.get('To','')),
                att=[str(z.get_filename() or '未命名附件') for z in m.iter_attachments()],
                date=date,id=hashlib.sha256((mid.encode() or raw)).hexdigest()[:24],
                sent=sent,peer=peer,customer=label or peer or header or '未知联系人',external=unsafe)

@contextmanager
def connect(secret):
    box=imaplib.IMAP4_SSL('imap.163.com',993,ssl_context=ssl.create_default_context(),timeout=20)
    try:
        box.login(ME,secret)
        if 'ID' in box.capabilities:
            box.xatom('ID','("name" "TradeFlow" "version" "0.5" "vendor" "TradeFlow")')
        yield box
    finally:
        try: box.logout()
        except Exception: pass

def sent_folder(box):
    typ,rows=box.list()
    for s in rows or []:
        if not s: continue
        match=re.match(rb'^\((.*?)\)\s+\S+\s+(.+)$',s)
        if not match: continue
        flags,name=match.groups()
        x=name.strip(b'"').lower()
        if b'\\sent' in flags.lower() or x in [b'sent',b'sent items',b'sent messages']+[b'&'+base64.b64encode(n.encode('utf-16-be')).rstrip(b'=').replace(b'/',b',').lower()+b'-' for n in ('已发送','已发邮件','已发送邮件')]:
            return name
LIMIT=2_000_000

def _uid_search(box,*terms):
    try:
        typ,r=box.uid('search',None,*terms)
        if typ=='OK':
            return [int(n) for line in r or [] if isinstance(line,bytes) for n in line.split() if n.isdigit()]
    except imaplib.IMAP4.abort: raise
    except imaplib.IMAP4.error: pass
    return None

def _candidate_headers(box,total,depth,report,needle):
    """Inspect only envelope fields, without relying on the sender search index."""
    candidates={}
    report['checked']=report['matched']=report['other']=0
    if total==0:return candidates
    fields='FROM TO SUBJECT' if needle else 'FROM TO'
    spec='(UID RFC822.SIZE BODY.PEEK[HEADER.FIELDS ('+fields+')])'
    def batch(seq):
        try:
            typ,data=box.fetch(seq,spec)
            return data if typ=='OK' else []
        except imaplib.IMAP4.abort: raise
        except imaplib.IMAP4.error: return []
    def inspect(data):
        for j,part in enumerate(data):
            if not isinstance(part,tuple): continue
            prefix,h=part[:2]
            if j+1<len(data) and isinstance(data[j+1],bytes) and b'(' not in data[j+1]:
                prefix+=b' '+data[j+1]
            uid=re.search(rb'\bUID\s+(\d+)',prefix,re.I)
            size=re.search(rb'\bRFC822.SIZE\s+(\d+)',prefix,re.I)
            if not uid or not h:continue
            try:
                meta=email.message_from_bytes(h,policy=policy.default)
                subject=str(meta.get('Subject',''))
            except Exception:continue
            report['checked']+=1
            hit=needle and needle in normalize(subject)
            report['matched']+=1
            candidates[int(uid[1])]=(int(size[1]) if size else 0,bool(hit))
    if total is not None:
        for end in range(total,max(0,total-depth),-50):
            start=max(1,total-depth+1,end-49)
            inspect(batch(str(start)+':'+str(end)))
    if report['checked']<min(total if total is not None else depth,depth):
        # A server can refuse sequence-number fetches. Fall back to UID addressing.
        ids=_uid_search(box,'ALL')
        if ids is not None and ids:
            report['total']=max(total or 0,len(ids))
            prior=report.copy()
            prior_candidates=candidates.copy()
            report.update(checked=0,matched=0,other=0)
            candidates.clear()
            for n in range(0,min(len(ids),depth),50):
                seq=','.join(str(k) for k in ids[-depth:][n:n+50])
                try:
                    typ,data=box.uid('fetch',seq,spec)
                    if typ=='OK':inspect(data)
                except imaplib.IMAP4.abort: raise
                except imaplib.IMAP4.error: pass
            if report['checked']<prior['checked']:
                report.update(prior)
                candidates.clear(); candidates.update(prior_candidates)
    return candidates

def normalize(s):
    import unicodedata
    return re.sub(r'[\s#.:：—–‑－-]','',unicodedata.normalize('NFKC',s).lower())

def _read(box,uid,size):
    if size>LIMIT:return None,'oversize'
    # Some servers return NO or an empty literal for a partial BODY.PEEK request.
    opts=['(BODY.PEEK[])','(BODY.PEEK[]<0.2000001>)'] if size else ['(BODY.PEEK[]<0.2000001>)']
    if not size:
        try:
            typ,meta=box.uid('fetch',str(uid),'(RFC822.SIZE)')
            z=next((re.search(rb'RFC822.SIZE\s+(\d+)',v,re.I) for v in meta or [] if isinstance(v,bytes) and b'RFC822.SIZE' in v.upper()),None)
            if z:
                if int(z[1])>LIMIT:return None,'oversize'
                opts=['(BODY.PEEK[])','(BODY.PEEK[]<0.2000001>)']
        except imaplib.IMAP4.abort:raise
        except imaplib.IMAP4.error:pass
    for option in opts:
        try: typ,data=box.uid('fetch',str(uid),option)
        except imaplib.IMAP4.abort:raise
        except imaplib.IMAP4.error:continue
        raw=next((v[1] for v in data or [] if isinstance(v,tuple) and v[1]),None)
        if typ=='OK' and raw:
            if len(raw)>LIMIT:return None,'oversize'
            return raw,''
    return None,'failed'

def fetch(box,folder,sent,known,report=None,needle='',deep=False):
    typ,counts=box.select(folder,readonly=True)
    if typ!='OK':raise ValueError('无法读取文件夹')
    gen=(box.response('UIDVALIDITY')[1] or [None])[0] or b'0'
    total=int(counts[0]) if counts and counts[0] and counts[0].isdigit() else None
    if report is None: report={}
    report.update(total=total,matched=0,checked=0,other=0,failed=0,oversize=0,invalid=0,excluded=0,cached=0,read=0)
    ids=_uid_search(box,'ALL')
    report['server']=len(ids) if ids is not None else None
    headers=_candidate_headers(box,total,500 if deep else 50,report,needle) if not sent or total else {}
    if ids is None and not headers and total!=0 and not report['checked']:raise ValueError('邮件检索失败')
    # Add exact matches for a requested PO even when they fall outside the newest 50.
    recent=sorted(set((ids or [])[-50:])|set(headers))[-50:]
    hits=[i for i,(_,match) in headers.items() if match][-50:]
    items=[]
    for uid in sorted(set(recent+hits)):
        key=str(int(sent))+':'+gen.decode()+':'+str(uid)
        if key in known:
            report['cached']+=1;continue
        size=headers.get(uid,(0,False))[0]
        raw,why=_read(box,uid,size)
        if why:
            report[why]+=1;continue
        try: msg=parse(raw,sent)
        except Exception: report['invalid']+=1;continue
        if not msg:
            report['excluded']+=1;continue
        report['read']+=1
        items.append((key,msg))
    return items,sum(report[k] for k in ('failed','oversize','invalid','excluded'))

@contextmanager
def outbound(secret):
    server=smtplib.SMTP_SSL('smtp.163.com',465,timeout=20,context=ssl.create_default_context())
    try:
        server.login(ME,secret)
        yield server
    finally: server.close()
def make_reply(src,body):
    m=EmailMessage(policy=policy.SMTP)
    m['From']=ME; m['To']=target(src)
    m['Subject']=re.sub(r'^(?:re:\s*)*','Re: ',src['subject'],count=1,flags=re.I)
    m['Date']=formatdate(localtime=True); m['Message-ID']=make_msgid(domain='163.com')
    if src['mid']: m['In-Reply-To']=src['mid']; m['References']=src['mid']
    m.set_content(body)
    return m
