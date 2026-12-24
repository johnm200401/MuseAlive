# 測試用：真的小夥伴程式，配上假的小夥伴、假的翻譯、假的聲音。
# 只能由「執行測試.py」在暫存資料夾裡啟動，不會碰到真的聊天、金鑰和設定。
import sys,os,asyncio,threading,contextlib,urllib.parse,json,base64,re
from pathlib import Path
HERE=Path.cwd();PORT=int(os.environ["MA_TEST_PORT"])
assert (HERE/"這是測試.txt").exists(),"只能在測試用的暫存資料夾裡跑"
sys.path.insert(0,str(HERE))
import musealive as y
assert Path(y.__file__).resolve().parent==HERE.resolve(),"載入到別的小夥伴了"
from musegadget.link_client import LinkSession,Header
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==");F={}
def ev(name,seq,**p): return {"type":"event","event":name,"seq":seq,"payload":p}

SPACE={"kind":"space_build_completed","widget_id":"w1","data":{"display_name":"測試作品","space_path":"/space/demo","slug":"demo","summary":"作品的說明","preview_image":{"icon_url":"https://x.metaaivm.com/fs/raw/workspace/a/icon.webp","card_url":"https://x.metaaivm.com/fs/raw/workspace/a/space-preview-card_640x400.webp?v=1"}}}
H=[]
for i in range(1,251):
    if i==100: r=dict(event_name="message.assistant",display_text="選一個",payload={"widgets":[{"widget_id":"o","kind":"option","data":{"options":["甲","乙"]}}]})
    elif i==101: r=dict(event_name="message.user",display_text="乙",payload={})
    elif i in(120,248): r=dict(event_name="message.assistant",display_text="做好了 [hatch_widget:w1]",payload={"widgets":[SPACE]})
    elif i==249: r=dict(event_name="delta.presentation",display_text="",payload=SPACE)
    elif i==30: r=dict(event_name="delta.presentation",display_text="",payload={"kind":"image","data":{"images":[{"mime":"image/png","path":"sandbox://workspace/z.png"}]}})
    else: r=dict(event_name=("message.user","message.assistant")[i%2],display_text=f"第 {i} 則"+("\n多一行"*(i%4)),payload={})
    H.append(dict(r,seq=i*10,message_id=f"h{i}"))
class Body:
    def __init__(s,st,b,h=()): s.status=st;s.b=b;s.headers=list(h)
    async def __aiter__(s):
        for i in range(0,len(s.b),16384): yield s.b[i:i+16384]
class Ses:
    class _device: node_id="fake"
    send_image=LinkSession.send_image
    def __init__(s): s.q=None
    async def wait_registered(self,t):pass
    async def _post_chat(self,b):
        im=b["items"][-1];raw=base64.b64decode(im["data_base64"]);print("IMAGE",im["mime_type"],len(raw),repr(b["message"]),raw[:3],flush=True)
        await self.q.put(b["message"]+"\n[image:%s workspace/user/up.png]"%im["mime_type"]);return {"ok":True,"status":200}
    async def send_chat(self,t): print("SENT",repr(t),flush=True);await self.q.put(t);return {"ok":True,"status":200}
    @contextlib.asynccontextmanager
    async def stream_http(self,m,path,max_buffer_bytes=0,headers=()):
        if path.startswith("/chat/history"):
            b=re.search(r"before_seq=(\d+)",path);print("HISTORY",path,flush=True);x=[h for h in H if not b or h["seq"]<int(b[1])];yield Body(200,json.dumps({"result":{"chat_events":x[-100:],"has_more":len(x)>100}}).encode());return
        p=urllib.parse.unquote(path);d=F.get(p.rpartition("/")[2],PNG);r=[h.value for h in headers if h.key=="Range"]
        if r:
            a,b=map(int,re.findall(r"\d+",r[0]));print("RANGE",p,r[0],flush=True)
            yield Body(206,d[a:b+1],[Header("Content-Range",f"bytes {a}-{min(b,len(d)-1)}/{len(d)}")])
        else: yield Body(200,d)
    async def subscribe_chat(self,opened=None):
        self.q=asyncio.Queue();opened.set();await asyncio.sleep(5)
        n=5
        while True:
            t=await self.q.get();yield ev("message.user",n,message_id="z%d"%n,role="user",display_text=t);n+=1
            if t=="回我": yield ev("message.assistant",n,message_id="r%d"%n,role="assistant",display_text="「第 %d 句」"%n);n+=1
