import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {createRequire} from 'node:module';

const require=createRequire(import.meta.url);
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {chromium}=require('playwright');
const {transform}=require('esbuild');
const source=await readFile(new URL('../src/SdkInstall.tsx',import.meta.url),'utf8');
const {code}=await transform(source,{loader:'tsx',format:'cjs',jsx:'automatic',target:'es2020'});
const module={exports:{}};
vm.runInNewContext(code,{module,exports:module.exports,require:name=>name==='./api'?{API_BASE:'http://127.0.0.1:8010'}:name==='./components'?{Notice:({children})=>React.createElement('div',null,children)}:require(name),AbortController,setTimeout,clearTimeout});
const project={id:'project',name:'Example',public_id:'fm_pub_example',website_url:'http://127.0.0.1:5175',status:'active',created_at:0,updated_at:0};
const markup=task=>renderToStaticMarkup(React.createElement(module.exports.SdkInstall,{project,origins:['http://127.0.0.1:5175'],configuration:{version:1,tasks:task?[task]:[]}}));
const task=(elements,fields)=>({task_id:'example_task',elements,fields,ordered_steps:[],event_types:['click','keydown','validation_error','submit_attempt','submit_result']});
const css=await readFile(new URL('../src/styles.css',import.meta.url),'utf8');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{
 const page=await browser.newPage({viewport:{width:320,height:900}});
 const show=async value=>page.setContent(`<style>${css}</style>${value}`);
 await show(markup(task(['application_name','submit_application'],['application_name'])));
 let example=await page.locator('.sdk-section').nth(2).locator('pre').first().innerText();
 assert.match(example,/<input type="text" autocomplete="off" data-fm-element="application_name">/);
 assert.doesNotMatch(example,/<button[^>]*data-fm-element="application_name"/);
 assert.match(example,/Example non-sensitive field/);
 await page.locator('.sdk-section details').evaluate(el=>{el.open=true});
 assert.equal(await page.locator('.sdk-section pre').count(),3);
 for(const width of [320,375]){
  await page.setViewportSize({width,height:900});
  for(const pre of await page.locator('.sdk-section pre').all()){
   const dimensions=await pre.evaluate(el=>({client:el.clientWidth,scroll:el.scrollWidth,overflow:getComputedStyle(el).overflowX,page:document.documentElement.scrollWidth,viewport:innerWidth}));
   assert(dimensions.scroll>dimensions.client,`Expected long code to overflow at ${width}px`);
   assert(['auto','scroll'].includes(dimensions.overflow),`Code block cannot scroll at ${width}px`);
   assert(dimensions.page<=dimensions.viewport,`Page overflows at ${width}px`);
   await pre.evaluate(el=>{el.scrollLeft=0});await pre.scrollIntoViewIfNeeded();const box=await pre.boundingBox();await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.wheel(300,0);await page.waitForTimeout(100);
   assert(await pre.evaluate(el=>el.scrollLeft)>0,`Code block did not scroll horizontally at ${width}px`);
  }
 }
 await show(markup(task(['submit_application','application_name'],['application_name'])));
 example=await page.locator('.sdk-section').nth(2).locator('pre').first().innerText();
 assert.match(example,/<button type="button" data-fm-element="submit_application">/);
 assert.doesNotMatch(example,/<input[^>]*data-fm-element="submit_application"/);
 await show(markup(task(['only_field'],['only_field'])));
 example=await page.locator('.sdk-section').nth(2).locator('pre').first().innerText();
 assert.match(example,/<input type="text" autocomplete="off" data-fm-element="only_field">/);
 await show(markup(null));
 assert(await page.getByText('Register a task and at least one element to generate an example.').isVisible());
 console.log('PASS: configured field, ordinary control, field-only and empty examples; all three code blocks scroll within the page at 320px and 375px');
}finally{await browser.close()}
