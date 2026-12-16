import React from 'react';
import type {PollStatus} from './useAdaptivePolling';

export function AutoRefreshStatus({status}:{status:PollStatus}){
 const normal=status.lastSuccess!==null&&(status.phase==='live'||status.phase==='updating');
 const label=status.phase==='paused'?'Auto-refresh paused':status.phase==='reconnecting'?'Reconnecting — data may be stale':
  status.phase==='stopped'?'Auto-refresh stopped':status.lastSuccess===null?'Connecting automatic updates':'Auto-refresh on';
 return <div className={'auto-refresh-status '+(normal?'is-current':'is-'+status.phase)} role="status" aria-live="polite" aria-atomic="true" title={status.error||undefined} aria-label={status.error?`${label}. ${status.error}`:undefined}>
  <span><i aria-hidden="true"/>{label}</span>
  <small>{status.lastSuccess===null?'No successful update yet':<>Updated <time dateTime={new Date(status.lastSuccess).toISOString()}>{new Date(status.lastSuccess).toLocaleTimeString()}</time></>}
   {status.phase!=='paused'&&status.phase!=='stopped'&&<> · {status.delayMs/1000}s after each update</>}</small>
 </div>;
}
