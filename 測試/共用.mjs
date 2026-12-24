import {spawn} from "child_process";import fs from "fs";
// 開一個假小夥伴和一個看不見的 Edge，讓測試操作畫面。只能由「執行測試.py」啟動
const S=process.cwd(),PORT=+process.env.MA_TEST_PORT,PY=process.env.MA_TEST_PY,EDGE=["C:/Program Files (x86)","C:/Program Files"].map(x=>x+"/Microsoft/Edge/Application/msedge.exe").find(x=>fs.existsSync(x));export const wait=t=>new Promise(r=>setTimeout(r,t));
const srv=spawn(PY,[process.env.MA_TEST_FAKE],{cwd:S,stdio:["pipe",fs.openSync("t.log","w"),fs.openSync("t.err","w")],env:{...process.env,PYTHONUTF8:"1"}});
let br0;srv.on("exit",x=>{if(!ending){console.log("BAD 假小夥伴沒有開起來或中途關掉",x,fs.readFileSync("t.err","utf8").slice(-600));br0?.kill();process.exit(1)}});let ending=false;
fs.rmSync(S+"/edgep",{recursive:true,force:true});
const br=br0=spawn(EDGE,["--headless=new","--remote-debugging-port="+(PORT+3),"--user-data-dir="+S+"/edgep","--no-first-run","--disable-background-networking","--disable-component-update","--disable-sync","--disable-extensions","--mute-audio","--autoplay-policy=no-user-gesture-required","about:blank"],{stdio:"ignore"});
let l;for(let i=0;i<50&&!l;i++){await wait(300);l=await fetch(`http://127.0.0.1:${PORT+3}/json`).then(r=>r.json()).then(a=>a.find(x=>x.type==="page")).catch(()=>0)}
const w=new WebSocket(l.webSocketDebuggerUrl);await new Promise(r=>w.onopen=r);let n=0;const P={},errs=[],net=[];
w.onmessage=e=>{const d=JSON.parse(e.data);if(d.id){P[d.id](d);delete P[d.id]}else if(d.method==="Runtime.exceptionThrown")errs.push(d.params.exceptionDetails.exception?.description||d.params.exceptionDetails.text);else if(d.method==="Network.responseReceived")net.push([d.params.response.status,d.params.response.url.replace(/k=[^&]*/,""),d.params.response.fromDiskCache])};
export const c=(method,params={})=>new Promise(r=>{P[++n]=r;w.send(JSON.stringify({id:n,method,params}))});
export const js=async x=>{const r=await c("Runtime.evaluate",{expression:"(async()=>{"+x+"})()",awaitPromise:true,returnByValue:true,userGesture:true});if(r.result.exceptionDetails)return "ERR "+r.result.exceptionDetails.exception.description;return r.result.result.value};
let bad=0;export const ok=(n,v,x="")=>{if(!v)bad++;console.log(v?"ok ":"BAD",n,x)};
await c("Page.enable");await c("Runtime.enable");await c("Page.bringToFront");await c("Emulation.setFocusEmulationEnabled",{enabled:true});
export const shot=async f=>fs.writeFileSync(f,Buffer.from((await c("Page.captureScreenshot",{format:"png"})).result.data,"base64"));
export const g=(p,o={})=>fetch(`http://127.0.0.1:${PORT+1}/`+p+"?"+new URLSearchParams(o));export const log=()=>fs.readFileSync("t.log","utf8");
await c("Emulation.setDeviceMetricsOverride",{width:900,height:700,deviceScaleFactor:1,mobile:false});
await c("Page.navigate",{url:`http://127.0.0.1:${PORT}/?k=test&app=1`});for(let i=0;i<30;i++){await wait(250);if(await js("return typeof topics!=='undefined'&&topics.length>0&&!!cur")===true)break}
await js("$('go').hidden=true;chat(true);muted=false;listen();window.logs=[];window.at={};setInterval(()=>{const d=$('log').lastElementChild,e=els[d.dataset.m];logs.push([Math.round(performance.now()),d.classList.contains('hush')?-1:d.querySelector('span').textContent.length,playing?saying.part??'w':'-',state,!!e?.p,d.dataset.m]);if(playing&&!player.paused&&player.currentTime>0&&saying.part>=0){const k=saying.id+'/'+saying.part;at[k]??=[saying.part,d.querySelector('span').textContent,Math.round(performance.now())]}},50)");await wait(4500);
export const done=async()=>{ok("網頁沒有錯誤",!errs.length,errs.join("|"));console.log("沒過的",bad);ending=true;await c("Browser.close");srv.kill();process.exit(bad?1:0)};
