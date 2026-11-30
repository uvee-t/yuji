// Node-only browser mocks: verify asynchronous playback cancellation and fallback.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const code=fs.readFileSync(require('node:path').join(__dirname,'../web/app.js'),'utf8');
function harness(fetchImpl){
  const elements=new Map();let calls=[],nodes=[],cancels=0;
  const box={console:{debug(){}},document:{getElementById(id){if(!elements.has(id))elements.set(id,{});return elements.get(id);}},window:{speechSynthesis:{speak(u){calls.push(u.text);u.onend?.();},cancel(){cancels++;}}},SpeechSynthesisUtterance:function(t){this.text=t;},fetch:fetchImpl,AbortController,setTimeout,clearTimeout,TextEncoder,performance};
  vm.createContext(box);vm.runInContext(code,box);
  box.fakeCtx={state:'running',currentTime:0,sampleRate:48000,destination:{},createBuffer(ch,n,rate){return {samples:new Float32Array(n),getChannelData(){return this.samples;}};},async decodeAudioData(){return {};},createBufferSource(){const n={started:false,stopped:false,connect(){},disconnect(){},start(at){this.started=true;this.at=at;},stop(){this.stopped=true;}};nodes.push(n);return n;}};
  vm.runInContext('ctx=fakeCtx',box);
  return {box,calls,nodes,run:s=>vm.runInContext(s,box)};
}
const flush=()=>new Promise(r=>setImmediate(r));
test('Aparna audio plays and can be interrupted without a button',async()=>{
  const h=harness(async()=>({ok:true,arrayBuffer:async()=>new ArrayBuffer(2)}));
  h.run('speak("Hello")');await flush();assert.equal(h.nodes.length,1);assert.equal(h.nodes[0].started,true);assert.equal(h.run('speaking'),true);
  h.run('hush()');assert.equal(h.nodes[0].stopped,true);assert.equal(h.run('speaking'),false);assert.equal(h.calls.length,0);
});
test('late synthesis response cannot restart interrupted speech',async()=>{
  let resolve,signal;const h=harness((url,opts)=>{signal=opts.signal;return new Promise(r=>{resolve=r;});});
  h.run('speak("Hello")');h.run('hush()');assert.equal(signal.aborted,true);
  resolve({ok:true,arrayBuffer:async()=>new ArrayBuffer(2)});await flush();assert.equal(h.nodes.length,0);assert.equal(h.calls.length,0);
});
test('provider error uses browser fallback; Hindi script uses Hindi language',async()=>{
  let body;const h=harness(async(url,opts)=>{body=JSON.parse(opts.body);return {ok:false};});
  h.run('speak("आपका order तैयार है।")');await flush();assert.equal(body.language,'hi-IN');assert.deepEqual(h.calls,['आपका order तैयार है।']);assert.equal(h.run('speaking'),false);
});
test('queued utterances retain their own language even after a language switch',async()=>{
  const bodies=[]; const h=harness(async(url,opts)=>{bodies.push(JSON.parse(opts.body));return {ok:true,arrayBuffer:async()=>new ArrayBuffer(2)};});
  h.run('speak("English first",null,"en-IN"); speak("Hinglish baat",null,"hi-IN"); lang="en-IN"');
  await flush();assert.equal(bodies[0].language,'en-IN');h.nodes[0].onended();await flush();assert.equal(bodies[1].language,'hi-IN');
});
function pcmResponse(reader){return {ok:true,headers:{get(k){return k.toLowerCase()==='content-type'?'audio/pcm':k.toLowerCase()==='x-yuji-sample-rate'?'24000':null;}},body:{getReader(){return reader;}}};}
test('PCM audio is scheduled before the stream has finished',async()=>{
  let resolveEnd;let calls=0;
  const h=harness(async()=>pcmResponse({read(){return ++calls===1?Promise.resolve({value:new Uint8Array(4800),done:false}):new Promise(r=>resolveEnd=r);},async cancel(){},releaseLock(){}}));
  h.run('speak("Hello")');await flush();assert.equal(h.nodes.length,1);assert.equal(h.nodes[0].started,true);assert.equal(h.nodes[0].at,.1);assert.equal(h.run('speaking'),true);
  resolveEnd({done:true});await flush();assert.equal(h.run('speaking'),true);h.nodes[0].onended();assert.equal(h.run('speaking'),false);
});
test('streamed audio and delayed chunks are cancelled on barge-in',async()=>{
  let resolveNext;let calls=0;let signal;
  const h=harness(async(url,opts)=>{signal=opts.signal;return pcmResponse({read(){return ++calls===1?Promise.resolve({value:new Uint8Array(9600),done:false}):new Promise(r=>resolveNext=r);},async cancel(){},releaseLock(){}});});
  h.run('speak("Hello")');await flush();assert.equal(h.nodes.length,2);h.run('hush()');assert.ok(signal.aborted);assert.ok(h.nodes.every(n=>n.stopped));resolveNext({value:new Uint8Array(4800),done:false});await flush();assert.equal(h.nodes.length,2);assert.equal(h.calls.length,0);
});
test('odd network chunk boundaries preserve PCM samples',async()=>{
  const chunks=[new Uint8Array([0,128,255]),new Uint8Array([127])];
  const h=harness(async()=>pcmResponse({async read(){return chunks.length?{value:chunks.shift(),done:false}:{done:true};},async cancel(){},releaseLock(){}}));
  h.run('speak("Hi")');await flush();assert.equal(h.nodes.length,1);assert.equal(h.nodes[0].buffer.samples[0],-1);assert.equal(h.nodes[0].buffer.samples[1],32767/32768);h.nodes[0].onended();assert.equal(h.run('speaking'),false);
});
test('ordinary microphone frames stream before finish; private and busy captures do not',()=>{
  const h=harness(async()=>({ok:false}));const packets=[];h.box.mockWS={readyState:1,bufferedAmount:0,send(p){packets.push(p);}};h.run('ws=mockWS; pending={id:"a".repeat(32),private:false,streaming:true}; begin(true); sendPCM(new Float32Array(2048).fill(.1))');
  assert.equal(JSON.parse(packets[0]).type,'stream_start');assert.equal(Buffer.from(packets[1]).subarray(0,36).toString(),'pcm:'+'a'.repeat(32));
  h.run('stopRecord(); pending={id:"b".repeat(32),private:true,streaming:true}; begin(true); sendPCM(new Float32Array(2048).fill(.1))');assert.equal(packets.length,3);assert.equal(JSON.parse(packets[2]).type,'stream_abort');
  h.run('stopRecord(); pending=null; begin(true); sendPCM(new Float32Array(2048).fill(.1))');assert.equal(packets.length,3);
});
