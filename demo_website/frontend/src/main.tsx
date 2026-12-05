import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Tracker} from '../../tracker';
import {PROFILE_SAMPLE,APPOINTMENT_SAMPLE,FIELD_LABELS,MESSAGES,validateProfile,validateAppointment} from './validation';
import './style.css';

type Attempt={task_attempt_id:string;task_family:'profile'|'appointment';task_id:string;variant_id:'A'|'B';task_order:number;terminal_status:string;rating_recorded_at:string|null};
type Session={participant_id:string;session_id:string;study_mode:'human'|'synthetic';scenario_id:string|null;withdrawn_at?:string|null;recovery_state?:string;assignments:Attempt[]};
type Outcome='completed'|'abandoned'|'timeout'|'failed';
// A fresh token per page load; the server, not browser storage, enforces ownership.
const tabOwner=crypto.randomUUID();
sessionStorage.setItem('frictionmap.tabOwner',tabOwner);
async function api<T>(path:string,payload?:unknown):Promise<T>{
  const response=await fetch('/api'+path,{method:payload===undefined?'GET':'POST',headers:payload===undefined?{}:{'Content-Type':'application/json','X-FrictionMap-Owner':tabOwner},body:payload===undefined?undefined:JSON.stringify(payload)});
  if(!response.ok){const data=await response.json().catch(()=>null);throw new Error(data?.detail||'The local study service is unavailable. Please retry.');}
  return response.json();
}
const names={profile:'Profile registration',appointment:'Appointment booking'};
const anchors=['Very easy','Easy','Rather easy','Indecisive','Rather difficult','Difficult','Very difficult'];
function Mark(){return <svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true"><path d="M5 25V7h7v10h8V7h7v18h-7v-5h-8v5" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round"/></svg>;}

