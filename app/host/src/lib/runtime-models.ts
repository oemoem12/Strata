import type { Hardware, MonitorState, RuntimeModel, RuntimeModels, ServeRequest } from './types';
import { gpuId } from './monitor-hardware';
/** An external engine's chat stream does not hand the host its token usage, so the host's serving
 *  rows only carry timing and live state. The engine's own /metrics rows do carry the full
 *  statistics. Merge by completion time: keep the serving row (state, cancel, instance), and fill
 *  the statistics the engine measured. A row that already has stats is left alone. */
function mergeRealRequests(reported:ServeRequest[]|undefined,log:ServeRequest[]):ServeRequest[]{
  if(!reported?.length)return log;
  return log.map(r=>{
    if(r.tokensIn!=null||r.tokensOut!=null||r.tps!=null)return r;
    const at=Date.parse(r.at??'');
    if(!Number.isFinite(at))return r;
    // The host row's at is the start time; the engine row's at is when it finished.
    const done=at+(r.durationMs??0);
    const match=reported.find(e=>{
      const when=Date.parse(e.at??'');
      return Number.isFinite(when)&&(Math.abs(when-done)<3000||Math.abs(when-at)<3000);
    });
    if(!match)return r;
    return {...r,tokensIn:match.tokensIn,tokensOut:match.tokensOut,cachedTokens:match.cachedTokens,
      tps:match.tps,promptTps:match.promptTps,hitRate:match.hitRate,pcieShare:match.pcieShare,
      finishReason:match.finishReason,usageSource:match.usageSource,durationMs:r.durationMs||match.durationMs};
  });
}
export function deviceLabel(ids:string[],hardware:Hardware|null){
  if(!ids.length)return 'CPU only';
  return ids.map(id=>{const index=hardware?.gpus.findIndex(g=>gpuId(g)===id)??-1;return index>=0?`GPU ${index+1}`:'GPU unavailable';}).join(' + ');
}
export function scopedMonitor(live:MonitorState|null,runtime:RuntimeModels|null,id:string,requests:ServeRequest[]):MonitorState|null{
  if(!live || !runtime)return live;
  const selected=runtime.instances.find(i=>i.id===id);
  const entries=selected?[selected]:runtime.instances;
  const ids=new Set(entries.map(i=>i.id));
  const log=selected?requests.filter(r=>r.instanceId===selected.id):requests;
  if(runtime.mode==='real')return {...live,requests:mergeRealRequests(live.requests,log)};
  const current=entries.find(i=>['generating','thinking'].includes(i.phase))??entries.find(i=>i.phase==='reading');
  const done=log.filter(r=>r.state==='done');
  const phase=current?.phase??'idle';
  const instance=selected??(entries.length===1?entries[0]:undefined);
  const prompt=instance?.prompt??{done:0,total:0,pct:0};
  const count=(key:'tokensIn'|'tokensOut')=>done.reduce((n,r)=>n+(r[key]??0),0);
  return {...live,variantId:instance?.variantId??null,phase,phaseLabel:current?`${current.family} · ${phase==='reading'?'Reading':'Generating'}`:'Waiting for a request',prompt,generation:{done:null,total:null},outputTps:0,promptTps:0,
    queue:{running:requests.filter(r=>ids.has(r.instanceId??'')&&r.state==='generating').length,waiting:requests.filter(r=>ids.has(r.instanceId??'')&&r.state==='queued').length},
    context:instance?.context??{usedTokens:0,maxTokens:0,pct:0},
    telemetry:{thermals:'unavailable',memory:'unavailable',...live.telemetry,throughput:current?'unavailable':done.length?'demo':'unavailable',context:instance&&instance.context.usedTokens>0?'demo':'unavailable'},
    expertCache:{used:0,total:0,source:'unavailable'},conversationCache:undefined,
    history:live.history.map(s=>({...s,outputTps:null,promptTps:null})),requests:log,
    totals:{...live.totals,tokensIn:count('tokensIn'),tokensOut:count('tokensOut'),requests:done.length,cachedTokens:0,uncachedTokens:count('tokensIn'),promptMs:undefined,decodeMs:undefined,avgTps:0}
  };
}
// A quantisation tag is written the way the rest of the app writes it: Q2_0, not q2_0.
// The catalogue stores the id in lower case, so labels read as a typo beside the
// Models screen without this.
const quantLabel=(name:string)=>/^q\d/i.test(name)?name.toUpperCase():name;
export const instanceLabel=(i:RuntimeModel)=>`${i.family}${i.family.toLowerCase().endsWith(i.name.toLowerCase())?"":` · ${quantLabel(i.name)}`}${i.memory.context>0?` · ${i.memory.context/1024}K`:""}`;
