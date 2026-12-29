const $=s=>document.querySelector(s),home=$('#home'),modal=$('#modal'),E=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
if(location.hash){sessionStorage.tf=location.hash.slice(1);history.replaceState(null,'','/')}
let S,m,tab=0,sel='',demo=sessionStorage.tfMode==='demo',filter=0,busy=false,dirty=false,timer,query=''
const names=['今日工作台','往来邮件','截止日历','协作审批','历史记录','连接设置']
const paths=['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','M2 5h20v14H2z M2 6l10 7L22 6','M3 5h18v16H3z M7 2v6M17 2v6M3 10h18M8 15h4','M5 4h14v17H5z M9 2h6v4H9z M8 13l3 3 6-6','M3 11a9 9 0 1 1 2 7M3 5v6h6M12 6v6l4 2','M2 6h6m4 0h10M2 17h10m4 0h6M8 4h4v4H8zM12 15h4v4h-4z']
const icon=i=>'<svg viewBox="0 0 24 24" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[i]+'"/></svg>'
const btn=(op,txt,cl='',attrs='')=>'<button class="'+cl+'" data-op="'+op+'" '+attrs+'>'+txt+'</button>'
const badge=(s,c='')=>'<span class="badge '+c+'">'+E(s)+'</span>'
const box=(title,content)=>{modal.innerHTML='<div class="between"><h2>'+title+'</h2>'+btn('cancel','关闭','mini')+'</div>'+content+'<p class="notice warn" id="err" hidden></p>';modal.showModal()}
function toast(s){if(modal.open){$('#err').textContent=s;$('#err').hidden=false;return}$('#toast').textContent=s;$('#toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('#toast').hidden=true,4500)}
const loadNode=$('#load')
let role=sessionStorage.tfRole||'跟单员',handoff='',roleFilter='all',pendingAI=''
function chooseRole(){
 box('选择演示身份','<p class="sub">当前身份为 '+E(S.roster[role])+'。选择新身份将退出当前工作空间。仅限当前工作区模拟。</p><div class="staffGrid">'+Object.entries(S.roster).map(([k,v])=>btn('switchRole','<b>'+k+'</b><small>'+E(v)+'</small>',role===k?'selected':'','data-k="'+k+'"')).join('')+'</div>')
}
function aiSettings(){
 const runs=S.runs||[],sum=k=>runs.reduce((a,r)=>a+(r[k]||0),0)
 box('DeepSeek 设置','<section class="block"><div class="between"><h3>'+E(S.model)+'</h3>'+badge(S.ai?'已填密钥':'未配置',S.ai?'green':'amber')+'</div><p class="sub">仅在确认拆解或拟信时调用，按平台实际用量付费。密钥只保存在当前工作区进程，结束程序后清除。</p><label>DeepSeek API Key</label><input id="dskey" type="password" autocomplete="off" placeholder="粘贴密钥，请勿截图"><div class="flex footer">'+btn('setAI',S.ai?'更换密钥':'保存密钥','primary')+(S.ai?btn('offAI','清除密钥'):'')+'</div></section><section class="block"><h3>当前工作区调用记录</h3><small>最近 '+runs.length+' 次 · 输入 '+sum('prompt_tokens')+' / 输出 '+sum('completion_tokens')+' tokens。未返回的用量不计入，费用以平台为准。</small>'+runs.slice(-6).reverse().map(r=>'<div class="run"><b>'+E(r.po)+' · '+E(r.operation)+'</b>'+badge(r.ok?'成功':'未采用',r.ok?'green':'amber')+'<small>'+E(r.when)+' · '+E(r.scope)+' · '+(r.total_tokens??'—')+' tokens</small></div>').join('')+'</section>')
}
async function aiPreview(kind){
 if(!S.ai){if(dirty&&!confirm('更改密钥会清空未保存的编辑。继续吗？'))return;aiSettings();return}
 if(dirty&&!confirm('运行成功后会替换当前编辑。先保留手工修改请取消。仍要继续吗？'))return
 if(kind==='compose'&&m.draft&&!dirty&&!confirm('新草稿会替换已保存的文字，继续吗？'))return
 busy=true
 try{
   const data=await call(kind,{id:m.id,rev:m.rev,preview:true})
   pendingAI=kind
   const keys={current:'最新正文',subject:'主题',received:'来信时间',previous:'上一封正文节选',previous_date:'上封时间',previous_answers:'历史反馈',answers:'本轮反馈',tasks:'核实任务',reason:'退回意见',resolution:'确认的回复方式',verified_quotes:'引文'}
   box(kind==='compose'?'AI 汇总与拟信':'AI 拆解来信','<div class="notice">将以下内容交给 DeepSeek 处理一次，可能产生费用。请只使用获准的测试资料。不会自动分派或发信。</div><div class="preview">'+Object.entries(data).filter(([k,v])=>v&&Object.keys(v).length).map(([k,v])=>'<b>'+keys[k]+'</b><pre>'+E(typeof v==='string'?v:JSON.stringify(v,null,2))+'</pre>').join('')+'</div><div class="footer">'+btn('runAI','确认调用一次','primary')+'</div>')
 }catch(err){toast(err.message)}finally{busy=false}
}
function aiBlock(x){
 let a=x.ai
 if(!a)return '<div class="block between"><span><b>本地建议</b><small>用客户原句核实变化与期限</small></span>'+btn('extract','AI 拆解来信','smart')+'</div>'
 return '<section class="block intel"><div class="between"><b>DeepSeek · 待核实</b>'+btn('extract','重新拆解','bare')+'</div><p>'+E(a.changes||a.action)+'</p>'+a.warnings.map(v=>'<p class="risk">'+E(v)+'</p>').join('')+
 '<details><summary>核对原句与日期</summary>'+a.items.map(v=>'<div class="cite"><b>'+E(v.field)+' · '+E(v.status)+'</b> '+E(v.before?v.before+' → ':'')+E(v.after)+'<small>'+E(v.quote)+'</small></div>').join('')+Object.entries(a.quotes).map(([k,v])=>'<div class="cite">'+E(k)+'<small>'+E(v)+'</small></div>').join('')+(a.due?'<div class="cite">'+E(a.due)+'<small>'+E(a.evidence)+'</small></div>':'<small>未确认明确回复日期。</small>')+(x.original?'<div class="cite"><b>运行前的本地建议</b><small>'+E(Object.keys(x.original.tasks).join('、')||'未匹配部门')+' · 回复日 '+E(x.original.due||'未定')+'</small></div>':'')+'</details></section>'
}
function brief(x){
 const a=x.analysis
 return a?'<section class="block intel"><b>AI 意见 · 仅供内部核对</b><p>'+E(a.brief)+'</p>'+a.risks.map(v=>'<p class="risk">'+E(v)+'</p>').join('')+(a.flags.length?'<p class="risk">初稿中未匹配反馈的数字　'+E(a.flags.join('、'))+'</p>':'')+'<small>基于生成时的反馈，修改后请重新核对正文。</small></section>':''
}
function staffDetail(x){
 const mgr=role==='主管'
 let title='<div class="intro"><div class="eyeline">'+orderTitle(x)+'　/　'+E(role)+'</div><h2>'+E(mgr?'审核客户回复':x.po||'协作事项')+'</h2></div>'
 if(mgr)return title+mailHistory(x)+'<div class="block"><h3>部门意见</h3>'+responses(x)+'</div>'+restrictions(x)+brief(x)+
 '<section class="block"><div class="between"><h3>送审正文</h3>'+btn('verify','核对数字','mini')+'</div><textarea id="draft" rows="9" readonly>'+E(x.draft)+'</textarea><small>批准后交回跟单员发送</small></section><div class="dock">'+btn('return','退回修改')+btn('approve','批准回复','primary')+'</div>'
 const f=x.feedback||{},examples={'财务':'如：最低接受 25% 预付款，余款安排不变','生产':'如：可生产 5000 台，最早 1 月 8 日完工','销售':'请填写可执行的报价、币种及有效期','物流':'请区分装运日和预计到港日'}
 return title+'<div class="block"><h3>本次要核实的事项</h3><p>'+E(x.task)+'</p></div><div class="datesHint">部门反馈提醒　'+E(x.follow||'未指定')+'　　对客回复　'+E(x.due||'未指定')+'</div>'+
 mailHistory(x)+
 '<div class="block"><h3>'+role+'意见</h3><label>可行性</label><select id="verdict">'+['','可执行','有条件','无法满足','待核实'].map(t=>'<option value="'+t+'" '+(t===f.verdict?'selected':'')+'>'+(t||'请选择')+'</option>').join('')+'</select><label>具体条件或可用替代方案</label><textarea maxlength="600" rows="5" id="answer" placeholder="'+E(examples[role])+'">'+E(f.text||x.answer)+'</textarea><small>反馈将交给跟单员，客户不会收到这段话。选「待核实」会保留待办。</small></div>'+
 (x.answer?'<p class="warning">修改意见将撤销现有草稿与审批。</p>':'')+'<div class="dock">'+btn('feedback',x.answer?'更新并通知跟单员':'提交给跟单员','primary')+'</div>'
}
const modeStatus=v=>v==='无法满足'?'red':v==='可执行'?'green':v==='有条件'||v==='待核实'?'amber':''
function decisionTags(x){
 return Object.entries(x.opinions||{}).map(([k,f])=>badge(k+' · '+f.verdict,modeStatus(f.verdict))).join('')
}
function restrictions(x){
 return Object.keys(x.resolution||{}).length?'<section class="block limits"><h3>本次回复边界</h3>'+Object.entries(x.resolution).map(([k,c])=>'<p><b>'+E(k)+' · '+E(c.kind)+'</b>　'+E(c.note)+'</p>').join('')+'</section>':''
}
function exceptionPanel(x){
 const pending=Object.entries(x.opinions).filter(([k,v])=>['待核实','待反馈'].includes(v.verdict))
 if(pending.length)return titleBlock(x,'先补齐部门反馈')+miniMail(x)+
 '<section class="block"><h3>还需补充</h3>'+pending.map(([k,f])=>'<div class="request"><div class="between"><b>'+k+' · '+f.verdict+'</b>'+btn('urge','提醒部门','mini','data-dept="'+k+'"')+'</div><p>'+E(f.text||x.tasks[k])+'</p>'+(x.urged?.[k]?'<small>已提醒 '+E(x.urged[k])+'</small>':'')+'</div>').join('')+'</section>'+
 '<section class="block limits"><h3>已知限制</h3><small>补齐反馈后，逐项确认如何回复客户。当前已暂停拟信与送审。</small>'+x.issues.map(k=>'<div class="conflict"><div class="between"><b>'+k+'　'+badge(x.opinions[k].verdict,modeStatus(x.opinions[k].verdict))+'</b>'+btn('reopen','请重新核实','mini','data-dept="'+k+'"')+'</div><p>'+E(x.opinions[k].text)+'</p></div>').join('')+'</section>'+received(x,true)+datesHint(x)+actionMenu(x)
 return titleBlock(x,'先处理履约限制')+miniMail(x)+
 '<section class="block limits"><h3>客户要求暂不能全部答应</h3><small>请根据部门意见逐项确定如何回复。也可以请相关部门补充信息。</small>'+
 x.issues.map((k,i)=>{const f=x.opinions[k];return '<div class="conflict"><div class="between"><strong>'+k+'　'+badge(f.verdict,modeStatus(f.verdict))+'</strong>'+btn('reopen','请重新核实','mini','data-dept="'+k+'"')+'</div><p>'+E(f.text)+'</p><select id="way'+i+'" aria-label="'+k+'处理方式"><option value="">选择回复方式</option><option>维持原条件</option><option>提出替代方案</option><option>暂不承诺</option></select><textarea rows="2" maxlength="400" id="note'+i+'" placeholder="写明要告知客户的限制或替代条件"></textarea></div>'}).join('')+'</section>'+
 received(x,true)+datesHint(x)+actionMenu(x)+'<div class="dock"><small>不改变部门原意见</small>'+btn('resolve','保存回复方式','primary')+'</div>'
}
let thread=null
function mailHistory(x,open=false){
 if(!thread||thread.id!==x.id)return '<div class="block">正在读取客户往来…</div>'
 const current=thread.same.find(y=>y.id===x.id),others=thread.same.filter(y=>y.id!==x.id)
 function past(list,empty){
    return list.map(y=>'<details class="pastMail"><summary><small>'+E(y.date)+'　'+(y.sent?'我方回复':'客户来信')+'</small>'+E(y.subject)+'</summary>'+bodyHTML(y)+'</details>').join('')||'<small>'+empty+'</small>'
 }
 return '<section class="block contextMail"><h3>客户与订单</h3><div class="contextId"><b>'+E(person(x))+'</b><small>'+E(x.peer||'演示客户')+'</small></div>'+
 (current?'<details class="nowMsg" open><summary>本次来信 · 展开或收起全文</summary>'+bodyHTML(current)+'</details>':'')+
 '<details '+(open?'open':'')+'><summary>同一订单的其他往来　'+others.length+'</summary>'+past(others,'当前工作区尚无该订单的其他邮件。')+'</details>'+
 '<details><summary>同一客户的历史订单邮件　'+thread.previous.length+'</summary>'+past(thread.previous,'当前工作区尚无该客户其他已识别的历史订单。')+'</details></section>'
}
function staffHome(){
 const mgr=role==='主管',pool=S.rows.filter(x=>x.demo===demo)
 const rows=pool.filter(x=>!query||[x.po,x.customer,x.peer,x.task,x.subject].join(' ').toLowerCase().includes(query.toLowerCase()))
 const current=rows.filter(x=>!x.archived),todo=current.filter(x=>!x.answer),done=rows.filter(x=>x.answer||x.feedback?.who===S.roster[role]&&x.archived)
 const byTime=(a,b)=>(a.follow||a.due||'9999').localeCompare(b.follow||b.due||'9999')
 const pages=mgr?[[0,'主管审批'],[1,'客户往来'],[2,'截止日历']]:[[0,role+'待办'],[1,'客户往来'],[2,'截止日历'],[4,'反馈记录']]
 if(!pages.some(([i])=>i===tab))tab=0
 let title=pages.find(([i])=>i===tab)[1]
 m=pool.find(x=>x.id===sel)
 if(!m)drawer=false
 $('#nav').innerHTML=pages.map(([i,t])=>btn('tab',icon(i)+t,tab===i?'on':'','data-i="'+i+'"')).join('')
 $('#connection').textContent=demo?'演示样本':'部门工作空间'
 $('#account').hidden=true;$('#aiBtn').hidden=true
 const cards=[['待处理',todo.length,3,'todo'],['截至明日',todo.filter(x=>(x.follow||x.due)&&(x.follow||x.due)<=dateAdd(S.today,1)).length,2,'near'],['已反馈',done.length,4,'done']]
 const desk='<div class="stats roleStats">'+cards.map(([t,n,i,v])=>btn('staffFilter','<div><span>'+t+'</span><br><b>'+String(n).padStart(2,'0')+'</b></div><div class="glyph">'+icon(i)+'</div>','tile '+(roleFilter===v?'on':''),'data-v="'+v+'"')).join('')+'</div>'
 let list=tab===4?done:tab===1?rows:roleFilter==='done'?done:roleFilter==='near'?todo.filter(x=>(x.follow||x.due)&&(x.follow||x.due)<=dateAdd(S.today,1)):roleFilter==='todo'?todo:current
 let content=''
 if(tab===2){
   content=cal(todo.map(x=>({...x,plan:false,action:x.task||x.subject,answers:{},tasks:{},follow:x.follow||''})))
 }else{
   let table='<div class="sheet"><div class="bar"><h2>'+(tab===1?'按任务查看来信与历史':tab===4?'我的反馈':mgr?'待我审核':'分派给我的任务')+'　'+list.length+'</h2>'+searchBtn()+'</div>'
   table+=list.slice().sort(tab===4?(a,b)=>(b.feedback?.time||b.date).localeCompare(a.feedback?.time||a.date):byTime).map(x=>{
     let value=x.feedback?.verdict||'待反馈'
     return openButton(x,identity(x)+'<span><b>'+E(tab===1||mgr?x.subject:tab===4?x.feedback?.text||'任务已结束':x.task)+'</b><small>'+E(tab===4?x.feedback?.time||x.date:tab===1?x.date:'反馈提醒 '+(x.follow||'未定')+'　对客回复 '+(x.due||'未定'))+'</small></span>'+badge(x.archived?'已归档':mgr?'待审批':x.urge&&!x.answer?'已催办':value,x.archived?'':modeStatus(value)),'record staffRow')
   }).join('')||none('暂无匹配的事项')
   content=(tab===0&&!mgr?desk:'')+table+'</div>'
 }
 home.innerHTML='<div class="between pageTitle"><div><h1>'+title+'</h1><p class="sub">'+E(S.roster[role])+'　/　'+S.today+'</p></div>'+(tab===0&&!mgr?btn('staffFilter','全部任务',roleFilter==='all'?'on':'','data-v="all"'):'')+'</div>'+content+
 (drawer?'<div class="veil" data-op="back"></div><article class="drawer" id="details"><div class="between drawerTop"><b>'+role+' · '+E(S.roster[role])+'</b>'+btn('back','关闭 ×','mini')+'</div>'+(tab===1||tab===4||xArchived(m)?titleBlock(m,m.subject)+mailHistory(m,true)+(m.feedback?.text?'<section class="block"><h3>我的反馈 · '+E(m.feedback.verdict)+'</h3><p>'+E(m.feedback.text)+'</p></section>':''):staffDetail(m))+'</article>':'')
 dirty=false
}
function xArchived(x){return !!x.archived}
function skeleton(text){
 return '<section class="ghost" role="status"><small>'+E(text)+'</small><div class="skhead"></div><div class="skcards"><i></i><i></i><i></i></div>'+[1,2,3,4].map(()=>'<div class="skrow"><i></i><i></i><i></i></div>').join('')+'</section>'
}
let loads=0
function loading(on,label){
 loads=Math.max(0,loads+(on?1:-1))
 const el=loadNode
 if(!loads){el.hidden=true;el.innerHTML='';return}
 if(on){el.hidden=false;el.innerHTML=skeleton(label)}
}
async function call(op,data={}){
 const label=op==='state'?(data.role?'正在切换工作空间':!S?'正在加载工作台':''):op==='correspondence'?'读取客户往来…':op==='extract'||op==='compose'?(data.preview?'准备资料…':'DeepSeek 正在分析…'):['connect','sync','reload','locate','importMail'].includes(op)?'正在读取邮件…':op==='send'?'正在核对发送状态…':''
 const target=modal.open?modal:document.body
 if(label){let el=loadNode;if(el.parentNode!==target)target.appendChild(el);loading(true,label)}
 try{return await request(op,data)}finally{if(label)loading(false)}
}
async function request(op,data={}){
 let r=await fetch('/api',{method:'POST',headers:{'X-Token':sessionStorage.tf||'','Content-Type':'application/json'},body:JSON.stringify({op,role,...data})})
 if(r.status===403){sessionStorage.removeItem('tf');location.reload();throw Error('请重新验证工作台口令')} if(!r.ok)throw Error('服务暂时不可用，请确认 Python 服务仍在运行')
 let a=await r.json();if(a.error)throw Error(a.error);return a.result
}
const active=x=>!x.sent&&!x.old&&!x.closed
const waiting=x=>x.plan&&Object.keys(x.answers).length<Object.keys(x.tasks).length
function state(x){
 if(x.sent)return badge(x.demo?'模拟发出':'已发送','green')
 if(x.closed)return badge('已处理','green')
 if(x.old)return badge('此前来信','amber')
 if(x.pending)return badge('核对发送','red')
 if(x.blocked)return badge('异常待处理','red')
 if(x.mail_only)return badge('来信')
 if(x.approved)return badge('待发信','green')
 if(!x.plan)return badge(x.hold?'待确认':'待分派','amber')
 return waiting(x)?badge('等反馈'):badge(x.submitted?'待审批':'待拟信','green')
}
function ddl(x){
 if(!x.due)return '未定回复日'
 let d=Math.round((Date.parse(x.due)-Date.parse(S.today))/86400000)
 return E(x.due.slice(5))+' · '+(d<0?'已过 '+(-d)+' 天':d==0?'今天到期':d==1?'明天到期':d+' 天后')
}
const near=x=>earliest(x)&&Date.parse(earliest(x))-Date.parse(S.today)<=86400000
const dept=['生产','物流','财务','销售']
const follow=x=>active(x)&&!x.approved&&x.follow&&(!x.plan||waiting(x))?x.follow:''
const earliest=x=>[x.due,follow(x)].filter(Boolean).sort()[0]||''
function shortDate(x){
 const d=earliest(x)
 return !d?'待确认日期':badge((follow(x)===d?'内部催办 ':'客户回复 ')+ddl({due:d}),d<S.today?'red':near(x)?'amber':'green')
}
let drawer=false, anchor='', week=false,folder='all',hist='all'
function dateAdd(s,n){return new Date(Date.parse(s)+86400000*n).toISOString().slice(0,10)}
const weekday=s=>(new Date(s).getUTCDay()+6)%7
const monthStart=s=>s.slice(0,7)+'-01'
const monthShift=(s,n)=>new Date(Date.UTC(+s.slice(0,4),+s.slice(5,7)-1+n,1)).toISOString().slice(0,10)
const dayName=s=>s===S.today?'今天':s===dateAdd(S.today,1)?'明天':s===dateAdd(S.today,-1)?'昨天':s.slice(5)
const person=x=>x.customer||(x.demo?(x.po==='PO-1036'?'Michael':'Alex'):x.peer||'未知联系人')
const identity=x=>'<span class="who"><i class="face f'+(Number(x.po.slice(-1))%4||0)+'">'+E(person(x).slice(0,1))+'</i><span>'+E(person(x))+'<small>'+E((role==='跟单员'&&x.company)||x.po||'未关联订单')+'</small></span></span>'
const openButton=(x,html,c,line='')=>btn('row',html,c,'data-id="'+E(x.id)+'" data-entry="'+E(line)+'"')
const none=t=>'<div class="empty">'+E(t)+'</div>'
const seg=(op,k,v,t)=>btn(op,t,k===v?'on':'','data-v="'+v+'"')
const searchBtn=()=>'<div class="find"><input type="search" id="find" aria-label="搜索订单、主题或客户" placeholder="订单号、主题或客户" value="'+E(query)+'">'+btn('search',tab===1&&!demo&&role==='跟单员'?'搜索':'搜索','mini')+(query?btn('clear','清除','bare'):'')+'</div>'
function dueSort(a,b){return (earliest(a)||'9999').localeCompare(earliest(b)||'9999')||b.date.localeCompare(a.date)}
const nextAction=x=>x.blocked?(waiting(x)?'先补齐'+Object.keys(x.tasks).filter(k=>!x.answers[k]).join('、')+'反馈':x.issues.join('、')+'需确认回复方式'):x.pending?'核实发件结果':x.approved?'核对后发送':!x.plan?x.action:waiting(x)?'等'+Object.keys(x.tasks).filter(k=>!x.answers[k]).join('、')+'反馈':x.submitted?'等待主管审批':'汇总反馈并起草回复'
function dashboard(all){
 let groups=[all,all.filter(near),all.filter(x=>x.blocked),all.filter(x=>x.submitted&&!x.approved)]
 let html='<div class="stats">'+['在办事项','截至明日','异常待处理','待主管审批'].map((t,i)=>btn('filter','<div><span>'+t+'</span><br><b>'+String(groups[i].length).padStart(2,'0')+'</b></div><div class="glyph '+['','amber','','green'][i]+'">'+icon([0,2,4,3][i])+'</div>','tile '+(filter===i?'on':''),'data-i="'+i+'"')).join('')+'</div>'
 let list=groups[filter].slice().sort(dueSort),late=all.filter(x=>earliest(x)&&earliest(x)<S.today)
 html+='<div class="sheet"><div class="bar"><div class="flex"><h2>今日跟进</h2>'+badge(late.length+' 项逾期',late.length?'red':'green')+'</div>'+searchBtn()+'</div><div class="trow labels"><span>客户</span><span>订单与下一步</span><span>最近节点</span><span>进度</span><span></span></div>'
 return html+(list.map(x=>openButton(x,identity(x)+'<span><b>'+E(x.po||x.subject)+'</b><small>'+E(nextAction(x))+'</small></span><span>'+shortDate(x)+'</span><span>'+state(x)+'</span><i>›</i>','trow record')).join('')||none(query?'没有匹配的在办事项，请到往来邮件查找已处理的来信。':'这一组暂无待处理任务'))+'</div>'
}
let diagnosis=null
function counters(r){
 if(!r||r.checked===undefined)return ''
 return '可见 '+(r.total??'未知')+' 封 · 核对邮件头 '+r.checked+' 封 · 邮箱索引 '+(r.server??'失败')+' · 读取 '+r.read+' 封 · 已缓存 '+r.cached+' 封<br>读取失败 '+r.failed+' · 超过 2 MB '+r.oversize+' · 格式异常 '+r.invalid+' · 地址不符 '+r.excluded
}
function diagnostic(){
 let d=diagnosis
 if(demo||!d||d.q!==query)return ''
 return '<div class="notice diagnosis"><b>'+E(d.reason)+'</b><div>'+counters(d.report)+'</div></div>'
}
function inbox(pool){
 let list=pool.slice().reverse().filter(x=>folder==='all'||(folder==='sent'?x.sent:!x.sent)).sort((a,b)=>b.date.localeCompare(a.date))
 return '<div class="sheet"><div class="bar"><div class="segments">'+[['all','全部'],['in','收件箱'],['sent','已发送']].map(([v,t])=>seg('folder',folder,v,t)).join('')+'</div>'+searchBtn()+'</div>'+diagnostic()+
 (!demo?'<div class="lookup"><span>'+(S.connected?'可绕过缓存，按关键词核对收件箱最近 500 封的邮件头。':'连接后可直接复查 163 收件箱。')+'</span><div class="flex">'+btn('eml','导入原信 .eml','bare')+(S.connected?btn('locate','复查 163 收件箱','mini'):'')+'</div></div>':'')+
 (list.map(x=>openButton(x,identity(x)+'<span class="mailmain"><b>'+E(x.subject)+'</b><small>'+E(x.sent?'我方 → '+person(x):(x.body||'未提取到正文').replace(/\s+/g,' ').slice(0,150))+'</small></span><span>'+state(x)+'</span><time>'+dayName(x.date.slice(0,10))+' '+E(x.date.slice(11,16))+'</time>','inrow record')).join('')||none(query?'未找到匹配的邮件。请核对来源、文件夹及订单号。':'此文件夹暂无邮件'))+'</div>'
}
const dueEvents=all=>all.flatMap(x=>[[x.due,'回复','reply'],[follow(x),'催办','chase']].filter(z=>z[0]).map(([d,t,c])=>({d,t,c,x})))
function cal(all){
 let start=week?anchor:monthStart(anchor),first=dateAdd(start,-weekday(start)),end=week?dateAdd(first,6):dateAdd(monthShift(anchor,1),-1)
 let count=week?7:Math.ceil(((Date.parse(end)-Date.parse(first))/86400000+1)/7)*7
 let events=dueEvents(all), title=week?first.replaceAll('-','.')+' — '+end.replaceAll('-','.'):anchor.slice(0,4)+' 年 '+Number(anchor.slice(5,7))+' 月'
 let html='<div class="sheet calendar"><div class="bar"><div class="flex">'+btn('prev','‹','arrow','aria-label="前一期"')+'<h2>'+title+'</h2>'+btn('next','›','arrow','aria-label="下一期"')+btn('today','今天','mini')+'</div><div class="segments">'+seg('calmode',week,false,'月度')+seg('calmode',week,true,'周视图')+'</div></div><div class="legend"><span class="reply">对外回复</span><span class="chase">内部催办</span><span class="past">已逾期</span><small>点击事项查看订单，点击日期展开当日清单</small></div><div class="calwrap"><div class="days '+(week?'week':'')+'">'
 for(let name of '一二三四五六日')html+='<div class="dow">周'+name+'</div>'
 for(let i=0;i<count;i++){
    let d=dateAdd(first,i),es=events.filter(y=>y.d===d)
    html+='<div class="day '+(!week&&d.slice(0,7)!==anchor.slice(0,7)?'dim ':'')+(d===S.today?'today':'')+'">'+btn('datepick','<span>'+Number(d.slice(-2))+'</span>'+(d===S.today?' 今天':'')+(week?' · '+es.length+' 项':''),'daynum','data-v="'+d+'"')
    for(let {t,c,x} of es.slice(0,week?es.length:2))html+=openButton(x,'<b>'+t+'</b> '+E(person(x).split(' ')[0])+(week?'<small>'+E(x.po)+'</small><p>'+E(nextAction(x))+'</p>':'<small class="slotid">'+E(x.po)+'</small>'),'slot '+(d<S.today?'past':c))
    if(es.length>2&&!week)html+=btn('datepick','另有 '+(es.length-2)+' 项','more','data-v="'+d+'"')
    html+='</div>'
 }
 let missing=all.filter(x=>!earliest(x))
 return html+'</div></div></div>'+(missing.length?'<div class="notice">待补期限　'+missing.map(x=>openButton(x,E(x.po||x.subject),'mini')).join(' ')+'</div>':'')
}
function board(all){
 const groups=[['部门反馈',all.filter(x=>!x.blocked&&waiting(x)),'blue'],['异常待处理',all.filter(x=>x.blocked),'red'],['拟信与送审',all.filter(x=>x.plan&&!x.blocked&&!waiting(x)&&!x.approved),'amber'],['已批待发',all.filter(x=>x.approved&&!x.blocked),'green']]
 let html='<div class="between boardTop"><span class="sub">按履约条件区分订单进度</span>'+searchBtn()+'</div><div class="board">'
 html+=groups.map(([t,group,cl],i)=>'<section class="lane"><div class="between"><h2>'+t+'</h2>'+badge(group.length,cl)+'</div>'+
 (group.sort(dueSort).map(x=>openButton(x,'<div class="between"><b>'+E(x.po||'未关联')+'</b>'+shortDate(x)+'</div><p>'+E(x.blocked?x.issues.join('、')+'有履约限制':x.action)+'</p><small>'+E(person(x))+'</small><div class="flex tags">'+decisionTags(x)+'</div><div class="openline">'+['跟进部门','处理限制',x.submitted?'等待主管审批':'汇总并拟信','核对并发送'][i]+'　→</div>','kan')).join('')||none('暂无事项'))+'</section>').join('')
 let a=all.filter(x=>!x.plan)
 return html+'</div>'+(a.length?'<div class="notice">待分派　'+a.map(x=>openButton(x,E(x.po||x.subject),'mini')).join(' ')+'</div>':'')
}
function timeline(pool){
 let events=[]
 for(let x of pool.filter(x=>!x.sent)){
  for(let line of x.log){
   let match=line.match(/^((?:\d{4}-)?\d\d-\d\d \d\d:\d\d)\s+([\s\S]*)/)
   if(!match)continue
   let time=match[1].length===11?x.date.slice(0,5)+match[1]:match[1],msg=match[2]
   let type=/审批|批准|退回|分派|反馈|催办/.test(msg)?'flow':/受理|发送|收悉|模拟完成/.test(msg)?'send':'update'
   if(hist==='all'||hist===type)events.push({x,time,msg,type,line})
  }
 }
 let last='',html='<div class="sheet"><div class="bar"><div class="segments">'+[['all','全部动态'],['flow','协作'],['send','发信'],['update','变更']].map(([k,v])=>seg('hist',hist,k,v)).join('')+'</div>'+searchBtn()+'</div><div class="timeline">'
 for(let {x,time,msg,type,line} of events.sort((a,b)=>b.time.localeCompare(a.time))){
  let d=time.slice(0,10)
  if(last!==d){last=d;html+='<h3>'+E(d)+'　'+(dayName(d).includes('天')?dayName(d):'')+'</h3>'}
  html+=openButton(x,'<time>'+E(time.slice(11))+'</time><i></i><span><b>'+E(x.po||x.subject)+'　'+E(person(x))+'</b><small>'+E(x.subject)+'</small><span>'+E(msg)+'</span></span>'+badge({flow:'协作',send:'发信',update:'变更'}[type],type==='send'?'green':type==='flow'?'':'amber'),'hitem',line)
 }
 return html+(events.length?'':none('没有符合条件的事件'))+'</div></div>'
}
let pane='',entry=''
const orderTitle=x=>E(x.po||'无订单号')
const viewAction=x=>x.blocked?'处理限制':x.old?'查看最新来信':x.approved?'核对并发送':!x.plan?'安排跟进':waiting(x)?'收集反馈':x.submitted?'查看送审回复':'汇总并拟信'
const stage=x=>!active(x)?'read':!x.plan?'assign':waiting(x)?'collect':x.approved?'release':'audit'
const contacts=x=>[x.sender||(x.sent?(demo?'Jing':S.me||'163 邮箱'):demo?person(x):x.peer),x.recipient||(x.sent?(demo?person(x):x.peer):demo?'Jing':S.me||'163 邮箱')]
const sourceName=x=>x.source==='eml'?'当前工作区导入 · EML 原信':x.demo?'演示样本 · 非真实邮件':x.source==='local'?'发信留底 · SMTP 已受理':x.source==='imap'?'163 邮箱 · '+(x.sent?'已发送':'收件箱'):'旧版缓存 · 正文可能不全'
function meta(x){
 const [from,to]=contacts(x)
 return '<div class="from"><div><span>发件人</span>'+E(from)+'</div><div><span>收件人</span>'+E(to)+'</div><div><span>时间</span>'+E(x.date)+'　北京时间</div></div>'
}
const trail=x=>S.rows.filter(y=>x.demo===y.demo&&x.contact===y.contact&&(x.id===y.id||x.po&&x.po===y.po)).reverse().sort((a,b)=>b.date.localeCompare(a.date))
function bodyHTML(x){
 const notes=[]
 if(x.match_info&&(!x.po||!x.subject.includes(x.po)))notes.push(x.match_info+(x.po?' · '+x.po:''))
 if(x.format==='text/html')notes.push('HTML 已转为纯文本，图片和排版请到邮箱查看。')
 if(x.att?.length)notes.push('附件仅列名称：'+x.att.join('、'))
 if(!x.demo&&!x.source)notes.push('可在往来邮件复查收件箱，或到网页版查看原信。')
 return '<article class="paper"><div class="between"><small>'+E(sourceName(x))+'</small>'+badge(x.sent?'发出':'收到',x.sent?'green':'')+'</div><h2>'+E(x.subject)+'</h2>'+meta(x)+
 (notes.length?'<p class="footnote">'+E(notes.join(' '))+'</p>':'')+
 '<div class="letter">'+E(x.body||'未提取到可读正文，请在原邮箱中查看。')+'</div></article>'
}
function threadHTML(x){
 const batch=trail(x)
 return '<div class="threadList">'+batch.map(y=>btn('letter', '<span class="between"><strong>'+E(y.sent?'我方发出':person(y)+' 来信')+'</strong><small>'+E(y.date.slice(0,16))+'</small></span><span>'+E(y.subject)+'</span>','threadLink '+(y.id===x.id?'selected':''),'data-id="'+E(y.id)+'"')).join('')+'</div>'
}
function safeSend(x){return active(x)&&!x.pending&&!x.external&&!x.hold}
function reader(x){
 const batch=trail(x),latest=batch.find(active)
 let work=active(x)?btn('work',viewAction(x)+'　→','primary'):latest?btn('letter','查看当前来信','primary','data-id="'+latest.id+'"'):''
 return (batch.length>1?'<details class="fold threadFold"><summary>同一订单的邮件　'+batch.length+' 封</summary>'+threadHTML(x)+'</details>':'')+bodyHTML(x)+(!x.sent&&x.external?'<p class="warning">回信地址需核实，请在原邮箱处理。</p>':'')+
 '<div class="dock">'+(safeSend(x)&&!x.approved&&!x.ack&&!x.seen_reply?btn('ack','预览收悉回信'):'')+(active(x)&&!x.plan&&!x.ai?btn('extract','AI 拆解来信','smart'):'')+work+'</div>'
}
function showDates(x){
 return '<div class="pairdates"><label>内部催办日<input type="date" id="follow" value="'+E(x.follow)+'"></label><label>回复客户日<input type="date" id="due" value="'+E(x.due)+'"></label></div>'
}
function miniMail(x){return '<details class="fold"><summary>'+(x.demo?'查看演示邮件':'查看邮件正文')+'</summary>'+bodyHTML(x)+'</details>'}
function prior(x){
 const prev=S.rows.find(y=>y.id===x.previous_id&&y.demo===x.demo)
 if(!prev||prev.contact!==x.contact)return ''
 return '<details class="fold"><summary>上一次来信与反馈　'+E(prev.date.slice(5,16))+'</summary>'+bodyHTML(prev)+responses(prev)+'</details>'
}
function responses(x){
 return Object.entries(x.answers).map(([k,v])=>'<div class="replyline"><b>'+E(k)+'</b><span>'+E(v)+'</span></div>').join('')
}
function titleBlock(x,t){
 return '<div class="intro"><div class="eyeline">'+orderTitle(x)+'　/　'+E(person(x))+'</div><h2>'+E(t)+'</h2></div>'
}
function currentNote(x){
 if(x.pending)return '<div class="warning">上次发送结果不明。先核实 发件记录与对方收件情况，避免重发。'+(x.pending==='待核对'?btn('check','确认未发出，解除锁定','mini'):'')+'</div>'
 if(x.external)return '<div class="warning">发件人或回复地址需要核实，请在原邮箱处理。</div>'
 if(x.seen_reply)return '<div class="warning">已发现我方回信，请确认是否还需回复。</div>'
 return ''
}
function actionMenu(x){
 return '<details class="fold"><summary>其他操作</summary><p class="sub">如果这次来信无需跟进，可从待办移除。历史和邮件仍会保留。</p>'+btn('close','不发邮件，结束本次跟进','mini')+'</details>'
}
const datesForm=showDates
function assignView(x){
 let carry=Object.keys(x.carry||{}).length>0
 let visible='',optional=''
 dept.forEach((k,i)=>{
   let task=x.tasks[k]||'',prev=x.carry?.[k]||''
   if(prev&&!x.ai&&task.replace(/^复核前序事项：/,'')===prev)task=''
   let field='<div class="deptLine"><b>'+k+'</b><textarea id="t'+i+'" maxlength="320" aria-label="'+k+'" rows="'+(task.length>38?'2':'1')+'" placeholder="填写协作事项">'+E(task)+'</textarea></div>'
   if(task)visible+=field
   else optional+=field
 })
 let ds=visible&&optional?visible+'<details class="moreDepts"><summary>添加其他部门</summary>'+optional+'</details>':visible+optional
 let oldTasks=carry?'<div class="priorTasks"><details class="previous"><summary>查看并沿用旧任务　'+Object.keys(x.carry).length+' 项</summary>'+Object.entries(x.carry).map(([k,v])=>'<div class="oldTask"><b>'+E(k)+'</b><span>'+E(v)+'</span>'+btn('carry','沿用','mini','data-i="'+dept.indexOf(k)+'"')+'</div>').join('')+'</details><label class="tick"><input type="checkbox" id="carryOK"> 本次只分派上方填写的任务</label></div>':'' 
 return titleBlock(x,x.reason?'调整后重新分派':x.hold?'重新安排跟进':'安排跟进')+
 (x.reason?'<div class="warning">退回原因 · '+E(x.reason)+'</div>':'')+
 (x.hold?'<div class="warning">'+(x.previous_id?'客户又发来了邮件。旧任务已暂停，之前的审批不能用于本次回复。':'请先核对订单归属和发件地址。')+'</div>':'')+
 (x.demo&&!x.ai?'<p class="lead">'+E(x.changes?.split('。')[0])+'</p>':'<p class="lead">'+E(x.subject)+'</p>')+miniMail(x)+prior(x)+aiBlock(x)+
 '<section class="block"><h3>需要哪些部门确认？</h3><p class="sub">留空即跳过。全部留空可直接拟信。</p>'+ds+
 oldTasks+'</section>'+
 '<section class="block"><h3>设置提醒</h3>'+showDates(x)+'<small>前者提醒你跟进部门进度，后者提醒你回复客户。均可留空。</small></section>'+actionMenu(x)+
 '<div class="dock">'+(safeSend(x)&&!x.approved&&!x.ack&&!x.seen_reply?btn('ack','预览收悉回信'):'')+btn('plan','确认分派','primary')+'</div>'
}
function deptFeedback(x){
 const missing=Object.keys(x.tasks).filter(k=>!x.answers[k])
 let html=titleBlock(x,'等待'+missing.join('、')+'反馈')+miniMail(x)+'<section class="block"><div class="between"><h3>待回复部门</h3>'+badge(missing.length+' 项','amber')+'</div>'
 for(const k of missing)html+='<div class="request"><b>'+E(k)+'</b><p>'+E(x.tasks[k])+'</p>'+(x.notes?.[k]?.verdict==='待核实'?'<p class="risk">待核实 · '+E(x.notes[k].text)+'</p>':'')+'<div class="flex">'+btn('urge','提醒部门','','data-dept="'+E(k)+'"')+(x.urged?.[k]?'<small>已催办 '+E(x.urged[k].slice(5,16))+'</small>':'')+'</div></div>'
 return html+'</section>'+received(x)+datesHint(x)+actionMenu(x)
}
function datesHint(x){
 return '<div class="datesHint between"><div>'+((follow(x)?'催办 '+E(x.follow)+'　':''))+'回复 '+E(x.due||'未定')+'</div>'+btn('editdate','调整日期','mini')+'</div>'
}
function received(x,skip=false){
 let html=Object.entries(x.opinions||{}).filter(([k,f])=>x.answers[k]&&(!skip||!x.issues.includes(k))).map(([k,f])=>'<div class="replyline"><b>'+E(k)+'</b><span>'+badge(f.verdict,modeStatus(f.verdict))+'　'+E(f.text)+(f.time?'<small>'+E(f.who)+' · '+E(f.time)+'</small>':'')+'</span>'+(!x.submitted&&!x.approved?btn('reopen','请补充','bare','data-dept="'+k+'"'):'')+'</div>').join('')
 return (html?'<section class="block"><h3>部门反馈</h3>'+html+'</section>':'')+restrictions(x)
}
function reviewView(x){
 if(x.submitted)return titleBlock(x,'等待主管审批')+received(x)+brief(x)+'<article class="paper"><small>已提交的正文</small><div class="letter">'+E(x.draft)+'</div></article><div class="dock">'+btn('withdraw','撤回修改')+'</div>'
 return titleBlock(x,'整理反馈与拟信')+(x.reason?'<div class="warning">主管退回 · '+E(x.reason)+'</div>':'')+miniMail(x)+received(x)+brief(x)+
 '<section class="block"><div class="between"><h3>给客户的英文回复</h3>'+btn('compose','AI 汇总并拟信','smart')+'</div><textarea id="draft" rows="8" maxlength="5000" placeholder="根据部门反馈起草，或点击 AI 汇总并拟信">'+E(x.draft)+'</textarea><div class="between">'+btn('saveDraft','保存草稿','bare')+btn('verify','核对数字','mini')+'</div></section>'+datesHint(x)+actionMenu(x)+'<div class="dock">'+btn('submit','提交主管审批','primary')+'</div>'
}
function releaseView(x){
 return titleBlock(x,'已批准，等待发送')+
 '<article class="paper"><small>收件人　'+E(x.demo?person(x)+'（模拟）':x.peer)+'</small><h3>'+E('Re: '+x.subject.replace(/^(?:re:\s*)+/i,''))+'</h3><div class="letter">'+E(x.draft)+'</div></article>'+
 miniMail(x)+'<details class="fold"><summary>核对部门反馈</summary>'+responses(x)+'</details>'+actionMenu(x)+
 '<div class="dock">'+btn('withdraw','撤回修改')+(safeSend(x)?btn('final',x.demo?'预览模拟回复':'预览并发送','primary'):'')+'</div>'
}
function records(x){
 let entries=x.log.map(line=>{let [dt,...rest]=line.split(/\s{2,}/);return '<div class="auditLine '+(line===entry?'picked':'')+'"><small>'+E(dt)+'</small><p>'+E(rest.join('  ')||line)+'</p></div>'}).join('')
 return titleBlock(x,'处理记录')+'<p class="sub">'+E(x.subject)+'</p><section class="audit">'+entries+'</section><div class="dock">'+btn('read','查看关联邮件')+'</div>'
}
function dueView(x){
 return titleBlock(x,'编辑日历节点')+showDates(x)+'<p class="sub">按北京时间记录。协作完成后，内部催办自动从日历移除。</p><div class="dock">'+btn('work','去处理订单')+btn('date','保存日期','primary')+'</div>'
}
function detail(x){
 if(pane==='history')return records(x)
 if(pane==='read'||!active(x))return reader(x)
 if(pane==='dates')return dueView(x)
 if(x.blocked)return exceptionPanel(x)
 return currentNote(x)+({assign:assignView,collect:deptFeedback,audit:reviewView,release:releaseView}[stage(x)])(x)
}
function settings(){
 box('163 邮箱','<div class="paper"><b>'+E(S.me)+'</b><p class="sub">同步收件箱及已发送，支持不同邮箱来信。服务运行时每 2 分钟检查一次。邮件缓存在运行 Python 的个人工作区。</p></div>'+
 (S.connected?'<div class="notice">'+E(S.status.info)+'<br>'+E(S.status.sent)+'　'+E(S.status.last)+'<br>'+counters(S.status.report)+'</div><div class="flex">'+btn('reload','重新检查收件箱')+btn('disconnect','断开连接')+'</div>':
 '<label>客户端授权码</label><input type="password" id="secret" autocomplete="off" placeholder="填写网易客户端授权码"><p class="sub">仅本次运行有效。不要输入邮箱登录密码。</p><br>'+btn('connect','连接并查看真实收件箱','primary'))+
 '<details class="fold"><summary>找不到刚发的邮件？</summary><p>先检查 163 网页收件箱、垃圾箱及客户端可见范围。在往来邮件输入订单号，点「复查 163 收件箱」。单封不超过 2 MB。</p></details>')
}
function render(){
 sessionStorage.tfMode=demo?'demo':'real'
 if(!anchor)anchor=S.today
 $('#worker').textContent=S.roster[role]
 $('.user').textContent=role==='跟单员'?'业':role[0]
 $('#roleBtn').textContent=S.roster[role].split(' · ')[0]+'　/　'+role+'　⌄'
 $('#real').className=demo?'':'on';$('#sandbox').className=demo?'on mock':''
 if(role!=='跟单员')return staffHome()
 $('#account').hidden=false;$('#aiBtn').hidden=false
 $('#aiBtn').textContent=S.ai?'AI 已配置':'AI 设置'
 $('#nav').innerHTML=names.map((t,i)=>btn('tab',icon(i)+t,tab===i?'on':'','data-i="'+i+'"')).join('')
 $('#real').className=demo?'':'on'
 $('#sandbox').className=demo?'on mock':''
 $('#connection').textContent=demo?'演示样本 · 不会向外发送邮件':S.connected?(S.status.busy?'同步中…':S.status.last.slice(11,16)+' 同步 · '+S.me):'未连接 · 仅显示当前工作区记录'
 $('#account').textContent=demo?'返回真实邮箱':S.connected?'邮箱设置':'连接 163'
 $('#account').dataset.op=demo?'real':'settings'
 const norm=v=>v.normalize('NFKC').toLowerCase().replace(/[\s#.:：—–‑－-]/g,'')
 let pool=S.rows.filter(x=>x.demo===demo&&(!query||norm([x.subject,x.po,x.action||'',person(x),x.sender||'',x.recipient||''].join(' ')).includes(norm(query))||tab===1&&norm(x.body||'').includes(norm(query)))),all=pool.filter(x=>active(x)&&!x.mail_only)
 m=S.rows.find(x=>x.demo===demo&&sel===x.id)
 if(!m)drawer=false
 let titles=['按最近截止日期排序','按邮件时间排序','内部催办与客户回复','单机模拟 · 部门反馈和主管审批均在当前工作区完成','按处理时间查看变更与操作']
 let controls=demo?btn('reset','重置样本')+(S.rows.some(x=>x.id==='demo10361')?'':btn('extra','演示 PO-1036 改单')):((tab<2?btn('example','测试邮件范例'):'')+(S.connected?btn('sync','立即同步','primary'):''))
 let top='<div class="between pageTitle"><div><h1>'+names[tab]+'</h1><div class="sub">'+(demo?'演示样本　':S.today+'　')+titles[tab]+'</div></div><div class="flex">'+controls+'</div></div>'
 let info=''
 if(!demo&&tab<2){
  if(!S.connected)info='<div class="notice between"><span>连接 '+E(S.me)+'，同步不同发件人的往来邮件。</span>'+btn('settings','连接邮箱','primary')+'</div>'
  else info='<div class="syncLine">'+E(S.status.info)+'　'+E(S.status.sent)+(S.status.smtp?'':' · 发信未连接')+'</div>'
 }
 let content=[()=>dashboard(all),()=>inbox(pool),()=>cal(all),()=>board(all),()=>timeline(pool)][tab]()
 const title=pane==='history'?'历史记录':pane==='dates'?'截止日历':pane==='read'?'往来邮件':'订单跟进 · 单机模拟'
 home.innerHTML=top+info+content+(drawer?'<div class="veil" data-op="back"></div><article id="details" class="drawer"><div class="between drawerTop"><b>'+(demo?'演示 / ':'')+title+'</b>'+btn('back','关闭 ×','mini')+'</div>'+detail(m)+'</article>':'')
 dirty=false
}
async function refresh(){S=await call('state');render()}
document.addEventListener('input',e=>{if(home.contains(e.target)&&e.target.id!=='find')dirty=true})
document.addEventListener('keydown',e=>{if(e.target.id==='find'&&e.key==='Enter'&&!busy)document.querySelector('[data-op=search]').click()})
document.addEventListener('click',async e=>{
 let b=e.target.closest('[data-op]');if(!b||busy||!S)return
 let op=b.dataset.op,i=+b.dataset.i
 if(op==='cancel')return modal.close()
 if(op==='roles')return chooseRole()
 if(op==='switchRole'){
    if(dirty&&!confirm('放弃尚未保存的编辑并切换身份？'))return
    const k=b.dataset.k,from=role
    if(!S.roster[k])return
    if(modal.open)modal.close()
    busy=true
    try{
       let next=await call('state',{role:k})
       role=k;sessionStorage.tfRole=k;roleFilter='all';query='';tab=0;filter=0;pane='work';sel='';thread=null
       drawer=false
       handoff='';S=next;render()
    }catch(e){role=from;toast(e.message)}finally{busy=false}
    return
 }
 if(op==='staffFilter'){roleFilter=b.dataset.v;render();return}
 if(op==='aiSettings')return aiSettings()
 if(op==='extract'||op==='compose')return aiPreview(op)
 if(op==='runAI'){if(!pendingAI)return;op=pendingAI}
 if(op==='eml'){if(!demo&&!dirty)$('#eml').click();return}
 if(op==='locate'){
    const q=$('#find').value.trim()
    if(!q)return toast('先在搜索框输入订单号，例如 5826')
    busy=true;b.disabled=true;b.textContent='核对中…'
    try{
       const r=await call('locate',{q})
       query=q;folder='in';filter=0;sel='';drawer=false;diagnosis={q,...r}
       await refresh()
    }catch(err){toast(err.message)}
    finally{busy=false;b.disabled=false;b.textContent='复查 163 收件箱'}
    return
 }
 if(op==='carry'){
   let field=$('#t'+i),v=m.carry[dept[i]]
   if(!field||!v)return
   if(field.value&&!confirm('用上一封的任务替换当前填写的内容？'))return
   if(field.closest('details'))field.closest('details').open=true
   field.value=v;field.focus();dirty=true;return
 }
 if(op==='settings'||op==='tab'&&i===5){
    if(dirty&&!confirm('打开设置后，如更改连接会重置未保存的编辑。继续吗？'))return
    return settings()
 }
 if(op==='example')return box('发到 '+E(S.me),'<p class="sub">可从不同邮箱发送，主题保留 PO 编号。</p><pre>'+E(S.example.subject+'\n\n'+S.example.body)+'</pre><p>第二封请沿用 PO 编号，将数量改为 8,000，检查旧任务是否暂停。</p>')
 const navOps=['tab','real','demo','clear','read','letter','work','filter','home','row','search','back','prev','next','today','calmode','datepick','hist','folder']
 if([...navOps,'extra','sync','analyze','draft','settings','editdate'].includes(op)&&dirty&&!confirm('放弃尚未保存的编辑？'))return
 if(navOps.includes(op)){
    if(!['row','back','read','work','letter'].includes(op))diagnosis=null
    let v=b.dataset.v
    if(op==='datepick'){
      let a=dueEvents(S.rows.filter(x=>x.demo===demo&&active(x)&&!x.mail_only&&!x.archived&&(role==='跟单员'||!x.answer)).map(x=>role==='跟单员'?x:{...x,plan:false,action:x.task||x.subject})).filter(y=>y.d===v)
      return box(v+' · '+a.length+' 项',a.map(({x,t})=>openButton(x,E(t)+'　'+E(x.po)+'　'+E(person(x))+'<small>'+E(nextAction(x))+'</small>','row')).join('')||none('当天暂无到期事项'))
    }
    if(modal.open)modal.close()
    drawer=false
    if(op==='row'&&role!=='跟单员'){
       busy=true
       try{thread={id:b.dataset.id,...await call('correspondence',{id:b.dataset.id})}}
       catch(err){toast(err.message);return}finally{busy=false}
    }
    if(op==='search'||op==='clear'){query=op==='clear'?'':$('#find').value.trim();filter=0}
    else if(op==='row'){handoff='';sel=b.dataset.id;drawer=true;pane=['work','read','dates','work','history'][tab];entry=b.dataset.entry||''}
    else if(['work','read','letter'].includes(op)){if(op==='letter')sel=b.dataset.id;drawer=true;pane=op==='work'?'work':'read'}
    else if(op==='back'){sel='';pane='';handoff=''}
    else if(op==='filter'){filter=i;sel=''}
    else if(op==='hist')hist=v
    else if(op==='folder')folder=v
    else if(op==='today')anchor=S.today
    else if(op==='calmode'){week=v==='true';if(week&&monthStart(anchor)===monthStart(S.today))anchor=S.today}
    else if(op==='prev'||op==='next'){let n=op==='prev'?-1:1;anchor=week?dateAdd(anchor,n*7):monthShift(anchor,n)}
    else{roleFilter='all';tab=op==='tab'?i:role==='跟单员'&&op==='real'?1:0;filter=0;query='';sel='';hist=folder='all';if(op==='demo'||op==='real')demo=op==='demo'}
    render();return
 }
 let data={id:m?.id,rev:m?.rev}
 if(op==='offAI'){op='setAI';data.key=''}
 else if(op==='setAI'){data.key=$('#dskey').value.trim();if(!data.key)return toast('请在当前工作区输入密钥')}
 if(op==='extract'||op==='compose')data.confirm=true
 if(op==='withdraw'&&!confirm('撤回当前审批，保留原稿供修改？'))return
 if(op==='editdate')return box('修改提醒日期',datesForm(m)+btn('date','保存','primary'))
 if(op==='saveDraft'||op==='submit')data.body=$('#draft').value
 if(op==='verify'||op==='approve'){
    data.body=$('#draft').value.trim()
    busy=true
    try{
      let issues=await call('audit',data)
      if(op==='verify')return box('数字比对', '<div class="notice warn">'+(issues.length?'未在部门反馈中找到 '+E(issues.join('、')):'没有发现缺少对应数字的情况。')+'</div><p>只检查阿拉伯数字和百分比是否出现，不判断币种、否定语义及数值归属。请逐条核对原文。</p>')
      if(issues.length){data.explain=prompt('部门反馈未提供这些数字：'+issues.join('、')+'。如已另行核实，请填写依据，否则取消并更正。');if(!data.explain)return}
    }catch(e){toast(e.message);return}finally{busy=false}
 }
 if(['date','plan'].includes(op)){
    data.follow=$('#follow').value;data.due=$('#due').value
    if(data.follow&&data.due&&data.follow>data.due&&!confirm('内部催办日在客户回复日之后，仍要保留吗？'))return
    if(op==='plan')data.carryOK=!!$('#carryOK')?.checked
 }
 if(op==='urge'){data.dept=b.dataset.dept}
 if(op==='resolve'){
    data.choices=Object.fromEntries(m.issues.map((k,i)=>[k,{kind:$('#way'+i).value,note:$('#note'+i).value.trim()}]))
    if(Object.values(data.choices).some(v=>!v.kind||v.note.length<3))return toast('每一项都需要选择处理方式并写明具体条件')
 }
 if(op==='reopen'){
    if(dirty&&!confirm('将放弃未保存的编辑，继续吗？'))return
    data.dept=b.dataset.dept;data.reason=prompt('请说明需要部门补充核实什么');if(!data.reason?.trim())return
 }
 if(op==='feedback'){
    data.value=$('#answer').value.trim();data.dept=role;data.verdict=$('#verdict').value
    if(!data.value||!data.verdict)return toast('请选择可行性并填写具体条件')
    if(m.answer&&!confirm('更新会取消已有审批和草稿，确认修改？'))return
 }
 if(dirty&&['urge','close'].includes(op)&&!confirm('这会丢弃尚未保存的编辑，继续吗？'))return
 if(op==='return'){data.reason=prompt('请输入退回原因');if(!data.reason)return}
 if(op==='extra'&&!confirm('添加 Michael 的第二封演示邮件？仅影响演示订单 PO-1036。'))return
 if(op==='reset'&&!confirm('仅重置离线演示数据，继续吗？'))return
 if(op==='plan'){data.tasks=Object.fromEntries(dept.map((k,j)=>[k,$('#t'+j).value]));data.due=$('#due').value}
 if(op==='approve'){if(!confirm('模拟主管确认。核对全部交易条件后锁定此版本？'))return}
 if(op==='close'&&!confirm('确认无需继续处理？此操作不会发送邮件。'))return
 if(op==='check'&&!confirm('确认上一次没有发出？如不确定，请取消。'))return
 if(op==='ack'||op==='final'){
    if(dirty&&!confirm('此操作会丢弃未保存的编辑，继续吗？'))return
    return box(m.demo?'离线模拟 · 不会发送':'核实真实收件人','<h3>收件人 · '+E(m.demo?person(m)+'（模拟）':m.peer)+'</h3><div>'+E('Re: '+m.subject.replace(/^(?:re:\s*)+/i,''))+'</div><pre id="letter">'+E(op==='ack'?S.ack:m.draft)+'</pre>'+btn('send',m.demo?'确认模拟':'确认发送邮件','primary','data-kind="'+op+'"'))
 }
 if(op==='send'){data.kind=b.dataset.kind;data.recipient=m.peer;data.confirm=$('#letter').textContent}
 if(op==='connect'){data.secret=$('#secret').value.trim();if(!data.secret)return toast('请输入授权码')}
 const before=b.textContent;b.textContent='处理中…';b.disabled=true;busy=true
 try{
 let result=await call(op,data)
 if(op==='extract'){pane='work';drawer=true}
 if(['feedback','approve','return'].includes(op)){handoff=sel;drawer=false}
 if(op==='feedback')result='意见已提交至 '+(m.po||'原订单')
 if(op==='submit')result='已送审，等待主管审核'
 if(op==='return')result='已将修改意见退回跟单员'
 if(modal.open){modal.close();modal.innerHTML=''}
 if(['extra','reset','connect','reload','sync'].includes(op)){diagnosis=null;drawer=op==='extra';anchor=S.today;demo=['extra','reset'].includes(op);tab=demo?tab:1;filter=0;query='';folder=hist='all';sel=drawer?'demo10361':'';pane='work'}
 let pos=drawer&&['urge','saveDraft','date'].includes(op)?$('#details')?.scrollTop||0:0
 if(op==='date'&&pane==='dates'||op==='close'||op==='send'&&data.kind==='final')drawer=false
 await refresh()
 if(drawer&&$('#details'))$('#details').scrollTop=pos
 if(op==='resolve')result=waiting(m)?'已记录限制，仍需等待其他部门核实':'已记录限制，可据此起草回复'
 if(op==='plan')result=Object.keys(m.tasks).length?'已进入对应部门待办':'可直接起草客户回复'
 if(op==='approve')result='已批准，等待跟单员发送'
 if(op==='saveDraft')result='草稿已保存'
 toast(result)
 }catch(e){if(op==='extract'||op==='compose'){pendingAI='';toast(e.message+' 关闭后可查看调用记录或重新预览。');b.hidden=true}else toast(e.message)}
 finally{b.disabled=false;b.textContent=before;busy=false}
})
$('#eml').addEventListener('change',async e=>{
 const f=e.target.files[0];e.target.value=''
 if(!f||busy||demo||dirty)return
 if(!/\.eml$/i.test(f.name)||f.size>2000000)return toast('请选择不超过 2 MB 的 .eml 原信')
 if(!confirm('导入到真实邮箱的当前工作区记录？同一订单的新来信会暂停旧任务。不会发送邮件。'))return
 busy=true
 try{
    const encoded=await new Promise((resolve,reject)=>{
       const reader=new FileReader()
       reader.onload=()=>resolve(reader.result.split(',')[1])
       reader.onerror=()=>reject(Error('当前工作区文件读取失败'))
       reader.readAsDataURL(f)
    })
    const result=await call('importMail',{eml:encoded})
    diagnosis=null;query='';folder='in';sel=result.id;drawer=true;tab=1;pane='read'
    await refresh();toast(result.text)
 }catch(err){toast(err.message)}finally{busy=false}
})
modal.addEventListener('close',()=>{if(!modal.open)modal.innerHTML=''})
refresh().catch(e=>toast(e.message))
setInterval(async()=>{
 if(busy||!S||modal.open||document.hidden)return
 try{
 let next=await call('state')
 if(busy||modal.open||next.role!==role)return
 if(JSON.stringify(next)!==JSON.stringify(S)){
 if(dirty||document.activeElement.matches('input,textarea')||drawer&&document.querySelector('#details details[open]')){
   if(m&&next.rows.find(x=>x.id===m.id)?.rev!==m.rev)toast('该订单有更新，请关闭详情后重新核对。')
   return
 }
 if(dirty)return;let pos=drawer?$('#details')?.scrollTop||0:0;S=next;render();if(drawer&&$('#details'))$('#details').scrollTop=pos
 }
 }catch(e){toast('服务已断开，请检查启动窗口。')}
},8000)

document.addEventListener('keydown',e=>{if(e.key==='Escape'&&drawer&&!modal.open&&!busy&&(!dirty||confirm('放弃还未保存的更改？'))){drawer=false;render()}})
