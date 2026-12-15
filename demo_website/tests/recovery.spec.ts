import {test,expect,Page} from 'playwright/test';
import {spawnSync} from 'node:child_process';
import {PROFILE_SAMPLE} from '../frontend/src/validation';

const field=(page:Page,key:string)=>page.locator(`[data-fm-key="${key}"]`);
async function enroll(page:Page){
  await page.goto('/?mode=qa');
  await page.getByRole('checkbox').check();
  await page.getByRole('button',{name:'Start Experiment'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
}

test('another tab cannot interrupt the owner and the real profile capture remains valid',async({page,context,request},info)=>{
  await enroll(page);
  const session=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  expect(await page.locator('.app').getAttribute('data-family')).toBe('profile');
  const attempt=await page.locator('.app').getAttribute('data-attempt-id');
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await field(page,'profile.name').fill(PROFILE_SAMPLE.name);
  await expect.poll(async()=> (await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('running');
  const other=await context.newPage();
  await other.goto('/?mode=qa');
  await expect(other.getByRole('heading',{name:'Task active in another tab'})).toBeVisible();
  expect((await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('running');
  await field(page,'profile.email').fill(PROFILE_SAMPLE.email);
  await field(page,'profile.phone').fill(PROFILE_SAMPLE.phone);
  await field(page,'profile.country').selectOption(PROFILE_SAMPLE.country);
  await field(page,'profile.dob').fill(PROFILE_SAMPLE.dob);
  await field(page,'profile.submit').click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  expect((await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('completed');
  const python=process.env.FRICTIONMAP_PYTHON!;
  const verify=`import sys\nfrom backend.store import Store\nfrom backend.features import extract_features\ns=Store(sys.argv[1],read_only=True)\n_,aa,ee,_=s.snapshot()\na=next(a for a in aa if a['task_attempt_id']==sys.argv[2])\nr=extract_features(a,[e for e in ee if e['task_attempt_id']==sys.argv[2]])\nassert r['capture_valid'] and all(r[k] is not None for k in ('duration_ms','click_count','keypress_count')), r\nprint('capture_valid; predictors present')`;
  const result=spawnSync(python,['-B','-c',verify,process.env.FRICTIONMAP_TEST_DB!,attempt!],{encoding:'utf8'});
  expect(result.status,result.stdout+result.stderr).toBe(0);
  await page.screenshot({path:info.outputPath('owner-survey.png')});
});

test('reload honestly interrupts the capture and permits continuation',async({page,request})=>{
  await enroll(page);
  const session=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await page.locator('.app').getAttribute('data-family');
  await field(page,`${family}.${family==='profile'?'name':'service'}`).focus();
  await expect.poll(async()=> (await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('running');
  await page.reload();
  await expect.poll(async()=> (await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('incomplete');
  if(await page.getByRole('button',{name:'Check again'}).isVisible())await page.getByRole('button',{name:'Check again'}).click();
  await expect(page.getByText(/Capture interrupted/)).toBeVisible();
  await page.getByRole('button',{name:'Skip rating'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','instructions');
});

test('lost page-exit request eventually releases an abandoned owner without inventing events',async({page,context,request})=>{
  test.setTimeout(60000);
  // Simulate a crash that cannot dispatch pagehide, instead of relying on
  // Playwright interception of a closing page's keepalive request.
  await page.addInitScript(()=>{
    const original=window.addEventListener;
    window.addEventListener=function(type:string,listener:any,options?:any){
      if(type!=='pagehide')original.call(window,type,listener,options);
    } as typeof window.addEventListener;
  });
  await enroll(page);
  const session=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  const family=await page.locator('.app').getAttribute('data-family');
  await field(page,`${family}.${family==='profile'?'name':'service'}`).focus();
  await expect.poll(async()=> (await (await request.get(`/api/sessions/${session}`)).json()).assignments[0].terminal_status).toBe('running');
  await page.close();
  const recovered=await context.newPage();await recovered.goto('/?mode=qa');
  await expect(recovered.getByRole('heading',{name:'Task active in another tab'})).toBeVisible();
  await expect.poll(async()=>{
    const response=recovered.waitForResponse(r=>r.url().includes('/recover')&&r.request().method()==='POST');
    await recovered.getByRole('button',{name:'Check again'}).click();
    return (await (await response).json()).recovery_state;
  },{timeout:45000,intervals:[3000]}).toBe('ready');
  await expect(recovered.locator('.app')).toHaveAttribute('data-screen','survey');
  await expect(recovered.getByText(/Capture interrupted/)).toBeVisible();
  const data=await (await request.get(`/api/sessions/${session}`)).json();
  expect(data.assignments[0].interruption_reason).toBe('owner_expired');
  expect(data.assignments[0].duration_ms).toBeNull();
});

test('a delayed end retry keeps its lease while the measured task remains stopped',async({page,request})=>{
  test.setTimeout(60000);
  await enroll(page);
  const session=await page.evaluate(()=>localStorage.getItem('frictionmap.session'));
  let first=true;
  await page.route('**/api/attempts/*/end',route=>{
    if(first){first=false;return route.abort('failed');}
    return route.continue();
  });
  await page.getByRole('button',{name:'Start Task',exact:true}).click();
  await page.getByRole('button',{name:'Give up on this task'}).click();
  await expect(page.getByRole('button',{name:'Retry saving'})).toBeVisible();
  await page.waitForTimeout(31000); // Longer than the server's 30-second lease.
  await page.getByRole('button',{name:'Retry saving'}).click();
  await expect(page.locator('.app')).toHaveAttribute('data-screen','survey');
  const data=await (await request.get(`/api/sessions/${session}`)).json();
  expect(data.assignments[0].terminal_status).toBe('abandoned');
  expect(data.assignments[0].duration_ms).toBeLessThan(30000);
});
