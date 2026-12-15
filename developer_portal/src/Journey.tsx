import {useState} from 'react';

const stages = [
  {name:'Start', title:'A task begins', copy:'A visitor starts a task that a developer has explicitly configured.'},
  {name:'Interact', title:'Interactions become signals', copy:'After consent, the browser SDK can capture permitted interaction events without collecting form values.'},
  {name:'Friction', title:'A moment to investigate', copy:'Repeated clicks on one configured element can be a signal of possible friction, not proof of a usability defect.'},
  {name:'Analyze', title:'Evidence in context', copy:'When the required evidence is available, repeated clicks can contribute to R01 and R02 findings.'},
  {name:'Improve', title:'Turn a signal into a question', copy:'Together, compatible R01 and R02 findings can support an REC01 investigation suggestion.'},
];

export function FrictionJourney() {
  const [selected,setSelected]=useState(2);
  return <section className="journey-explorer" aria-labelledby="journey-title">
    <div className="journey-top"><div><span className="eyebrow">THE FRICTION JOURNEY</span><h2 id="journey-title">From interaction to insight.</h2></div><span className="example-label">EDUCATIONAL EXAMPLE</span></div>
    <p className="journey-intro">Explore a conceptual path through one website task.</p>
    <div className="journey-path" role="group" aria-label="Explore the five journey stages">
      <svg className="journey-line" viewBox="0 0 400 60" preserveAspectRatio="none" aria-hidden="true"><path d="M 25 30 H 125 L 200 30 H 300 L 375 30"/></svg>
      {stages.map((stage,i)=><button key={stage.name} type="button" className={'journey-stage '+(selected===i?'is-current ':'')+(i===2?'is-friction':'')} aria-pressed={selected===i} onClick={()=>setSelected(i)}><span className="journey-node">{i===2?'!':String(i+1).padStart(2,'0')}</span><span>{stage.name}</span></button>)}
    </div>
    <div className="journey-detail" aria-live="polite"><span className="journey-index">0{selected+1} / 05</span><div><h3>{stages[selected].title}</h3><p>{stages[selected].copy}</p></div></div>
    <p className="journey-disclaimer">Illustrative only. This is not live analytics or an installed SDK.</p>
  </section>;
}
