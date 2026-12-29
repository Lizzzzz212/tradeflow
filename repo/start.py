"""Single-user personal workbench. Run only in a private GitHub Codespace or on localhost."""
from pathlib import Path
import re, os, sys, threading, webbrowser, hashlib
from http.server import ThreadingHTTPServer
def endpoint(env):
    code=env.get('CODESPACE_NAME','')
    if not code:
        if env.get('CODESPACES')=='true':raise SystemExit('缺少工作区名称，请使用个人 Codespace')
        return 'http://127.0.0.1:18765'
    site=env.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN') or 'app.github.dev'
    if not re.fullmatch('[a-zA-Z0-9-]+',code) or site!='app.github.dev':
        raise SystemExit('请使用 github.com 的个人 Codespace 或在本机运行。')
    return 'https://'+code+'-18765.'+site
def main():
    origin=endpoint(os.environ)
    cloud=origin.startswith('https')
    print('贸序 v0.5  |  本人专用。只输入邮箱地址，授权码与 API Key 在工作台中设置。')
    addr=input('163 邮箱地址（直接回车只体验演示与 AI） > ').strip().lower()
    if addr and not re.fullmatch(r'[a-z0-9_.+-]{1,64}@163\.com',addr):sys.exit('请使用 163.com 地址。')
    os.environ['TF_ADDRESS']=addr or 'demo@example.org'
    os.environ['TF_HOME']=str(Path.home()/'TradeFlowWorkspace'/hashlib.sha256((addr or 'demo').encode()).hexdigest()[:24])
    import app
    app.HOST='127.0.0.1:18765'
    app.HOSTS={app.HOST,'localhost:18765',origin.split('//')[1]}
    app.ORIGIN=origin
    if not addr:
        previous=app.act
        def demo_only(p):
            if p.get('op')=='connect':raise app.Issue('启动时未填写邮箱地址，请停止并重新运行，在终端输入163邮箱地址。')
            return previous(p)
        app.act=demo_only
    try:server=ThreadingHTTPServer(('127.0.0.1',18765),app.Handler)
    except OSError:sys.exit('18765 端口已被占用。请先停止之前的工作台。')
    threading.Thread(target=app.loop,daemon=True).start()
    print('个人工作台地址  '+origin+'/',flush=True)
    if cloud:print('请在 Ports 检查 18765 为 Private，再用本人 GitHub 登录的浏览器打开上述地址。')
    print('一次启动口令  '+app.TOKEN+'\n请勿转发或在录屏里展示。Ctrl+C 停止。',flush=True)
    if not cloud:webbrowser.open(origin+'/#'+app.TOKEN)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
