// 說話和動畫。第幾項：1 分段念、2 停止、失敗、靜音、3 沒有在做事時 8 秒就顯示、4 關掉「配合語音」、5 先場景再念、6 長場景時點一下和停止、7 不用等聲音的情況、8 都不能翻譯時的提示、9 待機影片每次不同、10 思考影片輪流、11 合成很慢時字會等、13 連著兩則、14 念出聲音才播說話影片
import {c,js,ok,g,log,wait,shot,done} from "./共用.mjs";
const run=async(t,ms,mid)=>{const old=await js("logs.length=0;return $('log').lastElementChild.dataset.m");await g("say",{t});if(mid)await mid();await wait(ms);return js("const old="+JSON.stringify(old)+";logs.splice(0,logs.findIndex(x=>x[5]!==old));const o=[];for(const x of logs){const l=o.at(-1);if(!l||l[2]!==x[2]||l[3]!==x[3]||(l[1]<0)!==(x[1]<0)||l[4]!==x[4])o.push(x)}const f=logs[0][0];return {ch:o.map(x=>[x[0]-f,...x.slice(1,5)].join(',')).join(' '),max:Math.max(...logs.map(x=>x[1])),steps:new Set(logs.map(x=>x[1])).size,mono:logs.every((x,i)=>!i||x[1]>=logs[i-1][1]||x[1]<0&&i<3),end:logs.at(-1),text:$('log').lastElementChild.querySelector('span').textContent}")};
const A="*走過來* 「你回來了！今天辛苦了喔。我煮了**好喝**的湯，快來喝吧。」（笑）「等你好久了喔！」 *抱住你*";
const part=process.argv[2];
if(part==="10"){await js("window.same=1;set('think')");await wait(700);const th=[];for(let q=0;q<11;q++){const x=await js("return cur.src.slice(-8)");if(th.at(-1)!==x)th.push(x);await wait(450)}
ok("thinking takes turns",await js("return same===1&&state==='think'&&!cur.loop")===true&&new Set(th).size===2&&th.length>=3,th.join(" "))}
if(part==="9"){const now=()=>js("return decodeURIComponent((cur?.src||'').split('?')[0].split('/').pop()+(cur?.src||'').replace(/k=[^&]*/,''))"),nm=x=>(String(x).match(/(idle2?|think2?|talk)\.mp4/)||[])[1]||x;
const seen=[];for(let r=0;r<3;r++){await js("set('idle')");await wait(700);const a=nm(await now());let same=true;for(let q=0;q<4;q++){await wait(500);if(nm(await now())!==a)same=false}seen.push(a);await js('idleAt-=20000');ok("idle round "+r+" stays",same&&await js("return !cur.paused&&cur.loop")===true,a);await js("set('think')");await wait(600)}
ok("different every time",seen.every((x,k)=>!k||x!==seen[k-1]),seen.join(" "));await js("set('idle')");await wait(700);const b=nm(await now());await js("set('think')");await wait(700);await js("set('idle')");await wait(700);ok("short stop does not use a turn",nm(await now())===b&&b!==seen.at(-1));await js("set('idle')");await wait(600);const a=nm(await now());await js("refit()");await wait(1800);ok("refresh list keeps it",nm(await now())===a&&await js("return cur.loop")===true)}
if(part==="11"){await g("set",{tr:11});const r=await run("*走過來* 「這次等得比較久，字還是要跟著聲音喔。」",15500);const first=await js("return Object.values(at)[0]");
ok("scene shown early, text waits past 8 s",first&&first[1].startsWith("走過來")&&!first[1].includes("這次等"),JSON.stringify(first)+r.ch);ok("typed with the voice",r.steps>12&&r.mono&&!r.end[4]&&r.text.includes("聲音喔"),r.steps)}
if(part==="13"){await g("say",{t:"第一則先來，念的時候第二則也到了。"});const r=await run("這是第二則，要等第一則念完才出來。",7000);ok("two in a row",r.ch.includes("talk")&&r.end[1]>10&&!r.end[4]&&r.steps>8,r.ch)}
if(part==="14"){await js("window.V=[];window.VT=[];const kind=()=>{const u=cur?.src;return Object.keys(clips).find(k=>clips[k].includes(u))};setInterval(()=>{const x=[kind(),state,!player.paused&&player.currentTime>0].join();if(V.at(-1)!==x){V.push(x);VT.push(performance.now())}},40)");
await js("set('reply')");await wait(1500);ok("replying: not the talking clip",await js("return V.at(-1)")==="think,reply,false",await js("return V.join(' | ')"));await js("V.length=VT.length=0");await g("set",{tr:2});await g("say",{t:"*揮手* 「你好呀，今天過得怎麼樣？」"});await wait(6500);const v=await js("return V");
ok("talking clip only with voice",v.filter(x=>x.startsWith("talk")).every(x=>/true$/.test(x)||x==="talk,idle,false"||x==="talk,talk,false")&&v.some(x=>x==="talk,talk,true"),v.join(" | "));const T=await js("return VT"),gap=T[v.findIndex(x=>/true$/.test(x))]-T[v.findIndex(x=>x.startsWith("talk"))];ok("clip and voice start together",gap<250,Math.round(gap)+" ms");ok("ends idle",v.at(-1).startsWith("idle,idle"),v.at(-1))}
if(part==="8"){await c("Emulation.setDeviceMetricsOverride",{width:290,height:420,deviceScaleFactor:1,mobile:false});await js("mini(1)");
const T="沒有聲音：xAI 說額度用完了，LM Studio 也沒有載入模型";await js(`stat({...last,lm:"xAI 說額度用完了，LM Studio 也沒有載入模型",voice:"${T}"})`);await wait(300);ok("notice shown",await js("return $('say').textContent+$('toast').textContent").then(x=>x.split("LM Studio 也沒有載入模型").length===3));await shot("fall_mini.png");
await c("Emulation.setDeviceMetricsOverride",{width:900,height:600,deviceScaleFactor:1,mobile:false});await wait(300);await shot("fall_pc.png");
await js(`stat({...last,lm:"ok",voice:"",by:"xAI 說額度用完了"})`);ok("lamp explains",await js("return lamps[1].classList.contains('ok')&&lamps[1].dataset.t")==="翻譯 正常（xAI 說額度用完了，先用 LM Studio）")}
if(part==="1"){
let r=await run(A,8500);ok("full at the end",r.text.endsWith("抱住你")&&!r.end[4]&&r.end[2]==="-"&&r.end[3]==="idle",r.ch);ok("typed gradually",r.steps>25&&r.mono,[r.steps,r.mono]);ok("scene first, three parts",/^0,\d+,-,think,true/.test(r.ch)&&[0,1,2].every(p=>r.ch.includes(","+p+",talk")),"");ok("no idle between",!/talk.*idle.*talk/.test(r.ch));
ok("later parts keep voice and context",(log().match(/SY --keep/g)||[]).length===3&&/TR 6/.test(log()),"");ok("whole audio kept",await js("const e=els[$('log').lastElementChild.dataset.m];return !!e.audio&&!e.d.querySelector('.keepv').hidden")===true);
await js("$('log').lastElementChild.querySelector('.read').click()");await wait(700);ok("read again plays whole",await js("return playing&&saying.part===undefined&&player.duration>3")===true);await js("$('stop').click()");await wait(200);ok("stopped",await js("return !playing&&state==='idle'")===true);
}if(part==="7"){let r;r=await run("沒有要念的。"+"這是很長的說明文字".repeat(30),600);ok("long not held",r.max>200&&!r.end[4],r.ch);
r=await run("*只有動作*",600);ok("action only shows at once",r.max===4&&!r.end[4],r.ch);
r=await run("這句話會先停住，然後點一下就全部出來。後面還有一句喔，慢慢念。",300,async()=>{await wait(150);await js("$('wait').click()")});ok("tap shows all",r.end[1]>25&&!r.end[4],r.ch);await wait(6000);ok("voice still finished",await js("return logs.some(x=>x[2]===1)&&state==='idle'")===true)}
if(part==="2"){
let r=await run(A,2600);const stopped=await js("$('stop').click();return [playing,state,els[$('log').lastElementChild.dataset.m].p]");await wait(3500);ok("stop skips the rest",stopped[0]===false&&!stopped[2]&&await js("return logs.slice(-50).every(x=>x[2]==='-')&&$('log').lastElementChild.querySelector('span').textContent.endsWith('抱住你')")===true,stopped);
await g("set",{fail:1});r=await run("翻譯突然壞掉的時候，文字也要出來。",900);ok("failure shows text",r.end[1]>10&&!r.end[4],r.ch);
await g("set",{fail:2});r=await run("翻譯沒有開的時候，文字馬上出來。",500);ok("service off: at once",!/,true/.test(r.ch)&&r.end[1]>10,r.ch);await g("set",{fail:0});await wait(300);
await g("set",{bad:"壞句"});r=await run("第一句正常的話是這樣。這個是壞句不能翻譯。第三句又正常的話了。",6500);ok("bad line skipped",r.ch.includes(",1,talk")&&!r.ch.includes(",2,talk")&&r.text.endsWith("正常的話了。"),r.ch);await g("set",{bad:""});
await js("$('mute').click()");await wait(300);r=await run("靜音的時候，文字馬上出來才對。",400);ok("muted: at once",!/,true/.test(r.ch)&&r.end[1]>10,r.ch);await js("$('mute').click()");await wait(300)}
if(part==="3"){
await js("setInterval(()=>{last={...last,voice:''}},50)"); // 假裝電腦沒有在做事
await g("set",{tr:10});const r=await run("等太久的時候，文字要自己出來喔。",9000),t=+(r.ch.match(/(\d+),\d+,-,idle,false/)||[])[1];ok("gives up after 8 s",t>7500&&t<8800,r.ch);await wait(4500);ok("late voice still plays",await js("return logs.some(x=>x[2]===0)")===true)}if(part==="4"){let r;await post3();r=await run("關掉之後文字馬上出來。",500);ok("setting off: at once",!/,true/.test(r.ch)&&r.end[1]>5,r.ch)}
if(part==="5"){
const heard=()=>js("return Object.values(at).map(x=>x.slice(0,2))"),clear=()=>js("at={}");
let r=await run(A,9500),h=await heard();ok("first line waits for the scene",h[0]?.[1].startsWith("走過來")&&!h[0][1].includes("你回來"),JSON.stringify(h[0]));
const L=h.at(-1);ok("middle scene shown before next line",L[1].includes("（笑）")&&!L[1].includes("等你"),JSON.stringify(L));ok("last scene at the end",r.text.endsWith("抱住你")&&!r.end[4]&&r.mono,r.ch);
await clear();const B="*"+"她慢慢地走到窗邊看著外面的雨".repeat(6)+"* 「下雨了呢，帶傘了嗎？」";r=await run(B,7500);h=await heard();ok("long scene finished first",h[0]?.[1].length>=84&&!h[0][1].includes("下雨了呢"),r.ch);
}if(part==="6"){let r,h;const heard=()=>js("return Object.values(at).map(x=>x.slice(0,2))"),clear=()=>js("at={}"),B="*"+"她慢慢地走到窗邊看著外面的雨".repeat(6)+"* 「下雨了呢，帶傘了嗎？」";
await clear();r=await run(B,300,async()=>{await wait(1000);await js("$('wait').click()")});await wait(2500);h=await heard();ok("tap shows all, voice still comes",r.end[1]>90&&h.length===1,r.ch);await wait(2500);
await clear();await g("say",{t:B});await wait(1500);await js("$('stop').click()");await wait(2500);ok("stop during scene: silent, all text",(await heard()).length===0&&await js("return !playing&&$('log').lastElementChild.querySelector('span').textContent.length>90")===true)}
async function post3(){await js("return post('/settings',{pace:false})");ok("saved",(await js("return (await (await fetch(U('/settings'))).json()).pace"))===false);await js("await new Promise(r=>setTimeout(r,2500))")}
if(part==="4"){await js("return post('/settings',{pace:true})")}
await done();
