import {test,expect,Page} from 'playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {PROFILE_SAMPLE,APPOINTMENT_SAMPLE,validateProfile,validateAppointment} from '../frontend/src/validation';
type Scenario='smooth'|'validation'|'repeated'|'slow'|'backtracking';
const field=(page:Page,key:string)=>page.locator(`[data-fm-key="${key}"]`);
let exportNumber=0;
let lastExportPath='';
function localExport(){
  const python=process.env.FRICTIONMAP_PYTHON||(process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
  lastExportPath=path.join(process.env.FRICTIONMAP_TEST_OUTPUT||'test-results',`e2e-export-${process.pid}-${Date.now()}-${exportNumber++}`);
  const output=spawnSync(python,['-B','-m','backend.exporting','--db',process.env.FRICTIONMAP_TEST_DB!,'--output',lastExportPath],{encoding:'utf8'});
  expect(output.status,output.stdout+output.stderr).toBe(0);
  return JSON.parse(output.stdout);
}
async function enroll(page:Page,scenario:string){
  await page.goto(`/?mode=synthetic&scenario=${scenario}`);
  await expect(page.getByRole('button',{name:'Start Experiment'})).toBeDisabled();
  await page.getByRole('checkbox').check();
  await page.getByRole('button',{name:'Start Experiment'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
}
async function fillProfile(page:Page){
  await field(page,'profile.name').fill('');
  await field(page,'profile.name').pressSequentially(PROFILE_SAMPLE.name,{delay:4});
  await field(page,'profile.email').fill(PROFILE_SAMPLE.email);
  await field(page,'profile.phone').fill(PROFILE_SAMPLE.phone);
  await field(page,'profile.country').selectOption(PROFILE_SAMPLE.country);
  await field(page,'profile.dob').fill(PROFILE_SAMPLE.dob);
}
async function profile(page:Page,scenario:Scenario){
  if(scenario==='repeated'){
    for(let i=0;i<3;i++)await field(page,'profile.help').click({delay:30});
    await field(page,'profile.name').focus();await field(page,'profile.email').focus();await field(page,'profile.name').focus();
    await field(page,'profile.submit').click();
    await expect(page.getByRole('alert')).toBeVisible();
  }
  if(scenario==='validation'){
    await field(page,'profile.name').fill('Single');await field(page,'profile.email').fill('invalid');
    await field(page,'profile.phone').fill('123');await field(page,'profile.country').selectOption('Pakistan');await field(page,'profile.dob').fill('not-a-date');
    await field(page,'profile.submit').click();
    await expect(page.getByRole('alert')).toBeVisible();
  }
  if(scenario==='slow'){
    await field(page,'profile.name').focus();await page.waitForTimeout(5350);
  }
  await fillProfile(page);
  // Enter and mouse follow the exact same form submit handler.
  if(scenario==='smooth')await field(page,'profile.dob').press('Enter');else await field(page,'profile.submit').click();
}
async function appointment(page:Page,scenario:Scenario){
  if(scenario==='validation'){await field(page,'appointment.next').click();await expect(page.getByRole('alert')).toBeVisible();}
  await field(page,'appointment.service').selectOption(APPOINTMENT_SAMPLE.service);
  await field(page,'appointment.next').click();
  if(scenario==='backtracking'){
    await field(page,'appointment.back').click();await field(page,'appointment.service').selectOption('follow-up');
    await field(page,'appointment.service').selectOption(APPOINTMENT_SAMPLE.service);await field(page,'appointment.next').click();
  }
  if(scenario==='validation'){await field(page,'appointment.next').click();await expect(page.getByRole('alert')).toBeVisible();}
  if(scenario==='slow'){await field(page,'appointment.date').focus();await page.waitForTimeout(5350);}
  await field(page,'appointment.date').fill(APPOINTMENT_SAMPLE.date);await field(page,'appointment.slot').selectOption(APPOINTMENT_SAMPLE.slot);
  await field(page,'appointment.next').click();
  if(scenario==='backtracking'){
    await field(page,'appointment.back').click();await field(page,'appointment.slot').selectOption('11:00');
    await field(page,'appointment.slot').selectOption(APPOINTMENT_SAMPLE.slot);await field(page,'appointment.next').click();
  }
  await field(page,'appointment.confirm').click();
}

test('validation functions accept the same fictional task details and reject malformed inputs',()=>{
  expect(validateProfile(PROFILE_SAMPLE)).toEqual({});
  expect(Object.keys(validateProfile({...PROFILE_SAMPLE,email:'invalid',phone:'123'}))).toEqual(['email','phone']);
  expect(validateAppointment(APPOINTMENT_SAMPLE,3)).toEqual({});
  expect(validateAppointment({...APPOINTMENT_SAMPLE,date:'2027-02-13'},3).date).toBe('date_unavailable');
});

for(const scenario of ['smooth','validation','repeated','slow','backtracking'] as Scenario[]){
  test(`synthetic ${scenario}: both task families, independent missing ratings, reconciled exports`,async({page,request})=>{
    const failures:string[]=[];page.on('pageerror',error=>failures.push(error.message));
    await enroll(page,scenario);
    const sessionId=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
    const attempts:string[]=[];
    for(let task=0;task<2;task++){
      const root=page.locator('.app');
      const family=await root.getAttribute('data-family');const id=(await root.getAttribute('data-attempt-id'))!;attempts.push(id);
      await page.getByRole('button',{name:'Start Task',exact:true}).click();
      await expect(page.getByText('Ready when you are',{exact:true})).toBeVisible();
      // Opening and reading instructions has not started this attempt.
      const before=await (await request.get(`/api/sessions/${sessionId}`)).json();
      expect(before.assignments.find((a:any)=>a.task_attempt_id===id).terminal_status).toBe('not_started');
      if(family==='profile')await profile(page,scenario);else await appointment(page,scenario);
      await expect(root).toHaveAttribute('data-screen','survey');
      await expect(page.getByRole('radio').first()).toBeDisabled();
      localExport();
      const eventsBefore=fs.readFileSync(path.join(lastExportPath,'synthetic/events.csv'),'utf8');
      await page.getByRole('button',{name:'Continue without a rating'}).click();
      localExport();
      const eventsAfter=fs.readFileSync(path.join(lastExportPath,'synthetic/events.csv'),'utf8');
      expect(eventsAfter).toBe(eventsBefore); // Survey actions generated no task events.
      await expect(root).toHaveAttribute('data-screen',task===0?'instructions':'complete');
    }
    await expect(page.locator('.app')).toHaveAttribute('data-screen','complete');
    expect(failures).toEqual([]);
    expect((await request.post('/api/export')).status()).toBe(404);
    const report=localExport();
    expect(report.integrity_passed).toBe(true);expect(report.human_labeled_training_rows).toBe(0);
    const records=fs.readFileSync(path.join(lastExportPath,'synthetic/events.csv'),'utf8');
    for(const secret of Object.values(PROFILE_SAMPLE))expect(records).not.toContain(secret);
    // Ask a Python verifier to compare this participant's exported row to its actual event stream.
    const python=process.env.FRICTIONMAP_PYTHON||(process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
    const result=spawnSync(python,['tests/verify_browser_export.py',scenario,...attempts],{encoding:'utf8',env:{...process.env,FRICTIONMAP_BROWSER_EXPORT:lastExportPath}});
    expect(result.status,result.stdout+result.stderr).toBe(0);
    if(scenario==='smooth'){
      await page.screenshot({path:path.join(process.env.FRICTIONMAP_TEST_OUTPUT||'test-results','completion-desktop.png'),fullPage:true});
    }
  });
}

test('synthetic abandonment and unexpected reload remain distinct, with no invented ratings',async({page,request})=>{
  await enroll(page,'lifecycle');
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await page.getByRole('button',{name:'Give up on this task'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  await expect(page.getByText(/Task abandoned/)).toBeVisible();
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await page.locator('.app').getAttribute('data-family');
  await field(page,`${family}.${family==='profile'?'name':'service'}`).focus();
  await page.waitForTimeout(1000); // Allow start and initial event batch acknowledgment.
  await page.reload();
  if(await page.getByRole('button',{name:'Check again'}).isVisible()){
    await expect.poll(async()=> (await (await request.get(`/api/sessions/${await page.evaluate(()=>localStorage.getItem('frictionmap.session'))}`)).json()).assignments[1].terminal_status).toBe('incomplete');
    await page.getByRole('button',{name:'Check again'}).click();
  }
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  await expect(page.getByText(/Capture interrupted/)).toBeVisible();
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','complete');
  expect((await request.get('/api/export.zip')).status()).toBe(404);
  const r=localExport();expect(r.integrity_passed).toBe(true);
});

test('mobile consent page remains readable with keyboard focus and reduced motion',async({page})=>{
  await page.setViewportSize({width:390,height:844});await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/?mode=synthetic&scenario=smooth');
  await expect(page.getByRole('heading',{name:/Small tasks/})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:path.join(process.env.FRICTIONMAP_TEST_OUTPUT||'test-results','introduction-mobile.png'),fullPage:true});
});

test('real browser time limit produces timeout, then an independent missing survey',async({page})=>{
  await enroll(page,'lifecycle');
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await page.locator('.app').getAttribute('data-family');
  await field(page,`${family}.${family==='profile'?'name':'service'}`).focus();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey',{timeout:25000});
  await expect(page.getByText(/Task timeout/)).toBeVisible();
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await page.getByRole('button',{name:'Give up on this task'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','complete');
});

test('lost batch acknowledgment retries the same real events without duplication',async({page,request})=>{
  await enroll(page,'lifecycle');
  let loseOnce=true;
  await page.route('**/api/attempts/*/events',async route=>{
    const response=await route.fetch();
    if(loseOnce){loseOnce=false;await route.abort('failed');}else await route.fulfill({response});
  });
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await page.getByRole('button',{name:'Give up on this task'}).click();
  await expect(page.getByRole('button',{name:'Retry saving'})).toBeVisible();
  await page.getByRole('button',{name:'Retry saving'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await page.getByRole('button',{name:'Give up on this task'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  await page.getByRole('button',{name:'Continue without a rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','complete');
  const report=localExport();
  expect(report.integrity_passed).toBe(true);
});

test('QA only: both tasks and seven-point ratings use isolated local export',async({page,request})=>{
  await page.goto('/?mode=qa');
  await expect(page.getByText(/SOFTWARE QA ONLY/)).toBeVisible();
  await page.getByRole('checkbox').check();
  await page.getByRole('button',{name:'Start Experiment'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
  const sessionId=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  for(let task=0;task<2;task++){
    const family=await page.locator('.app').getAttribute('data-family');
    await page.getByRole('button',{name:'Start Task',exact:true}).click();
    if(family==='profile')await profile(page,'smooth');else await appointment(page,'smooth');
    await expect(page.getByRole('radio')).toHaveCount(7);
    await page.getByRole('radio').nth(task===0?3:6).check();
    await page.getByRole('button',{name:/Save rating/}).click();
    await expect(page.locator('.app')).toHaveAttribute('data-screen',task===0?'instructions':'complete');
  }
  await expect(page.locator('.app')).toHaveAttribute('data-screen','complete');
  await expect(page.getByRole('link',{name:/export/i})).toHaveCount(0);
  expect((await request.get('/api/export.zip')).status()).toBe(404);
  const report=localExport(); expect(report.integrity_passed).toBe(true);
  const data=fs.readFileSync(path.join(lastExportPath,'human/ratings.csv'),'utf8');
  expect(data).toContain('difficulty_rating_1_7');expect(data).toContain('eyenalyzer-style-1-7-v1');
  expect(data.split('\n').filter(line=>line.includes(sessionId!))).toHaveLength(2);
  expect(report.human_labeled_training_rows).toBe(0);
});

test('QA consent refusal and mid-task withdrawal remain isolated',async({page,request})=>{
  const before=localExport().rows.human.attempts;
  await page.goto('/?mode=qa');
  await page.getByRole('button',{name:'Decline'}).click();
  await expect(page.getByText('No study session or task was created.')).toBeVisible();
  expect(localExport().rows.human.attempts).toBe(before);
  await page.goto('/?mode=qa');
  await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Start Experiment'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
  const sessionId=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await page.locator('.app').getAttribute('data-family');
  await field(page,`${family}.${family==='profile'?'name':'service'}`).focus();
  await page.getByRole('button',{name:'Stop and withdraw this QA session'}).click();
  await expect(page.getByText(/marked withdrawn and excluded/)).toBeVisible();
  const session=await(await request.get(`/api/sessions/${sessionId}`)).json();
  expect(session.withdrawn_at).toBeTruthy();
  expect(localExport().rows.human.attempts).toBe(before);
  await page.evaluate(id=>localStorage.setItem('frictionmap.session',id!),sessionId);
  await page.reload();
  await expect(page.getByText(/marked withdrawn and excluded/)).toBeVisible();
});