from musegadget.link_client import SideChat,HttpStreamError
MAIN="00000000-0000-4000-8000-000000000001"
SIDE={"11111111-1111-4111-8111-111111111111":[dict(event_name=("message.user","message.assistant")[i%2],display_text=f"旅行 {i}",payload={},seq=i*10,message_id=f"t{i}") for i in range(1,131)]}
Q={}
class T(Ses):
    """有話題的假小夥伴：每個話題各自的紀錄和訂閱。說「回我」會回一句；說「別處」會讓旅行話題收到新訊息"""
    n=0
    async def open_side_chat(s,i): return SideChat(i,i in SIDE)
    @contextlib.asynccontextmanager
    async def stream_http(s,m,path,**k):
        t=re.search("session_id=([^&]+)",path)
        if path.startswith("/chat/history") and t:
            H=SIDE.get(t[1])
            if H is None: yield Body(404,b"{}");return
            b=re.search("before_seq=([0-9]+)",path);x=[h for h in H if not b or h["seq"]<int(b[1])]
            yield Body(200,json.dumps({"result":{"chat_events":x[-100:],"has_more":len(x)>100}}).encode());return
        async with super().stream_http(m,path,**k) as r: yield r
    async def subscribe_chat(s,sid=None,opened=None):
        if sid and sid not in SIDE: raise HttpStreamError(404,"/chat/subscribe")
        q=Q[sid]=asyncio.Queue();opened.set()
        while True:
            e=await q.get()
            if e is None: return
            yield e
    async def put(s,sid,role,text):
        T.n+=1;mid=f"L{T.n}"
        if sid: SIDE[sid].append(dict(event_name="message."+role,display_text=text,payload={},seq=10**6+T.n,message_id=mid))
        if sid in Q: await Q[sid].put({"type":"event","event":"message."+role,"seq":10**6+T.n,"payload":dict(message_id=mid,role=role,display_text=text,session_id=sid or MAIN)})
    async def send_voice(s,w,sid=None,**k): print("VOICE",(sid or "main")[:8],len(w),k,flush=True);return {"ok":True,"status":200}
    async def send_image(s,pic,mime,sid=None,*,message=""): print("IMAGE",(sid or "main")[:8],mime,len(pic),flush=True);return {"ok":True,"status":200}
    class _device: node_id="n1"
    async def _post_chat(s,b):
        import base64
        print("FILES",repr(b["message"]),[(i["type"],i.get("mime_type"),i.get("filename"),len(base64.b64decode(i.get("data_base64",""))),i.get("text")) for i in b["items"]],b.get("session_id","main")[:8],flush=True);return {"ok":not G.refuse,"status":415 if G.refuse else 200}
    async def send_chat(s,t,sid=None):
        print("SENT",(sid or "main")[:8],t,flush=True)
        if sid: SIDE.setdefault(sid,[])
        await s.put(sid,"user",t)
        async def later():
            await asyncio.sleep(1.2)
            if t=="回我": await s.put(sid,"assistant",f"「回答 {(sid or 'main')[:4]}」")
            async def st(code,text=None,name="agent.status"): await Q[sid].put({"type":"event","event":name,"payload":dict(activity_code=code,activity_text=text,session_id=sid or MAIN)})
            if t=="忙到底":
                await st("thinking","Thinking...");await asyncio.sleep(3);await st("researching","Searching the web");await asyncio.sleep(3)
                await st("generating","正在畫一張星空");await asyncio.sleep(3);await s.put(sid,"assistant","畫好了喔");await asyncio.sleep(2);await st("idle")
            if t=="錄影":
                await st("working");await asyncio.sleep(3.5);await st("responding");await asyncio.sleep(.5);await st("working");await asyncio.sleep(.5);await st("responding");await asyncio.sleep(1.5);await s.put(sid,"assistant","想好了喔");await st("online")
            if t=="很久":
                await st("working");await asyncio.sleep(17);await st("responding");await asyncio.sleep(1);await st("working");await asyncio.sleep(4);await st("online")
            if t=="怪": await Q[sid].put({"type":"event","event":"agent.status","payload":dict(activity_code="something_new",session_id=sid or MAIN)});await asyncio.sleep(1.5);await Q[sid].put({"type":"event","event":"task.status","payload":dict(status="completed",session_id=sid or MAIN)})
            if t=="別人": await Q[sid].put({"type":"event","event":"agent.status","payload":dict(activity_code="working",session_id="someone-else")})
            if t=="斷線": G.cut=True;y_hub().set_status(muse="重新連線中");await asyncio.sleep(19);G.cut=False
            if t=="別處": await s.put(next(iter(SIDE)),"assistant","「旅行有新訊息」")
        asyncio.ensure_future(later());return {"ok":True,"status":200}
