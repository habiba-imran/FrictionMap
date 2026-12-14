type Client = {
  initialize(): Promise<void>;
  declineConsent(): void;
  grantConsent(): Promise<void>;
  startTask(id: string, root: HTMLElement): Promise<void>;
  finalizeTask(outcome: 'completed' | 'abandoned'): Promise<{status:string;processing_status:string}>;
  recordValidationError(field:string,cycle:number,rule:'required'|'range'):void;
  recordSubmissionAttempt(id:number,cycle:number):void;
  recordSubmissionResult(id:number,result:'success'|'validation_blocked'):void;
  recordStepChange(step:number):void;
  getConfiguration():{instrumentation:{tasks:Array<{task_id:string;event_types:string[]}>}};
  getStatus():{phase:string};
  withdrawConsent():Promise<void>;
  destroy():void;
};
declare global { interface Window { FrictionMapSDK?: {createClient(options:{apiBase:string;integrationId:string}):Client} } }

export class AnalyticsBridge {
  private client:Client|null=null;
  private ready:Promise<void>|null=null;
  private active:string|null=null;
  private enabled=false;
  private hasSession=false;
  private caps=new Set<string>();
  private abandoned=false;
  constructor(private notify:(message:string)=>void){}

  init():Promise<void> {
    if (this.ready) return this.ready;
    const api=(import.meta.env.VITE_FRICTIONMAP_API_BASE || 'http://127.0.0.1:8010').replace(/\/$/,'');
    const id=(import.meta.env.VITE_FRICTIONMAP_INTEGRATION_ID || '').trim();
    if (!id) { this.notify('Optional analytics are not configured. The website works normally.'); return Promise.resolve(); }
    this.ready=(async()=>{
      const base=new URL(api);
      if (base.origin!==api || !['http:','https:'].includes(base.protocol)) throw new Error('Invalid backend origin');
      const script=document.createElement('script');script.src=api+'/sdk/frictionmap-sdk-1.0.0.js';script.crossOrigin='anonymous';script.referrerPolicy='no-referrer';
      await new Promise<void>((resolve,reject)=>{const timer=window.setTimeout(()=>{script.remove();reject(new Error('SDK loading timed out'))},4000);script.onload=()=>{clearTimeout(timer);resolve()};script.onerror=()=>{clearTimeout(timer);reject(new Error('SDK unavailable'))};document.head.append(script)});
      if(!window.FrictionMapSDK) throw new Error('SDK unavailable');
      const client=window.FrictionMapSDK.createClient({apiBase:api,integrationId:id});
      let timer=0;
      try { await Promise.race([client.initialize(),new Promise<never>((_,reject)=>{timer=window.setTimeout(()=>{client.destroy();reject(new Error('Configuration timed out'))},4000)})]); }
      finally { clearTimeout(timer); }
      this.client=client;this.notify('Optional analytics are ready. Choose whether to allow them.');
    })().catch(()=>{this.client=null;this.notify('Analytics are unavailable. You can still use DeskSpace normally.');});
    return this.ready;
  }
  async allow():Promise<void>{await this.init();if(!this.client){this.notify('Analytics are unavailable. No permission was recorded.');return}if(this.enabled){this.notify('Analytics are already allowed for this page session.');return}try{await this.client.grantConsent();this.hasSession=true;this.enabled=true;this.abandoned=false;this.notify('Analytics allowed for this page session.');}catch{this.notify('Analytics could not be enabled. DeskSpace remains usable.');}}
  async decline():Promise<void>{await this.init();if(this.enabled){this.notify('Analytics are active. Choose Withdraw to stop collection and request deletion.');return}try{if(this.client?.getStatus().phase==='ready')this.client.declineConsent()}catch{}this.notify('Analytics declined. You can use DeskSpace without tracking.');}
  async start(task:string,root:HTMLElement):Promise<void>{if(!this.enabled||!this.client||this.active||this.abandoned)return;const client=this.client;let timer=0;try{const config=client.getConfiguration().instrumentation.tasks.find(x=>x.task_id===task);if(!config)throw new Error('Task not configured');await Promise.race([client.startTask(task,root),new Promise<never>((_,reject)=>{timer=window.setTimeout(()=>{client.destroy();reject(new Error('Task start timed out'))},4000)})]);this.active=task;this.caps=new Set(config.event_types)}catch{this.enabled=false;this.abandoned=true;this.notify('Analytics task capture could not be confirmed. DeskSpace remains usable.');}finally{clearTimeout(timer)}}
  hook(action:(client:Client)=>void,required:string[]):void{if(!this.active||!this.client||!required.every(x=>this.caps.has(x)))return;try{action(this.client)}catch{this.notify('Analytics capture is incomplete; your reservation can still continue.')}}
  async finish(outcome:'completed'|'abandoned'):Promise<void>{if(!this.active||!this.client)return;const client=this.client;this.active=null;let timer=0;try{await Promise.race([client.finalizeTask(outcome),new Promise<never>((_,reject)=>{timer=window.setTimeout(()=>{client.destroy();reject(new Error('Finalization timed out'))},4000)})])}catch{this.enabled=false;this.abandoned=true;this.notify('Analytics delivery was not confirmed. Your website action can still continue.')}finally{clearTimeout(timer)}}
  async withdraw():Promise<void>{if(!this.client||!this.hasSession){this.notify('No confirmed analytics session is available on this page; an uncertain server outcome cannot be ruled out.');return}try{await this.client.withdrawConsent();this.hasSession=false;this.active=null;this.enabled=false;this.abandoned=true;this.notify('Withdrawal confirmed by the server for this page session. Copies and backups are not covered.')}catch{this.active=null;this.enabled=false;this.notify('Tracking stopped, but server withdrawal is not confirmed. You may retry while this page remains open.')}}
}
