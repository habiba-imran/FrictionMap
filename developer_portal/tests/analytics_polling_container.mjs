// Focused real DeskSpace -> SDK -> constrained container -> automatic portal
// updates. Loopback origin translation simulates Render ingress; no cloud or
// genuine participants are used. Existing Dockerfile/security are unchanged.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import net from 'node:net';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {spawn,execFileSync} from 'node:child_process';
import {chromium} from 'playwright';
const portal=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),root=path.dirname(portal),client=path.join(root,'client_demo');
fs.mkdirSync(path.join(root,'scratch'),{recursive:true});const dir=fs.mkdtempSync(path.join(root,'scratch','analytics-polling-'));
const name='fm-polling-'+crypto.randomBytes(6).toString('hex'),canonical='https://frictionmap-polling-fixture.onrender.com';
const docker=args=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const free=async()=>{const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const p=s.address().port;await new Promise(r=>s.close(r));return p};
const pp=await free(),cp=await free(),front=`http://127.0.0.1:${pp}`,site=`http://127.0.0.1:${cp}`;
let started=false,proxy,browser,preview,timer,sampling=false,phase='startup';const samples=[],timings=[],consoleErrors=[];let portalPage;
function sample(){if(sampling)return;sampling=true;const atPhase=phase,p=spawn('docker',['stats','--no-stream','--format','{{json .}}',name],{windowsHide:true});let out='';p.stdout.on('data',x=>out+=x);p.on('close',()=>{try{const row=JSON.parse(out),m=row.MemUsage.split('/')[0].trim().match(/^([\d.]+)\s*(GiB|MiB|KiB|B)$/);if(m)samples.push({phase:atPhase,memMiB:Number(m[1])*({GiB:1024,MiB:1,KiB:1/1024,B:1/1048576}[m[2]]),cpuPercent:Number(row.CPUPerc.replace('%',''))})}catch{}sampling=false});p.on('error',()=>sampling=false)}
const wait=ms=>new Promise(r=>setTimeout(r,ms));
try{
 const begin=Date.now();docker(['run','-d','--name',name,'--cpus='+(process.env.FRICTIONMAP_QA_CPU||'0.1'),'--memory=512m','--memory-swap=512m','-p','127.0.0.1::10000',
  '-e','PORT=10000','-e','FRICTIONMAP_PRODUCT_ENV=production','-e','FRICTIONMAP_PRODUCT_TLS_MODE=render-free',
  '-e',`FRICTIONMAP_PRODUCT_CANONICAL_ORIGIN=${canonical}`,'-e',`FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=${canonical}`,
  '-e','FRICTIONMAP_PRODUCT_DB=/tmp/frictionmap.sqlite','-e','FRICTIONMAP_DB_MODE=temporary','-e','FRICTIONMAP_HOSTED_INFERENCE=1',
  '-e','RENDER=true','-e','RENDER_SERVICE_TYPE=web','-e',`RENDER_EXTERNAL_URL=${canonical}`,'frictionmap-polling:verify']);started=true;
 const port=Number(docker(['port',name,'10000/tcp']).match(/:(\d+)$/)[1]);
 proxy=http.createServer((req,res)=>{const start=performance.now(),current=phase,headers={...req.headers,host:'frictionmap-polling-fixture.onrender.com'};
  if(headers.origin===front)headers.origin=canonical;
  const up=http.request({host:'127.0.0.1',port,path:req.url,method:req.method,headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);r.on('end',()=>timings.push({phase:current,path:req.url.split('?')[0],status:r.statusCode,ms:Math.round(performance.now()-start)}))});
  up.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(up);
 });await new Promise(r=>proxy.listen(pp,'127.0.0.1',r));timer=setInterval(sample,2500);
 let ready=false;for(let i=0;i<240;i++){await wait(1000);try{if((await fetch(front+'/readyz',{signal:AbortSignal.timeout(2000)})).ok){ready=true;break}}catch{}}
 assert(ready,'Container readiness');const startupMs=Date.now()-begin;console.log('READY',startupMs,'ms');
 phase='idle';await wait(10000);
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const owner=await browser.newContext({viewport:{width:1440,height:1000}}),page=await owner.newPage();portalPage=page;page.setDefaultTimeout(process.env.FRICTIONMAP_QA_CPU?20000:90000);
 page.on('pageerror',e=>{consoleErrors.push(e.message);console.error('PORTAL ERROR',e.message)});
 await page.goto(front+'/#/register');await page.locator('#email').fill('polling-qa@example.test');await page.locator('#password').fill('Disposable polling password 123!');
 const logged=page.waitForResponse(r=>r.url().endsWith('/api/v1/auth/login')&&r.request().method()==='POST');await page.getByRole('button',{name:'Create account',exact:true}).click();const csrf=(await (await logged).json()).csrf_token;
 await page.getByRole('heading',{name:'Projects',exact:true}).waitFor();
 const setup=await page.evaluate(async({front,site,csrf})=>{
  async function call(path,method,body){const r=await fetch(front+path,{method,credentials:'include',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)});if(!r.ok)throw Error('Setup '+r.status);return r.json()}
  const project=await call('/api/v1/projects','POST',{name:'DeskSpace polling QA',website_url:site});
  await call('/api/v1/projects/'+project.id+'/instrumentation','PUT',{tasks:[
   {task_id:'workspace_discovery',elements:['workspace_search','workspace_type','workspace_capacity','workspace_sort','apply_filters','select_workspace'],fields:['workspace_search','workspace_type','workspace_capacity','workspace_sort'],ordered_steps:[],event_types:['click','keydown','focusin','input_change','visibility_change']},
   {task_id:'workspace_booking',elements:['booking_date','booking_time','booking_duration','booking_capacity','booking_continue','booking_back','booking_confirm'],fields:['booking_date','booking_time','booking_duration','booking_capacity'],ordered_steps:['details','review'],event_types:['click','keydown','focusin','input_change','visibility_change','validation_error','submit_attempt','submit_result','page_step_change']}]});return project;
 },{front,site,csrf});
 await page.reload();await page.locator('#project-switch').selectOption(setup.id);await page.getByRole('heading',{name:'Integration',exact:true}).waitFor();
 await page.getByRole('button',{name:'Difficulty',exact:true}).click();await page.getByText('No difficulty estimate available').waitFor();
 phase='polling';await wait(16000);
 const out=path.join(dir,'client');execFileSync(process.execPath,[path.join(client,'node_modules/vite/bin/vite.js'),'build','--outDir',out,'--emptyOutDir'],{cwd:client,env:{...process.env,VITE_FRICTIONMAP_API_BASE:front,VITE_FRICTIONMAP_INTEGRATION_ID:setup.public_id},stdio:'pipe'});
 preview=spawn(process.execPath,[path.join(client,'node_modules/vite/bin/vite.js'),'preview','--outDir',out,'--host','127.0.0.1','--port',String(cp),'--strictPort'],{cwd:client,stdio:'ignore',windowsHide:true});
 for(let i=0;i<100;i++){try{if((await fetch(site)).ok)break}catch{}await wait(100)}
 phase='combined';const visitor=await browser.newPage({viewport:{width:1280,height:900}});visitor.setDefaultTimeout(60000);visitor.on('pageerror',e=>consoleErrors.push(e.message));
 await visitor.goto(site);await visitor.getByRole('button',{name:'Privacy',exact:true}).click();await visitor.getByText('Optional analytics are ready. Choose whether to allow them.').waitFor();
 await visitor.getByRole('button',{name:'Allow analytics',exact:true}).click();await visitor.getByText('Analytics allowed for this page session.').waitFor();
 await visitor.getByRole('button',{name:'Find a space',exact:true}).click();await visitor.locator('#apply-filters').click();await wait(9500);
 await visitor.getByRole('button',{name:'View The Fern Room',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('1 available predictions / 1'));
 console.log('PASS automatic actual discovery prediction while DeskSpace window has focus; portal visible:',await page.evaluate(()=>!document.hidden));
 await visitor.locator('#begin-booking').click();for(let i=0;i<4;i++)await visitor.locator('#booking-continue').click();
 const day=new Date();day.setDate(day.getDate()+2);const date=[day.getFullYear(),String(day.getMonth()+1).padStart(2,'0'),String(day.getDate()).padStart(2,'0')].join('-');
 await visitor.locator('#booking-date').fill(date);await visitor.locator('#booking-time').selectOption('09:00');await visitor.locator('#booking-continue').click();
 await visitor.getByRole('heading',{name:'Review your visit',exact:true}).waitFor();await visitor.locator('#booking-back').click();await visitor.locator('#booking-continue').click();await visitor.locator('#booking-confirm').click();
 await visitor.getByRole('heading',{name:"You've made room.",exact:true}).waitFor();
 await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('2 available predictions / 2'));
 const authoritative=await page.evaluate(async({id})=>(await (await fetch('/api/v1/projects/'+id+'/analytics/difficulty',{credentials:'include'})).json()).data,{id:setup.id});
 assert((await page.locator('.difficulty-score').innerText()).includes(authoritative.mean_bounded.toFixed(2)));
 assert.equal(await page.locator('.analytics-intro').count(),1);assert.equal(await page.getByRole('button',{name:'Refresh data',exact:true}).count(),0);
 const shot=path.join(portal,'test-results','screenshots','analytics-header');fs.mkdirSync(shot,{recursive:true});await page.screenshot({path:path.join(shot,'difficulty-auto-refresh-real.png'),fullPage:true});
 await page.getByRole('button',{name:'Struggle Insights',exact:true}).click();await page.locator('.analytics-content tbody tr').first().waitFor();
 await page.getByRole('button',{name:'Recommendations',exact:true}).click();await page.locator('.recommendation-row').first().waitFor();
 await page.getByRole('button',{name:'Difficulty',exact:true}).click();await page.locator('.difficulty-score').waitFor();
 await visitor.getByRole('button',{name:'Privacy',exact:true}).click();await visitor.getByRole('button',{name:'Withdraw analytics',exact:true}).click();await visitor.getByText(/Withdrawal confirmed by the server/).waitFor();
 await page.getByText('No difficulty estimate available').waitFor();assert.equal(await page.locator('.difficulty-marker').count(),0);
 const empty=await page.evaluate(async({id})=>(await (await fetch('/api/v1/projects/'+id+'/analytics/difficulty',{credentials:'include'})).json()).data,{id:setup.id});assert.equal(empty.available,0);assert.equal(empty.cohort_attempts,0);
 assert.deepEqual(consoleErrors,[]);sample();await wait(1500);
 const report={startupMs,limits:{cpu:Number(process.env.FRICTIONMAP_QA_CPU||'0.1'),memoryMB:512},samples,requests:timings,oom:docker(['inspect','-f','{{.State.OOMKilled}}',name]),actualDifficultyBeforeWithdrawal:authoritative,withdrawal:'automatically reflected',portalInterval:await page.locator('.auto-refresh-status').innerText(),transport:'Local HTTP loopback with canonical origin translation; not live Render HTTPS'};
 fs.writeFileSync(path.join(dir,'measurements.json'),JSON.stringify(report,null,2));
 const summary=Object.fromEntries(['idle','polling','combined'].map(p=>{const list=samples.filter(x=>x.phase===p);return [p,{samples:list.length,peakMiB:Math.max(...list.map(x=>x.memMiB)),meanCPUPercent:list.reduce((s,x)=>s+x.cpuPercent,0)/(list.length||1)}]}));
 const reads=timings.filter(x=>/\/analytics\//.test(x.path));console.log('PASS real container polling, two actual DeskSpace tasks, API parity, findings/recommendations and automatic withdrawal',JSON.stringify({startupMs,summary,analyticsMaxMs:Math.max(...reads.map(x=>x.ms)),oom:report.oom,interval:report.portalInterval}));
}catch(e){if(portalPage){console.log('FAIL UI',await portalPage.locator('body').innerText(),'ERRORS',JSON.stringify(consoleErrors));await portalPage.screenshot({path:path.join(dir,'failure.png'),fullPage:true})}throw e}finally{
 if(timer)clearInterval(timer);if(browser)await browser.close();if(preview){preview.kill();await wait(500)}
 if(proxy)await new Promise(r=>proxy.close(r));if(started)docker(['rm','-f',name]);console.log('EVIDENCE',dir);
}
