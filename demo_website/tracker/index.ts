/** Standalone scoped count-only tracker. Never reads .value, .key, text or URLs. */
export type TaskEvent = {
  schema_version:'1.0'; sdk_version:'0.1.0'; capture_config_version:'pilot-1'; project_id:'frictionmap-study';
  participant_id:string;session_id:string;task_attempt_id:string;event_id:string;sequence_no:number;
  event_type:string;timestamp:number;element_key:string|null;page_path:'profile'|'appointment';metadata:Record<string,unknown>;
};
export type Context = Pick<TaskEvent,'participant_id'|'session_id'|'task_attempt_id'|'page_path'>;
export type Sink = (route:'start'|'events'|'end',payload:TaskEvent|{events:TaskEvent[]})=>Promise<unknown>;
const FIELDS=new Set(['profile.name','profile.email','profile.phone','profile.country','profile.dob','appointment.service','appointment.date','appointment.slot']);
const APPROVED=new Set([...FIELDS,'profile.submit','profile.help','appointment.next','appointment.back','appointment.confirm','appointment.help','task.give_up']);

export class Tracker {
  private origin:number|null=null;
  private seq=0;
  private alive=true;
  private pending:TaskEvent[]=[];
  private startEvent:TaskEvent|null=null;
  private endEvent:TaskEvent|null=null;
  private startSent=false;
  private lock:Promise<void>|null=null;
  private removals:(()=>void)[]=[];
  private scrollTimer:ReturnType<typeof setTimeout>|null=null;
  private scrollDirty=false;
  private lastScrollAt=0;
  private interval:ReturnType<typeof setInterval>;
  private timeout:ReturnType<typeof setTimeout>|null=null;
  private heartbeat:ReturnType<typeof setInterval>|null=null;
  public failure:string|null=null;

  constructor(private context:Context,private scope:HTMLElement,private sink:Sink,private onStart:()=>void,private onTimeout:()=>void,private timeoutMs=300000,private owner=''){
    const listen=(target:EventTarget,type:string,fn:EventListener)=>{
      target.addEventListener(type,fn,true);
      this.removals.push(()=>target.removeEventListener(type,fn,true));
    };
    for(const type of ['click','keydown','focusin','focusout','input','change']){
      listen(scope,type,(e:Event)=>{
        if(!this.alive)return;
        const element=e.target instanceof Element?e.target.closest<HTMLElement>('[data-fm-key]'):null;
        const key=element?.dataset.fmKey;
        if(!key||!APPROVED.has(key)||!element||!scope.contains(element)||element.matches('[type=password],[data-fm-private]'))return;
        if(type==='click'){
          // Label default activation produces a second control click. Count the control only.
          if((e.target instanceof Element&&e.target.closest('label'))|| (e as MouseEvent).button!==0)return;
          this.emit('click',key,{button:'primary'});
        }else if(type==='keydown')this.emit('keydown',key,{repeat:(e as KeyboardEvent).repeat});
        else if(type==='focusin'||type==='focusout'){
          if(FIELDS.has(key))this.emit(type,key,{});
        }else if(FIELDS.has(key)){
          // Text-like inputs: input only. Select/date: change only. No values are read.
          const usesChange=element.tagName==='SELECT'||element.getAttribute('type')==='date';
          if((usesChange&&type==='change')||(!usesChange&&type==='input'))this.emit('input_change',key,{});
        }
      });
    }
    listen(scope,'scroll',()=>{
      if(!this.alive)return;
      this.ensureStarted();
      this.scrollDirty=true;
      const wait=Math.max(0,100-(performance.now()-this.lastScrollAt));
      if(this.scrollTimer===null)this.scrollTimer=setTimeout(()=>{this.scrollTimer=null;this.captureScroll();},wait);
    });
    listen(document,'visibilitychange',()=>{if(this.origin!==null&&this.alive)this.emit('visibility_change',null,{state:document.hidden?'hidden':'visible'});});
    listen(window,'pagehide',()=>{
      if(this.alive&&this.origin!==null){
        // Unexpected exit has no valid task_end or invented duration. Recovery also checks this.
        void fetch(`/api/attempts/${context.task_attempt_id}/interrupt`,{method:'POST',headers:{'Content-Type':'application/json','X-FrictionMap-Owner':this.owner},body:JSON.stringify({reason:'page_exit'}),keepalive:true}).catch(()=>{});
      }
    });
    this.interval=setInterval(()=>{void this.flush().catch(()=>{});},700);
  }

