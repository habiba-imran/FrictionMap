/** Browser actions only. Never emits SDK events, sets clocks or fabricates features. */
import type {Page} from '../../demo_website/node_modules/playwright/types/test.d.ts';
import {Random} from './personas.ts';
import type {TaskPlan} from './plans.ts';
export type Audit=(entry:Record<string,unknown>)=>void;
const DATA={name:'Avery Example',email:'avery@example.test',phone:'03001234567',country:'Pakistan',dob:'2000-05-17'};
const INVALID={name:'Avery',email:'avery-example.test',phone:'0312',dob:'2000-99-99'};
const el=(page:Page,key:string)=>page.locator(`[data-fm-key="${key}"]`);
export class Behavior {
  page:Page;plan:TaskPlan;r:Random;audit:Audit;
  constructor(page:Page,plan:TaskPlan,audit:Audit){this.page=page;this.plan=plan;this.r=new Random(plan.seed^0xa517);this.audit=audit;}
  async wait(ms:number,kind='pause'){this.audit({kind,planned_wait_ms:ms});await this.page.waitForTimeout(ms);}
  async active(){return await this.page.locator('.app').getAttribute('data-screen')==='task';}
  async pause(){await this.wait(this.r.boundedLogNormal(this.plan.parameters.field_pause_median_ms,.60,60,2300),'between_fields');}
  async click(key:string,rapid=false){
    await this.wait(rapid?this.r.boundedLogNormal(110,.40,45,260):this.r.boundedLogNormal(this.plan.parameters.click_gap_median_ms,.60,50,1400),'click_interval');
    this.audit({kind:'click',element_key:key});await el(this.page,key).click({delay:this.r.boundedLogNormal(50,.35,20,120)});
  }
  async text(key:string,value:string,clear=false){
    const target=el(this.page,key);await this.click(key);
    if(clear){await target.press('ControlOrMeta+A');await target.press('Backspace');}
    let i=0;
    while(i<value.length){
      const n=this.r.int(1,4),chunk=value.slice(i,i+n),delay=this.r.boundedLogNormal(this.plan.parameters.typing_median_ms,.45,25,340);
      this.audit({kind:'type_chunk',element_key:key,character_count:chunk.length,key_interval_ms:delay});
      await target.pressSequentially(chunk,{delay});i+=chunk.length;
      if(this.r.chance(.06))await this.wait(this.r.boundedLogNormal(260,.65,80,900),'typing_pause');
    }
    if(this.r.chance(this.plan.parameters.typo_probability)){
      await target.pressSequentially('x',{delay:this.r.int(40,180)});await this.wait(this.r.int(100,500),'noticed_typo');await target.press('Backspace');
      this.audit({kind:'self_corrected_typo',element_key:key});
    }
    await this.pause();
  }
  async select(key:string,value:string){
    await this.click(key);await el(this.page,key).press('Escape');
    await el(this.page,key).selectOption(value);this.audit({kind:'select',element_key:key,fixture_choice:'approved_fictional_option'});await this.pause();
  }
  async date(value:string){
    await this.click('appointment.date');await el(this.page,'appointment.date').fill(value);await el(this.page,'appointment.date').press('Tab');await this.pause();
  }
  async fieldRevisits(keys:string[]){
    for(let i=0;i<this.plan.parameters.revisit_pairs;i++){
      const [a,b]=this.r.shuffle(keys).slice(0,2);
      await this.click(a);await el(this.page,a).press('Escape');await this.pause();
      await this.click(b);await el(this.page,b).press('Escape');await this.pause();await this.click(a);await el(this.page,a).press('Escape');
    }
  }
  async scroll(){
    for(let i=0;i<this.plan.parameters.scroll_passes;i++){
      await this.page.locator('.task-scroll').hover();const delta=this.r.int(100,420)*(i%2?-1:1);
      this.audit({kind:'wheel',delta_pixels:delta});await this.page.mouse.wheel(0,delta);await this.wait(this.r.boundedLogNormal(380,.55,140,1000),'scroll_reading');
    }
  }
  async help(){for(let i=0;i<this.plan.parameters.help_clicks;i++)await this.click(this.plan.family+'.help',this.plan.parameters.rapid_help);}
  async submit(key:string,keyboard=false){
    if(keyboard){this.audit({kind:'keyboard_submit',element_key:key});await el(this.page,key).focus();await el(this.page,key).press('Enter');}
    else await this.click(key);
  }
  async begin(){
    await this.wait(this.plan.parameters.instruction_ms,'outside_task_instruction_reading');
    await this.page.getByRole('button',{name:'Start Task',exact:true}).click();
    await this.page.locator('.task-scroll').waitFor({state:'visible'});
    await this.click(this.plan.family==='profile'?'profile.name':'appointment.service');
    if(this.plan.family==='appointment')await el(this.page,'appointment.service').press('Escape');
    await this.wait(this.plan.parameters.reading_ms,'in_task_reading');
  }
  async run(timeoutMs:number){
    await this.begin();
    if(this.plan.outcome==='timeout'){
      if(this.plan.family==='profile')await this.text('profile.name',DATA.name);
      else await this.select('appointment.service','consultation');
      this.audit({kind:'wait_for_actual_timeout',configured_timeout_ms:timeoutMs});
      await this.page.locator('.app[data-screen="survey"]').waitFor({timeout:timeoutMs+15000});return;
    }
    await this.help();
    for(const ms of this.plan.parameters.thinking_pauses_ms)await this.wait(ms,'thinking');
    if(this.plan.outcome==='abandoned'&&this.plan.parameters.abandon_after===1){await this.scroll();await this.click('task.give_up');return;}
    if(this.plan.family==='profile')await this.profile();else await this.appointment();
  }
  async profile(){
    const filled=new Set<string>();
    for(const key of this.plan.parameters.initial_field_order){
      if(key==='country')await this.select('profile.country',DATA.country);
      else await this.text('profile.'+key,DATA[key as keyof typeof DATA]);
      filled.add(key);
    }
    await this.fieldRevisits(['profile.name','profile.email','profile.phone','profile.dob']);await this.scroll();
    for(let cycle=0;cycle<this.plan.parameters.error_cycles;cycle++){
      const bad=this.r.shuffle(['name','email','phone','dob']).slice(0,this.r.int(1,2));
      for(const key of bad)await this.text('profile.'+key,INVALID[key as keyof typeof INVALID],true);
      await this.submit('profile.submit',this.plan.parameters.keyboard_submit&&cycle%2===0);
      await this.page.locator('.error-summary').waitFor({state:'visible'});
      if(cycle===0)for(let retry=0;retry<this.plan.parameters.unchanged_retry_count;retry++)await this.submit('profile.submit');
      if(this.plan.outcome==='abandoned'&&this.plan.parameters.abandon_after===2){await this.click('task.give_up');return;}
      for(const key of bad)await this.text('profile.'+key,DATA[key as keyof typeof DATA],true);
    }
    if(this.plan.outcome==='abandoned'){await this.click('task.give_up');return;}
    await this.submit('profile.submit',this.plan.parameters.keyboard_submit);
  }
  async appointment(){
    const errors=this.plan.parameters.error_cycles;
    if(errors>0){
      await this.submit('appointment.next',this.plan.parameters.keyboard_submit);
      await this.page.locator('.error-summary').waitFor({state:'visible'});
      for(let retry=0;retry<this.plan.parameters.unchanged_retry_count;retry++)await this.submit('appointment.next');
      if(this.plan.outcome==='abandoned'&&this.plan.parameters.abandon_after===2){await this.click('task.give_up');return;}
    }
    await this.select('appointment.service','consultation');await this.submit('appointment.next');
    await el(this.page,'appointment.date').waitFor({state:'visible'});
    for(let i=0;i<this.plan.parameters.backtrack_count;i++){
      await this.click('appointment.back');await el(this.page,'appointment.service').waitFor({state:'visible'});
      if(this.r.chance(.55))await this.select('appointment.service','follow-up');
      await this.select('appointment.service','consultation');await this.submit('appointment.next');await el(this.page,'appointment.date').waitFor({state:'visible'});
    }
    if(errors>1){await this.submit('appointment.next');await this.page.locator('.error-summary').waitFor({state:'visible'});}
    await this.date('2027-02-12');await this.select('appointment.slot','10:00');
    await this.fieldRevisits(['appointment.date','appointment.slot']);await this.scroll();
    if(errors>2){await this.date('2027-02-13');await this.submit('appointment.next');await this.page.locator('.error-summary').waitFor({state:'visible'});await this.date('2027-02-12');}
    if(this.plan.outcome==='abandoned'){await this.click('task.give_up');return;}
    await this.submit('appointment.next');await el(this.page,'appointment.confirm').waitFor({state:'visible'});
    if(this.plan.parameters.backtrack_count>0&&this.r.chance(.50)){
      await this.click('appointment.back');await this.select('appointment.slot','11:00');await this.select('appointment.slot','10:00');await this.submit('appointment.next');
    }
    await this.wait(this.r.boundedLogNormal(900,.60,250,3200),'review_confirmation');
    await this.submit('appointment.confirm',this.plan.parameters.keyboard_submit);
  }
}
