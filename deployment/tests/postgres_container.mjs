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
import {spawn,spawnSync,execFileSync} from 'node:child_process';
import {chromium} from '../../developer_portal/node_modules/playwright/index.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..'),portal=path.join(root,'developer_portal'),client=path.join(root,'client_demo');
const fixture=JSON.parse(fs.readFileSync(path.join(root,'scratch/d144_context.json')));
assert(fixture.name.startsWith('fm-d144-')&&fixture.pg.startsWith(fixture.name));
fs.mkdirSync(path.join(root,'scratch'),{recursive:true});const dir=fs.mkdtempSync(path.join(root,'scratch','d144-browser-'));
let name=fixture.name+'-app1',canonical='https://frictionmap-polling-fixture.onrender.com';
const docker=args=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const resume=process.env.FRICTIONMAP_D144_RESUME_EMPTY_SETUP==='1';
const checkpoint=resume?JSON.parse(docker(['exec',fixture.pg,'psql','-U','postgres','-d',fixture.browser_db,'-At','-c',`SELECT json_build_object('project',(SELECT row_to_json(p) FROM frictionmap_product.projects p),'developers',(SELECT count(*) FROM frictionmap_product.developers),'visitors',(SELECT count(*) FROM frictionmap_product.visitor_sessions),'attempts',(SELECT count(*) FROM frictionmap_product.task_attempts))`])):null;
if(checkpoint){assert.equal(checkpoint.developers,1);assert.equal(checkpoint.visitors,0);assert.equal(checkpoint.attempts,0);assert.equal(checkpoint.project.name,'DeskSpace polling QA');assert(new URL(checkpoint.project.website_url).hostname==='127.0.0.1');}
const free=async()=>{const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const p=s.address().port;await new Promise(r=>s.close(r));return p};
const pp=await free(),cp=checkpoint?Number(new URL(checkpoint.project.website_url).port):await free(),front=`http://127.0.0.1:${pp}`,site=`http://127.0.0.1:${cp}`;
let started=false,upstreamPort,proxy,browser,preview,timer,sampling=false,phase='startup';const samples=[],timings=[],consoleErrors=[];let portalPage;
function sample(){if(sampling)return;sampling=true;const atPhase=phase,p=spawn('docker',['stats','--no-stream','--format','{{json .}}',name],{windowsHide:true});let out='';p.stdout.on('data',x=>out+=x);p.on('close',()=>{try{const row=JSON.parse(out),m=row.MemUsage.split('/')[0].trim().match(/^([\d.]+)\s*(GiB|MiB|KiB|B)$/);if(m)samples.push({phase:atPhase,memMiB:Number(m[1])*({GiB:1024,MiB:1,KiB:1/1024,B:1/1048576}[m[2]]),cpuPercent:Number(row.CPUPerc.replace('%',''))})}catch{}sampling=false});p.on('error',()=>sampling=false)}
const wait=ms=>new Promise(r=>setTimeout(r,ms));
try{
 const containerArgs=()=>['run','-d','--name',name,'--label','frictionmap.qa=d144','--network',fixture.network,'--cpus=0.1','--memory=512m','--memory-swap=512m','-p','127.0.0.1::10000',
  '--env-file',fixture.app_env,'--mount',`type=bind,source=${path.join(fixture.folder,'ca-bundle.pem')},target=/qa-ca.pem,readonly`,
  '-e','PORT=10000','-e','FRICTIONMAP_PRODUCT_ENV=production','-e','FRICTIONMAP_PRODUCT_TLS_MODE=render-free',
  '-e',`FRICTIONMAP_PRODUCT_CANONICAL_ORIGIN=${canonical}`,'-e',`FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=${canonical}`,
  '-e','FRICTIONMAP_PRODUCT_DB_ENGINE=postgresql','-e','FRICTIONMAP_HOSTED_INFERENCE=1',
  '-e','RENDER=true','-e','RENDER_SERVICE_TYPE=web','-e',`RENDER_EXTERNAL_URL=${canonical}`,'frictionmap-d144:verify'];
 function startApp(){docker(containerArgs());started=true;upstreamPort=Number(docker(['port',name,'10000/tcp']).match(/:(\d+)$/)[1]);}
 const begin=Date.now();if(resume){const info=JSON.parse(docker(['inspect',name]))[0];assert.equal(info.Config.Labels['frictionmap.qa'],'d144');assert.equal(info.Image,docker(['image','inspect','-f','{{.Id}}','frictionmap-d144:verify']));assert.equal(info.HostConfig.NanoCpus,100000000);assert.equal(info.HostConfig.Memory,536870912);upstreamPort=Number(docker(['port',name,'10000/tcp']).match(/:(\d+)$/)[1]);started=true;}else startApp();
 proxy=http.createServer((req,res)=>{const start=performance.now(),current=phase,headers={...req.headers,host:'frictionmap-polling-fixture.onrender.com'};
  if(headers.origin===front)headers.origin=canonical;
  const up=http.request({host:'127.0.0.1',port:upstreamPort,path:req.url,method:req.method,headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);r.on('end',()=>timings.push({phase:current,path:req.url.split('?')[0],status:r.statusCode,ms:Math.round(performance.now()-start)}))});
  up.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(up);
 });await new Promise(r=>proxy.listen(pp,'127.0.0.1',r));timer=setInterval(sample,2500);
 let ready=false;for(let i=0;i<240;i++){await wait(1000);try{if((await fetch(front+'/readyz',{signal:AbortSignal.timeout(2000)})).ok){ready=true;break}}catch{}}
 assert(ready,'Container readiness');const startupMs=Date.now()-begin;console.log('READY',startupMs,'ms');
 phase='idle';await wait(10000);
 // Actual independent windows are needed for visible-but-unfocused evidence;
 // headless targets don't reliably expose desktop focus semantics.
 browser=await chromium.launch({headless:false,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const owner=await browser.newContext({viewport:{width:1440,height:1000}}),page=await owner.newPage();portalPage=page;page.setDefaultTimeout(90000);
 page.on('pageerror',e=>{consoleErrors.push(e.message);console.error('PORTAL ERROR',e.message)});
 await page.goto(front+(resume?'/#/login':'/#/register'));await page.locator('#email').fill('polling-qa@example.test');await page.locator('#password').fill('Disposable polling password 123!');
 const logged=page.waitForResponse(r=>r.url().endsWith('/api/v1/auth/login')&&r.request().method()==='POST');await page.getByRole('button',{name:resume?'Log in':'Create account',exact:true}).click();const csrf=(await (await logged).json()).csrf_token;
 await page.getByRole('heading',{name:'Projects',exact:true}).waitFor();
 const setup=checkpoint?checkpoint.project:await page.evaluate(async({front,site,csrf})=>{
  async function call(path,method,body){const r=await fetch(front+path,{method,credentials:'include',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)});if(!r.ok)throw Error('Setup '+r.status);return r.json()}
  const project=await call('/api/v1/projects','POST',{name:'DeskSpace polling QA',website_url:site});
  await call('/api/v1/projects/'+project.id+'/instrumentation','PUT',{tasks:[
   {task_id:'workspace_discovery',elements:['workspace_search','workspace_type','workspace_capacity','workspace_sort','apply_filters','select_workspace'],fields:['workspace_search','workspace_type','workspace_capacity','workspace_sort'],ordered_steps:[],event_types:['click','keydown','focusin','input_change','visibility_change']},
   {task_id:'workspace_booking',elements:['booking_date','booking_time','booking_duration','booking_capacity','booking_continue','booking_back','booking_confirm'],fields:['booking_date','booking_time','booking_duration','booking_capacity'],ordered_steps:['details','review'],event_types:['click','keydown','focusin','input_change','visibility_change','validation_error','submit_attempt','submit_result','page_step_change']}]});return project;
 },{front,site,csrf});
 await page.reload();await page.locator('#project-switch').selectOption(setup.id);await page.getByRole('heading',{name:'Integration',exact:true}).waitFor();
 await page.getByRole('button',{name:'Difficulty',exact:true}).click();await page.getByText('No difficulty estimate available').waitFor();
 phase='polling';await wait(16000);
 const get=async suffix=>page.evaluate(async({id,suffix})=>{const r=await fetch('/api/v1/projects/'+id+suffix,{credentials:'include'});if(!r.ok)throw Error('API '+r.status);return r.json()},{id:setup.id,suffix});
 const snapshot=()=>JSON.parse(docker(['exec',fixture.pg,'psql','-U','postgres','-d',fixture.browser_db,'-At','-c',`SELECT json_build_object('developers',(SELECT count(*) FROM frictionmap_product.developers),'sessions',(SELECT count(*) FROM frictionmap_product.sessions),'projects',(SELECT count(*) FROM frictionmap_product.projects),'visitors',(SELECT count(*) FROM frictionmap_product.visitor_sessions),'attempts',(SELECT count(*) FROM frictionmap_product.task_attempts),'events',(SELECT count(*) FROM frictionmap_product.interaction_events),'analytics',(SELECT count(*) FROM frictionmap_product.attempt_analytics),'tls',(SELECT bool_and(ssl) FROM pg_stat_ssl WHERE pid IN (SELECT pid FROM pg_stat_activity WHERE usename='fm_browser_runtime')))`]));
 const out=path.join(dir,'client');execFileSync(process.execPath,[path.join(client,'node_modules/vite/bin/vite.js'),'build','--outDir',out,'--emptyOutDir'],{cwd:client,env:{...process.env,VITE_FRICTIONMAP_API_BASE:front,VITE_FRICTIONMAP_INTEGRATION_ID:setup.public_id},stdio:'pipe'});
 preview=spawn(process.execPath,[path.join(client,'node_modules/vite/bin/vite.js'),'preview','--outDir',out,'--host','127.0.0.1','--port',String(cp),'--strictPort'],{cwd:client,stdio:'ignore',windowsHide:true});
 for(let i=0;i<100;i++){try{if((await fetch(site)).ok)break}catch{}await wait(100)}
 const declinedContext=await browser.newContext(),declined=await declinedContext.newPage();await declined.goto(site);await declined.getByRole('button',{name:'Privacy',exact:true}).click();await declined.getByText('Optional analytics are ready. Choose whether to allow them.').waitFor();await declined.getByRole('button',{name:'Decline analytics',exact:true}).click();await wait(1000);assert.equal(snapshot().visitors,0);assert.equal(snapshot().events,0);await declinedContext.close();console.log('PASS consent declined: no visitor, event or attempt');
 phase='combined';const visitor=await browser.newPage({viewport:{width:1280,height:900}});visitor.setDefaultTimeout(60000);visitor.on('pageerror',e=>consoleErrors.push(e.message));
 await visitor.goto(site);await visitor.getByRole('button',{name:'Privacy',exact:true}).click();await visitor.getByText('Optional analytics are ready. Choose whether to allow them.').waitFor();
 await visitor.getByRole('button',{name:'Allow analytics',exact:true}).click();await visitor.getByText('Analytics allowed for this page session.').waitFor();
 await visitor.getByRole('button',{name:'Find a space',exact:true}).click();await visitor.locator('#apply-filters').click();await wait(9500);
 await visitor.getByRole('button',{name:'View The Fern Room',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('1 available predictions / 1'));
 const windows=await browser.newBrowserCDPSession();
 async function position(target,left){const session=await target.context().newCDPSession(target);const {targetInfo}=await session.send('Target.getTargetInfo');const {windowId}=await windows.send('Browser.getWindowForTarget',{targetId:targetInfo.targetId});await windows.send('Browser.setWindowBounds',{windowId,bounds:{left,top:0,width:680,height:900,windowState:'normal'}});await session.send('Emulation.setFocusEmulationEnabled',{enabled:false});await session.detach();return windowId}
 const ownerWindow=await position(page,0),visitorWindow=await position(visitor,700);assert.notEqual(ownerWindow,visitorWindow);
 await visitor.bringToFront();await wait(500);const focus=await page.evaluate(()=>({visible:!document.hidden,focused:document.hasFocus()}));assert(focus.visible&&!focus.focused,'Portal must actually remain visible but unfocused');console.log('PASS automatic actual discovery prediction, visible unfocused portal',JSON.stringify(focus));
 await visitor.locator('#begin-booking').click();for(let i=0;i<4;i++)await visitor.locator('#booking-continue').click();
 const day=new Date();day.setDate(day.getDate()+2);const date=[day.getFullYear(),String(day.getMonth()+1).padStart(2,'0'),String(day.getDate()).padStart(2,'0')].join('-');
 await visitor.locator('#booking-date').fill(date);await visitor.locator('#booking-time').selectOption('09:00');await visitor.locator('#booking-continue').click();
 await visitor.getByRole('heading',{name:'Review your visit',exact:true}).waitFor();await visitor.locator('#booking-back').click();await visitor.locator('#booking-continue').click();await visitor.locator('#booking-confirm').click();
 await visitor.getByRole('heading',{name:"You've made room.",exact:true}).waitFor();
 await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('2 available predictions / 2'));
 const authoritative=await page.evaluate(async({id})=>(await (await fetch('/api/v1/projects/'+id+'/analytics/difficulty',{credentials:'include'})).json()).data,{id:setup.id});
 assert((await page.locator('.difficulty-score').innerText()).includes(authoritative.mean_bounded.toFixed(2)));
 assert.equal(await page.locator('.analytics-intro').count(),1);assert.equal(await page.getByRole('button',{name:'Refresh data',exact:true}).count(),0);
 const shot=path.join(dir,'screenshots');fs.mkdirSync(shot,{recursive:true});await page.screenshot({path:path.join(shot,'difficulty-auto-refresh-real.png'),fullPage:true});
 await page.getByRole('button',{name:'Struggle Insights',exact:true}).click();await page.locator('.analytics-content tbody tr').first().waitFor();
 await page.getByRole('button',{name:'Recommendations',exact:true}).click();await page.locator('.recommendation-row').first().waitFor();
 await page.locator('.recommendation-row').first().click();await page.getByRole('region',{name:'Recommendation evidence explorer'}).waitFor();await page.getByRole('button',{name:'Open supporting attempt 1'}).click();await page.getByRole('heading',{name:'Attempt evidence'}).waitFor();await page.locator('.attempt-prediction-score').waitFor();
 const attempts=(await get('/attempts?limit=20')).items;assert.equal(attempts.length,2);assert(attempts.every(x=>x.capture_valid&&x.status==='completed'));
 const details=await Promise.all(attempts.map(x=>get('/attempts/'+x.attempt_id+'/analytics')));assert(details.every(x=>x.analytics.prediction.available));
 assert.deepEqual(new Set(attempts.map(x=>x.task_id)),new Set(['workspace_discovery','workspace_booking']));
 for(const nav of ['Overview','Difficulty','Tasks & Trends','Attempts','Struggle Insights','Recommendations']){await page.getByRole('button',{name:nav,exact:true}).click();await page.locator('.cohort-note').waitFor();assert.equal(await page.locator('.analytics-intro').count(),1);assert.equal(await page.locator('.analytics-filters').count(),1);}
 await page.getByRole('button',{name:'Difficulty',exact:true}).click();await page.locator('.difficulty-score').waitFor();
 const expectedRange=authoritative.mean_bounded<3.5?'Low':authoritative.mean_bounded<4.5?'Moderate':'High';assert.equal(await page.locator('.difficulty-range').innerText(),expectedRange+' range');
 assert((await page.locator('.difficulty-extrapolation').innerText()).startsWith(String(authoritative.outside_training_range)+' of 2'));
 const before=snapshot(),savedProject=await get(''),savedConfig=await get('/instrumentation');assert.equal(savedConfig.tasks.length,2);assert.equal(before.tls,true);
 console.log('PASS browser tasks, actual prediction, findings, recommendations, Evidence Explorer and single headers',JSON.stringify(before));
 phase='replacement';const old=name;const oldId=docker(['inspect','-f','{{.Id}}',old]);assert.equal(docker(['inspect','-f','{{.State.OOMKilled}}',old]),'false');docker(['rm','-f',old]);started=false;name=fixture.name+'-app2';const replacementBegin=Date.now();startApp();
 let replaced=false;for(let i=0;i<240;i++){await wait(1000);try{if((await fetch(front+'/readyz',{signal:AbortSignal.timeout(2000)})).ok){replaced=true;break}}catch{}}
 assert(replaced);const replacementMs=Date.now()-replacementBegin;assert.notEqual(docker(['inspect','-f','{{.Id}}',name]),oldId);assert(!docker(['ps','-a','--format','{{.Names}}']).split('\n').includes(old));
 // Actual browser fetch login on a different application container, same database.
 const relogin=await page.evaluate(async()=>{const r=await fetch('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'polling-qa@example.test',password:'Disposable polling password 123!'})});return r.status});assert.equal(relogin,200);
 assert.deepEqual(await get(''),savedProject);assert.deepEqual(await get('/instrumentation'),savedConfig);
 for(const d of details)assert.deepEqual(await get('/attempts/'+d.attempt_id+'/analytics'),d);
 const afterReplacement=snapshot();assert.equal(afterReplacement.sessions,before.sessions+1);for(const k of ['developers','projects','visitors','attempts','events','analytics'])assert.equal(afterReplacement[k],before[k]);
 console.log('PASS old application removed, new container persistence',JSON.stringify({oldId,newId:docker(['inspect','-f','{{.Id}}',name]),publicID:setup.public_id,before,afterReplacement,replacementMs}));
 phase='post-replacement';const additionalContext=await browser.newContext(),additional=await additionalContext.newPage();additional.setDefaultTimeout(60000);await additional.goto(site);await additional.getByRole('button',{name:'Privacy',exact:true}).click();await additional.getByText('Optional analytics are ready. Choose whether to allow them.').waitFor();await additional.getByRole('button',{name:'Allow analytics',exact:true}).click();await additional.getByText('Analytics allowed for this page session.').waitFor();await additional.getByRole('button',{name:'Find a space',exact:true}).click();await additional.getByRole('button',{name:'View The Fern Room',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('3 available predictions / 3'));assert.equal(snapshot().attempts,3);
 await additional.getByRole('button',{name:'Privacy',exact:true}).click();await additional.getByRole('button',{name:'Withdraw analytics',exact:true}).click();await additional.getByText(/Withdrawal confirmed by the server/).waitFor();await page.waitForFunction(()=>document.querySelector('.difficulty-denominator')?.textContent?.includes('2 available predictions / 2'));assert.equal(snapshot().attempts,2);await additionalContext.close();
 // Sustained actual server outage, bounded readiness/API failures, then recovery.
 phase='outage';docker(['stop','-t','2',fixture.pg]);const unavailableStart=Date.now();const outage=await fetch(front+'/readyz',{signal:AbortSignal.timeout(20000)});assert.equal(outage.status,503);assert.deepEqual(await outage.json(),{status:'unavailable'});
 const unavailableAPI=await fetch(front+'/api/v1/sdk/'+setup.public_id+'/config',{headers:{Origin:site},signal:AbortSignal.timeout(20000)});assert.equal(unavailableAPI.status,503);assert.deepEqual(await unavailableAPI.json(),{detail:'Product database unavailable'});
 const outageMs=Date.now()-unavailableStart;docker(['start',fixture.pg]);let recovered=false;for(let i=0;i<60;i++){await wait(1000);try{if((await fetch(front+'/readyz',{signal:AbortSignal.timeout(15000)})).ok){recovered=true;break}}catch{}}assert(recovered);assert.equal(snapshot().attempts,2);
 assert.equal(docker(['exec',name,'python','-c',"from pathlib import Path; print(len(list(Path('/app').rglob('*.sqlite'))))"]),'0');
 console.log('PASS sustained actual PostgreSQL outage, generic 503, recovery, no SQLite fallback',outageMs,'ms');
 phase='withdrawal';
 await visitor.getByRole('button',{name:'Privacy',exact:true}).click();await visitor.getByRole('button',{name:'Withdraw analytics',exact:true}).click();await visitor.getByText(/Withdrawal confirmed by the server/).waitFor();
 await page.getByText('No difficulty estimate available').waitFor();assert.equal(await page.locator('.difficulty-marker').count(),0);
 const empty=await page.evaluate(async({id})=>(await (await fetch('/api/v1/projects/'+id+'/analytics/difficulty',{credentials:'include'})).json()).data,{id:setup.id});assert.equal(empty.available,0);assert.equal(empty.cohort_attempts,0);
 assert.deepEqual(consoleErrors,[]);sample();await wait(1500);
 const pool=JSON.parse(docker(['exec',fixture.pg,'psql','-U','postgres','-d',fixture.browser_db,'-At','-c',`SELECT json_build_object('runtimeConnections',count(*),'active',count(*) FILTER (WHERE state='active'),'idleInTransaction',count(*) FILTER (WHERE state='idle in transaction')) FROM pg_stat_activity WHERE usename='fm_browser_runtime'`]));assert(pool.runtimeConnections<=2);assert.equal(pool.idleInTransaction,0);
 const capturedLogs=spawnSync('docker',['logs',name],{encoding:'utf8',windowsHide:true});assert.equal(capturedLogs.status,0);const logs=capturedLogs.stdout+capturedLogs.stderr;assert(!logs.includes('postgresql://')&&!logs.includes('password='));
 const report={setupResumed:resume,initialColdStartupMs:resume?null:startupMs,replacementMs,before,afterReplacement,details,publicID:setup.public_id,pool,outageMs,startupMs,limits:{cpu:0.1,memoryMB:512},samples,requests:timings,oom:docker(['inspect','-f','{{.State.OOMKilled}}',name]),actualDifficultyBeforeWithdrawal:authoritative,withdrawal:'automatically reflected',portalInterval:await page.locator('.auto-refresh-status').innerText(),transport:'Local HTTP loopback with canonical origin translation; not live Render HTTPS'};
 fs.writeFileSync(path.join(dir,'measurements.json'),JSON.stringify(report,null,2));
 const summary=Object.fromEntries(['idle','polling','combined'].map(p=>{const list=samples.filter(x=>x.phase===p);return [p,{samples:list.length,peakMiB:Math.max(...list.map(x=>x.memMiB)),meanCPUPercent:list.reduce((s,x)=>s+x.cpuPercent,0)/(list.length||1)}]}));
 const reads=timings.filter(x=>/\/analytics\//.test(x.path));console.log('PASS real container polling, two actual DeskSpace tasks, API parity, findings/recommendations and automatic withdrawal',JSON.stringify({startupMs,summary,analyticsMaxMs:Math.max(...reads.map(x=>x.ms)),replacementMs,pool,outageMs,httpStatuses:timings.reduce((a,x)=>(a[x.status]=(a[x.status]||0)+1,a),{}),oom:report.oom,interval:report.portalInterval}));
}catch(e){if(portalPage){console.log('FAIL UI',await portalPage.locator('body').innerText(),'ERRORS',JSON.stringify(consoleErrors));await portalPage.screenshot({path:path.join(dir,'failure.png'),fullPage:true})}throw e}finally{
 if(timer)clearInterval(timer);if(browser)await browser.close();if(preview){preview.kill();await wait(500)}
 if(proxy)await new Promise(r=>proxy.close(r));if(started)docker(['rm','-f',name]);console.log('EVIDENCE',dir);
}
