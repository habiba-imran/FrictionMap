import assert from 'node:assert/strict';
import {readFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import vm from 'node:vm';
import {createRequire} from 'node:module';

// Synthetic, UI-only fixtures: no model, database, or research records are accessed.
const require=createRequire(import.meta.url);
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {chromium}=require('playwright');
const {transform}=require('esbuild');
const source=await readFile(new URL('../src/DifficultySummary.tsx',import.meta.url),'utf8');
const css=await readFile(new URL('../src/styles.css',import.meta.url),'utf8');
const {code}=await transform(source,{loader:'tsx',format:'cjs',jsx:'automatic',target:'es2020'});
const module={exports:{}};
vm.runInNewContext(code,{module,exports:module.exports,require});
const {DifficultySummary,DifficultyDistribution,AttemptPrediction}=module.exports;
const screenshots=path.resolve('test-results/screenshots');await mkdir(screenshots,{recursive:true});
const base={available:2,cohort_attempts:4,coverage:.5,mean_bounded:2.25,mean_raw:2.25,outside_training_range:1};
const categories={Low:{count:1,proportion:.5},Moderate:{count:1,proportion:.5},High:{count:0,proportion:0}};
const markup=(data,distribution=false)=>renderToStaticMarkup(React.createElement(React.Fragment,null,
 React.createElement(DifficultySummary,{data}),distribution&&React.createElement(DifficultyDistribution,{categories,available:data.available})));
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{
 const page=await browser.newPage({viewport:{width:1280,height:900}});
 const show=html=>page.setContent(`<style>${css}</style><main class="analytics" style="max-width:1100px;margin:40px auto;padding:0 20px">${html}</main>`);
 const cases=[[1,'Low','1.00',0],[3.49999,'Low','<3.50',(3.49999-1)/6*100],[3.5,'Moderate','3.50',2.5/6*100],[4.49999,'Moderate','<4.50',(4.49999-1)/6*100],[4.5,'High','4.50',3.5/6*100],[7,'High','7.00',100]];
 for(const [score,range,display,position] of cases){await show(markup({...base,mean_bounded:score}));assert.equal(await page.locator('.difficulty-range').innerText(),`${range} range`);assert((await page.locator('.difficulty-score').innerText()).includes(display));assert(Math.abs(Number(await page.locator('.difficulty-marker').getAttribute('data-position'))-position)<1e-8);}
 await show(markup(base));assert((await page.locator('.difficulty-denominator').innerText()).includes('2 available predictions / 4'));assert((await page.locator('.difficulty-extrapolation').innerText()).includes('1 of 2'));assert((await page.locator('.difficulty-caveat').innerText()).includes('not accuracy'));await page.screenshot({path:path.join(screenshots,'difficulty-refinement-overview.png'),fullPage:true});
 await show(markup({...base,mean_bounded:7,mean_raw:8.123456,outside_training_range:2},true));await page.locator('.difficulty-technical summary').click();assert((await page.locator('.difficulty-technical').innerText()).includes('8.123456'));assert((await page.locator('.difficulty-technical').innerText()).includes('below 1 or above 7'));assert((await page.locator('.distribution-low').innerText()).includes('1 (50.0%)'));assert((await page.locator('.distribution-moderate').innerText()).includes('1 (50.0%)'));assert((await page.locator('.distribution-high').innerText()).includes('0 (0.0%)'));await page.screenshot({path:path.join(screenshots,'difficulty-refinement-difficulty.png'),fullPage:true});
 await show(markup({...base,available:0,coverage:null,mean_bounded:null,mean_raw:null,outside_training_range:0}));assert(await page.getByText('No difficulty estimate available').isVisible());assert.equal(await page.locator('.difficulty-marker').count(),0);
 const interpretation={raw_prediction:3.49999,bounded_score:3.49999,display_score:'<3.50',difficulty_level:'Low',was_bounded:false};
 await show(renderToStaticMarkup(React.createElement(AttemptPrediction,{interpretation})));assert((await page.locator('.attempt-prediction-score').innerText()).includes('<3.50'));assert((await page.locator('.attempt-prediction-score').innerText()).includes('Low'));await page.getByText('Raw model prediction',{exact:true}).click();assert((await page.locator('.attempt-prediction').innerText()).includes('3.49999'));await page.screenshot({path:path.join(screenshots,'difficulty-refinement-attempt.png'),fullPage:true});
 await show(renderToStaticMarkup(React.createElement(AttemptPrediction,{interpretation:{raw_prediction:8.123456,display_score:'7.00',difficulty_level:'High',was_bounded:true}})));assert((await page.locator('.attempt-prediction').innerText()).includes('bounded for display'));await page.getByText('Raw model prediction',{exact:true}).click();assert((await page.locator('.attempt-prediction').innerText()).includes('8.123456'));
 await show(renderToStaticMarkup(React.createElement(AttemptPrediction,{})));assert(await page.getByText('Prediction details unavailable.').isVisible());
 for(const width of [320,375,768,1280]){await page.setViewportSize({width,height:900});await show(markup(base,true));assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Page overflow at ${width}px`);const box=await page.locator('.difficulty-scale').boundingBox(),marker=await page.locator('.difficulty-marker').boundingBox();assert(box&&marker&&marker.x>=box.x-5&&marker.x<=box.x+box.width+5);for(const [index,fraction] of [[1,2.5/6],[2,3.5/6]]){const tick=await page.locator('.difficulty-ticks span').nth(index).boundingBox();assert(tick&&Math.abs((tick.x+tick.width/2)-(box.x+box.width*fraction))<1,`Incorrect tick at ${width}px`)}}
 // Exercise the actual built portal, intercepting APIs with synthetic values only.
 const portalPage=await browser.newPage({viewport:{width:1280,height:900}});
 const project={id:'fixture-project',name:'Software fixture',public_id:'fixture',website_url:'http://fixture.test',status:'active',created_at:0,updated_at:0};
 const cohort={start:'2026-12-01T00:00:00Z',end:'2026-12-02T00:00:00Z',timezone:'UTC'};
 const envelope=data=>({data,cohort});const empty={items:[],total:0,limit:20,offset:0};
 const difficulty={...base,unavailable:2,categories,unavailable_reasons:{},by_task:[]};
 const overview={attempts:4,completion:{numerator:3,denominator:3,rate:1},prediction_available:2,prediction_unavailable:2,recommendation_groups:0,sessions_represented_by_attempts:1,processing_states:{partial:3},attempts_with_findings:0};
 const attempt={attempt_id:'fixture-attempt',task_id:'sample_task',instrumentation_version:1,started_at:1796100000,status:'completed',processing_status:'completed',capture_valid:true,prediction_available:true,difficulty_level:'Low',finding_count:0,recommendation_count:0};
 const detail={attempt_id:'fixture-attempt',status:'completed',processing_status:'completed',analytics:{capture:{features:{duration_ms:12345,click_count:2,keypress_count:0},availability:{duration_ms:'available',click_count:'available',keypress_count:'available'}},prediction:{available:true,interpretation:{...interpretation,policy_version:'fixture'},outside_training_range:{}},detection:{available_rules:{R01:true},findings:[]},recommendations:{recommendations:[]},provenance:{task_id:'sample_task',instrumentation_version:1}}};
 await portalPage.route('http://fixture.local/**',async route=>{const pathname=new URL(route.request().url()).pathname;const file=pathname==='/'?'index.html':pathname.slice(1);if(file.includes('..'))return route.abort();try{const body=await readFile(path.join('dist',file));return route.fulfill({status:200,contentType:file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':'text/html',body})}catch{return route.fulfill({status:404,body:''})}});
 await portalPage.route('http://127.0.0.1:8010/**',async route=>{const p=new URL(route.request().url()).pathname;let value=empty;
  if(p==='/api/v1/auth/me')value={id:'fixture-owner',email:'fixture@example.test',status:'active',email_verified:false};
  else if(p==='/api/v1/projects')value={projects:[project]};
  else if(p==='/api/v1/projects/fixture-project')value=project;
  else if(p.endsWith('/origins'))value={origins:['http://fixture.test']};
  else if(p.endsWith('/instrumentation'))value={version:1,tasks:[]};
  else if(p.endsWith('/analytics/overview'))value=envelope(overview);
  else if(p.endsWith('/analytics/difficulty'))value=envelope(difficulty);
  else if(p.endsWith('/analytics/trends'))value=envelope({buckets:[]});
  else if(p.endsWith('/integration-status'))value=envelope({telemetry_status:'pending',retained_analytics_in_cohort:2,retained_attempts_in_cohort:4});
  else if(p.endsWith('/attempts/fixture-attempt/analytics'))value=detail;
  else if(p.endsWith('/attempts'))value={items:[attempt],total:1,limit:20,offset:0};
  return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(value)});
 });
 await portalPage.goto('http://fixture.local/#/workspace');await portalPage.locator('#project-switch').selectOption('fixture-project');
 await portalPage.getByRole('button',{name:'Overview',exact:true}).click();await portalPage.locator('.difficulty-summary').getByText('Low range').waitFor();assert((await portalPage.locator('.difficulty-score').innerText()).includes('2.25'));await portalPage.screenshot({path:path.join(screenshots,'difficulty-refinement-overview.png'),fullPage:true});
 await portalPage.getByRole('button',{name:'Difficulty',exact:true}).click();await portalPage.getByRole('heading',{name:'Predicted difficulty distribution'}).waitFor();assert((await portalPage.locator('.distribution-low').innerText()).includes('50.0%'));await portalPage.screenshot({path:path.join(screenshots,'difficulty-refinement-difficulty.png'),fullPage:true});
 await portalPage.getByRole('button',{name:'Attempts',exact:true}).click();await portalPage.getByRole('button',{name:'View',exact:true}).click();await portalPage.locator('.attempt-prediction-score').waitFor();assert((await portalPage.locator('.attempt-prediction-score').innerText()).includes('<3.50'));assert((await portalPage.locator('.attempt-detail').innerText()).includes('keypress_count'));await portalPage.screenshot({path:path.join(screenshots,'difficulty-refinement-attempt.png'),fullPage:true});await portalPage.close();
 console.log('PASS difficulty presentation: 6 scale boundaries, unrounded labels, marker positions, unavailable predictions, raw/bounded distinction, distribution counts and percentages, extrapolation, 4 responsive widths, and built portal Overview/Difficulty/attempt integration; 3 synthetic UI-only screenshots');
}finally{await browser.close()}
