import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {createRequire} from 'node:module';
import {transform} from 'esbuild';
const require=createRequire(import.meta.url);
async function compile(file,imports={}){
 const {code}=await transform(await readFile(new URL('../src/'+file,import.meta.url),'utf8'),{loader:'ts',format:'cjs',define:{'import.meta.env.VITE_API_BASE_URL':'""'}});
 const module={exports:{}};vm.runInNewContext(code,{module,exports:module.exports,require:name=>imports[name]||require(name),AbortController,Date,setTimeout,clearTimeout,DOMException,fetch:(...args)=>globalThis.fetch(...args)});return module.exports;
}
const api=await compile('api.ts'),{ApiError,retryAfterMilliseconds}=api;
const {AdaptivePoller}=await compile('useAdaptivePolling.ts',{'./api':api});
const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve()};
function fixture(load){
 let now=0,id=0,state;const tasks=new Map(),listeners=new Set(),values=[],denied=[];
 const clock={now:()=>now,later:(fn,ms)=>{tasks.set(++id,{at:now+ms,fn});return id},cancel:key=>tasks.delete(key)};
 const visibility={hidden:false,addEventListener:(name,fn)=>{assert.equal(name,'visibilitychange');listeners.add(fn)},removeEventListener:(_,fn)=>listeners.delete(fn)};
 const poller=new AdaptivePoller(signal=>load(signal,clock),data=>values.push(data),s=>state=s,e=>denied.push(e),visibility,clock,{until:0});
 return {poller,values,denied,get state(){return state},get pending(){return tasks.size},
  async advance(ms){const end=now+ms;await flush();for(;;){const next=[...tasks.entries()].sort((a,b)=>a[1].at-b[1].at).find(x=>x[1].at<=end);if(!next)break;now=next[1].at;tasks.delete(next[0]);next[1].fn();await flush()}now=end;await flush()},
  async hidden(value){visibility.hidden=value;for(const fn of listeners)fn();await flush()}};
}
let checks=0;
{
 let calls=0;const f=fixture(async()=>++calls);f.poller.start();await flush();
 for(let i=0;i<10;i++)await f.advance(5000);
 assert.equal(calls,11);assert.equal(f.state.phase,'live');f.poller.stop();await f.advance(60000);assert.equal(calls,11);assert.equal(f.pending,0);checks++;
}
{
 let delay=4000,active=0,max=0,calls=0;const f=fixture((_,clock)=>new Promise(resolve=>{calls++;max=Math.max(max,++active);clock.later(()=>{active--;resolve(calls)},delay)}));
 f.poller.start();await f.advance(4000);assert.equal(f.state.delayMs,10000);await f.advance(14000);assert.equal(f.state.delayMs,15000);
 delay=0;for(const expected of [12500,10000,7500,5000]){await f.advance(f.state.delayMs);assert.equal(f.state.delayMs,expected)}
 assert.equal(max,1);f.poller.stop();checks++;
}
{
 let calls=0;const f=fixture(async()=>++calls);f.poller.start();await flush();await f.hidden(true);await f.advance(60000);assert.equal(calls,1);assert.equal(f.state.phase,'paused');
 await f.hidden(false);assert.equal(calls,2);f.poller.stop();checks++;
}
{
 let finish,calls=0;const f=fixture(()=>{calls++;return new Promise(r=>finish=r)});f.poller.start();await f.hidden(true);await f.hidden(false);assert.equal(calls,1);
 finish('obsolete');await flush();await f.advance(0);assert.equal(calls,2);assert.equal(f.values.length,0);f.poller.stop();finish('late');await flush();assert.equal(f.values.length,0);checks++;
}
{
 let failure=false;const f=fixture(async()=>{if(failure)throw new ApiError(503,'Unavailable');return 'retained'});f.poller.start();await flush();failure=true;
 for(const expected of [5000,10000,20000,40000,60000,60000]){await f.advance(f.state.delayMs);assert.equal(f.state.delayMs,expected);assert.equal(f.state.phase,'reconnecting')}
 assert.equal(f.values.at(-1),'retained');failure=false;await f.advance(60000);assert.equal(f.state.phase,'live');assert.equal(f.state.delayMs,5000);f.poller.stop();checks++;
}
{
 let calls=0;const f=fixture(async()=>{calls++;throw new ApiError(429,'Rate limited',90000)});f.poller.start();await flush();assert.equal(f.state.delayMs,90000);
 await f.advance(89999);assert.equal(calls,1);await f.advance(1);assert.equal(calls,2);f.poller.stop();checks++;
}
{
 let calls=0;const f=fixture(async()=>{calls++;throw new ApiError(429,'Rate limited',20000)});f.poller.start();await flush();
 await f.hidden(true);await f.advance(1000);await f.hidden(false);f.poller.refresh();await f.advance(18000);assert.equal(calls,1);
 await f.advance(1000);assert.equal(calls,2);f.poller.stop();checks++;
}
for(const status of [401,403,404,400,422]){
 let calls=0;const f=fixture(async()=>{calls++;throw new ApiError(status,'Stopped')});f.poller.start();await flush();await f.advance(120000);
 assert.equal(calls,1);assert.equal(f.denied.length,1);assert.equal(f.state.phase,'stopped');f.poller.stop();checks++;
}
{
 const f=fixture(signal=>new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')))));
 f.poller.start();await f.advance(30000);assert.equal(f.state.phase,'reconnecting');assert.equal(f.state.delayMs,5000);f.poller.stop();checks++;
}
assert.equal(retryAfterMilliseconds('15',0),15000);assert.equal(retryAfterMilliseconds('Thu, 01 Jan 1970 00:00:20 GMT',5000),15000);
assert.equal(retryAfterMilliseconds('invalid',0),null);assert.equal(retryAfterMilliseconds(null),null);checks++;
{
 let calls=0;const f=fixture(async()=>{if(++calls===1)throw new ApiError(0,'Network failure');return 'recovered'});
 f.poller.start();await flush();assert.equal(f.state.phase,'reconnecting');await f.advance(5000);assert.equal(f.state.phase,'live');f.poller.stop();checks++;
}
{
 let finish;const f=fixture(()=>new Promise(resolve=>finish=resolve));f.poller.start();await f.advance(30000);finish('late timeout result');await flush();
 assert.equal(f.state.phase,'reconnecting');assert.equal(f.values.length,0);f.poller.stop();checks++;
}
{
 const original=globalThis.fetch;
 try{globalThis.fetch=async()=>({ok:true,json:async()=>{throw Error('HTML wake-up page')}});await assert.rejects(api.api('/fixture'),e=>e.status===0&&e.message.includes('unreadable'))}
 finally{globalThis.fetch=original}checks++;
}
console.log(`PASS ${checks} deterministic polling scenarios: ten cycles, non-overlap, adaptive recovery, visibility, obsolete replies, backoff, Retry-After, access expiry, timeout and unreadable responses`);
