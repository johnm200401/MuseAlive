# 安全和不弄丟資料：危險的檔案、檔案太大、同時存設定、備份不含鑰匙、壞掉的連線
import sys,os,json,shutil,tempfile,time,asyncio,threading,socket,types,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,os.getcwd());import musealive as y
R=Path.cwd();PORT=int(os.environ['MA_TEST_PORT']);BK=Path(tempfile.mkdtemp());assert y.ROOT==R.resolve();bad=0
def ok(n,v,x=""):
    global bad;bad+=not v;print("ok " if v else "BAD",n,x)
# 相簿
class Hub: 
    def everywhere(s,*a):pass
    def notify(s,*a):pass
loop=asyncio.new_event_loop();threading.Thread(target=loop.run_forever,daemon=True).start()
D={"a.pdf.exe":b"MZ","x.lnk":b"L","好.pdf":b"P"*900000,"p.png":b"i","n.exe. ":b"z"}
async def part(s,path,a,b):
    n=path.rpartition("/")[2]
    if n=="huge.zip": return b"x"*100,1<<45
    return D[n][a:b+1],len(D[n])
y.fetch_part=part
al=y.Album.__new__(y.Album);al.loop=loop;al.lock=threading.Lock();al.had=set();al.hub=Hub()
for i,n in enumerate(D): al.fetch(None,str(i),"application/octet-stream","/w/"+n,1.7e9)
names=sorted(p.name for p in y.ALBUM.rglob("*") if p.is_file());ok("runnable files get _",all(not n.lower().endswith((".exe",".lnk")) for n in names)and any(n.endswith("a.pdf.exe_")for n in names),names)
f=next(y.ALBUM.rglob("*好.pdf"));ok("marked as from outside","ZoneId=3" in open(str(f)+":Zone.Identifier").read() and abs(f.stat().st_mtime-1.7e9)<1 and f.stat().st_size==900000)
try: al.fetch(None,"h","","/w/huge.zip",1);ok("huge refused",False)
except RuntimeError as e: ok("huge refused",True,e)
ok("no temp left",not list(y.ALBUM.glob("*.tmp")))
# 設定
cfg=y.load_settings();k=cfg["key"]
ts=[threading.Thread(target=y.save_settings,args=(cfg,{"auto_speak_max":i} if i%2 else {"speed":1+i/100})) for i in range(40)];[t.start() for t in ts];[t.join() for t in ts]
d=json.loads((R/"settings.json").read_text("utf-8"));ok("saves at once",d["key"]==k and d["auto_speak_max"]==cfg["auto_speak_max"] and d["speed"]==cfg["speed"])
ok("no folder: no program",y.tool({"sovits_dir":""},"ffmpeg.exe") is None and y.tool({"sovits_dir":"."},"t.py") is None)
# 備份
b=y.Backup.__new__(y.Backup);b.cfg={**cfg,"backup":"C","gpt":"","sovits":"","sovits_dir":str(R)};b.hub=Hub();b.home=lambda:BK
b.copy();ks=[json.loads(p.read_text("utf-8"))["key"] for p in (BK).rglob("settings.json")];ok("key not in backup",ks==["",""],ks);ok("real key kept",json.loads((R/"settings.json").read_text("utf-8"))["key"]==k)
# 連線
cfg.update(port=PORT,listen="127.0.0.1");hub=y.Hub()
sv=y.make_server(cfg,hub,types.SimpleNamespace(),None,loop,types.SimpleNamespace(all={}),al,b);threading.Thread(target=sv.serve_forever,daemon=True).start()
def raw(s,w=3):
    c=socket.create_connection(("127.0.0.1",PORT));c.settimeout(w);c.sendall(s)
    try: return c.recv(300).split(b"\r\n")[0]
    except TimeoutError: return b"timeout"
ok("negative length",b"400" in raw(f"POST /settings?k={k} HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n".encode()))
def face(b,n=None):
    q=urllib.request.Request(f"http://127.0.0.1:{PORT}/face?k={k}",b,{"Content-Type":"image/png"});return urllib.request.urlopen(q).status
face(b"AAAA");c=socket.create_connection(("127.0.0.1",PORT));c.sendall(f"POST /face?k={k} HTTP/1.1\r\nHost: x\r\nContent-Type: image/png\r\nContent-Length: 99\r\n\r\nBB".encode());c.shutdown(1);time.sleep(.5)
ok("cut upload keeps old face",(y.FACE/"face.png").read_bytes()==b"AAAA");face(b"CCCC");ok("same kind replaced",(y.FACE/"face.png").read_bytes()==b"CCCC" and len(list(y.FACE.iterdir()))==1)
c=socket.create_connection(("127.0.0.1",PORT));c.sendall(b"GET / HT");t=time.time();c.settimeout(40);r=c.recv(9);ok("silent stranger dropped",r==b"" and 28<time.time()-t<34,round(time.time()-t))
shutil.rmtree(BK,ignore_errors=True);print("沒過的",bad,flush=True);os._exit(bool(bad))
