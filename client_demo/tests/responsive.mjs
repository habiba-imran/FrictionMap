import {promises as fs} from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';

// The fixture contains only disposable software-test interactions. The same real
// pages are resized; no model results, events, or API responses are invented.
const viewports = [[320,568],[360,800],[375,812],[390,844],[430,932],
  [768,1024],[1024,768],[1280,720],[1366,768],[1440,900],
  [1920,1080],[2560,1440],[844,390],[320,320],
  [649,800],[650,800],[651,800],[759,800],[760,800],[761,800],
  [767,800],[769,800],[1000,800],[1001,800]];
const failures=[];
const states=[];
let assertions=0;

export async function auditViewportState(page,name,root){
  const original=page.viewportSize();
  const directory=path.join(root,'responsive');
  await fs.mkdir(directory,{recursive:true});
  for(const [width,height] of viewports){
    await page.setViewportSize({width,height});
    await page.waitForTimeout(35);
    const measure=await page.evaluate(()=>{
      const root=document.documentElement;
      const offenders=[...document.querySelectorAll('body *')].filter(e=>{
        const s=getComputedStyle(e),r=e.getBoundingClientRect();
        return s.position!=='fixed'&&s.display!=='none'&&s.visibility!=='hidden'&&
          r.width>0&&r.height>0&&(r.right>innerWidth+2||r.left< -2)&&
          !e.closest('.table-wrap, pre, .code-block, .sidebar');
      }).slice(0,4).map(e=>`${e.tagName.toLowerCase()}.${String(e.className).replaceAll(' ','.')}`);
      return {document:root.scrollWidth,viewport:root.clientWidth,offenders};
    });
    assertions++;
    if(measure.document>measure.viewport+2){
      failures.push({name,width,height,...measure});
      if(failures.length<=8)await page.screenshot({path:path.join(directory,`${name}-${width}x${height}-failure.png`),fullPage:true});
    }
    if(name==='portal-project-create'){
      const clipped=await page.locator('.setup-step').evaluateAll(items=>items.some(e=>{
        const r=e.getBoundingClientRect(),p=e.parentElement.getBoundingClientRect();
        return r.right>p.right+1||r.left<p.left-1;
      }));
      assertions++;
      if(clipped)failures.push({name,width,height,problem:'Setup progress is clipped'});
      const fieldWidth=await page.locator('#project-name').evaluate(e=>e.getBoundingClientRect().width);
      assertions++;
      if(width>=360&&fieldWidth<200)failures.push({name,width,height,problem:'Project name field is unnecessarily narrow',fieldWidth});
    }
    if(name==='portal-archive-dialog'||name==='portal-reauth-dialog'){
      const badDialog=await page.locator('dialog').evaluate(e=>{
        const r=e.getBoundingClientRect(),s=getComputedStyle(e);
        return r.width>innerWidth+1||r.height>innerHeight+1||
          (e.scrollHeight>e.clientHeight+1&&!['auto','scroll'].includes(s.overflowY));
      });
      assertions++;
      if(badDialog)failures.push({name,width,height,problem:'Dialog does not fit or scroll'});
    }
    if(name==='portal-overview'&&width===320&&height===568){
      const menu=page.getByRole('button',{name:'Open navigation'});
      await menu.click();
      const nav=page.getByRole('dialog',{name:'Workspace menu'});
      await nav.waitFor();
      for(const destination of ['Projects','Overview','Tasks & Trends','Attempts','Difficulty','Struggle Insights','Recommendations','Integration','Settings'])
        assert(await nav.getByRole('button',{name:destination,exact:true}).isVisible(),`Mobile navigation missing ${destination}`);
      const last=nav.getByRole('button',{name:'Settings',exact:true});
      await last.scrollIntoViewIfNeeded();
      const visible=await last.evaluate(e=>{const r=e.getBoundingClientRect(),p=e.closest('aside').getBoundingClientRect();return r.top>=p.top-1&&r.bottom<=p.bottom+1});
      assert(visible,'Last mobile navigation destination cannot be scrolled into view');
      await last.focus();
      await page.screenshot({path:path.join(directory,'portal-mobile-navigation-320x568.png'),fullPage:true});
      await page.keyboard.press('Escape');
      await nav.waitFor({state:'hidden'});
      assertions++;
    }
    if([[320,568],[768,1024],[1440,900]].some(([w,h])=>w===width&&h===height))
      await page.screenshot({path:path.join(directory,`${name}-${width}x${height}.png`),fullPage:true});
  }
  states.push(name);
  if(original)await page.setViewportSize(original);
}

export async function finishViewportAudit(){
  console.log('RESPONSIVE_AUDIT',JSON.stringify({states,viewports,assertions,failures}));
  assert.deepEqual(failures,[],'Document-level responsive overflow');
}