class G(y.Gadget):
    def __init__(s,*a,**k): s.S=T()
    def attach(s,cfg,hub,sp): super().attach(cfg,hub,sp);hub.status["muse"]="已連線";G.hub0=hub;hub.main_id=MAIN
    cut=False
    refuse=False
    def _routable(s):
        if G.cut: return None
        s.S.chat_subscribed=threading.Event();s.S.chat_subscribed.set();return s.S
    async def run(s):
        try: await s.chats(s.S)
        finally: print("CLEAN EXIT",flush=True)
y_hub=lambda:G.hub0

import time,io,wave,http.server
C0=dict(tr=.4,sy=.5,fail=0,bad="")
_r=y.Speaker
class Sp(_r):
    def model(s): return "m"
    def _json(s,p,b=None,timeout=0):
        if C0["fail"]: raise y.urllib.error.URLError("off")
        m=b["messages"];print("TR",len(m),m[-1]["content"].replace("\n","/"),flush=True);time.sleep(C0["tr"])
        zh=m[-1]["content"];return {"choices":[{"message":{"content":"漢字漢字漢字漢字漢字漢字漢字" if C0["bad"] and C0["bad"] in zh else "これは"+zh}}]}
    def voice(s,more,ja):
        if more=="--load-only": time.sleep(.3);print("LOAD",flush=True);return b""
        time.sleep(C0["sy"]);print("SY",more,flush=True);b=io.BytesIO();w=wave.open(b,"wb");w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(b"\x10\x00"*int(24000*max(.5,len(ja)*.08)));w.close();return b.getvalue()
_lk=y.look;y.look=lambda cfg,sp:_lk(cfg,sp) if cfg['translator']=='xai' else {"lm":"沒有開" if C0["fail"]==2 else "ok","tts":"ok"}
class Ct(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        u=y.urllib.parse.urlsplit(s.path);q=dict(y.urllib.parse.parse_qsl(u.query))
        if u.path=="/set":
            for k,v in q.items(): C0[k]=type(C0[k])(float(v)) if k!="bad" else v
            if "fail" in q: G.hub0.set_status(lm="沒有開" if C0["fail"]==2 else "ok")
        if u.path=="/say": asyncio.run_coroutine_threadsafe(G.S0.put(None,"assistant",q["t"]),LOOP[0]).result(5)
        s.send_response(200);s.end_headers();s.wfile.write(b"ok")
    def log_message(s,*a): pass
threading.Thread(target=lambda:http.server.ThreadingHTTPServer(("127.0.0.1",PORT+1),Ct).serve_forever(),daemon=True).start()
LOOP=[]
_ru=G.run
async def run(s): LOOP.append(asyncio.get_running_loop());G.S0=s.S;await _ru(s)
G.run=run
class Sv(http.server.BaseHTTPRequestHandler):
    """假的 LM Studio 和 GPT-SoVITS，只回答「有開」"""
    def do_GET(s): b=b'{"data":[{"id":"m","type":"llm","state":"loaded"}]}';s.send_response(200);s.send_header("Content-Length",str(len(b)));s.end_headers();s.wfile.write(b)
    do_POST=do_GET
    def log_message(s,*a): pass
threading.Thread(target=lambda:http.server.ThreadingHTTPServer(("127.0.0.1",PORT+2),Sv).serve_forever(),daemon=True).start()
def ml(s,key=""):
    k=key or y.xai_key()
    if "bad" in k: raise RuntimeError("xAI 金鑰不對")
    return ["grok-9-new","grok-4.7","grok-4.3"]
Sp.xai_models=ml
def fx(s,rule,talk,key="",model="",trying=False):
    print("MODEL",model or s.cfg["xai_model"],flush=True)
    k=key or y.xai_key()
    if not k: raise RuntimeError("還沒有 xAI 金鑰")
    if "bad" in k: raise RuntimeError("xAI 金鑰不對")
    return "これは雲です。"
Sp.ask_xai=fx
y.Gadget=G;y.Speaker=Sp;y.token=lambda:"x";y.identity.load_or_create=lambda:None;y.autostart_on=lambda:False
y.LIGHT_S=2
y.Backup.home=lambda s:HERE/"備份"
y.Phones.API=f"http://127.0.0.1:{PORT+2}/"
import logging;logging.basicConfig(level=logging.INFO)
try: asyncio.run(y.main())
except (KeyboardInterrupt,asyncio.CancelledError): pass
