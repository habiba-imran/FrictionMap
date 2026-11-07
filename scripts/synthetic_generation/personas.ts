/** Simulation policies, not demographic or psychological measurements. */
export const PROFILE_NAMES=['experienced','average','careful','impatient','confused','recovering'] as const;
export type Profile=typeof PROFILE_NAMES[number];
export class Random {
  state:number;
  constructor(seed:number){this.state=seed>>>0;}
  next(){let t=this.state+=0x6D2B79F5;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;}
  int(a:number,b:number){return a+Math.floor(this.next()*(b-a+1));}
  chance(p:number){return this.next()<p;}
  pick<T>(items:readonly T[]):T{return items[this.int(0,items.length-1)];}
  shuffle<T>(items:readonly T[]):T[]{const out=[...items];for(let i=out.length-1;i>0;i--){const j=this.int(0,i);[out[i],out[j]]=[out[j],out[i]];}return out;}
  boundedLogNormal(median:number,sigma:number,min:number,max:number){const z=Math.sqrt(-2*Math.log(Math.max(this.next(),1e-12)))*Math.cos(2*Math.PI*this.next());return Math.round(Math.max(min,Math.min(max,median*Math.exp(sigma*z))));}
}
export function deriveSeed(seed:number,index:number){let x=(seed^Math.imul(index+1,0x9e3779b9))>>>0;x=Math.imul(x^(x>>>16),0x85ebca6b);x=Math.imul(x^(x>>>13),0xc2b2ae35);return (x^(x>>>16))>>>0;}
const PRIOR:Record<Profile,{typing:number;pause:number;reading:number;mistake:number;revisit:number;back:number;abandon:number}>={
  experienced:{typing:80,pause:280,reading:1800,mistake:.20,revisit:.25,back:.15,abandon:.025},
  average:{typing:105,pause:420,reading:2600,mistake:.38,revisit:.40,back:.30,abandon:.045},
  careful:{typing:135,pause:650,reading:4500,mistake:.22,revisit:.45,back:.25,abandon:.025},
  impatient:{typing:80,pause:230,reading:1500,mistake:.38,revisit:.35,back:.20,abandon:.13},
  confused:{typing:115,pause:560,reading:3200,mistake:.60,revisit:.65,back:.50,abandon:.075},
  recovering:{typing:100,pause:410,reading:2500,mistake:.55,revisit:.50,back:.35,abandon:.04},
};
export type Parameters={typing_median_ms:number;field_pause_median_ms:number;reading_ms:number;instruction_ms:number;click_gap_median_ms:number;
  error_cycles:number;unchanged_retry_count:number;revisit_pairs:number;backtrack_count:number;help_clicks:number;rapid_help:boolean;scroll_passes:number;
  thinking_pauses_ms:number[];typo_probability:number;abandon_after:number;keyboard_submit:boolean;initial_field_order:string[]};
export function parameters(profile:Profile,seed:number,condition:0|1):Parameters{
  const r=new Random(seed),p=PRIOR[profile];
  // Wide attempt-level noise intentionally overlaps every policy's speed/error ranges.
  const pace=r.boundedLogNormal(100,.47,50,190)/100;
  const mistakePropensity=Math.min(.90,.50*p.mistake+.50*r.next()+(condition? .08:0));
  let errors=r.chance(mistakePropensity)?1:0;
  if(errors&&r.chance(.27))errors++;
  if(errors&&r.chance(.12))errors++;
  const revisits=r.chance(.5*p.revisit+.35*r.next()+(condition?.08:0))?r.int(1,4):0;
  const pauses=r.chance(profile==='careful'?.30:.16)?[r.boundedLogNormal(5200,.55,1600,11000)]:[];
  return {
    typing_median_ms:r.boundedLogNormal(p.typing*pace,.32,35,220),field_pause_median_ms:r.boundedLogNormal(p.pause*pace,.42,120,1100),
    reading_ms:r.boundedLogNormal(p.reading*pace,.60,500,10500),instruction_ms:r.boundedLogNormal(600,.65,150,2000),
    click_gap_median_ms:r.boundedLogNormal(220*pace,.45,70,650),error_cycles:errors,unchanged_retry_count:errors&&r.chance(.28)?r.int(1,2):0,
    revisit_pairs:revisits,backtrack_count:r.chance(.5*p.back+.28*r.next()+(condition?.06:0))?r.int(1,2):0,
    help_clicks:r.chance(profile==='impatient'?.58:.30)?r.int(1,4):0,rapid_help:r.chance(.48),scroll_passes:r.chance(.58)?r.int(1,3):0,
    thinking_pauses_ms:pauses,typo_probability:.015+.08*r.next(),abandon_after:r.int(1,3),keyboard_submit:r.chance(.40),
    initial_field_order:r.chance(.28)?r.shuffle(['name','email','phone','country','dob']):['name','email','phone','country','dob'],
  };
}
export const ABANDON_PROBABILITY=Object.fromEntries(PROFILE_NAMES.map(p=>[p,PRIOR[p].abandon])) as Record<Profile,number>;
