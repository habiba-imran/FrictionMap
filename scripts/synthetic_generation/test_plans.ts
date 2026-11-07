import assert from 'node:assert/strict';
import {makePlans} from './plans.ts';
import {PROFILE_NAMES} from './personas.ts';
const a=makePlans(20261107,50),b=makePlans(20261107,50),c=makePlans(20261219,500);
assert.deepEqual(a,b);assert.notDeepEqual(a,makePlans(20261108,50));
for(const [plans,count] of [[a,50],[c,500]] as const){
  assert.equal(plans.length*2,count);
  assert.equal(new Set(plans.map(p=>p.seed)).size,plans.length);
  assert.deepEqual(new Set(plans.map(p=>p.profile)),new Set(PROFILE_NAMES));
  assert.equal(plans.flatMap(p=>Object.values(p.tasks)).filter(t=>t.condition===1).length,count/2);
  for(const person of plans){
    assert.notEqual(person.tasks.profile.condition,person.tasks.appointment.condition);
    for(const task of Object.values(person.tasks)){
      assert.ok(task.parameters.error_cycles>=0&&task.parameters.error_cycles<=3);
      assert.ok(task.parameters.typing_median_ms>=35&&task.parameters.typing_median_ms<=220);
      assert.ok(!('difficulty_binary' in task)&&!('difficulty_rating_1_5' in task));
    }
  }
}
const tasks=c.flatMap(p=>Object.values(p.tasks));
assert.deepEqual(new Set(tasks.map(t=>t.outcome)),new Set(['completed','abandoned','timeout']));
assert.equal(new Set(tasks.map(t=>t.seed)).size,500);
for(const profile of PROFILE_NAMES){
  const own=tasks.filter(t=>t.profile===profile);
  assert.ok(own.some(t=>t.parameters.error_cycles===0),profile+' must sometimes avoid errors');
  assert.ok(own.some(t=>t.parameters.error_cycles>0),profile+' must sometimes make errors');
  assert.ok(own.some(t=>t.condition===0)&&own.some(t=>t.condition===1));
}
for(const condition of [0,1]){
  const own=tasks.filter(t=>t.condition===condition);
  assert.ok(own.some(t=>t.parameters.error_cycles===0)&&own.some(t=>t.parameters.error_cycles>=2));
}
// Verify the preassignment is orthogonal to the unchanged four-block UI variant rule.
const cells=new Map<string,number>();
for(const p of c)for(const t of Object.values(p.tasks)){
  const variant=t.family==='profile'?([0,3].includes(p.index%4)?'A':'B'):([0,3].includes(p.index%4)?'B':'A');
  const key=[t.family,variant,t.condition].join('|');cells.set(key,(cells.get(key)||0)+1);
}
assert.equal(cells.size,8);assert.ok(Math.max(...cells.values())-Math.min(...cells.values())<=2);
console.log('PASS: deterministic plans; 50/500 attempts; distinct seeds; six overlapping policies; both conditions across profiles/tasks/variants; complete/abandon/timeout; bounded parameters; no human labels');
