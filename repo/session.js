(()=>{
 const key=location.hash.slice(1)||sessionStorage.tf||'';
 if(location.hash)history.replaceState(null,'','/');
 const box=document.querySelector('#modal');
 function run(v){
  sessionStorage.tf=v;
  if(box.open)box.close();
  box.innerHTML='';
  const s=document.createElement('script');s.src='/desk.js';document.body.appendChild(s);
 }
 if(key)return run(key)
 box.innerHTML='<h2>打开个人工作台</h2><p>请从运行 start.py 的终端复制本次启动口令。请勿在这里输入授权码或 API Key。</p><form><input aria-label="启动口令" type="password" autocomplete="off" required maxlength="100" placeholder="启动口令"><p role="alert"></p><button class="primary">进入工作台</button></form>'
 box.addEventListener('cancel',e=>{if(!sessionStorage.tf)e.preventDefault()})
 box.showModal()
 box.querySelector('form').onsubmit=async e=>{
  e.preventDefault();const k=box.querySelector('input').value.trim()
  try{
   if(!/^[a-zA-Z0-9_-]{43}$/.test(k))throw Error()
   const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Token':k},body:'{"op":"state"}'})
   if(!r.ok||!(await r.json()).result)throw Error()
   run(k)
  }catch{box.querySelector('[role=alert]').textContent='请核对最新启动口令和终端网址，确认已登录对应的 Codespace。'}
 }
})()
