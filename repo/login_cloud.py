"""TradeFlow 0.5 private Codespaces launcher. Does not change project files.
Run python3 login_cloud.py in the repository root or next to start.py.
"""
import hashlib, json, os, re, secrets, sys, threading, webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SCRIPT = r"""
(()=>{
 const box=document.querySelector('#modal');
 const expected=__EXPECTED__;
 const marker=__MARKER__;
 const proof={'X-TF-Page':marker,'X-TF-Origin':location.origin};
 const tips={
  L03:'本次启动口令不匹配。请复制当前正在运行的终端中两条横线之间的内容，保留大小写。',
  L04:'当前页面和启动网址不一致。请从最新终端打开完整 HTTPS 地址，勿用内嵌预览。',
  L05:'来源与当前个人工作台不匹配。请在独立浏览器标签页打开本次终端链接。',
  L13:'页面已过期。请按 Ctrl+Shift+R 强制刷新后再登录。',
  L14:'请使用同一账号，在独立浏览器标签中打开本次终端给出的完整网址。',
  L15:'浏览器未能完成同源验证。请用 Chrome 或 Edge 新标签页打开，不要用内嵌预览。',
  L16:'工作台来源标记未送达，请用本次终端给出的网址刷新。',
  L17:'服务返回了未知来源。请检查 18765 的端口协议是否设为 HTTP。',
  L06:'服务未收到登录信息，请检查私有端口转发和浏览器会话。',
  L07:'登录接口不可用，请确认正在运行 login_cloud.py，并刷新网页。',
  L08:'口令通过，工作台数据未能加载。请检查终端提示。'
 };
 const site=document.createElement('meta');
 site.name='referrer';site.content='same-origin';document.head.appendChild(site);
 function login(){
  box.innerHTML='<h2>打开个人工作台</h2><p>云端修正版 · 请复制本次启动口令。这里不填写 163 授权码或 API Key。</p><form><input type="password" required autocomplete="off" autocapitalize="none" spellcheck="false" aria-label="启动口令" placeholder="粘贴终端口令"><small></small><p role="alert" style="color:#ad3030"></p><button class="primary">进入工作台</button></form>';
  box.showModal();
  const f=box.querySelector('form'),i=f.querySelector('input'),a=f.querySelector('[role=alert]'),b=f.querySelector('button');
  const value=()=>i.value.replace(/\s/g,'');
  i.oninput=()=>{f.querySelector('small').textContent='已输入 '+value().length+' / 43 位';a.textContent=''};
  const msg=(c,t)=>{a.textContent=c+' · '+t};
  b.disabled=i.disabled=true;
  if(location.origin!==expected){msg('L14',tips.L14);return}
  a.textContent='正在确认工作台连接…';
  fetch('/tf-check',{method:'POST',mode:'same-origin',credentials:'same-origin',referrerPolicy:'same-origin',redirect:'error',cache:'no-store',headers:{...proof,'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(12000)})
   .then(async r=>{
    if(!(r.headers.get('content-type')||'').includes('application/json'))return msg('L09','请登录 GitHub 后重新打开个人工作台。');
    const result=await r.json();
    if(!r.ok||!result.ready){const code=result.code||'L07';return msg(code,tips[code]||tips.L07)}
    a.textContent='';f.querySelector('small').textContent='连接检查通过，请输入本次启动口令。';
    i.disabled=b.disabled=false;i.focus()
   }).catch(()=>msg('L12','未能连接服务。请检查端口转发和 GitHub 登录状态。'));
  f.onsubmit=async e=>{
   e.preventDefault();const k=value();
   if(k.length!==43)return msg('L01','请只复制 43 位口令，不要复制说明文字和横线。');
   if(!/^[a-zA-Z0-9_-]+$/.test(k))return msg('L02','包含非英文字符，请从终端复制，不要手动输入。');
   b.disabled=true;a.textContent='正在核对…';
   const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),15000);
   try{
    const r=await fetch('/api',{method:'POST',mode:'same-origin',referrerPolicy:'same-origin',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{...proof,'Content-Type':'application/json','X-Token':k},body:JSON.stringify({op:'state',role:'跟单员'}),signal:ctrl.signal});
    if(!(r.headers.get('content-type')||'').includes('application/json'))return msg('L09','未收到工作台响应（HTTP '+r.status+'）。请在同一浏览器登录 GitHub 后重新打开终端链接。');
    const data=await r.json();
    if(!r.ok||!data.result){const c=data.code||(r.ok?'L08':'L07');return msg(c,tips[c]||tips.L07)}
    try{sessionStorage.tf=k;sessionStorage.tfRole='跟单员';sessionStorage.tfMode='demo'}catch{return msg('L10','请允许此网站使用会话存储后再试。')}
    i.value='';box.close();box.innerHTML='';
    const s=document.createElement('script');s.src='/desk.js';
    s.onerror=()=>{box.textContent='L11 · 口令已通过，但工作台脚本加载失败。请强制刷新。';box.showModal()};
    document.body.appendChild(s);
   }catch{return msg('L12','登录请求中断。请确认服务未停止、浏览器已登录 GitHub，并在新标签页打开私有端口。')}
   finally{b.disabled=false;clearTimeout(timer)}
  };
 }
 if(location.hash)history.replaceState(null,'','/');
 try{sessionStorage.removeItem('tf')}catch{}
 box.addEventListener('cancel',e=>{if(box.querySelector('form'))e.preventDefault()});
 login()
})();
"""

