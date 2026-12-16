import {useEffect,useRef,useState} from 'react';
import {ApiError} from './api';

export type PollStatus={phase:'loading'|'updating'|'live'|'paused'|'reconnecting'|'stopped';lastSuccess:number|null;delayMs:number;error:string};
type Clock={now:()=>number;later:(fn:()=>void,ms:number)=>ReturnType<typeof setTimeout>;cancel:(id:ReturnType<typeof setTimeout>)=>void};
type Visibility=Pick<Document,'hidden'|'addEventListener'|'removeEventListener'>;
type Cooldown={until:number};
// Preserve server-requested cooldowns across navigation and visibility changes.
const serverCooldown:Cooldown={until:0};
const initial=():PollStatus=>({phase:'loading',lastSuccess:null,delayMs:5000,error:''});

// One completion-aware loop per mounted view. No window-focus listener:
// a visible, unfocused window must continue updating during the demonstration.
export class AdaptivePoller<T>{
 private state=initial(); private active=false; private running=false; private stopped=false;
 private timer:ReturnType<typeof setTimeout>|undefined; private controller:AbortController|undefined;
 private pending=false; private failures=0; private normalDelay=5000;
 constructor(private load:(signal:AbortSignal)=>Promise<T>,private success:(data:T)=>void,
  private changed:(state:PollStatus)=>void,private denied:(error:ApiError)=>void=()=>{},
  private visibility:Visibility=document,private clock:Clock={now:()=>Date.now(),later:(fn,ms)=>setTimeout(fn,ms),cancel:id=>clearTimeout(id)},private cooldown:Cooldown=serverCooldown){}
 private emit(patch:Partial<PollStatus>){this.state={...this.state,...patch};this.changed({...this.state})}
 private clear(){if(this.timer!==undefined)this.clock.cancel(this.timer);this.timer=undefined}
 private schedule(ms:number){this.clear();this.timer=this.clock.later(()=>{this.timer=undefined;void this.run()},ms)}
 start(immediate=true){if(this.active)return;this.active=true;this.visibility.addEventListener('visibilitychange',this.visible);
  if(this.visibility.hidden)this.emit({phase:'paused'});else if(immediate)void this.run();else this.schedule(this.state.delayMs)}
 stop(){this.active=false;this.clear();this.controller?.abort();this.visibility.removeEventListener('visibilitychange',this.visible)}
 refresh=()=>{if(!this.active||this.stopped||this.visibility.hidden)return;this.clear();if(this.running)this.pending=true;else void this.run()};
 private visible=()=>{
  if(this.stopped)return;
  if(this.visibility.hidden){this.clear();this.pending=false;this.controller?.abort();this.emit({phase:'paused'})}
  else if(!this.stopped)this.refresh();
 };
 private async run(){
  if(!this.active||this.stopped||this.running||this.visibility.hidden)return;
  const remaining=this.cooldown.until-this.clock.now();
  if(remaining>0){this.emit({phase:'reconnecting',delayMs:remaining,error:'Waiting for the backend retry window.'});this.schedule(remaining);return}
  this.running=true;this.pending=false;const controller=new AbortController();this.controller=controller;
  const start=this.clock.now();let timeout=false;
  const deadline=this.clock.later(()=>{timeout=true;controller.abort()},30000);
  this.emit({phase:this.state.lastSuccess===null?'loading':this.failures?'reconnecting':'updating'});
  try{
   const value=await this.load(controller.signal);
   if(!this.active||this.visibility.hidden)return;
   if(controller.signal.aborted){if(timeout)throw new ApiError(0,'The update timed out.');return}
   const duration=this.clock.now()-start;
   if(duration>=3000)this.normalDelay=Math.min(15000,this.normalDelay+5000);
   else if(duration<1500)this.normalDelay=Math.max(5000,this.normalDelay-2500);
   this.failures=0;this.success(value);
   this.emit({phase:'live',lastSuccess:this.clock.now(),delayMs:this.normalDelay,error:''});
  }catch(error){
   if(!this.active||this.visibility.hidden||(controller.signal.aborted&&!timeout))return;
   const failure=error instanceof ApiError?error:new ApiError(0,timeout?'The update timed out.':error instanceof Error?error.message:'Update failed.');
   if([401,403,404,400,422].includes(failure.status)){
    this.stopped=true;this.emit({phase:'stopped',error:failure.message});this.denied(failure);
   }else{
    this.failures++;const backoff=Math.min(60000,5000*2**Math.min(this.failures-1,4));
    const delayMs=Math.max(this.normalDelay,backoff,failure.retryAfterMs||0);
    if(failure.status===429||failure.retryAfterMs!==null)this.cooldown.until=Math.max(this.cooldown.until,this.clock.now()+delayMs);
    this.emit({phase:'reconnecting',delayMs,error:failure.message});
   }
  }finally{
   this.clock.cancel(deadline);this.running=false;
   if(this.active&&!this.stopped&&!this.visibility.hidden)this.schedule(this.pending?0:this.state.delayMs);
  }
 }
}

export function useAdaptivePolling<T>({scope,enabled=true,load,onDenied,immediate=true}:{scope:string;enabled?:boolean;load:(signal:AbortSignal)=>Promise<T>;onDenied?:(error:ApiError)=>void;immediate?:boolean}){
 const callbacks=useRef({load,onDenied});callbacks.current={load,onDenied};
 const [value,setValue]=useState<{scope:string;data:T}|null>(null);
 const [state,setState]=useState<{scope:string;status:PollStatus}>({scope,status:initial()});
 const loop=useRef<AdaptivePoller<T>|null>(null);
 useEffect(()=>{
  if(!enabled)return;
  const loadCurrent=callbacks.current.load;let current=true;
  setState({scope,status:initial()});
  const poller=new AdaptivePoller(loadCurrent,data=>{if(current)setValue({scope,data})},
   status=>{if(current)setState({scope,status})},error=>{if(current)callbacks.current.onDenied?.(error)});
  loop.current=poller;poller.start(immediate);
  return()=>{current=false;poller.stop();if(loop.current===poller)loop.current=null};
 },[scope,enabled,immediate]);
 return {data:enabled&&value?.scope===scope?value.data:null,status:state.scope===scope?state.status:initial(),refresh:()=>loop.current?.refresh()};
}
