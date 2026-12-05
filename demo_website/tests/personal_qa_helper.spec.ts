import {test,expect,Page} from 'playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {PROFILE_SAMPLE,APPOINTMENT_SAMPLE} from '../frontend/src/validation';

const field=(p:Page,key:string)=>p.locator(`[data-fm-key="${key}"]`);
const root=process.env.FRICTIONMAP_TEST_OUTPUT!;
const python=process.env.FRICTIONMAP_PYTHON!;
function command(args:string[],success=true){
  const r=spawnSync(python,['-B',...args],{encoding:'utf8'});
  if(success)expect(r.status,r.stdout+r.stderr).toBe(0);else expect(r.status,r.stdout+r.stderr).not.toBe(0);
  return r.stdout+r.stderr;
}
function exportSnapshot(name:string){
  const out=path.join(root,name);
  command(['-m','backend.exporting','--db',process.env.FRICTIONMAP_TEST_DB!,'--output',out]);
  command(['-m','tests.validate_exports','--root',out]);
}
async function enroll(p:Page){
  await p.goto('/?mode=qa');await p.getByRole('checkbox').check();
  await p.getByRole('button',{name:'Start Experiment'}).click();
  await expect(p.locator('.app')).toHaveAttribute('data-screen','instructions');
}
async function complete(p:Page,family:string){
  await p.getByRole('button',{name:'Start Task',exact:true}).click();
  if(family==='profile'){
    await field(p,'profile.name').fill(PROFILE_SAMPLE.name);await field(p,'profile.email').fill(PROFILE_SAMPLE.email);
    await field(p,'profile.phone').fill(PROFILE_SAMPLE.phone);await field(p,'profile.country').selectOption(PROFILE_SAMPLE.country);
    await field(p,'profile.dob').fill(PROFILE_SAMPLE.dob);await field(p,'profile.submit').click();
  }else{
    await field(p,'appointment.service').selectOption(APPOINTMENT_SAMPLE.service);await field(p,'appointment.next').click();
    await field(p,'appointment.date').fill(APPOINTMENT_SAMPLE.date);await field(p,'appointment.slot').selectOption(APPOINTMENT_SAMPLE.slot);
    await field(p,'appointment.next').click();await field(p,'appointment.confirm').click();
  }
  await expect(p.locator('.app')).toHaveAttribute('data-screen','survey');
}

test('personal QA verifier checks two separate software fixtures and all export snapshots',async({browser},info)=>{
  test.setTimeout(180000);
  fs.copyFileSync('tests/verify_personal_qa.py',path.join(root,'verify_personal_qa.py'));
  fs.writeFileSync(path.join(root,'run_id.txt'),process.env.FRICTIONMAP_TEST_RUN!);
  const helper=path.join(root,'verify_personal_qa.py');
  const contextA=await browser.newContext();const a=await contextA.newPage();await enroll(a);
  expect(command([helper,'a'],false)).toContain('Missing export directory');
  expect(fs.existsSync(path.join(root,'baseline_a.json'))).toBe(false);
  for(let i=0;i<2;i++){
    await complete(a,(await a.locator('.app').getAttribute('data-family'))!);
    if(i===0){await a.getByRole('radio').nth(3).check();await a.getByRole('button',{name:/Save rating/}).click();}
    else await a.getByRole('button',{name:'Skip rating'}).click();
    await expect(a.locator('.app')).toHaveAttribute('data-screen',i===0?'instructions':'complete');
  }
  exportSnapshot('export_a');expect(command([helper,'a'])).toContain('RESULT PASS a');
  const contextB=await browser.newContext();const b=await contextB.newPage();await enroll(b);
  await b.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await b.locator('.app').getAttribute('data-family');
  await field(b,`${family}.${family==='profile'?'name':'service'}`).focus();
  // Allow the real tracker batch to persist before taking the snapshot.
  await expect.poll(()=>{
    const r=spawnSync(python,['-B',helper,'b'],{encoding:'utf8'});return r.status;
  },{timeout:10000}).toBe(0);
  exportSnapshot('export_before');expect(command([helper,'before'])).toContain('RESULT PASS before');
  await b.getByRole('button',{name:'Stop and withdraw this QA session'}).click();
  await expect(b.getByText(/marked withdrawn and excluded/)).toBeVisible();
  expect(command([helper,'replay'])).toContain('HTTP 409 Session withdrawn');
  exportSnapshot('export_after');expect(command([helper,'final'])).toContain('RESULT PASS final');
  await b.screenshot({path:info.outputPath('withdrawn.png')});
  await contextA.close();await contextB.close();
});