function App(){
  const [session,setSession]=useState<Session|null>(null),[screen,setScreen]=useState('intro');
  const [consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const registrationId=useRef(crypto.randomUUID());
  const query=new URLSearchParams(location.search);
  const synthetic=query.get('mode')==='synthetic';
  const qa=query.get('mode')==='qa';
  const scenario=query.get('scenario')||'smooth';
  const [timeoutMs,setTimeoutMs]=useState(300000);
  const [qaReady,setQaReady]=useState(false),[withdrawError,setWithdrawError]=useState(''),[withdrawDone,setWithdrawDone]=useState(false);
  function accept(s:Session){
    if(s.withdrawn_at){setSession(s);setWithdrawDone(true);setScreen('withdrawn');localStorage.removeItem('frictionmap.session');return;}
    setSession(s);localStorage.setItem('frictionmap.session',s.session_id);
    if(s.recovery_state==='active_elsewhere'){setScreen('active_elsewhere');return;}
    const next=s.assignments.find(a=>!a.rating_recorded_at);
    setScreen(!next?'complete':next.terminal_status==='not_started'?'instructions':'survey');
  }
  useEffect(()=>{
    void api<{task_timeout_ms:number;qa_enabled:boolean}>('/health').then(c=>{setTimeoutMs(c.task_timeout_ms);setQaReady(c.qa_enabled);}).catch(()=>{});
    const saved=localStorage.getItem('frictionmap.session');
    if(saved&&(qa||synthetic)){setBusy(true);void api<Session>(`/sessions/${saved}/recover`,{}).then(accept).catch(()=>{setError('The previous local session could not be restored. Check the local service and reload.');}).finally(()=>setBusy(false));}
  },[]);
  async function register(){
    setBusy(true);setError('');
    try{accept(await api<Session>('/sessions',{consent,study_mode:synthetic?'synthetic':'human',study_phase:synthetic?null:'qa',scenario_id:synthetic?scenario:null,registration_id:registrationId.current}));}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  const attempt=session?.assignments.find(a=>!a.rating_recorded_at);
  async function refresh(){if(session)accept(await api<Session>(`/sessions/${session.session_id}`));}
  async function checkRecovery(){if(!session)return;setBusy(true);setError('');try{accept(await api<Session>(`/sessions/${session.session_id}/recover`,{}));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function withdraw(){
    if(!session)return;
    setScreen('withdrawn');setWithdrawError('');
    try{await api(`/sessions/${session.session_id}/withdraw`,{});localStorage.removeItem('frictionmap.session');sessionStorage.removeItem('frictionmap.activeAttempt');setWithdrawDone(true);}
    catch{setWithdrawError('Withdrawal could not be saved. Keep this page open and retry.');}
  }
  return <div className="app" data-screen={screen} data-study-mode={session?.study_mode||(synthetic?'synthetic':'human')} data-attempt-id={attempt?.task_attempt_id} data-family={attempt?.task_family} data-variant={attempt?.variant_id}>
    <a className="skip" href="#main">Skip to content</a>
    <header><a className="brand" href="#main"><Mark/><span>FrictionMap<span className="brand-sub">INTERACTION STUDY</span></span></a><span className="local-label"><span/>Local research session</span></header>
    {((session?.study_mode==='synthetic')||(!session&&synthetic))&&<div className="synthetic-banner" role="status">Synthetic test session · scenario: {session?.scenario_id||scenario} · difficulty ratings disabled</div>}
    {qa&&<div className="synthetic-banner" role="status">SOFTWARE QA ONLY — fictional test records; do not recruit participants or use these results as research data.</div>}
    <div className="layout">
      <aside className="study-rail"><p className="eyebrow">A LITTLE CONTEXT</p><h2>Every interaction<br/>tells a story.</h2><p>Help us understand what makes everyday website tasks feel straightforward—or difficult.</p>
        <ol className="journey"><li className={screen==='intro'?'current':''}><span>01</span><div>Get comfortable<small>Introduction & consent</small></div></li><li className={screen==='instructions'||screen==='task'?'current':''}><span>02</span><div>Try two tasks<small>Profile & appointment forms</small></div></li><li className={screen==='survey'?'current':''}><span>03</span><div>Share your experience<small>A short rating after each task</small></div></li></ol>
        <div className="privacy-note"><span className="privacy-glyph" aria-hidden="true">↳</span><p>We collect interaction counts and timing. Your form contents are never sent to the study database.</p></div>
        {session&&<p className="session-code">PARTICIPANT<br/><code>{session.participant_id.slice(0,8)}</code></p>}
      </aside>
      <main id="main" tabIndex={-1}>
        {error&&<div className="error-banner" role="alert">{error}</div>}
        {screen==='intro'&&<section className="card welcome"><div className="pill">RESEARCH, AT YOUR PACE</div><h1>Small tasks.<br/>Useful insights.</h1><p className="lead">Try two familiar forms, then tell us how each one felt. There are no right or wrong difficulty ratings.</p>
          <div className="facts"><div><b>02</b><span>short tasks</span></div><div><b>~8 min</b><span>typical session</span></div><div><b>1–7</b><span>QA difficulty scale</span></div></div>
          <div className="consent-copy"><h2>Before you begin</h2><p>We record clicks, keyboard counts, field focus, change-event counts, scrolling, page visibility, validation results, navigation, and task timing. We do not collect typed characters, form values, clipboard data, or browser fingerprints.</p><p>Use only the fictional details supplied. Please do not enter your real name, contact details, or date of birth. You can give up on a task or skip a rating.</p><p>Your random study ID links these two tasks. The records stay in this local research system until a researcher exports them. Reloading during a task marks its capture incomplete.</p></div>
          <p className="callout">Development consent is unapproved. Researcher contact, retention, withdrawal deadline and institutional requirements are pending. Genuine research enrollment is disabled.</p>
          <label className="consent"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/><span>I acknowledge this is an isolated software test using fictional information.</span></label>
          <button className="primary" disabled={!consent||busy||!qaReady||(!qa&&!synthetic)} onClick={()=>void register()}>{busy?'Connecting…':'Start Experiment'}<span aria-hidden="true">→</span></button>
          <button className="secondary" onClick={()=>setScreen('declined')}>Decline</button>
        </section>}
        {screen==='instructions'&&attempt&&<section className="card"><div className="eyebrow">TASK {attempt.task_order} OF 2 · INSTRUCTIONS</div><h1>{names[attempt.task_family]}</h1><p className="lead">{attempt.task_family==='profile'?'Create a fictional profile using the details below. Complete every field, then register the profile.':'Book a consultation for the fictional participant. Choose the specified service, date and time, then review and confirm.'}</p><Sample family={attempt.task_family}/><div className="callout">Take a moment to read. The task timer starts with your first interaction inside the form, after you open it.</div><button className="primary" onClick={()=>setScreen('task')}>Start Task<span aria-hidden="true">→</span></button></section>}
        {screen==='task'&&session&&attempt&&<TaskView key={attempt.task_attempt_id} session={session} attempt={attempt} timeoutMs={timeoutMs} onEnd={refresh}/>}
        {screen==='survey'&&session&&attempt&&<Survey key={attempt.task_attempt_id} session={session} attempt={attempt} onDone={refresh}/>}
        {screen==='active_elsewhere'&&<section className="card"><h1>Task active in another tab</h1><p className="lead">Continue in the original tab. If it was closed or reloaded, wait up to 30 seconds and check again; an interrupted capture will remain incomplete.</p><button className="primary" disabled={busy} onClick={()=>void checkRecovery()}>Check again</button></section>}
        {screen==='complete'&&<section className="card complete"><div className="completion-mark" aria-hidden="true">✓</div><div className="eyebrow">SESSION COMPLETE</div><h1>Thank you for<br/>taking part.</h1><p className="lead">The software test procedure has finished.</p><div className="callout">{session?.assignments.every(a=>a.terminal_status==='completed')?'Both tasks were completed. Capture integrity is checked during export.':'One or more tasks were interrupted, abandoned, timed out or otherwise unavailable. The incomplete capture cannot be reconstructed.'} You can close this tab.</div><button className="text-button" onClick={()=>{localStorage.removeItem('frictionmap.session');location.assign(location.pathname+location.search);}}>Start a new participant session</button></section>}
        {screen==='declined'&&<section className="card"><h1>Session declined</h1><p>No study session or task was created.</p></section>}
        {screen==='withdrawn'&&<section className="card"><h1>Session stopped</h1><p>{withdrawDone?'This QA session is marked withdrawn and excluded from new exports. No deletion policy is implied.':'Stopping this QA session and saving its withdrawal status.'}</p>{withdrawError&&<div role="alert">{withdrawError}<button onClick={()=>void withdraw()}>Retry withdrawal</button></div>}</section>}
        {session&&session.study_mode==='human'&&screen!=='withdrawn'&&screen!=='active_elsewhere'&&<button className="text-button" onClick={()=>void withdraw()}>Stop and withdraw this QA session</button>}
      </main>
    </div><footer><span>FrictionMap / Experimental collection prototype</span><span>Fictional tasks. Independent feedback.</span></footer>
  </div>;
}

function Sample({family}:{family:'profile'|'appointment'}){
  return <div className="sample"><div className="eyebrow">FICTIONAL TASK DETAILS</div><dl>{family==='profile'?Object.entries(PROFILE_SAMPLE).map(([key,value])=><React.Fragment key={key}><dt>{FIELD_LABELS[key]}</dt><dd>{value}</dd></React.Fragment>):<><dt>Service</dt><dd>Consultation</dd><dt>Date</dt><dd>12 February 2027 (2027-02-12)</dd><dt>Slot</dt><dd>10:00 AM</dd></>}</dl></div>;
}

function TaskView({session,attempt,timeoutMs,onEnd}:{session:Session;attempt:Attempt;timeoutMs:number;onEnd:()=>Promise<void>}){
  const scope=useRef<HTMLDivElement>(null),tracker=useRef<Tracker|null>(null);
  const finishRef=useRef<(s:Outcome)=>Promise<void>>(async()=>{}),finishing=useRef(false);
  const [started,setStarted]=useState(false),[elapsed,setElapsed]=useState(0),[saving,setSaving]=useState(false),[saveError,setSaveError]=useState(''),[captureWarning,setCaptureWarning]=useState('');
  const [status,setStatus]=useState<Outcome>('completed'),[step,setStep]=useState(1),[help,setHelp]=useState(false),[failures,setFailures]=useState(0);
  const [values,setValues]=useState<Record<string,string>>({name:'',email:'',phone:'',country:'',dob:'',service:'',date:'',slot:''});
  const [errors,setErrors]=useState<Record<string,string>>({}),summary=useRef<HTMLDivElement>(null);
  const clear=attempt.variant_id==='A',family=attempt.task_family;
  useEffect(()=>{
    const t=new Tracker({participant_id:session.participant_id,session_id:session.session_id,task_attempt_id:attempt.task_attempt_id,page_path:family},scope.current!,
      (route,payload)=>api(`/attempts/${attempt.task_attempt_id}/${route}`,payload),()=>{setStarted(true);sessionStorage.setItem('frictionmap.activeAttempt',attempt.task_attempt_id);},()=>{void finishRef.current('timeout');},timeoutMs,tabOwner);
    tracker.current=t;
    const timer=setInterval(()=>{setElapsed(t.elapsed());setCaptureWarning(t.failure||'');},250);
    return()=>{clearInterval(timer);t.detach();};
  },[]);
  async function finish(outcome:Outcome){
    if(finishing.current)return;
    finishing.current=true;setSaving(true);setSaveError('');setStatus(outcome);
    try{await tracker.current!.finish(outcome);sessionStorage.removeItem('frictionmap.activeAttempt');await onEnd();}
    catch{setSaveError('We could not finish saving this task. Keep this tab open and retry. Your task timer and tracking have stopped.');setSaving(false);}
    finally{finishing.current=false;}
  }
  finishRef.current=finish;
  function navigate(to:number){
    tracker.current!.emit('page_step_change',null,{from_step:step,to_step:to,direction:to<step?'back':'next'});
    setStep(to);setErrors({});scope.current?.scrollTo({top:0});
  }
  async function submit(e:React.FormEvent){
    e.preventDefault();if(saving||saveError)return;
    const action=family==='profile'?'profile.submit':step===3?'appointment.confirm':'appointment.next';
    const id=crypto.randomUUID(),cycle=crypto.randomUUID();
    const problems=family==='profile'?validateProfile(values):validateAppointment(values,step);
    tracker.current!.emit('submit_attempt',action,{submit_attempt_id:id,validation_cycle_id:cycle});
    for(const [field,rule] of Object.entries(problems))tracker.current!.emit('validation_error',`${family}.${field}`,{validation_cycle_id:cycle,rule});
    const valid=Object.keys(problems).length===0;
    tracker.current!.emit('submit_result',action,{submit_attempt_id:id,result:valid?'success':'validation_blocked'});
    setErrors(problems);
    if(!valid){setFailures(n=>n+1);setTimeout(()=>summary.current?.focus(),0);return;}
    if(family==='appointment'&&step<3)navigate(step+1);else await finish('completed');
  }
  const hint=clear||help||failures>1;
  function field(key:string){
    const id=`field-${key}`,error=errors[key];
    const hints:Record<string,string>={name:'Use the fictional first and last name.',email:'Use the supplied example.test address.',phone:'11 digits, beginning with 03.',country:'Select the supplied country.',dob:'YYYY-MM-DD, for example 2000-05-17.',service:'Select Consultation for this task.',date:'Only 12 February 2027 is available.',slot:'Select the requested 10:00 AM slot.'};
    const common={id,'data-fm-key':`${family}.${key}`,value:values[key],onChange:(e:React.ChangeEvent<HTMLInputElement|HTMLSelectElement>)=>setValues(v=>({...v,[key]:e.target.value})),disabled:saving||!!saveError,'aria-invalid':!!error,'aria-describedby':`${id}-hint${error?' '+id+'-error':''}`};
    return <div className="field" key={key}><label htmlFor={id}>{FIELD_LABELS[key]} <span aria-hidden="true">*</span></label>
      {key==='country'?<select {...common}><option value="">Select a country</option><option>Pakistan</option><option>Nepal</option><option>Argentina</option></select>:
      key==='service'?<select {...common}><option value="">Choose a service</option><option value="consultation">Consultation</option><option value="follow-up">Follow-up</option></select>:
      key==='slot'?<select {...common}><option value="">Choose an available slot</option><option value="10:00">10:00 AM</option><option value="11:00">11:00 AM</option></select>:
      <input {...common} type={key==='email'?'email':key==='date'?'date':'text'} autoComplete="off" inputMode={key==='phone'?'numeric':undefined} maxLength={100} spellCheck={false}/>}
      <p className="hint" id={`${id}-hint`}>{hint?hints[key]:'Required field.'}</p>{error&&<p className="field-error" id={`${id}-error`}>{hint?MESSAGES[error]:'Check this field before continuing.'}</p>}</div>;
  }
  return <section className="card task-card"><div className="task-heading"><div><div className="eyebrow">TASK {attempt.task_order} OF 2</div><h1>{names[family]}</h1></div><span className="timer" role="status" aria-live="off">{started?`${Math.floor(elapsed/60000)}:${String(Math.floor(elapsed/1000)%60).padStart(2,'0')}`:'Ready when you are'}</span></div>
    <details className="task-reference"><summary>View fictional task details</summary><Sample family={family}/></details>
    <div className="task-scroll" ref={scope} data-fm-key="task.scroll" tabIndex={0} aria-label="Task form area">
      <div className="form-heading"><h2>{family==='profile'?(clear?'Your fictional profile':'Profile details'):(clear?['Choose a service','Choose date & time','Review your appointment'][step-1]:`Section ${step}`)}</h2><p>{clear?'Complete the required fields using the supplied details.':'Complete this section to proceed.'}</p><button type="button" className="help-button" data-fm-key={`${family}.help`} aria-expanded={help} onClick={()=>setHelp(h=>!h)} disabled={saving||!!saveError}>Format help</button></div>
      {family==='appointment'&&<ol className="steps" aria-label="Appointment progress">{[1,2,3].map(n=><li key={n} aria-current={n===step?'step':undefined} className={step===n?'active':''}><span>{n}</span>{clear?['Service','Availability','Review'][n-1]:`Section ${n}`}</li>)}</ol>}
      {Object.keys(errors).length>0&&<div className="error-summary" ref={summary} tabIndex={-1} role="alert"><strong>{hint?'Please check the following fields.':'Some details need attention.'}</strong><ul>{Object.keys(errors).map(key=><li key={key}><a href={`#field-${key}`} onClick={e=>{e.preventDefault();document.getElementById(`field-${key}`)?.focus();}}>{FIELD_LABELS[key]}{hint?`: ${MESSAGES[errors[key]]}`:''}</a></li>)}</ul></div>}
      {help&&<div className="callout">{family==='profile'?'Use a first and last name, an email address, an 11-digit phone number beginning with 03, a listed country, and a real calendar date in YYYY-MM-DD format.':'Choose Consultation, 12 February 2027 and the 10:00 AM slot. Back returns to the previous section without clearing your choices.'}</div>}
      <form noValidate onSubmit={e=>void submit(e)}>
        <div className="field-grid">{family==='profile'?(clear?['name','email','phone','country','dob']:['phone','dob','name','country','email']).map(field):step===1?field('service'):step===2?['date','slot'].map(field):<div className="review"><h3>Appointment summary</h3><dl><dt>Service</dt><dd>{values.service==='consultation'?'Consultation':'Follow-up'}</dd><dt>Date</dt><dd>{values.date}</dd><dt>Slot</dt><dd>{values.slot}</dd></dl><p>This is a fictional booking. No external appointment will be made.</p></div>}</div>
        <div className="form-actions">{family==='appointment'&&step>1&&<button type="button" className="secondary" data-fm-key="appointment.back" onClick={()=>navigate(step-1)} disabled={saving||!!saveError}>Back</button>}<button type="submit" className="primary" data-fm-key={family==='profile'?'profile.submit':step===3?'appointment.confirm':'appointment.next'} disabled={saving||!!saveError}>{saving?'Saving…':family==='profile'?'Register profile':step===3?'Confirm appointment':clear?'Next':'Continue'}<span aria-hidden="true">→</span></button></div>
      </form>
      <div className="task-footer"><span>All fields are required. Use fictional details only.</span><button type="button" className="text-button" data-fm-key="task.give_up" disabled={saving||!!saveError} onClick={()=>void finish('abandoned')}>Give up on this task</button></div>
    </div>
    <p className="save-note" role="status">{saving?'Saving the final task records…':started?'Interaction metadata is being collected for this task.':'The timer starts on your first form interaction. Time limit: '+Math.round(timeoutMs/60000)+' minutes.'}</p>
    {captureWarning&&!saveError&&<div role="alert" className="error-banner">{captureWarning}</div>}
    {saveError&&<div role="alert" className="error-banner">{saveError}<button className="secondary" onClick={()=>void finish(status)}>Retry saving</button></div>}
  </section>;
}

function Survey({session,attempt,onDone}:{session:Session;attempt:Attempt;onDone:()=>Promise<void>}){
  const [rating,setRating]=useState<number|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const synthetic=session.study_mode==='synthetic';
  async function save(value:number|null){setBusy(true);setError('');try{await api(`/attempts/${attempt.task_attempt_id}/rating`,synthetic?{difficulty_rating_1_5:value}:{difficulty_rating_1_7:value});await onDone();}catch(e){setError((e as Error).message);setBusy(false);}}
  return <section className="card survey"><div className="eyebrow">TASK {attempt.task_order} OF 2 · YOUR EXPERIENCE</div><h1>How difficult was this task to complete?</h1><p className="lead">{names[attempt.task_family]} · {attempt.terminal_status==='incomplete'?'Capture interrupted':attempt.terminal_status==='completed'?'Task completed':`Task ${attempt.terminal_status}`}. Please rate how it felt to you.</p>
    {synthetic&&<div className="callout">Automated behavior cannot provide a human difficulty rating. Continue without a rating; the label will remain missing.</div>}
    <fieldset disabled={synthetic||busy}><legend className="sr-only">Task difficulty rating</legend><div className="rating-options">{anchors.map((label,i)=><label key={label} className={rating===i+1?'selected':''}><input type="radio" name="difficulty" value={i+1} checked={rating===i+1} onChange={()=>setRating(i+1)}/><b>{i+1}</b><span>{label}</span></label>)}</div></fieldset>
    {error&&<div className="error-banner" role="alert">{error}</div>}<p className="hint">This feedback is saved separately. Interactions on this screen are not part of the task measurement.</p><div className="survey-actions">{!synthetic&&<button className="primary" disabled={rating===null||busy} onClick={()=>void save(rating)}>Save rating & continue<span aria-hidden="true">→</span></button>}<button className="secondary" disabled={busy} onClick={()=>void save(null)}>{synthetic?'Continue without a rating':'Skip rating'}</button></div>
  </section>;
}
createRoot(document.getElementById('root')!).render(<App/>);
