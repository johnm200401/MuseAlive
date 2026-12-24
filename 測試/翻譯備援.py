# xAI 沒回應就改用 LM Studio，都不行就提示。兩邊都是假的
import sys,json,threading,time,http.server,pathlib,os;PORT=int(os.environ['MA_TEST_PORT']);sys.path.insert(0,str(pathlib.Path.cwd()))
import musealive as y
assert pathlib.Path(y.__file__).resolve().parent==pathlib.Path.cwd().resolve();y.save_xai_key("xai-abcdefgh12345678")
X=["ok"];L=["ok"];n={"x":0,"l":0};bad=0
class H(http.server.BaseHTTPRequestHandler):
    def out(s,c,b):
        d=json.dumps(b).encode();s.send_response(c);s.send_header("Content-Length",str(len(d)));s.end_headers()
        try: s.wfile.write(d)
        except OSError: pass
    def do_GET(s): s.out(200,{"data":[{"id":"q","state":"loaded" if L[0]!="empty" else "not-loaded","type":"llm"}]})
    def do_POST(s):
        s.rfile.read(int(s.headers["Content-Length"]))
        if "responses" in s.path:
            n["x"]+=1
            if X[0]=="slow": time.sleep(3)
            s.out(*{"ok":(200,{"output":[{"type":"message","content":[{"type":"output_text","text":"エックスです"}]}]}),"slow":(200,{}),"credit":(403,{"error":"used all available credits"})}[X[0]])
        else: n["l"]+=1;s.out(*((200,{"choices":[{"message":{"content":"エルエムです"}}]}) if L[0]=="ok" else (500,{})))
    def log_message(s,*a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1",PORT),H).serve_forever,daemon=True).start()
B=f"http://127.0.0.1:{PORT}";cfg={**y.DEFAULT,"translator":"xai","xai_url":B+"/v1","lm_url":B};s=y.Speaker(cfg,None)
_x=s.xai;s.xai=lambda p,k,b=None,timeout=20:_x(p,k,b,1.5 if X[0]=="slow" else timeout)
def go():
    n.update(x=0,l=0);t=time.time()
    try: v=s.translate("歡迎回來喔。")
    except Exception as e: v="ERR "+str(e)
    d=y.look(cfg,s);return v,n["x"],n["l"],d["lm"],d["by"],round(time.time()-t,1)
def ck(name,got,want):
    global bad;ok=got[:len(want)]==want;bad+=not ok;print("ok " if ok else "BAD",name,got)
ck("xai fine",go(),("エックスです。",1,0,"ok",""))
X[0]="credit";ck("credit -> lm",go(),("エルエムです。",1,1,"ok","xAI 說額度用完了"))
ck("next: straight to lm",go(),("エルエムです。",0,1,"ok"))
X[0]="ok";ck("still resting",go(),("エルエムです。",0,1))
s.rest=time.monotonic()-1;ck("after rest: back to xai",go(),("エックスです。",1,0,"ok",""))
X[0]="slow";ck("no answer -> lm",go(),("エルエムです。",1,1,"ok","連不上 xAI"))
L[0]="empty";ck("both down, resting",go(),("ERR 連不上 xAI，LM Studio 也沒有載入模型",1,0,"連不上 xAI，LM Studio 也沒有載入模型",""))
X[0]="ok";ck("lm down while resting, xai back",go(),("エックスです。",1,0,"ok",""))
X[0]="credit";L[0]="fail";ck("lm errors",go(),("ERR xAI 說額度用完了，LM Studio 也翻譯失敗",1,1))
cfg["lm_url"]="http://127.0.0.1:9";ck("lm closed",go(),("ERR xAI 說額度用完了，LM Studio 也沒有開",))
cfg["lm_url"]=B;L[0]="ok";y.save_xai_key("");s.fresh();ck("no key -> lm",go(),("エルエムです。",0,1,"ok","還沒有 xAI 金鑰"))
cfg["translator"]="lm";L[0]="empty";X[0]="ok";s.fresh();ck("lm chosen never uses xai",go(),("ERR LM Studio 沒有載入模型",0,0,"沒有載入模型",""))
print("沒過的",bad);sys.exit(bool(bad))
