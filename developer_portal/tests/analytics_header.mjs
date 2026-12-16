import assert from 'node:assert/strict';
import {readFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {chromium} from 'playwright';
import {transform} from 'esbuild';

// Real built portal and browser, disposable API fixtures only. No live service,
// database, model or participant records are accessed or changed.
const screenshots=path.resolve('test-results/screenshots/analytics-header');
await mkdir(screenshots,{recursive:true});
const projects=['control','second'].map(id=>({id,name:id==='control'?'DeskSpace QA':'Second QA project',public_id:'fixture-'+id,
 website_url:'https://fixture.example.test',status:'active',created_at:0,updated_at:0}));
const cohort={start:'2026-12-01T00:00:00Z',end:'2026-12-02T00:00:00Z',timezone:'UTC'};
const empty={items:[],total:0,limit:20,offset:0};
const envelope=data=>({data,cohort});
let updated=false,withdrawn=false,failure=0,expire=false;
const difficulty=()=>withdrawn?({available:0,unavailable:0,cohort_attempts:0,coverage:null,mean_raw:null,mean_bounded:null,outside_training_range:0,unavailable_reasons:{},by_task:[],categories:{}}):({available:updated?3:2,unavailable:0,cohort_attempts:updated?3:2,coverage:1,
 mean_raw:updated?4:2.25,mean_bounded:updated?4:2.25,outside_training_range:0,unavailable_reasons:{},by_task:[],
 categories:{Low:{count:2,proportion:updated?2/3:1},Moderate:{count:updated?1:0,proportion:updated?1/3:0},High:{count:0,proportion:0}}});
const overview=()=>({attempts:updated?3:2,completion:{numerator:2,denominator:2,rate:1},prediction_available:updated?3:2,
 prediction_unavailable:0,recommendation_groups:1,sessions_represented_by_attempts:1,processing_states:{completed:2},attempts_with_findings:1});
const interpretation={raw_prediction:2.25,bounded_score:2.25,display_score:'2.25',difficulty_level:'Low',was_bounded:false,policy_version:'fixture'};
const attempt={attempt_id:'fixture-attempt',task_id:'booking',instrumentation_version:1,started_at:1796100000,status:'completed',
 processing_status:'completed',capture_valid:true,prediction_available:true,difficulty_level:'Low',finding_count:1,recommendation_count:1};
const detail={attempt_id:attempt.attempt_id,status:'completed',processing_status:'completed',analytics:{processing_status:'completed',
 capture:{capture_valid:true,capture_issues:[],features:{duration_ms:10000,click_count:4,keypress_count:0},availability:{}},
 prediction:{available:true,interpretation,outside_training_range:{},model_version:'fixture'},detection:{findings:[]},recommendations:{recommendations:[]},provenance:{}}};
const recommendation={aggregate_id:'fixture-rec',task_id:'booking',instrumentation_version:1,template_id:'REC01',element_id:null,
 title:'Review repeated interaction',explanation:'Software-only evidence fixture.',investigation:['Review the task.'],potential_improvements:['Test an alternative.'],
 verify_after_change:'Compare consented task captures.',affected_attempts:1,eligible_attempts:2,partial_evidence_affected_attempts:0,partial_evidence_eligible_attempts:0,
 source_severity:'Low',priority:{level:'Low',reason:'Limited software fixture.',recurrence:.5},supporting_rule_ids:['R01'],
 source_attempt_ids:['fixture-attempt'],source_finding_ids:['fixture-finding'],source_event_ids:[],source_finding_count:1,source_event_count:0,reference_limit:100,limitation:'Fixture only.'};

const until=async check=>{for(let i=0;i<1000;i++){if(await check())return;await new Promise(r=>setTimeout(r,20))}throw Error('Fixture condition timed out')};
const requests=[],errors=[];let active=0,maxActive=0,hold=null,release=null,held=false;
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 await page.clock.install({time:new Date('2026-12-16T12:00:00Z')});await page.clock.pauseAt(new Date('2026-12-16T12:00:01Z'));
 page.on('pageerror',e=>errors.push(e.message));
 page.on('console',m=>{if(m.type()==='error'&&!/Failed to load resource.*(?:401|429|503|ERR_FAILED)/.test(m.text()))errors.push(m.text())});
 await page.route('http://fixture.local/**',async route=>{
  const file=new URL(route.request().url()).pathname.slice(1)||'index.html';assert(!file.includes('..'));
  try{await route.fulfill({status:200,contentType:file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':'text/html',body:await readFile(path.join('dist',file))})}
  catch{await route.fulfill({status:404,body:''})}
 });
 const analytic=p=>/\/analytics\/|\/attempts$|\/findings$|\/recommendations$|\/integration-status$/.test(p);
 await page.route('http://127.0.0.1:8010/**',async route=>{
  const url=new URL(route.request().url()),p=url.pathname;let obsolete=false;requests.push(url);if(analytic(p)){active++;maxActive=Math.max(maxActive,active)}
  try{
   if(analytic(p)&&expire)return await route.fulfill({status:401,contentType:'application/json',body:'{"detail":"Session expired"}'});
   if(analytic(p)&&failure)return await route.fulfill({status:failure,headers:{'Retry-After':'12'},contentType:'application/json',body:'{"detail":"Controlled temporary failure"}'});
   if(hold&&p.endsWith(hold)){hold=null;held=true;obsolete=true;await new Promise(r=>release=r)}
   let value=empty;
   if(p==='/api/v1/auth/login'){expire=false;value={developer:{id:'fixture-owner',email:'qa@example.test',status:'active'},csrf_token:'fixture-csrf',expires_at:9999999999}}
   else if(p==='/api/v1/auth/logout')value={logged_out:true};
   else if(p==='/api/v1/auth/me')value={id:'fixture-owner',email:'qa@example.test',status:'active',email_verified:false};
   else if(p==='/api/v1/projects')value={projects};
   else if(projects.some(x=>p==='/api/v1/projects/'+x.id))value=projects.find(x=>p.endsWith('/'+x.id));
   else if(p.endsWith('/origins'))value={origins:['https://fixture.example.test']};
   else if(p.endsWith('/instrumentation'))value={version:1,tasks:[]};
   else if(p.endsWith('/analytics/overview'))value=envelope(overview());
   else if(p.endsWith('/analytics/difficulty'))value=envelope(obsolete?{...difficulty(),mean_bounded:1.25,mean_raw:1.25}:difficulty());
   else if(p.endsWith('/analytics/trends'))value=envelope({buckets:[]});
   else if(p.endsWith('/integration-status'))value=envelope({telemetry_status:'retained_telemetry_available',retained_analytics_in_cohort:2});
   else if(p.endsWith('/attempts/fixture-attempt/analytics'))value=detail;
   else if(p.endsWith('/attempts')){const offset=Number(url.searchParams.get('offset')||0),items=Array.from({length:21},(_,i)=>i===0?attempt:{...attempt,attempt_id:'fixture-attempt-'+i,status:'active',capture_valid:null,prediction_available:false,difficulty_level:null,finding_count:0,recommendation_count:0});value={...empty,items:items.slice(offset,offset+20),total:items.length,offset}}
   else if(p.endsWith('/recommendations'))value={...empty,items:withdrawn?[]:[{...recommendation,title:updated?'Updated investigation':'Review repeated interaction'}],total:withdrawn?0:1};
   else if(p.endsWith('/findings'))value={...empty,items:updated?[{task_id:'booking',instrumentation_version:1,rule_id:'R01',element_id:null,severity:'Low',finding_count:1,affected_attempts:1,eligible_attempts:2,partial_evidence:false}]:[],total:updated?1:0};
   await route.fulfill({status:200,contentType:p.startsWith('/sdk/')?'application/javascript':'application/json',body:JSON.stringify(value)});
  }catch(e){if(!held)throw e}finally{if(analytic(p))active--}
 });
 const ready=async()=>{await page.locator('.analytics-content .cohort-note').waitFor();await page.locator('.auto-refresh-status.is-current time').waitFor()};
 const singular=async()=>{
  await ready();for(const selector of ['.analytics','.analytics-intro','.analytics-intro .eyebrow','.analytics-intro p','.analytics-filters','.analytics-content','.analytics-intro .auto-refresh-status'])assert.equal(await page.locator(selector).count(),1,selector);
  assert.equal(await page.getByRole('button',{name:'Refresh data',exact:true}).count(),0);
 };
 const nav=async name=>{
  if(await page.getByRole('button',{name:'Open navigation',exact:true}).isVisible())await page.getByRole('button',{name:'Open navigation',exact:true}).click();
  await page.locator('nav[aria-label="Workspace navigation"]').getByRole('button',{name,exact:true}).click();
  await page.getByRole('heading',{name,exact:true,level:1}).waitFor();await singular();
 };
 let cycles=0;
 const tick=async(expected)=>{
  const first=requests.length,last=await page.locator('.analytics-intro time').getAttribute('datetime');
  const delay=Number((await page.locator('.auto-refresh-status').innerText()).match(/([\d.]+)s after each update/)[1])*1000;await page.clock.runFor(delay);await until(async()=>await page.locator('.analytics-intro time').getAttribute('datetime')!==last).catch(async e=>{throw Error(e.message+' '+JSON.stringify({last,status:await page.locator('.auto-refresh-status').innerText(),now:await page.evaluate(()=>Date.now()),requests:requests.slice(first).map(x=>x.pathname),errors}))});await singular();
  const batch=requests.slice(first);assert.equal(batch.length,expected,'Only active-page endpoints');assert.equal(new Set(batch.map(r=>r.pathname)).size,expected,'No duplicate endpoint requests');cycles++;
 };
 await page.goto('http://fixture.local/#/workspace');await page.locator('#project-switch').selectOption('control');
 await page.getByRole('heading',{name:'Integration',level:1,exact:true}).waitFor();await page.getByText('Artifact available',{exact:true}).waitFor();
 const integrationStart=requests.length;await page.clock.runFor(5000);await page.locator('.side-panel .auto-refresh-status.is-current').waitFor();
 assert.equal(requests.length,integrationStart+1);assert(requests.at(-1).pathname.endsWith('/integration-status'),'Only integration status is polled on Integration');
 const counts={'Overview':3,'Difficulty':1,'Tasks & Trends':2,'Attempts':1,'Struggle Insights':2,'Recommendations':1};
 for(const [name,count] of Object.entries(counts)){await nav(name);for(let i=0;i<10;i++)await tick(count)}
 assert.equal(maxActive,1,'Sequential page requests, no overlapping cycles');
 await page.locator('.recommendation-row').click();await page.locator('.evidence details summary').click();
 await tick(1);assert(await page.locator('.evidence details').evaluate(el=>el.open));
 updated=true;await tick(1);assert.equal(await page.locator('.recommendation-row strong').innerText(),'Updated investigation');
 updated=false;await nav('Struggle Insights');await page.getByRole('heading',{name:'No finding groups in this cohort'}).waitFor();updated=true;await tick(2);await page.getByRole('cell',{name:'R01 Repeated clicks',exact:true}).waitFor();
 await nav('Attempts');await page.locator('.pagination').getByRole('button',{name:'Next',exact:true}).click();await singular();await tick(1);assert.equal(requests.filter(x=>x.pathname.endsWith('/attempts')).at(-1).searchParams.get('offset'),'20');await page.locator('.pagination').getByRole('button',{name:'Previous',exact:true}).click();await singular();await page.getByRole('button',{name:'View',exact:true}).first().click();await page.locator('.attempt-prediction-score').waitFor();
 await page.locator('.attempt-detail details').last().locator('summary').click();await page.evaluate(()=>scrollTo(0,500));await tick(1);
 assert(await page.locator('.attempt-detail details').last().evaluate(el=>el.open));assert.equal(await page.evaluate(()=>scrollY),500);
 await nav('Difficulty');await page.locator('.analytics-filters summary').click();
 for(const [label,value] of [['Start date (UTC)','2026-12-01'],['End date (UTC)','2026-12-10'],['Task ID','booking'],['Instrumentation version','1']]){await page.getByLabel(label,{exact:true}).fill(value);await singular()}
 await tick(1);const query=requests.filter(x=>x.pathname.endsWith('/analytics/difficulty')).at(-1).searchParams;
 assert.equal(query.get('start'),'2026-12-01T00:00:00Z');assert.equal(query.get('end'),'2026-12-11T00:00:00.000Z');assert.equal(query.get('task_id'),'booking');
 assert((await page.locator('.difficulty-score').innerText()).includes('4.00'));assert.equal(await page.locator('.difficulty-range').innerText(),'Moderate range');
 await nav('Overview');await nav('Difficulty');assert.equal(await page.getByLabel('Task ID',{exact:true}).inputValue(),'booking');
 await new Promise(r=>setTimeout(r,650));await page.evaluate(()=>{window.qaNode=document.querySelector('.analytics-content');window.qaAnimations=0;document.querySelector('.analytics-content').addEventListener('animationstart',()=>window.qaAnimations++)});
 await page.clock.runFor(1000);await page.evaluate(()=>window.qaAnimations=0);await tick(1);
 assert(await page.evaluate(()=>window.qaNode===document.querySelector('.analytics-content')));assert.equal(await page.evaluate(()=>window.qaAnimations),0);
 for(const id of ['second','control']){await page.locator('#project-switch').selectOption(id);await nav('Difficulty');await tick(1);assert.equal(await page.locator('#project-switch').inputValue(),id)}
 // Hidden/visible is injected deterministically; focus is tested independently.
 await page.evaluate(()=>{window.qaHidden=true;Object.defineProperty(document,'hidden',{configurable:true,get:()=>window.qaHidden});document.dispatchEvent(new Event('visibilitychange'))});
 let first=requests.length;await page.clock.runFor(30000);assert.equal(requests.length,first);assert((await page.locator('.auto-refresh-status').innerText()).includes('paused'));
 await page.evaluate(()=>{window.qaHidden=false;document.dispatchEvent(new Event('visibilitychange'))});await page.locator('.auto-refresh-status.is-current').waitFor();assert.equal(requests.length,first+1);
 const other=await browser.newPage();await other.goto('about:blank');assert.equal(await page.evaluate(()=>document.hidden),false);await tick(1);await other.close();
 const headerHeight=(await page.locator('.analytics-intro').boundingBox()).height;failure=429;await page.clock.runFor(5000);await page.locator('.auto-refresh-status.is-reconnecting').waitFor();
 assert.equal((await page.locator('.analytics-intro').boundingBox()).height,headerHeight,'Status changes keep the header height stable');assert((await page.locator('.difficulty-score').innerText()).includes('4.00'));first=requests.length;await page.clock.runFor(11000);assert.equal(requests.length,first);
 failure=0;await page.clock.runFor(1000);await ready();assert.equal(requests.length,first+1);
 withdrawn=true;await tick(1);await page.getByText('No difficulty estimate available').waitFor();assert.equal(await page.locator('.difficulty-marker').count(),0);
 withdrawn=false;await tick(1);
 hold='/analytics/difficulty';await page.clock.runFor(Number((await page.locator('.auto-refresh-status').innerText()).match(/([\d.]+)s after each update/)[1])*1000);await until(async()=>held);
 await page.locator('.analytics-filters summary').click();await page.getByLabel('Task ID',{exact:true}).fill('new_task');await ready();release();await page.waitForTimeout(20);await singular();
 assert.equal(await page.getByLabel('Task ID',{exact:true}).inputValue(),'new_task');assert((await page.locator('.difficulty-score').innerText()).includes('4.00'),'Obsolete response must not replace current values');
 for(const width of [375,768,1440]){await page.setViewportSize({width,height:1000});await singular();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Overflow ${width}`)}
 await page.clock.runFor(1000);await page.screenshot({path:path.join(screenshots,'difficulty-auto-refresh.png'),fullPage:true});
 await page.locator('nav[aria-label="Workspace navigation"]').getByRole('button',{name:'Settings',exact:true}).click();await page.getByRole('heading',{name:'Project settings',exact:true}).waitFor();first=requests.length;await page.clock.runFor(30000);assert.equal(requests.length,first,'No settings polling');
 await nav('Difficulty');expire=true;await page.clock.runFor(5000);await page.getByText('Your session has expired. Please log in again.').waitFor();first=requests.length;await page.clock.runFor(60000);assert.equal(requests.length,first,'Expired authentication stops polling');
 await page.locator('#email').fill('qa@example.test');await page.locator('#password').fill('fixture-password-123');await page.getByRole('button',{name:'Log in',exact:true}).click();await page.locator('#project-switch').selectOption('control');await nav('Difficulty');
 await page.getByRole('button',{name:'Log out',exact:true}).click();await page.getByRole('heading',{name:/Understand the friction/}).waitFor();first=requests.length;await page.clock.runFor(60000);assert.equal(requests.length,first,'Logout cleans up polling');
 const native=await browser.newPage();const source=(await readFile('src/useAdaptivePolling.ts','utf8')).replace(/^import[^\n]*\n/gm,'');
 const bundle=await transform(source,{loader:'ts',format:'iife',globalName:'PollingFixture'});
 await native.addScriptTag({content:bundle.code});
 await native.evaluate(async()=>{const states=[];const poller=new PollingFixture.AdaptivePoller(async()=>42,()=>{},s=>states.push(s));poller.start();await new Promise(r=>setTimeout(r,20));poller.stop();if(!states.some(s=>s.phase==='live'))throw Error('Native timer lifecycle did not complete');const delayed=new PollingFixture.AdaptivePoller(async()=>42,()=>{},()=>{});delayed.start(false);delayed.stop()});await native.close();
 assert.deepEqual(errors,[],'No unexpected browser console errors');console.log(`PASS: ${cycles} automatic cycles; native browser timers; six pages, details, evidence, one header/status/filter section, selective requests, no overlap, filters/dates/projects, detail/scroll preservation, visibility/unfocused polling, Retry-After, withdrawal, stale replies, auth/logout cleanup, animation stability and 3 widths`);
}finally{await browser.close()}