def main():
    here=Path(__file__).resolve().parent
    root=next((p for p in (here,here/'repo',here.parent) if all((p/v).is_file() for v in ['app.py','start.py','private.html','desk.js','session.js'])),None)
    if root is None:sys.exit('请把 login_cloud.py 放在 start.py 所在的文件夹，或放在 repo 的上一级。')
    sys.path.insert(0,str(root))
    import start
    origin=start.endpoint(os.environ)
    addr=input('163 邮箱地址（直接回车只体验演示与 AI，不要填授权码） > ').strip().lower()
    if addr and not re.fullmatch(r'[a-z0-9_.+-]{1,64}@163\.com',addr):sys.exit('请填写 163 邮箱地址。')
    os.environ['TF_ADDRESS']=addr or 'demo@example.org'
    os.environ['TF_HOME']=str(Path.home()/'TradeFlowWorkspace'/hashlib.sha256((addr or 'demo').encode()).hexdigest()[:24])
    import app
    app.HOST='127.0.0.1:18765'
    app.HOSTS={app.HOST,'localhost:18765',urlsplit(origin).netloc}
    app.ORIGIN=origin
    if not addr:
        act=app.act
        def demo(p):
            if p.get('op')=='connect':raise app.Issue('请重新启动 login_cloud.py 并输入邮箱地址。')
            return act(p)
        app.act=demo
    # A per-process page proof is independent of the startup token. Only the
    # same-origin application fetches these scripts. No permissive CORS.
    marker=secrets.token_urlsafe(32)
    login_js=SCRIPT.replace('__EXPECTED__',json.dumps(origin)).replace('__MARKER__',json.dumps(marker)).encode()
    desk=(root/'desk.js').read_text(encoding='utf-8')
    old="fetch('/api',{method:'POST',headers:{"
    if desk.count(old)!=1:sys.exit('desk.js 版本不匹配。请使用 TradeFlow v0.5 GitHub 版。')
    new="fetch('/api',{method:'POST',mode:'same-origin',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'same-origin',headers:{'X-TF-Origin':location.origin,'X-TF-Page':"+json.dumps(marker)+","
    desk=desk.replace(old,new).encode()
    def local_forward(value):
        # Accept only a loopback translation or a missing/redacted value from
        # the private reverse proxy. Page proof and browser checks still apply.
        if value in (None,'','null'):return True
        if value=='http://'+urlsplit(origin).netloc:return True
        return bool(re.fullmatch(r'https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/?',value))
    class Personal(app.Handler):
        def end_headers(self):
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            super().end_headers()

        def send_header(self,key,value):
            if key.lower()=='referrer-policy':value='same-origin'
            super().send_header(key,value)
        def do_GET(self):
            if self.headers.get('Host') not in app.HOSTS:return self.reply(404,b'')
            if self.path in ('/session.js','/desk.js'):
                if self.headers.get('Sec-Fetch-Site') not in (None,'same-origin','none'):return self.reply(403,b'')
                return self.reply(200,login_js if self.path=='/session.js' else desk,'text/javascript; charset=utf-8')
            super().do_GET()
        def do_POST(self):
            def fail(c):
                print('请求未通过 · '+c,flush=True)
                self.reply(403,json.dumps({'code':c}).encode())
            if self.path not in ('/api','/tf-check'):return fail('L07')
            h=self.headers
            if len(h.get_all('Host',[]))!=1 or h.get('Host') not in app.HOSTS:return fail('L04')
            if h.get_all('X-TF-Origin')!=[app.ORIGIN]:return fail('L16')
            if len(h.get_all('X-TF-Page',[]))!=1 or not secrets.compare_digest(h['X-TF-Page'].encode(),marker.encode()):return fail('L13')
            if h.get_content_type()!='application/json':return fail('L07')
            if len(h.get_all('Origin',[]))>1:return fail('L05')
            if h.get('Sec-Fetch-Site') not in (None,'same-origin'):return fail('L15')
            if h.get('Sec-Fetch-Mode') not in (None,'same-origin','cors'):return fail('L15')
            if h.get('Origin')!=app.ORIGIN:
                if not origin.startswith('https://'):return fail('L05')
                if not local_forward(h.get('Origin')):return fail('L17')
                # Normalise only a validated proxy request. Never trust a
                # client-supplied forwarded host, and never change X-Token.
                if 'Origin' in h:h.replace_header('Origin',app.ORIGIN)
                else:h['Origin']=app.ORIGIN
            if self.path=='/tf-check':
                if h.get("Content-Length")=="2":self.rfile.read(2)
                self.close_connection=True
                return self.reply(200,b'{"ready":true}')
            if len(h.get_all('X-Token',[]))>1:return fail('L06')
            k=self.headers.get('X-Token','')
            if not k:return fail('L06')
            if not secrets.compare_digest(k.encode(),app.TOKEN.encode()):return fail('L03')
            # Keep the original server's checks and business rules.
            super().do_POST()
    try:server=ThreadingHTTPServer(('127.0.0.1',18765),Personal)
    except OSError:sys.exit('18765 端口不可用。先到旧终端按 Ctrl+C 停止旧服务，再重新运行 login_cloud.py。')
    threading.Thread(target=app.loop,daemon=True).start()
    print('云端修正版 · 请使用同一账号，在独立浏览器标签页打开以下网址。Codespaces 的端口保持 Private。')
    print(origin+'/',flush=True)
    print('请只复制两条横线中间的整行，不要分享口令或截图。')
    print('───────────────────────────────────────────')
    print(app.TOKEN,flush=True)
    print('───────────────────────────────────────────')
    print('登录前会自动检查连接。请保持这个终端打开，按 Ctrl+C 停止。',flush=True)
    if not origin.startswith('https:'):webbrowser.open(origin+'/')
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