  private ensureStarted(){
    if(this.origin!==null)return;
    this.origin=performance.now();
    this.startEvent=this.event('task_start',null,{visibility:document.hidden?'hidden':'visible'},0);
    this.timeout=setTimeout(this.onTimeout,this.timeoutMs);
    this.onStart();
    this.heartbeat=setInterval(()=>{if(this.startSent)void fetch(`/api/attempts/${this.context.task_attempt_id}/heartbeat`,{method:'POST',headers:{'X-FrictionMap-Owner':this.owner}}).catch(()=>{});},5000);
    void this.flush().catch(()=>{});
  }
  elapsed(){return this.origin===null?0:Math.max(0,Math.round(performance.now()-this.origin));}
  private event(type:string,key:string|null,metadata:Record<string,unknown>,timestamp=this.elapsed()):TaskEvent{
    return {...this.context,schema_version:'1.0',sdk_version:'0.1.0',capture_config_version:'pilot-1',project_id:'frictionmap-study',
      event_id:crypto.randomUUID(),sequence_no:++this.seq,event_type:type,timestamp,element_key:key,metadata};
  }
  emit(type:string,key:string|null,metadata:Record<string,unknown>={}){
    if(!this.alive)return;
    this.ensureStarted();
    this.pending.push(this.event(type,key,metadata));
  }
  private captureScroll(){
    if(!this.scrollDirty)return;
    this.scrollDirty=false;
    this.lastScrollAt=performance.now();
    this.emit('scroll','task.scroll',{container_key:'task.scroll',scroll_top:Math.max(0,this.scope.scrollTop),scroll_left:Math.max(0,this.scope.scrollLeft)});
  }
  async flush():Promise<void>{
    if(this.lock){await this.lock; if(this.pending.length)return this.flush();return;}
    this.lock=(async()=>{
      if(this.startEvent&&!this.startSent){await this.sink('start',this.startEvent);this.startSent=true;}
      while(this.pending.length){
        const batch=this.pending.slice(0,200);
        await this.sink('events',{events:batch});
        this.pending.splice(0,batch.length);
      }
      this.failure=null;
    })();
    try{await this.lock;}catch(error){this.failure=error instanceof Error && /another tab|ownership has expired/.test(error.message)?'This task is active in another tab or its ownership expired. Continue in the original tab, or recover the session.':'Interaction data is waiting to be saved. Please keep this tab open.';throw error;}
    finally{this.lock=null;}
  }
  async finish(status:'completed'|'abandoned'|'failed'|'timeout'){
    if(!this.endEvent){
      this.ensureStarted();
      this.captureScroll();
      this.endEvent=this.event('task_end',null,{status});
      this.detach(true); // Freeze measurement, but keep ownership while a save can be retried.
    }
    await this.flush();
    await this.sink('end',this.endEvent);
    if(this.heartbeat){clearInterval(this.heartbeat);this.heartbeat=null;}
  }
  detach(keepHeartbeat=false){
    this.alive=false;
    clearInterval(this.interval);
    if(this.heartbeat&&!keepHeartbeat){clearInterval(this.heartbeat);this.heartbeat=null;}
    if(this.timeout)clearTimeout(this.timeout);
    if(this.scrollTimer)clearTimeout(this.scrollTimer);
    this.removals.forEach(remove=>remove());
    this.removals=[];
  }
}
