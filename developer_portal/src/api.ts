export type Developer = { id: string; email: string; status: string; email_verified: boolean };
export type Project = { id: string; name: string; website_url: string; status: 'active' | 'archived'; public_id: string; created_at: number; updated_at: number };
export type Task = {task_id:string; elements:string[]; fields:string[]; ordered_steps:string[]; event_types:string[]};
export type Instrumentation = {version:number; tasks:Task[]};
export type Readiness = {project_created:boolean; project_status:string; instrumentation_configured:boolean; ready_for_integration:boolean; retained_attempts_in_cohort:number; retained_analytics_in_cohort:number; retained_telemetry_attempts_in_cohort:number; telemetry_status:string; browser_sdk_installed:string};

const configured = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8010';
// Explicit build-time option for a portal served by the product API itself.
// Keep the existing localhost default for the local preview workflow.
export const API_BASE = (configured === 'same-origin' ? window.location.origin : configured).replace(/\/$/, '');
export class ApiError extends Error { constructor(public status:number, message:string, public retryAfterMs:number|null=null) {super(message);} }
export function retryAfterMilliseconds(value:string|null,now=Date.now()):number|null {
  if(!value)return null;
  const seconds=/^\d+(?:\.\d+)?$/.test(value.trim())?Number(value):null;
  const delay=seconds===null?Date.parse(value)-now:seconds*1000;
  return Number.isFinite(delay)?Math.max(0,Math.min(delay,2147483647)):null;
}
export async function api<T>(path:string, options:{method?:string; body?:unknown; csrf?:string; signal?:AbortSignal}={}):Promise<T> {
  let response:Response;
  try {
    response=await fetch(API_BASE+path, {method:options.method || 'GET', credentials:'include', signal:options.signal,
      headers:{...(options.body!==undefined?{'Content-Type':'application/json'}:{}),...(options.csrf?{'X-CSRF-Token':options.csrf}:{})},
      ...(options.body!==undefined?{body:JSON.stringify(options.body)}:{})});
  } catch(error) { if(error instanceof DOMException && error.name==='AbortError') throw error; throw new ApiError(0,'Cannot reach the product backend. Check that it is running and that the portal origin is allowed.'); }
  const payload=await response.json().catch(()=>{
    if(response.ok)throw new ApiError(0,'The backend returned an unreadable response. Please wait while the connection recovers.');
    return {};
  });
  if(!response.ok) throw new ApiError(response.status, typeof payload.detail==='string'?payload.detail:'The request could not be completed. Check your inputs and try again.',retryAfterMilliseconds(response.headers.get('Retry-After')));
  return payload as T;
}
export const CAPABILITIES=['click','keydown','focusin','input_change','scroll','page_step_change','visibility_change','validation_error','submit_attempt','submit_result'];
export const safeId=(value:string)=>/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(value)&&!/\d{7,}/.test(value);
export function validateOrigin(value:string):boolean {
  try { const u=new URL(value); return (u.protocol==='http:'||u.protocol==='https:') && !u.username && !u.password && (u.pathname==='/'||u.pathname==='') && !u.search && !u.hash && !value.includes('*'); } catch{return false;}
}
