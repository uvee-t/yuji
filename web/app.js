'use strict';
const $=id=>document.getElementById(id),start=$('start'),talk=$('talk'),stop=$('stop'),repeat=$('repeat'),state=$('state'),log=$('log');
const CONTROL='0'.repeat(32);
let ws,stream,ctx,source,proc,sink,highpass,lowpass,pending=null,lastPrompt='',lastSpoken='',lastPromptLang='en-IN',lastSpokenLang='en-IN',auto=true,recording=false,parts=[],began=0,lastSound=0,heardSound=false,lang='en-IN',mode='en-IN',speechQueue=[],speaking=false,generation=0;
let captureId=null,capturePrivate=false,waiting=false,noise=.006,voiceMs=0,pre=[],preSamples=0,startedAt=0;
let haptic=false,highContrast=false;
function vibrate(pattern){if(haptic&&typeof navigator!=='undefined'&&typeof navigator.vibrate==='function'){try{navigator.vibrate(pattern);}catch(_){}}}
function status(t){if(state.textContent!==t)state.textContent=t;}
function add(t){const p=document.createElement('p');p.textContent=t;if(p.dataset)p.dataset.speaker=t.startsWith('You:')?'user':'assistant';log.append(p);while(log.children.length>50)log.firstChild.remove();log.scrollTop=log.scrollHeight;}
// The browser queues assistant output only; recognized input (including private digits)
// is never passed to TTS. Generation IDs prevent stale audio after voice interruption.
let ttsRequest=null,ttsSource=null;
const streamNodes=new Set();
function stopStreamNodes(){for(const node of streamNodes){node.onended=null;try{node.stop();}catch(_){}node.disconnect();}streamNodes.clear();}
let streamCapture=null,pcmOffset=0;
function speechChunks(t){
  const chunks=[];let rest=String(t).trim();
  while(rest.length>750){
    const head=rest.slice(0,750), boundary=Math.max(head.lastIndexOf('. '),head.lastIndexOf('। '),head.lastIndexOf('? '),head.lastIndexOf('! '),head.lastIndexOf('; '));
    let cut=boundary>=180?boundary+1:head.lastIndexOf(' ');
    if(cut<1)cut=750;
    chunks.push(rest.slice(0,cut).trim());rest=rest.slice(cut).trim();
  }
  if(rest)chunks.push(rest);return chunks;
}
function speak(t,after,language){const chunks=speechChunks(t);chunks.forEach((chunk,i)=>speechQueue.push({t:chunk,after:i===chunks.length-1?after:null,language:language||(/[\u0900-\u097f]/.test(chunk)?'hi-IN':lang),full:t}));pump();}
function pump(){
  if(speaking||recording||!speechQueue.length)return;
  const {t,after,language,full}=speechQueue.shift(),g=generation;
  speaking=true;lastSpoken=full;lastSpokenLang=language;status('Speaking — you can interrupt');
  let finished=false;
  const done=()=>{if(finished||g!==generation)return;finished=true;speaking=false;if(after)after();pump();if(!speaking&&!recording)status(pending?'Listening for your reply':'Working — say pause or stop');};
  const fallback=()=>{if(g!==generation)return;try{const u=new SpeechSynthesisUtterance(t);u.lang=language;u.rate=1;u.onend=done;u.onerror=done;window.speechSynthesis.speak(u);}catch(_){done();}};
  if(!ctx||ctx.state!=='running'){fallback();return;}
  const ctl=new AbortController();ttsRequest=ctl;
  let timer=setTimeout(()=>ctl.abort(),8500);
  const refresh=()=>{clearTimeout(timer);timer=setTimeout(()=>ctl.abort(),8500);};
  (async()=>{
    try{
      const response=await fetch('/speech/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,language}),signal:ctl.signal,cache:'no-store'});
      if(!response.ok)throw new Error('TTS unavailable');
      if(response.headers?.get('content-type')?.split(';')[0]==='audio/pcm' && response.body?.getReader){
        const rate=Number(response.headers.get('X-Yuji-Sample-Rate'));
        if(![8000,16000,22050,24000].includes(rate))throw new Error('Invalid sample rate');
        const reader=response.body.getReader();let tail=new Uint8Array(0),next=0,ended=false,played=false;
        const settle=()=>{if(ended&&!streamNodes.size)done();};
        function schedule(bytes){
          if(!bytes.length||g!==generation)return;
          const samples=bytes.length/2,buffer=ctx.createBuffer(1,samples,rate),channel=buffer.getChannelData(0),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
          for(let i=0;i<samples;i++)channel[i]=view.getInt16(i*2,true)/32768;
          const node=ctx.createBufferSource();node.buffer=buffer;node.connect(ctx.destination);streamNodes.add(node);
          node.onended=()=>{node.disconnect();streamNodes.delete(node);settle();};
          next=Math.max(next,ctx.currentTime+.035);if(!played){next=ctx.currentTime+.10;played=true;}
          node.start(next);next+=samples/rate;
        }
        const block=Math.floor(rate*.10)*2;
        try{
          while(g===generation){
            // Bound queued playback; stop reading while more than ~3 seconds ahead.
            while(g===generation&&next-ctx.currentTime>3){clearTimeout(timer);await new Promise(r=>setTimeout(r,50));}
            if(g!==generation)return;
            refresh();const {value,done:finishedRead}=await reader.read();
            if(g!==generation)return;
            if(finishedRead)break;
            const combined=new Uint8Array(tail.length+value.length);combined.set(tail);combined.set(value,tail.length);
            let offset=0;while(combined.length-offset>=block){schedule(combined.subarray(offset,offset+block));offset+=block;}tail=combined.slice(offset);
          }
          if(g!==generation)return;
          if(tail.length%2)throw new Error('Truncated PCM');
          schedule(tail);if(!played)throw new Error('Empty PCM');ended=true;settle();return;
        }finally{try{await reader.cancel();}catch(_){}reader.releaseLock?.();}
      }
      const raw=await response.arrayBuffer();
      if(g!==generation)return;
      const buffer=await ctx.decodeAudioData(raw);
      if(g!==generation)return;
      const node=ctx.createBufferSource();node.buffer=buffer;node.connect(ctx.destination);ttsSource=node;
      node.onended=()=>{node.disconnect();if(ttsSource===node)ttsSource=null;done();};
      node.start();
    }catch(_){if(g===generation){stopStreamNodes();console.debug('YUJI_TTS browser fallback');fallback();}}
    finally{clearTimeout(timer);if(ttsRequest===ctl)ttsRequest=null;}
  })();
}
function hush(){generation++;speechQueue=[];speaking=false;if(ttsRequest){ttsRequest.abort();ttsRequest=null;}if(ttsSource){const node=ttsSource;ttsSource=null;node.onended=null;try{node.stop();}catch(_){}node.disconnect();}stopStreamNodes();window.speechSynthesis.cancel();}
function resetPre(){pre=[];preSamples=0;voiceMs=0;}
function abortStreamCapture(){if(streamCapture&&ws?.readyState===1)ws.send(JSON.stringify({type:'stream_abort',id:streamCapture}));streamCapture=null;pcmOffset=0;}
function sendPCM(frame){
  if(!streamCapture||ws?.readyState!==1)return;
  if(ws.bufferedAmount>256000){abortStreamCapture();return;}
  // Preserve fractional resampling phase across consecutive microphone frames.
  const step=ctx.sampleRate/16000,values=[];
  for(;pcmOffset<frame.length;pcmOffset+=step){const x=Math.max(-1,Math.min(1,frame[Math.floor(pcmOffset)]||0));values.push(x<0?x*32768:x*32767);}
  pcmOffset-=frame.length;
  const packet=new Uint8Array(36+values.length*2),v=new DataView(packet.buffer);packet.set(new TextEncoder().encode('pcm:'+streamCapture));
  for(let i=0;i<values.length;i++)v.setInt16(36+i*2,values[i],true);
  if(values.length)ws.send(packet);
}
function stopRecord(){abortStreamCapture();recording=false;parts=[];captureId=null;talk.textContent='Speak';resetPre();}
function begin(manual=false){if(recording||waiting||!ctx||ws?.readyState!==1)return;hush();captureId=pending?.id||CONTROL;capturePrivate=!!pending?.private;parts=manual?[]:pre.slice();if(captureId!==CONTROL&&!capturePrivate&&pending?.streaming){streamCapture=captureId;pcmOffset=0;ws.send(JSON.stringify({type:'stream_start',id:streamCapture}));for(const frame of parts)sendPCM(frame);}recording=true;began=performance.now();lastSound=began;heardSound=!manual;resetPre();talk.textContent='Finish speaking';status('Listening');}
function finish(){if(!recording)return;const id=captureId;recording=false;captureId=null;talk.textContent='Speak';const n=parts.reduce((s,p)=>s+p.length,0);if(!heardSound||n<ctx.sampleRate*.12){abortStreamCapture();parts=[];resetPre();status('Listening for your voice');pump();return;}const raw=new Float32Array(n);let off=0;for(const p of parts){raw.set(p,off);off+=p.length;}parts=[];resetPre();const count=Math.floor(n*16000/ctx.sampleRate),buf=new ArrayBuffer(44+count*2),v=new DataView(buf);function str(o,s){for(let j=0;j<s.length;j++)v.setUint8(o+j,s.charCodeAt(j));}str(0,'RIFF');v.setUint32(4,36+count*2,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,count*2,true);for(let j=0;j<count;j++){const k=j*ctx.sampleRate/16000,a=Math.floor(k),f=k-a;const x=Math.max(-1,Math.min(1,raw[a]*(1-f)+(raw[a+1]||0)*f));v.setInt16(44+j*2,x<0?x*32768:x*32767,true);}const packet=new Uint8Array(32+buf.byteLength);packet.set(new TextEncoder().encode(id),0);packet.set(new Uint8Array(buf),32);if(id!==CONTROL)pending=null;waiting=true;status('Understanding your voice');ws.send(packet);streamCapture=null;pcmOffset=0;}
function audio(e){const p=e.inputBuffer.getChannelData(0),now=performance.now(),dt=p.length/ctx.sampleRate*1000;let rms=0;for(const x of p)rms+=x*x;rms=Math.sqrt(rms/p.length);
  if(now-startedAt<350&&!recording){noise=Math.max(.002,noise*.85+rms*.15);return;}
  const threshold=Math.max(speaking?.022:.009,noise*(speaking?4.2:2.6));const voiced=rms>threshold;
  if(recording){parts.push(new Float32Array(p));sendPCM(p);if(voiced){heardSound=true;lastSound=now;}if((heardSound&&now-lastSound>(captureId===CONTROL?550:capturePrivate?1800:650))||now-began>25000||(!heardSound&&now-began>10000))finish();return;}
  if(!auto||waiting||ws?.readyState!==1){resetPre();return;}
  const frame=new Float32Array(p);pre.push(frame);preSamples+=frame.length;while(preSamples>ctx.sampleRate*.48&&pre.length>1)preSamples-=pre.shift().length;
  if(!speaking&&!voiced)noise=Math.max(.002,Math.min(.04,noise*.97+rms*.03));
  voiceMs=voiced?voiceMs+dt:Math.max(0,voiceMs-2*dt);
  // Playback is interrupted only after sustained foreground energy, not a single transient.
  if(voiceMs>=(speaking?220:130))begin();
}
function requestDeviceLocation(id){
  // This release uses spoken/saved locations only. Never access device GPS.
  if(ws?.readyState===1)ws.send(JSON.stringify({type:'location_result',id,position:null}));
}
async function setup(){start.disabled=true;try{stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});ctx=new AudioContext();await ctx.resume();source=ctx.createMediaStreamSource(stream);highpass=ctx.createBiquadFilter();highpass.type='highpass';highpass.frequency.value=100;lowpass=ctx.createBiquadFilter();lowpass.type='lowpass';lowpass.frequency.value=7200;proc=ctx.createScriptProcessor(2048,1,1);sink=ctx.createGain();sink.gain.value=0;source.connect(highpass);highpass.connect(lowpass);lowpass.connect(proc);proc.connect(sink);sink.connect(ctx.destination);startedAt=performance.now();proc.onaudioprocess=audio;ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/voice');ws.onopen=()=>{stop.disabled=false;talk.disabled=false;$('pause').disabled=false;$('end').disabled=false;$('mic-state').textContent='Microphone on';$('mic-state').setAttribute('data-on','true');$('start-label').textContent='Yuji is connected';if(document.activeElement===start||document.activeElement===document.body)talk.focus?.({preventScroll:true});vibrate([35,30,35]);status('Connected — microphone on');};ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.type==='task_state'){if(m.state==='working'&&!pending)status('Working — say pause or stop');}else if(m.type==='location_request'){requestDeviceLocation(m.id);}else if(m.type==='say'){add(m.text);speak(m.text,null,m.language);}else if(m.type==='prompt'||m.type==='retry'){stopRecord();waiting=false;pending={id:m.id,private:!!m.private,streaming:!!m.streaming};if(m.text){lastPrompt=m.text;lastPromptLang=m.language||lang;}talk.disabled=false;repeat.disabled=false;if(m.text)add(m.text);status('Listening for your voice');if(m.text)speak(m.text,null,m.language);}else if(m.type==='accepted'){if(!pending)waiting=false;vibrate(25);}else if(m.type==='heard'){add('You: '+m.text);}else if(m.type==='language'){lang=m.language==='hi-IN'?'hi-IN':'en-IN';mode=m.mode||lang;}else if(m.type==='control_result'){waiting=false;if(m.action==='repeat'){speak(lastSpoken||lastPrompt,null,lastSpoken?lastSpokenLang:lastPromptLang);}else if(m.action==='cancel'||m.action==='pause'){hush();$('handoff').hidden=true;$('link').removeAttribute('href');status(m.action==='pause'?'Pausing task':'Stopping task');}else{status(pending?'Listening for your reply':'Working — say pause or stop');pump();}}else if(m.type==='link'){const u=new URL(m.url);if(!((u.protocol==='https:'&&['m.uber.com','www.indianrail.gov.in','enquiry.indianrail.gov.in'].includes(u.hostname))||(u.protocol==='upi:'&&u.hostname==='pay')))return;$('link').href=m.url;$('link').textContent=m.label;$('handoff').hidden=false;vibrate([60,40,60]);speak(mode==='hi-IN'?'आगे बढ़ने के लिए लिंक उपलब्ध है: '+m.label+'। उसे खोलिए।':mode==='hinglish'?'Aage badhne ke liye link available hai: '+m.label+'. Use open kijiye.':'An accessible link is available: '+m.label+'. Activate it to continue.');}else if(m.type==='metric'){console.debug(m.text);}};ws.onclose=cleanup;}catch(e){cleanup();status('Microphone unavailable. Use localhost or HTTPS and grant microphone permission.');}}
function cleanup(){stopRecord();pending=null;waiting=false;hush();lang='en-IN';mode='en-IN';lastPrompt='';lastSpoken='';lastPromptLang='en-IN';lastSpokenLang='en-IN';stream?.getTracks().forEach(t=>t.stop());if(ctx&&ctx.state!=='closed')ctx.close();start.disabled=false;talk.disabled=true;stop.disabled=true;repeat.disabled=true;$('pause').disabled=true;$('start-label').textContent='Start Yuji';$('mic-state').textContent='Microphone off';$('mic-state').setAttribute('data-on','false');$('end').disabled=true;$('handoff').hidden=true;$('link').removeAttribute('href');status('Disconnected. Start Yuji to reconnect.');}
function taskControl(action){stopRecord();hush();pending=null;waiting=true;$('handoff').hidden=true;$('link').removeAttribute('href');status(action==='pause'?'Pausing task':'Stopping task');if(ws?.readyState===1)ws.send(action);}
start.onclick=setup;talk.onclick=()=>recording?finish():begin(true);stop.onclick=()=>taskControl('cancel');$('pause').onclick=()=>taskControl('pause');repeat.onclick=()=>{stopRecord();hush();speak(lastPrompt||lastSpoken,null,lastPrompt?lastPromptLang:lastSpokenLang);};$('auto').onclick=()=>{auto=!auto;$('auto').setAttribute('aria-pressed',String(auto));$('auto').textContent='Automatic listening: '+(auto?'on':'off');};$('end').onclick=()=>{ws?.close();cleanup();};

function paintSettings(){document.documentElement?.setAttribute('data-contrast',String(highContrast));$('contrast').setAttribute('aria-pressed',String(highContrast));$('contrast').textContent='High contrast: '+(highContrast?'on':'off');$('haptic').setAttribute('aria-pressed',String(haptic));$('haptic').textContent='Vibration: '+(haptic?'on':'off');}
function saveSettings(){try{localStorage.setItem('yuji-accessibility',JSON.stringify({highContrast,haptic}));}catch(_){}}
try{const saved=JSON.parse(localStorage.getItem('yuji-accessibility')||'{}');highContrast=saved.highContrast===true;haptic=saved.haptic===true;}catch(_){}
if(document.documentElement)paintSettings();
$('haptic').onclick=()=>{haptic=!haptic;paintSettings();saveSettings();if(haptic)vibrate(35);};
$('contrast').onclick=()=>{highContrast=!highContrast;paintSettings();saveSettings();};
$('clear-log').onclick=()=>{log.textContent='';};
