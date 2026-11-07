import {Random,PROFILE_NAMES,deriveSeed,parameters,ABANDON_PROBABILITY} from './personas.ts';
import type {Parameters,Profile} from './personas.ts';
export type Family='profile'|'appointment';
export type TaskPlan={plan_id:string;family:Family;seed:number;profile:Profile;condition:0|1;condition_name:'routine'|'review_pressure';outcome:'completed'|'abandoned'|'timeout';parameters:Parameters};
export type ParticipantPlan={index:number;simulated_participant_key:string;seed:number;profile:Profile;viewport:{width:number;height:number};tasks:Record<Family,TaskPlan>};
export function makePlans(seed:number,attempts:number):ParticipantPlan[]{
  if(!Number.isInteger(attempts)||attempts<2||attempts%2)throw new Error('Attempts must be positive/even: two tasks per participant');
  const count=attempts/2,r=new Random(seed);
  const profiles=r.shuffle(Array.from({length:count},(_,i)=>PROFILE_NAMES[i%6]));
  const out:ParticipantPlan[]=[];
  for(let block=0;block<Math.ceil(count/4);block++){
    // Before execution: orthogonal to the fresh DB's four-block UI assignment.
    const orientation:number[]=[];
    const a=r.shuffle([0,1]);orientation[0]=a[0];orientation[3]=a[1];
    const b=r.shuffle([0,1]);orientation[1]=b[0];orientation[2]=b[1];
    for(let k=0;k<4&&out.length<count;k++){
      const index=out.length,profile=profiles[index],personSeed=deriveSeed(seed,index),pr=new Random(personSeed);
      const tasks={} as Record<Family,TaskPlan>;
      for(const [j,family] of (['profile','appointment'] as Family[]).entries()){
        const taskSeed=deriveSeed(personSeed,j),condition=(family==='profile'?orientation[k]:1-orientation[k]) as 0|1;
        tasks[family]={plan_id:`seed-${seed}-person-${index+1}-${family}`,family,seed:taskSeed,profile,condition,condition_name:condition?'review_pressure':'routine',
          outcome:pr.chance(ABANDON_PROBABILITY[profile])?'abandoned':'completed',parameters:parameters(profile,taskSeed,condition)};
      }
      out.push({index,seed:personSeed,simulated_participant_key:`seed-${seed}-person-${index+1}`,profile,viewport:{width:pr.pick([1100,1280,1366,1440]),height:pr.pick([800,900,1000])},tasks});
    }
  }
  // Rare actual-clock timeouts are preassigned independently of condition/features.
  const all=out.flatMap(p=>[p.tasks.profile,p.tasks.appointment]);
  for(const task of r.shuffle(all).slice(0,Math.max(1,Math.round(attempts*.02))))task.outcome='timeout';
  return out;
}
