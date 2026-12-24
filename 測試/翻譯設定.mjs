// xAI 的金鑰和模型選單。裡面的金鑰是假的
import fs from "fs";import {c,js,ok,g,log,wait,shot,done} from "./共用.mjs";
const set=async()=>{await js("$('gear').click()");await wait(900);await js("$('tab-trans').click()")},tellT=()=>js("return $('set').querySelector('p span').textContent"),K="xai-TESTsecret1234567890";
await set();ok("LM by default",await js("return $('strl').value==='lm'&&$('sxai').hidden")===true);
await js("$('strl').value='xai';$('strl').onchange()");ok("key box shows",await js("return !$('sxai').hidden&&$('sxdel').hidden&&$('sxk').type==='password'")===true);
const opts=()=>js("return [...$('sxm').options].map(o=>o.value).join('|')+' ='+$('sxm').value");ok("built-in list, default 4.3",(await opts()).split("|").length===5&&(await opts()).endsWith("=grok-4.3"),await opts());
await js("save.click()");await wait(500);ok("needs key",(await tellT()).includes("先貼上"),await tellT());
await js("$('sxk').value='xai-badbadbadbad';$('sxtest').click()");await wait(500);ok("wrong key message",(await tellT())==="xAI 金鑰不對",await tellT());
await js(`$('sxk').value='${K}';$('sxk').onchange();`);await wait(500);ok("names only",await js("return [...$('sxm').options].every(o=>o.textContent===o.value)")===true);ok("account list",(await opts())==="grok-4.3|grok-4.7|grok-9-new =grok-4.3",await opts());await js(`$('sxm').value='grok-4.7';$('sxtest').click()`);await wait(500);ok("tries chosen model",log().includes("MODEL grok-4.7"));ok("try works before saving",(await tellT()).startsWith("可以用")&&!fs.existsSync("token_xai.bin"),await tellT());
await js("$('sxai').scrollIntoView({block:'center'})");await shot("xai.png");await js("save.click()");await wait(900);ok("saved to its own file",fs.existsSync("token_xai.bin")&&!fs.readFileSync("token_xai.bin","latin1").includes("TEST")&&!fs.readFileSync("settings.json","utf8").includes("TESTsecret"));
const d=await js("return (await fetch(U('/settings'))).text()");ok("never sent back",!d.includes("TESTsecret")&&JSON.parse(d).xai_key===true&&JSON.parse(d).translator==="xai");
await js("if($('set').open)$('set').close()");await set();ok("remembered, box empty",await js("return $('strl').value==='xai'&&$('sxk').value===''&&!$('sxdel').hidden&&$('sxk').placeholder.includes('存好了')")===true);
await js("$('sxdel').click()");await wait(500);ok("model remembered",fs.readFileSync("settings.json","utf8").includes('"xai_model": "grok-4.7"'));ok("removed",!fs.existsSync("token_xai.bin"),await tellT());await js("return post('/settings',{translator:'lm',xai_model:'grok-4.3'})");
ok("not in logs",!(log()+fs.readFileSync("t.err","utf8")).includes("TESTsecret"));await done();
