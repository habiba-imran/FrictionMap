/** Launch unchanged app, execute real UI actions, export through original backend. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {spawn,spawnSync} from 'node:child_process';
import type {Browser,BrowserContext,Page} from '../../demo_website/node_modules/playwright/types/test.d.ts';
import {makePlans} from './plans.ts';
import type {ParticipantPlan,TaskPlan} from './plans.ts';
import {Behavior} from './scenarios.ts';

const GENERATOR=path.dirname(fileURLToPath(import.meta.url));
const WORKSPACE=path.resolve(GENERATOR,'../..'),ROOT=path.join(WORKSPACE,'datasets','simulation_runs'),APP=path.join(WORKSPACE,'demo_website');
const require=createRequire(path.join(APP,'package.json'));
const {chromium}=require('playwright');
const option=(name:string,fallback:string)=>{const i=process.argv.indexOf('--'+name);return i<0?fallback:process.argv[i+1];};
const stage=option('stage','pilot'),attempts=Number(option('attempts',stage==='final'?'500':'50'));
const seed=Number(option('seed',stage==='final'?'20261219':'20261107'));
const concurrency=Number(option('concurrency',stage==='final'?'6':'4'));
const timeoutMs=Number(option('timeout-ms','120000'));
const python=process.env.FRICTIONMAP_PYTHON||path.join(APP,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
if(!['pilot','final'].includes(stage)||attempts!==(stage==='pilot'?50:500)||!Number.isInteger(seed)||!Number.isInteger(concurrency)||concurrency<1||concurrency>8||timeoutMs<60000)throw new Error('Use pilot/50 or final/500, integer seed, concurrency 1..8, timeout >=60000ms');
const hash=(file:string)=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const generatorFiles=['personas.ts','plans.ts','scenarios.ts','run_generation.ts','quality.py'];
const codeHashes=Object.fromEntries(generatorFiles.map(f=>[f,hash(path.join(GENERATOR,f))]));
if(stage==='final'){
  const gatePath=path.join(ROOT,'pilot','quality_report.json');
  if(!fs.existsSync(gatePath))throw new Error('Generate and evaluate the 50-attempt pilot first');
  const gate=JSON.parse(fs.readFileSync(gatePath,'utf8'));
  if(!gate.gate_passed||gate.attempts!==50)throw new Error('Pilot quality gate did not pass; scaling is blocked');
  if(JSON.stringify(gate.generator_code_hashes)!==JSON.stringify(codeHashes))throw new Error('Generator changed since the pilot; rerun pilot before scaling');
}
const runId=`${stage}-${seed}-${new Date().toISOString().replace(/[:.]/g,'-')}-${crypto.randomUUID().slice(0,8)}`;
const run=path.join(ROOT,stage,'runs',runId);fs.mkdirSync(run,{recursive:true});
fs.mkdirSync(path.join(run,'generator_snapshot'));
for(const file of generatorFiles)fs.copyFileSync(path.join(GENERATOR,file),path.join(run,'generator_snapshot',file));
const log=(entry:Record<string,unknown>)=>fs.appendFileSync(path.join(run,'generation_log.jsonl'),JSON.stringify({recorded_at:new Date().toISOString(),...entry})+'\n');
const csvCell=(x:unknown)=>{const s=x==null?'':typeof x==='object'?JSON.stringify(x):String(x);return /[",\n\r]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;};
const metadataColumns=['run_id','run_seed','simulated_participant_key','participant_seed','attempt_seed','profile','generator_scenario_id','ui_scenario_id','participant_id','session_id','task_attempt_id','task_family','variant_id','task_order','planned_outcome','viewport_width','viewport_height','task_timeout_ms','parameters_json','generator_version'];
fs.writeFileSync(path.join(run,'simulation_metadata.csv'),metadataColumns.join(',')+'\n');
fs.writeFileSync(path.join(run,'simulation_conditions.csv'),'task_attempt_id,simulated_friction_condition,condition_name,assignment_source\n');
const plans=makePlans(seed,attempts);
fs.writeFileSync(path.join(run,'pre_execution_plan.json'),JSON.stringify({seed,attempts,created_before_browser_launch:true,plans},null,2));
const config={generator_version:'1.0.0',run_id:runId,stage,seed,attempts,participants:attempts/2,concurrency,task_timeout_ms:timeoutMs,
  generator_code_hashes:codeHashes,condition_policy:'routine versus stochastic review_pressure; no feature thresholds; one condition per family for every person',
  human_difficulty_ratings:'never supplied',event_clock:'actual browser monotonic clock; no acceleration',browser_executable:'',browser_version:''};
fs.writeFileSync(path.join(run,'run_config.json'),JSON.stringify(config,null,2));

async function available(url:string){try{await fetch(url,{signal:AbortSignal.timeout(1500)});return true;}catch{return false;}}
async function waitFor(url:string){for(let i=0;i<100;i++){if(await available(url))return;await new Promise(r=>setTimeout(r,300));}throw new Error('Owned local server did not become ready: '+url);}
const children:ReturnType<typeof spawn>[]=[];
let browser:Browser|undefined;
let interrupted=false;
const serverLog=fs.openSync(path.join(run,'server.log'),'a');
const start=(exe:string,args:string[],env:Record<string,string>)=>{
  const child=spawn(exe,args,{cwd:APP,env:{...process.env,...env},stdio:['ignore',serverLog,serverLog],windowsHide:true});
  children.push(child);child.on('error',e=>log({kind:'server_launch_error',name:e.name}));return child;
};
const stop=async()=>{
  if(browser){await browser.close().catch(()=>{});browser=undefined;}
  for(const child of children.reverse()){if(child.exitCode===null)child.kill();}
  await new Promise(r=>setTimeout(r,500));
};
for(const signal of ['SIGINT','SIGTERM'] as const)process.on(signal,()=>{interrupted=true;void stop().then(()=>process.exit(130));});

function executablePath(){
  if(process.env.FRICTIONMAP_BROWSER)return process.env.FRICTIONMAP_BROWSER;
  if(fs.existsSync(chromium.executablePath()))return chromium.executablePath();
  const cache=path.join(process.env.LOCALAPPDATA||'','ms-playwright');
  if(fs.existsSync(cache))return fs.readdirSync(cache).filter(n=>/^chromium-\d+$/.test(n)).sort((a,b)=>Number(b.split('-')[1])-Number(a.split('-')[1])).map(n=>path.join(cache,n,'chrome-win64','chrome.exe')).find(p=>fs.existsSync(p));
  return undefined;
}
function runPython(args:string[]){const r=spawnSync(python,['-B',...args],{cwd:APP,encoding:'utf8',maxBuffer:5*1024*1024,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}});if(r.status!==0)throw new Error(`Python step failed (${r.status}): ${r.stdout}\n${r.stderr}`);return r.stdout;}

let completed=0,failures=0;
const observations:Record<string,unknown>[]=[];
try{
  if(await available('http://127.0.0.1:8000/api/health')||await available('http://127.0.0.1:5173'))throw new Error('Ports 8000/5173 are in use; never reuse an unknown study server');
  if(!fs.existsSync(path.join(APP,'frontend','dist','index.html')))throw new Error('Build the existing frontend first with npm run build');
  start(python,['-B','-m','backend.run'],{FRICTIONMAP_DB:path.join(run,'study.sqlite'),FRICTIONMAP_EXPORT_DIR:path.join(run,'exports'),FRICTIONMAP_TIMEOUT_MS:String(timeoutMs),FRICTIONMAP_TEST_RUN:runId,PYTHONDONTWRITEBYTECODE:'1'});
  start(process.execPath,['node_modules/vite/bin/vite.js','preview','frontend','--configLoader','native','--host','127.0.0.1','--port','5173','--strictPort'],{});
  await waitFor('http://127.0.0.1:8000/api/health');await waitFor('http://127.0.0.1:5173');
  const health=await(await fetch('http://127.0.0.1:8000/api/health')).json() as {test_run_id:string};
  if(health.test_run_id!==runId)throw new Error('Server run nonce mismatch');
  const executable=executablePath();
  browser=await chromium.launch({headless:true,executablePath:executable,args:['--disable-background-timer-throttling','--disable-renderer-backgrounding']});
  config.browser_executable=executable||'Playwright default';config.browser_version=browser!.version();
  fs.writeFileSync(path.join(run,'run_config.json'),JSON.stringify(config,null,2));
  console.log(JSON.stringify({kind:'started',run_id:runId,attempts,concurrency,browser:config.browser_version}));
  const pending=new Set<Promise<void>>();
  async function person(p:ParticipantPlan,context:BrowserContext,page:Page,session:any){
    try{
      for(const assignment of session.assignments){
        const task:TaskPlan=p.tasks[assignment.task_family as 'profile'|'appointment'];
        const meta={run_id:runId,run_seed:seed,simulated_participant_key:p.simulated_participant_key,participant_seed:p.seed,attempt_seed:task.seed,profile:p.profile,generator_scenario_id:task.plan_id,ui_scenario_id:'lifecycle',participant_id:session.participant_id,session_id:session.session_id,task_attempt_id:assignment.task_attempt_id,task_family:assignment.task_family,variant_id:assignment.variant_id,task_order:assignment.task_order,planned_outcome:task.outcome,viewport_width:p.viewport.width,viewport_height:p.viewport.height,task_timeout_ms:timeoutMs,parameters_json:task.parameters,generator_version:'1.0.0'};
        fs.appendFileSync(path.join(run,'simulation_metadata.csv'),metadataColumns.map(k=>csvCell(meta[k as keyof typeof meta])).join(',')+'\n');
        fs.appendFileSync(path.join(run,'simulation_conditions.csv'),[assignment.task_attempt_id,task.condition,task.condition_name,'pre_execution_plan'].map(csvCell).join(',')+'\n');
        const audit=(entry:Record<string,unknown>)=>fs.appendFileSync(path.join(run,'action_plan_log.jsonl'),JSON.stringify({task_attempt_id:assignment.task_attempt_id,...entry})+'\n');
        log({kind:'attempt_begun',task_attempt_id:assignment.task_attempt_id,plan_id:task.plan_id});
        const behavior=new Behavior(page,task,audit);
        try{await behavior.run(timeoutMs);}catch(error){
          const current=await page.locator('.app').getAttribute('data-screen').catch(()=>null);
          if(current!=='survey')throw error;
          log({kind:'action_interrupted_by_supported_terminal_state',task_attempt_id:assignment.task_attempt_id});
        }
        // Wait for async saving; a retry button can appear after the first observation.
        const survey=page.locator('.app[data-screen="survey"]');
        try{await survey.waitFor({timeout:15000});}catch{
          const retry=page.getByRole('button',{name:'Retry saving'});
          if(await retry.isVisible()){
            log({kind:'post_action_save_retry',task_attempt_id:assignment.task_attempt_id});
            await retry.click();await survey.waitFor({timeout:15000});
          }else{
            const saved=await page.request.get(`http://127.0.0.1:5173/api/sessions/${session.session_id}`).then(r=>r.json());
            const terminal=saved.assignments.find((a:any)=>a.task_attempt_id===assignment.task_attempt_id).terminal_status;
            const screen=await page.locator('.app').getAttribute('data-screen');
            log({kind:'survey_transition_stalled',task_attempt_id:assignment.task_attempt_id,terminal_status:terminal,screen});
            // Only reload a durable terminal attempt: never interrupt an active measurement.
            if(!['completed','abandoned','timeout','failed'].includes(terminal))throw new Error('Survey transition stalled before a durable terminal outcome');
            await page.reload();await survey.waitFor({timeout:20000});
            log({kind:'post_terminal_ui_recovered',task_attempt_id:assignment.task_attempt_id});
          }
        }
        if(await survey.getAttribute('data-attempt-id')!==assignment.task_attempt_id)throw new Error('Survey attempt linkage mismatch');
        const status=await page.request.get(`http://127.0.0.1:5173/api/sessions/${session.session_id}`).then(r=>r.json());
        const actual=status.assignments.find((a:any)=>a.task_attempt_id===assignment.task_attempt_id).terminal_status;
        if(!['completed','abandoned','timeout','failed'].includes(actual))throw new Error('No supported saved terminal outcome');
        if(!(await page.getByRole('radio').first().isDisabled()))throw new Error('Synthetic survey was not disabled');
        await page.getByRole('button',{name:'Continue without a rating'}).click();
        await page.locator(`.app[data-screen="${assignment.task_order===1?'instructions':'complete'}"]`).waitFor({timeout:15000});
        completed++;observations.push({task_attempt_id:assignment.task_attempt_id,planned_outcome:task.outcome,actual_outcome:actual,collection_status:'success'});
        log({kind:'attempt_saved',task_attempt_id:assignment.task_attempt_id,actual_outcome:actual,completed});
        console.log(JSON.stringify({kind:'progress',stage,completed,total:attempts,profile:p.profile,actual_outcome:actual}));
      }
    }catch(error){
      failures++;log({kind:'participant_collection_failure',person_index:p.index,error_name:(error as Error).name,error_summary:(error as Error).message.split('\n')[0]});
      console.log(JSON.stringify({kind:'collection_failure',person_index:p.index,name:(error as Error).name,message:(error as Error).message.split('\n')[0]}));
    }finally{await context.close();}
  }
  for(const p of plans){
    if(interrupted)break;
    while(pending.size>=concurrency)await Promise.race(pending);
    if(failures>0){log({kind:'fail_fast_enrollment_stopped',completed,failures});break;}
    const context=await browser!.newContext({viewport:p.viewport,reducedMotion:'reduce',locale:'en-US'});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    page.on('pageerror',error=>log({kind:'page_error',person_index:p.index,error_name:error.name,summary:error.message.split('\n')[0]}));
    page.on('requestfailed',request=>log({kind:'browser_request_failed',person_index:p.index,method:request.method(),failure:request.failure()?.errorText}));
    page.on('response',response=>{if(response.url().includes('/api/')&&response.status()>=400)log({kind:'api_error',status:response.status(),person_index:p.index,endpoint:response.url().split('/api/')[1]?.split('/').at(-1)});});
    // Enrollment is deliberately sequential, so the existing counterbalance is replayable.
    await page.goto('http://127.0.0.1:5173/?mode=synthetic&scenario=lifecycle');
    await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Start Experiment',exact:true}).click();
    await page.locator('.app[data-screen="instructions"][data-study-mode="synthetic"]').waitFor();
    const sessionId=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
    const session=await page.request.get(`http://127.0.0.1:5173/api/sessions/${sessionId}`).then(r=>r.json());
    if(session.study_mode!=='synthetic'||session.assignment_block!==p.index%4)throw new Error('Synthetic enrollment/counterbalance mismatch');
    const job=person(p,context,page,session);pending.add(job);void job.finally(()=>pending.delete(job));
  }
  await Promise.all(pending);await browser!.close();browser=undefined;
  fs.writeFileSync(path.join(run,'outcome_audit.json'),JSON.stringify({completed,participant_collection_failures:failures,observations},null,2));
  console.log(runPython(['-m','backend.exporting','--db',path.join(run,'study.sqlite'),'--output',path.join(run,'exports')]));
  const qualityScript=path.join(GENERATOR,'quality.py');
  console.log(runPython([qualityScript,'--run',run,'--expected',String(attempts)]));
  // Publication copies only backend-produced CSVs; history and failed runs remain intact.
  const stageRoot=path.join(ROOT,stage);const quality=JSON.parse(fs.readFileSync(path.join(run,'quality_report.json'),'utf8'));
  for(const name of ['events.csv','attempts.csv','task_features.csv'])fs.copyFileSync(path.join(run,'exports','synthetic',name),path.join(stageRoot,name));
  for(const name of ['simulation_metadata.csv','simulation_conditions.csv','quality_report.json','feature_distributions.csv','feature_correlations.csv','condition_associations.csv'])fs.copyFileSync(path.join(run,name),path.join(stageRoot,name));
  fs.writeFileSync(path.join(stageRoot,'selected_run.json'),JSON.stringify({run_id:runId,run_directory:path.relative(ROOT,run),gate_passed:quality.gate_passed},null,2));
  console.log(JSON.stringify({kind:'finished',run_id:runId,gate_passed:quality.gate_passed,completed,failures}));
  if(!quality.gate_passed)process.exitCode=2;
}catch(error){
  log({kind:'run_failed',name:(error as Error).name,summary:(error as Error).message.split('\n')[0]});
  console.error(error);process.exitCode=1;
}finally{await stop();fs.closeSync(serverLog);}
