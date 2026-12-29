"""Offline tests. No credentials, network traffic or real customer data."""
import tempfile, os, unittest, json
from contextlib import nullcontext
from unittest.mock import patch,MagicMock
tmp=tempfile.TemporaryDirectory()
os.environ['TF_HOME']=tmp.name
import app as a
from mailbox163 import *
PEER='buyer@example.org'
from analysis_engine import local
def raw(mid='<aa@example.com>',sender=PEER,html=False):
    m=EmailMessage();m['From']=sender;m['To']=ME;m['Message-ID']=mid
    m['Subject']='PO-1112 / 报价修改'
    m.set_content('<div>订单</div><script>bad()</script>' if html else 'Can you quote 5,000 units? Please reply by 2027-01-04.',subtype='html' if html else 'plain')
    return m.as_bytes()
class Test(unittest.TestCase):
    def setUp(self):
        a.rows.clear();a.D['known']=[];a.secret='fake';a.api_key='';a.status['smtp']=True
        self.m=a.insert(parse(raw()))
        self.refresh=patch('app.sync');self.sync=self.refresh.start();self.addCleanup(self.refresh.stop)
    def do(self,op,**kw):
        if op=='send':kw.setdefault('recipient',self.m.get('peer'))
        kw.setdefault('role',kw.get('dept','') if op=='feedback' else '主管' if op in ('approve','return') else '跟单员')
        return a.act(dict(op=op,id=self.m['id'],rev=self.m['rev'],**kw))
    def test_parse(self):
        self.assertIn('报价',self.m['subject'])
        self.assertEqual(self.m['due'],'2027-01-04')
        self.assertEqual(set(self.m['tasks']),{'生产','销售'})
        self.assertNotIn('bad()',parse(raw(html=True))['body'])
        self.assertEqual(parse(raw(sender='other@example.org'))['peer'],'other@example.org')
        self.assertIsNone(a.insert(parse(raw())))
    def test_sync(self):
        self.refresh.stop()
        a.rows.clear()
        box=MagicMock()
        box.select.side_effect=lambda f,readonly:('OK',[b'1' if f=='INBOX' else b'0']);box.fetch.return_value=('OK',[(b'1 (UID 2 RFC822.SIZE 400',raw())]);box.response.return_value=('UIDVALIDITY',[b'1'])
        box.uid.side_effect=[('OK',[b'2']),('OK',[(b'2 stuff',raw())]),('OK',[b'']),('OK',[b'2']),('OK',[b''])]
        box.list.return_value=('OK',[b'(\\Sent) "/" "Sent"'])
        with patch('mailbox163.connect',return_value=nullcontext(box)),patch('mailbox163.outbound',return_value=nullcontext(None)):
            a.sync(True);a.sync()
        self.assertEqual(len(a.rows),1)
        self.assertEqual(box.uid.call_count,5)
        self.assertEqual(sent_folder(box),b'"Sent"')
    def plan(self):
        self.do('plan',tasks={'生产':'可否增产'},due='2027-01-04')
        with self.assertRaises(a.Issue):self.do('approve',body='yes')
        self.do('feedback',dept='生产',value='5,000 台 可生产')
        self.do('submit',body='We can supply 5,000 units.')
        self.do('approve',body='We can supply 5,000 units.')
    def test_feedback(self):
        self.plan()
        self.do('feedback',dept='生产',value='pending')
        self.assertFalse(self.m['approved'])
        self.assertFalse(self.m['draft'])
        with self.assertRaises(a.Issue):self.do('return',reason='补充')
        self.assertTrue(self.m['plan'])
    def test_revision(self):
        self.plan()
        n=a.insert(parse(raw('<bb@example.com>')))
        self.assertTrue(self.m['old'] and n['hold'])
        self.assertFalse(self.m['approved'])
        with self.assertRaises(a.Issue):self.do('send',kind='final',confirm=self.m['draft'])
    def test_send(self):
        self.plan()
        srv=MagicMock()
        with patch('mailbox163.outbound',return_value=nullcontext(srv)):
            self.do('send',kind='final',confirm=self.m['draft'])
            m=srv.send_message.call_args[0][0]
            self.assertEqual(m['To'],PEER);self.assertEqual(m['In-Reply-To'],self.m['mid'])
            self.assertEqual(m['Subject'],'Re: '+self.m['subject'])
            with self.assertRaises(a.Issue): self.do('send',kind='final',confirm=self.m['draft'])
            self.assertEqual(srv.send_message.call_count,1)
            self.assertEqual(parse(m.as_bytes(),True)['ref'],self.m['mid'])
    def test_refresh_before_send(self):
        self.plan()
        self.sync.side_effect=lambda:a.insert(parse(raw('<changed@example.org>')))
        with patch('mailbox163.outbound') as server:
            with self.assertRaises(a.Issue):self.do('send',kind='final',confirm=self.m['draft'])
            server.assert_not_called()
    def test_uncertain(self):
        srv=MagicMock();srv.send_message.side_effect=TimeoutError()
        with patch('mailbox163.outbound',return_value=nullcontext(srv)):
            for _ in range(2):
                with self.assertRaises(a.Issue):self.do('send',kind='ack',confirm=a.ACK)
            self.assertEqual(srv.send_message.call_count,1)
    def test_demo_no_network(self):
        a.seed();self.m=a.rows['demo10360']
        with patch('mailbox163.outbound') as server:
            self.do('send',kind='ack',confirm=a.ACK)
            server.assert_not_called()
        self.assertTrue(self.m['ack'])
    def test_ignore_quoted_deadline(self):
        from decisions import latest,supported
        message='Please ship by 2027-01-20.\nOn Friday Bob wrote:\nPlease reply by 2027-01-05.'
        content=latest(message)
        self.assertNotIn('01-05',content)
        self.assertFalse(supported('2027-01-20',content,content))
        self.assertFalse(supported('2027-01-05','Please reply by 2027-01-05.',content))
        text='Please reply by January 18, 2027.'
        self.assertTrue(supported('2027-01-18',text,text))
    def test_number_checks(self):
        from decisions import review
        self.assertEqual(review('5,000 units at 25%',{'财务':'25％','生产':'5000 台'}),[])
        self.assertEqual(review('5,000 units at 20%',{'财务':'25%','生产':'5,000台'}),['20%'])
        self.plan()
        self.do('feedback',dept='生产',value='5000 台')
        with self.assertRaises(a.Issue):self.do('approve',body='8000 units')
    def test_carry(self):
        self.plan()
        self.m=a.insert(parse(raw('<new@example.org>')))
        self.assertIn('生产',self.m['carry'])
        with self.assertRaises(a.Issue):self.do('plan',tasks={},due='')
        self.do('plan',tasks={'生产':'check'},due='2027-01-03',carryOK=True,follow='2027-01-01')
        self.assertEqual(self.m['follow'],'2027-01-01')
    def test_evidence(self):
        from decisions import validated
        items,warnings=validated({'items':[{'field':'单价','after':'15 USD','quote':'quote invented'}]},'Please confirm.')
        self.assertFalse(items)
        self.assertTrue(warnings)
    def test_board(self):
        a.add_examples()
        self.m=a.rows['sample1028']
        self.do('return',reason='请核价')
        self.assertTrue(self.m['plan'])
        self.do('submit',body=self.m['draft'])
        self.do('approve',body=self.m['draft'])
        self.assertTrue(self.m['approved'])
        self.m=a.rows['sample1032']
        self.do('urge',dept='物流')
        self.assertTrue('物流' in self.m['urged'])
        self.do('date',due='2027-03-04',follow='2027-03-02')
        self.assertEqual(self.m['due'],'2027-03-04')
    def test_disabled_legacy_ops(self):
        for op in ['key','analyze','draft']:
            with self.assertRaises(a.Issue):self.do(op)
    def test_copy_and_merge(self):
        self.plan()
        srv=MagicMock()
        with patch('mailbox163.outbound',return_value=nullcontext(srv)):
            self.do('send',kind='final',confirm=self.m['draft'])
        sent=parse(srv.send_message.call_args[0][0].as_bytes(),True)
        self.assertEqual(a.rows[sent['id']]['body'],self.m['draft'])
        a.insert(sent)
        self.assertEqual(len(a.rows),2)
        self.assertEqual(a.rows[sent['id']]['source'],'imap')
    def test_long_body_reload(self):
        m=EmailMessage();m['From']=PEER;m['To']=ME;m['Message-ID']='<a2@demo.org>'
        m['Subject']='QQ 测试客户 PO 5826'
        m.set_content('Dear Jing,\n\n'+'abc\n'*5500+'END OF MAIL')
        parsed=parse(m.as_bytes())
        old=a.insert(dict(parsed))
        self.assertIn('END OF MAIL',old['body'])
        self.assertEqual(old['po'],'PO-5826')
        old['source']='';old['body']=old['body'][:18000]
        a.insert(parsed)
        self.assertTrue(old['body'].endswith('END OF MAIL\n'))
        self.assertEqual(old['source'],'imap')
        self.assertEqual(len(a.rows),2)
    def test_order_isolation(self):
        a.seed();a.seed(1036,True)
        one=a.insert(dict(parse(raw('<o@x>')),subject='PO-1036'))
        two=a.insert(dict(parse(raw('<t@x>')),subject='Re: PO5826',ref=one['mid']))
        self.assertEqual(two['po'],'PO-5826')
        self.assertFalse(one['old'] or one['hold'] or two['hold'])
        self.assertTrue(a.rows['demo10360']['old'])
        self.assertEqual(a.order_numbers({'subject':'5826'}),['5826'])
        self.assertEqual(a.order_numbers({'subject':'订单PO－5826'}),['5826'])
    def test_draft_saved_before_review(self):
        self.do('plan',tasks={},due='')
        self.do('saveDraft',body='Please confirm.')
        self.assertEqual(self.m['draft'],'Please confirm.')
        self.assertFalse(self.m['approved'])
        self.do('submit',body=self.m['draft'])
        self.do('approve',body=self.m['draft'])
        with self.assertRaises(a.Issue):self.do('saveDraft',body='changed')
    def fakebox(self,sender=PEER):
        box=MagicMock()
        box.select.return_value=('OK',[b'1'])
        box.response.return_value=('UIDVALIDITY',[b'4'])
        box.list.return_value=('OK',[])
        m=EmailMessage();m['From']=sender;m['To']=ME;m['Message-ID']='<5826@qq.com>'
        m['Subject']='QQ 测试客户 PO-5826'
        m.set_content('Is the price still valid?\nPlease reply by 2026-12-30.')
        body=m.as_bytes()
        box.fetch.return_value=('OK',[(b'1 (RFC822.SIZE 405 BODY[HEADER.FIELDS (FROM TO SUBJECT)] {95}',body.split(b'\n\n')[0]),b' UID 7)'])
        def uid(op,*args):
            if op=='search':return ('OK',[b''])
            if args[0]!='7':raise AssertionError(args)
            return ('OK',[(b'1 (UID 7 BODY[] {405}',body),b')'])
        box.uid.side_effect=uid
        return box,body

    def test_search_index_miss_and_cache(self):
        self.refresh.stop()
        box,_=self.fakebox()
        a.D['known']=['0:4:7']
        with patch('mailbox163.connect',return_value=nullcontext(box)):
            report=a.sync()
            self.assertEqual(report['cached'],1)
            result=self.do('locate',q='5826')
            self.assertEqual(result['count'],1)
            self.assertEqual(result['report']['server'],0)
            self.assertEqual(result['report']['matched'],1)
            self.assertEqual(self.do('locate',q='PO 5826')['count'],1)
            self.assertEqual(len(a.rows),2)
            self.assertEqual(a.sync()['cached'],1)
        self.assertTrue(box.select.call_args.kwargs['readonly'])
        self.assertIn('PEEK',box.fetch.call_args.args[1])

    def test_other_sender_body(self):
        self.refresh.stop()
        box,_=self.fakebox('other@qq.com')
        with patch('mailbox163.connect',return_value=nullcontext(box)):
            result=self.do('locate',q='5826')
        self.assertEqual(result['report']['other'],0)
        self.assertEqual(result['count'],1)
        self.assertEqual(box.uid.call_count,2)

    def test_retry_unreadable(self):
        self.refresh.stop()
        box,body=self.fakebox()
        box.uid.side_effect=[('OK',[b'']),('NO',[]),('NO',[]),('OK',[b'']),('NO',[]),('OK',[(b'1 (UID 7',body)])]
        with patch('mailbox163.connect',return_value=nullcontext(box)):
            self.assertEqual(a.sync()['failed'],1)
            self.assertFalse(a.D['known'])
            self.assertEqual(a.sync()['read'],1)
            self.assertEqual(a.D['known'],['0:4:7'])

    def test_import_eml(self):
        box,body=self.fakebox()
        m=self.do('importMail',eml=base64.b64encode(body).decode())
        x=a.rows[m['id']]
        self.assertEqual(x['source'],'eml')
        self.assertEqual(x['po'],'PO-5826')
        self.do('importMail',eml=base64.b64encode(body).decode())
        self.assertEqual(len(a.rows),2)
        with self.assertRaises(a.Issue):self.do('importMail',eml=base64.b64encode(raw(sender='alias@qq.com')).decode())
        a.insert(parse(body))
        self.assertEqual(x['source'],'imap')
        self.assertEqual(len(a.rows),2)

    def test_smtp_issue_still_reads(self):
        self.refresh.stop()
        box,_=self.fakebox()
        with patch('mailbox163.connect',return_value=nullcontext(box)),patch('mailbox163.outbound',side_effect=TimeoutError):
            self.do('connect',secret='dummy')
            self.assertFalse(a.status['smtp'])
            self.assertEqual(a.status['report']['read'],1)

    def test_zero_visible(self):
        self.refresh.stop()
        box,_=self.fakebox()
        box.select.return_value=('OK',[b'0'])
        with patch('mailbox163.connect',return_value=nullcontext(box)):
            self.assertIn('空收件箱',self.do('locate',q='5826')['reason'])
        box.fetch.assert_not_called()

    def test_finance_queue_and_rules(self):
        self.do('plan',tasks={'财务':'确认预付下限','生产':'确认数量'},due='2027-01-04')
        with self.assertRaises(a.Issue):self.do('feedback',role='财务',dept='生产',value='OK')
        with self.assertRaises(a.Issue):self.do('feedback',role='跟单员',dept='财务',value='OK')
        self.do('feedback',role='财务',dept='财务',verdict='待核实',value='需确认')
        self.assertNotIn('财务',self.m['answers'])
        self.do('feedback',role='财务',dept='财务',verdict='有条件',value='最低接受25%')
        view=self.do('state',role='财务')
        self.assertNotIn('body',view['rows'][0])
        self.assertNotIn('生产',str(view['rows'][0]))
        self.assertEqual(self.do('state',role='物流')['rows'],[])
        self.assertEqual(self.do('state',role='主管')['rows'],[])
        self.assertIn('25%',self.m['answers']['财务'])
        with self.assertRaises(a.Issue):self.do('submit',body='Premature.')
        self.do('feedback',role='生产',dept='生产',value='5000可执行')
        self.do('resolve',choices={'财务':{'kind':'提出替代方案','note':'最低预付25%'}})
        self.do('submit',body='We can do 25%.')
        with self.assertRaises(a.Issue):self.do('approve',role='主管',body='Wrong body')
        with self.assertRaises(a.Issue):self.do('approve',role='财务',body=self.m['draft'])
        self.do('return',reason='确认余款',role='主管')
        self.assertEqual(len(self.m['answers']),2)
        self.assertTrue(self.m['draft'])
        self.do('submit',body='We can accept 25%.')
        self.do('approve',role='主管',body=self.m['draft'])
        self.do('feedback',role='财务',dept='财务',value='仅30%')
        self.assertFalse(self.m['approved'] or self.m['draft'] or self.m['submitted'])
    def test_ai_evidence_and_meter(self):
        self.do('setAI',key='dummy-credential')
        with self.assertRaises(a.Issue):self.do('extract')
        q='Can you quote 5,000 units?'
        obj=dict(action='确认增量',items=[dict(field='数量',after='6000 units',quote=q)],tasks={'生产':dict(task='确认5000台',quote=q),'销售':dict(task='核价',quote='made up')},due='2030-01-01',evidence='fake')
        http=MagicMock()
        def reply(data):
            http.status=200
            http.read.return_value=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(data)}}],'usage':{'total_tokens':430}}).encode()
        with patch('intelligence.http.client.HTTPSConnection') as transport:
            transport.return_value.getresponse.return_value=http
            reply(obj)
            self.do('extract',confirm=True)
            self.assertEqual(self.m['ai']['items'],[])
            self.assertFalse(self.m['ai']['due'])
            self.assertEqual(list(self.m['tasks']),['生产'])
            self.assertEqual(a.D['runs4'][-1]['total_tokens'],430)
            self.do('plan',tasks=self.m['tasks'],due=self.m['due'])
            with self.assertRaises(a.Issue):self.do('compose',confirm=True)
            self.do('feedback',role='生产',dept='生产',value='可做5000台')
            reply(dict(brief='误承诺',risks=['数字不符'],body='We can supply 8000 units.'))
            self.do('compose',confirm=True)
            self.assertIn('8000',self.m['analysis']['flags'])
            self.assertFalse(self.m['approved'])
            self.assertNotIn('dummy-credential',str(a.D)+str(self.do('state')))
            req=json.loads(transport.return_value.request.call_args.kwargs['body'])
            self.assertIn('可做5000台',req['messages'][1]['content'])
            self.assertEqual(req['model'],'deepseek-flash')
            http.status=402
            with self.assertRaisesRegex(a.Issue,'余额'):self.do('compose',confirm=True)
            self.assertIn('8000',self.m['draft'])
            self.assertFalse(a.D['runs4'][-1]['ok'])
    def test_ai_stale(self):
        self.do('setAI',key='dummy-credential')
        def late(*_):
            a.insert(parse(raw('<newreal@demo>')))
            return dict(action='确认',tasks={},items=[])
        with patch('intelligence.request',side_effect=late):
            with self.assertRaises(a.Issue):self.do('extract',confirm=True)
        self.assertNotIn('ai',self.m)
    def test_unsupported_approval(self):
        self.do('plan',tasks={},due='')
        self.do('submit',body='We offer 20%.')
        with self.assertRaises(a.Issue): self.do('approve',role='主管',body=self.m['draft'])
        self.do('approve',role='主管',body=self.m['draft'],explain='人工核对正式授权')
        self.assertTrue(self.m['approved'])

    def test_other_sender_reply_locked(self):
        self.m=a.insert(parse(raw('<y@y.net>','Tina <tina@buyer.example>')))
        self.plan()
        srv=MagicMock()
        with patch('mailbox163.outbound',return_value=nullcontext(srv)):
            with self.assertRaises(a.Issue):self.do('send',kind='final',confirm=self.m['draft'],recipient=PEER)
            srv.send_message.assert_not_called()
            self.do('send',kind='final',confirm=self.m['draft'])
            receipt=srv.send_message.call_args
            self.assertEqual(receipt.kwargs['to_addrs'],['tina@buyer.example'])
            self.assertEqual(receipt.args[0]['To'],'tina@buyer.example')
        self.assertEqual(self.m['customer'],'Tina')
    def test_unsafe_reply(self):
        self.m=a.insert(parse(b'Reply-To: alt@example.org\n'+raw('<t@buyer.example>','tina@buyer.example')))
        self.assertTrue(self.m['external'])
        self.plan()
        with self.assertRaises(a.Issue):self.do('send',kind='final',confirm=self.m['draft'])
    def test_contacts_and_history(self):
        a.insert(parse(raw('<other@x>','other@example.org')))
        self.assertFalse(self.m['old'])
        msg=parse(raw('<history@t>'))
        msg.update(subject='PO-5544 / Previous invoice',date='2026-01-01 11:00:00')
        a.insert(msg)
        self.m=a.insert(parse(raw('<t@new>')))
        self.do('plan',tasks={'生产':'核实供应量'},carryOK=True,due='')
        r=self.do('correspondence',role='生产')
        self.assertEqual(len(r['same']),2)
        self.assertEqual(len(r['previous']),1)
        self.assertTrue(all(m['peer']==PEER for m in r['same']+r['previous']))
        self.assertIn('Please reply',r['same'][0]['body'])
        with self.assertRaises(a.Issue):self.do('correspondence',role='财务')
    def test_unactionable(self):
        self.do('plan',tasks={'销售':'核实价格'},due='')
        self.do('feedback',dept='销售',value='？何意味',verdict='可执行')
        self.assertFalse(self.m['answers'])
        self.assertEqual(self.m['notes']['销售']['verdict'],'待核实')
        with self.assertRaises(a.Issue):self.do('submit',body='Price confirmed.')
    def test_constraints(self):
        self.do('plan',tasks={'生产':'数量','物流':'装运','财务':'付款','销售':'价格'},due='')
        for k,v,d in [('生产','可以生产3000台，截止日期需要延长','可执行'),('物流','装运日不可更改，信用证已提交审核','无法满足'),('财务','最低接受25%','可执行'),('销售','？何意味','可执行')]:
            self.do('feedback',dept=k,value=v,verdict=d)
        row=a.flow.view(self.m)
        self.assertTrue(row['blocked'])
        self.assertEqual([row['opinions'][k]['verdict'] for k in ['生产','物流','财务','销售']],['有条件','无法满足','有条件','待核实'])
        for op in ['submit','approve','compose']:
            with self.assertRaises(a.Issue):self.do(op,body='yes',preview=True)
        with self.assertRaises(a.Issue):self.do('resolve',choices={})
        self.do('feedback',dept='销售',value='原报价有效')
        with self.assertRaises(a.Issue):self.do('submit',body='yes')
        c={k:dict(kind='暂不承诺',note='维持原有条款') for k in row['issues']}
        self.do('resolve',choices=c)
        self.assertEqual(self.do('compose',preview=True)['resolution'],c)
        self.do('submit',body='The original shipment date stands.')
        self.do('approve',body=self.m['draft'])
        self.do('feedback',dept='物流',verdict='无法满足',value='仍不可更改')
        self.assertFalse(self.m['approved'] or self.m['draft'] or self.m['resolution'])
        self.assertTrue(a.flow.unresolved(self.m))
        self.do('reopen',dept='物流',reason='核对船期')
        self.assertNotIn('物流',self.m['answers'])
    def test_limits_demo(self):
        a.seed_limits()
        self.m=a.rows['trial7816b']
        thread=self.do('correspondence',role='生产')
        self.assertEqual([r['id'] for r in thread['same']],['trial7816b','trial7816a'])
        self.assertEqual([r['id'] for r in thread['previous']],['trial7602'])
        self.assertTrue(a.flow.unresolved(self.m))
        choices={k:dict(kind='暂不承诺',note='暂不改动') for k in a.flow.risks(self.m)}
        with self.assertRaises(a.Issue):self.do('resolve',choices=choices)
        self.do('feedback',dept='销售',value='单价保持不变')
        self.do('resolve',choices=choices)
        self.assertTrue(a.flow.ready(self.m))
    def test_explicit_denial_kept(self):
        self.assertEqual(a.flow.classify('无法满足','无法满足，具体下一班船尚不确定'),'无法满足')
    def test_mail_without_po(self):
        m=parse(raw('<a@y>','support@example.net'));m['subject']='Notification'
        self.m=a.insert(m)
        self.assertTrue(self.m['mail_only'])
        self.do('plan',tasks={'财务':'核对'},due='')
        self.assertFalse(self.m['mail_only'])
    def test_customer_cross_reference_and_same_id(self):
        m=parse(raw(sender='other@example.net'))
        m.update(ref=self.m['mid'],subject='Re: Info')
        r=a.insert(m)
        self.assertNotEqual(r['id'],self.m['id'])
        self.assertFalse(r['po'])
        self.assertFalse(self.m['old'])
        self.assertEqual(len(a.rows),2)

if __name__=='__main__':unittest.main(verbosity=2)
