"""Local single-user voice server. One worker owns browser and provider sessions."""
import asyncio, os, queue, threading, uuid, time, logging, traceback, re, json
import anyio
from yuji.friendly import STAGE_MESSAGES
from yuji.conversation import render, locale, preference, ONBOARD
from yuji.railway import RailRadarError
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Response
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from yuji.voice_io import session, digits, command, normalize
from yuji.speech import transcribe, SpeechError
from yuji.tts import synthesize, TTSError, stream_pcm
from yuji.streaming import StreamingTurn, enabled as streaming_enabled
from yuji.device_location import Fix
load_dotenv()
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
root=Path(__file__).parent/'web'
app.mount('/static',StaticFiles(directory=root),name='static')
@app.get('/')
def index(): return FileResponse(root/'index.html',headers={'Cache-Control':'no-store'})
@app.get('/health')
def health(): return {'ok':True}
lock=threading.Lock()
tts_slots=threading.BoundedSemaphore(2)

class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: Literal['en-IN','hi-IN'] = 'en-IN'

@app.post('/speech')
def speech_output(body: SpeechRequest, request: Request):
    # The key stays server-side. Only the active same-origin local demo can request audio.
    origin=request.headers.get('origin',''); host=request.headers.get('host','')
    allowed={'http://localhost:8008','http://127.0.0.1:8008'} | {x.strip().rstrip('/') for x in os.getenv('YUJI_ALLOWED_ORIGINS','').split(',') if x.strip()}
    headers={'Cache-Control':'no-store'}
    if origin not in allowed or origin not in ('http://'+host,'https://'+host) or not lock.locked():
        return Response(status_code=403,headers=headers)
    if not tts_slots.acquire(blocking=False):
        return Response(status_code=429,headers=headers)
    try:
        audio=synthesize(body.text,body.language)
        return Response(content=audio,media_type='audio/wav',headers=headers)
    except TTSError as exc:
        logging.getLogger('uvicorn.error').warning('YUJI_TTS provider=sarvam status=error reason=%s',str(exc))
        return Response(status_code=503,headers=headers)
    finally:
        tts_slots.release()

@app.post('/speech/stream')
async def speech_stream(body: SpeechRequest, request: Request):
    origin=request.headers.get('origin',''); host=request.headers.get('host','')
    allowed={'http://localhost:8008','http://127.0.0.1:8008'} | {x.strip().rstrip('/') for x in os.getenv('YUJI_ALLOWED_ORIGINS','').split(',') if x.strip()}
    headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'}
    if origin not in allowed or origin not in ('http://'+host,'https://'+host) or not lock.locked():
        return Response(status_code=403,headers=headers)
    if os.getenv('YUJI_STREAM_TTS','true').lower()!='true':
        return await asyncio.to_thread(speech_output,body,request)
    if not tts_slots.acquire(blocking=False): return Response(status_code=429,headers=headers)
    audio=stream_pcm(body.text,body.language)
    try:
        rate=int(os.getenv('SARVAM_TTS_SAMPLE_RATE','24000'))
        first=await asyncio.wait_for(anext(audio),8)
    except BaseException as exc:
        try:
            with anyio.CancelScope(shield=True): await audio.aclose()
        finally: tts_slots.release()
        if isinstance(exc,asyncio.CancelledError): raise
        logging.getLogger('uvicorn.error').warning('YUJI_TTS_STREAM status=error reason=%s',str(exc) if isinstance(exc,TTSError) else type(exc).__name__)
        return Response(status_code=503,headers=headers)
    async def chunks():
        try:
            yield first
            async for chunk in audio: yield chunk
        except TTSError as exc:
            logging.getLogger('uvicorn.error').warning('YUJI_TTS_STREAM status=error reason=%s',str(exc))
            # Abort transfer rather than signal a successful, truncated utterance.
            raise RuntimeError('tts_stream_incomplete') from None
        finally:
            try:
                with anyio.CancelScope(shield=True): await audio.aclose()
            finally: tts_slots.release()
    return StreamingResponse(chunks(),media_type='audio/pcm',headers={**headers,'X-Yuji-Sample-Rate':str(rate)})

class Cancelled(Exception): pass
class Paused(Exception): pass
class ReplyTimeout(Exception): pass
class Session:
    def __init__(self,loop):
        self.loop=loop; self.events=asyncio.Queue(); self.answers=queue.Queue(); self.closed=threading.Event(); self.cancelled=threading.Event(); self.pending=None; self.prompt_text=None; self.last_said=None; self.guard=threading.Lock(); self.missed=0; self.context_observer=None; self.location_id=None; self.location_answers=queue.Queue(); self.language_mode='en-IN'; self.preference_handler=None; self.pause_requested=threading.Event(); self.next_request=None; self.interrupt_handler=None
    def emit(self,event_type,**fields):
        if event_type in ('say','prompt','retry') and 'text' in fields:
            fields['text']=render(fields['text'],self.language_mode,fields.get('private',False))
            fields['language']='hi-IN' if re.search(r'[\u0900-\u097f]',fields['text']) else locale(self.language_mode)
            if event_type=='say': self.last_said=fields['text']
            else: fields['streaming']=streaming_enabled() and not fields.get('private',False) and fields.get('kind')!='digits'
        if not self.closed.is_set(): self.loop.call_soon_threadsafe(self.events.put_nowait,{'type':event_type,**fields})
    def say(self,text): self.check(); self.emit('say',text=str(text)[:8000])
    def check(self):
        if self.closed.is_set() or self.cancelled.is_set(): raise Cancelled()
        if self.pause_requested.is_set(): raise Paused()
    def ask(self,prompt,kind='text',private=False):
        self.check(); token=uuid.uuid4().hex
        raw_prompt=prompt
        prompt=render(raw_prompt,self.language_mode,private)
        with self.guard: self.pending=(token,private,kind); self.prompt_text=prompt; self.missed=0
        self.emit('prompt',id=token,text=prompt,private=private,kind=kind)
        deadline=time.monotonic()+180
        try:
            while time.monotonic()<deadline:
                self.check()
                try: tid,value=self.answers.get(timeout=.2)
                except queue.Empty: continue
                if tid==token:
                    self.check()
                    if command(value)=='cancel': raise Cancelled()
                    if command(value)=='pause': raise Paused()
                    # A standalone language change is not a locality, a choice,
                    # or a yes/no approval. Repeat the same pending prompt.
                    mode=preference(value) if raw_prompt and raw_prompt!=ONBOARD and not private and kind!='digits' else None
                    if mode and self.preference_handler:
                        self.preference_handler(mode)
                        prompt=render(raw_prompt,self.language_mode,private)
                        with self.guard: self.prompt_text=prompt; self.missed=0
                        self.emit('retry',id=token,text=prompt,private=private,kind=kind)
                        continue
                    if raw_prompt and raw_prompt!=ONBOARD and not private and kind!='digits' and self.interrupt_handler and self.interrupt_handler(value,kind,raw_prompt):
                        self.check(); self.next_request=value
                        raise Paused()
                    if self.context_observer and prompt and not private and kind!='digits':
                        if kind=='yesno': self.context_observer('user_choice',{'confirmation':normalize(value,'yesno')})
                        elif kind=='choice': self.context_observer('user_choice',{'option':normalize(value,'choice')})
                        # Free-form answers can contain addresses or credentials: avoid persisting raw audio transcripts here.
                    return value
            raise ReplyTimeout()
        finally:
            with self.guard: self.pending=None; self.prompt_text=None
    def request_location(self):
        self.check(); token=uuid.uuid4().hex
        with self.guard: self.location_id=token
        self.emit('location_request',id=token)
        deadline=time.monotonic()+22
        try:
            while time.monotonic()<deadline:
                self.check()
                try: tid,fix=self.location_answers.get(timeout=.2)
                except queue.Empty: continue
                if tid==token: return fix
            return None
        finally:
            with self.guard: self.location_id=None
    def accept_location(self,msg):
        with self.guard:
            token=self.location_id
            if not token or msg.get('id')!=token: return
            self.location_id=None # one response per request
        self.location_answers.put((token,Fix.parse(msg.get('position'))))
    def work(self):
        t=session.set(self); flow=None
        try:
            from yuji.voice_flow import VoiceFlow
            flow=VoiceFlow(self); first=True; onboarding=True
            while not self.closed.is_set():
                self.cancelled.clear(); self.pause_requested.clear()
                try:
                    text=self.next_request; self.next_request=None
                    if onboarding:
                        onboarding=False
                        if hasattr(flow,'onboard'): text=flow.onboard()
                    if text is None:
                        text=self.ask((flow.greeting() if hasattr(flow,'greeting') else 'What can I help you with?') if first else '')
                    first=False
                    self.emit('task_state',state='working'); start=time.perf_counter(); flow.run(text); self.check(); self.emit('metric',text=f'Workflow wall time: {time.perf_counter()-start:.2f} seconds, including user responses')
                except Paused:
                    if flow and hasattr(flow,'flags'): flow.flags()
                    self.emit('say',text='Paused. I’ve kept your unfinished request. You can continue it when you’re ready.' if self.next_request is None else 'I’ll switch tasks now. Your unfinished request is saved.')
                except ReplyTimeout:
                    # Silence is not a cancellation. Preserve unfinished order for resume.
                    self.emit('say',text='I didn’t hear a reply. Your unfinished request is saved. You can ask me to continue.')
                except Cancelled:
                    self.next_request=None
                    # VoiceFlow owns cancellation state for the active service only.
                    # Cancelling railway must not discard an unrelated shopping task.
                    self.emit('say',text='Stopped. '+('An item or payment may already have gone through. Let’s check before trying again.' if getattr(flow,'cart_uncertain',False) or getattr(flow,'payment_pending',False) else 'You can tell me what you need next.'))
                except Exception as e:
                    stage=getattr(flow,'stage','understand'); ref=uuid.uuid4().hex[:8]
                    # No exception text, page URL, request payload, DOM, address, OTP or secrets in logs.
                    frames=traceback.extract_tb(e.__traceback__)
                    stack=' > '.join(f'{Path(f.filename).name}:{f.lineno}:{f.name}' for f in frames[-8:])
                    logging.getLogger('uvicorn.error').warning('YUJI_FAILURE ref=%s stage=%s error=%s stack=%s',ref,stage,type(e).__name__,stack)
                    self.emit('metric',text=f'Failure reference: {ref}, step: {stage}')
                    self.emit('say',text=e.spoken() if isinstance(e,RailRadarError) else STAGE_MESSAGES.get(stage,'I couldn’t finish that just now. Please try again.'))
                    if isinstance(e,RailRadarError) and e.status!=400 and e.code!='TRAIN_NOT_FOUND':
                        self.emit('link',url='https://enquiry.indianrail.gov.in/ntes/',label='Official railway enquiry')
                finally:
                    self.emit('task_state',state='idle')
        finally:
            try:
                if flow: flow.close()
            finally: session.reset(t); lock.release()

@app.websocket('/voice')
async def voice(ws:WebSocket):
    # Same-origin only, loopback deployment. Do not expose this demo publicly.
    origin=ws.headers.get('origin',''); host=ws.headers.get('host','')
    allowed={'http://localhost:8008','http://127.0.0.1:8008'} | {x.strip().rstrip('/') for x in os.getenv('YUJI_ALLOWED_ORIGINS','').split(',') if x.strip()}
    if origin not in allowed or origin not in ('http://'+host,'https://'+host) or not lock.acquire(blocking=False):
        await ws.close(code=1008); return
    await ws.accept(); s=Session(asyncio.get_running_loop()); worker=threading.Thread(target=s.work,daemon=True); worker.start()
    active=None; streaming=None; accepted_token=None
    async def send():
        nonlocal accepted_token
        while True:
            event=await s.events.get()
            # Language changes repeat the same prompt token; allow a fresh answer.
            if event.get('type')=='retry' and event.get('id')==accepted_token:
                accepted_token=None
            await ws.send_json(event)
    sender=asyncio.create_task(send())
    def valid_stream(p):
        with s.guard: return s.pending==p and not p[1] and p[2]!='digits' and not s.cancelled.is_set() and not s.pause_requested.is_set() and not s.closed.is_set()
    async def recognize(data,pending,turn=None):
        nonlocal accepted_token
        token,private,kind=pending
        try:
            start=time.perf_counter()
            if turn is not None:
                try: text=await turn.result()
                except (SpeechError,TimeoutError) as exc:
                    logging.getLogger('uvicorn.error').warning('YUJI_STT_STREAM status=fallback reason=%s',str(exc) if isinstance(exc,SpeechError) else 'timeout')
                    if not valid_stream(pending): return
                    text=await asyncio.to_thread(transcribe,data,False)
            else: text=await asyncio.to_thread(transcribe,data,private)
            with s.guard: valid=s.pending==pending
            if not valid or s.cancelled.is_set() or s.pause_requested.is_set(): return
            action=command(text or '')
            if action in ('cancel','pause'):
                (s.cancelled if action=='cancel' else s.pause_requested).set(); s.emit('control_result',action=action); return
            if action=='repeat':
                s.emit('retry',id=token,text=s.prompt_text or 'Please speak again.',private=private,kind=kind); return
            normalized=lambda x: ' '.join(re.findall(r'\w+',str(x or '').casefold()))
            echo=not private and len(normalized(text).split())>=5 and normalized(text) in (normalized(s.prompt_text),normalized(s.last_said))
            if not text or echo or (private and not digits(text)):
                s.missed+=1
                msg='Please speak the digits again.' if private else ('I didn’t hear that clearly.' if s.missed%3==0 else '')
                s.emit('retry',id=token,text=msg,private=private,kind=kind); return
            if kind=='choice' and not normalize(text,'choice') and not (not private and (preference(text) or s.interrupt_handler)):
                s.emit('retry',id=token,text='Which option number?',private=private,kind=kind); return
            if not private: s.emit('heard',text=text)
            s.emit('metric',text=f'Transcription: {(time.perf_counter()-start)*1000:.0f} ms')
            accepted_token=token
            s.answers.put((token,text)); s.emit('accepted',id=token)
        except Exception as exc:
            with s.guard: valid=s.pending==pending
            if not valid or s.cancelled.is_set() or s.pause_requested.is_set(): return
            # Never log raw audio, provider response, secret or transcript.
            logging.getLogger('uvicorn.error').warning('YUJI_STT status=failed private=%s error=%s',private,type(exc).__name__)
            s.missed+=1
            if private: message='I couldn’t hear the digits. Please say them again, one at a time.' if s.missed%3==1 else ''
            elif isinstance(exc,SpeechError) and str(exc)=='missing_sarvam_key': message='Speech recognition needs to be configured. Please ask the administrator to check the settings.' if s.missed==1 else ''
            else: message='I’m having trouble hearing you. Try again in a moment.' if s.missed%3==1 else ''
            s.emit('retry',id=token,text=message,private=private,kind=kind)
    async def recognize_control(data):
        # The busy channel is always local, even if a private prompt appears mid-capture.
        try:
            text=await asyncio.to_thread(transcribe,data,False,True)
            action=command(text or '')
            with s.guard: busy=s.pending is None
            if busy and action in ('cancel','pause'): (s.cancelled if action=='cancel' else s.pause_requested).set()
            if busy: s.emit('control_result',action=action or 'ignored')
        except Exception:
            s.emit('control_result',action='ignored')
    try:
        while True:
            msg=await ws.receive()
            if msg['type']=='websocket.disconnect': break
            if msg.get('text') in ('cancel','pause'):
                (s.cancelled if msg['text']=='cancel' else s.pause_requested).set()
                if streaming: streaming.dispose(); streaming=None
                continue
            if msg.get('text'):
                try: event=json.loads(msg['text'])
                except (ValueError,TypeError): continue
                if isinstance(event,dict):
                    if event.get('type')=='location_result': s.accept_location(event)
                    elif event.get('type')=='stream_start' and streaming_enabled():
                        with s.guard: pending=s.pending
                        if pending and pending[0]!=accepted_token and event.get('id')==pending[0] and valid_stream(pending) and (active is None or active.done()):
                            if streaming: streaming.dispose()
                            streaming=StreamingTurn(pending,lambda p=pending:valid_stream(p))
                    elif event.get('type')=='stream_abort' and streaming and event.get('id')==streaming.pending[0]:
                        streaming.dispose(); streaming=None
                continue
            if msg.get('bytes'):
                with s.guard: pending=s.pending
                raw=msg['bytes']
                if raw.startswith(b'pcm:'):
                    if streaming and raw[4:36]==streaming.pending[0].encode('ascii'):
                        if valid_stream(streaming.pending): streaming.feed(raw[36:])
                        else: streaming.dispose(); streaming=None
                    continue
                if active is None or active.done():
                    if pending and pending[0]!=accepted_token and raw[:32] == pending[0].encode('ascii'):
                        turn=streaming if streaming and streaming.pending==pending and valid_stream(pending) else None
                        if streaming and turn is None: streaming.dispose()
                        streaming=None
                        active=asyncio.create_task(recognize(raw[32:],pending,turn))
                    elif not pending and raw[:32] == b'0'*32: active=asyncio.create_task(recognize_control(raw[32:]))
                    elif pending and pending[0]!=accepted_token: s.emit('retry',id=pending[0],text=s.prompt_text or 'Please speak again.',private=pending[1],kind=pending[2])
                    elif not pending: s.emit('control_result',action='ignored')
                elif raw[:32] == b'0'*32: s.emit('control_result',action='ignored')
                elif pending and pending[0]!=accepted_token: s.emit('retry',id=pending[0],text=s.prompt_text or 'Please speak again.',private=pending[1],kind=pending[2])
    except WebSocketDisconnect: pass
    finally:
        s.closed.set(); s.cancelled.set(); s.answers.put((None,'')); sender.cancel()
        if streaming: streaming.dispose()
        if active: active.cancel()
        # Release the single-user lock promptly when the worker is between operations.
        await asyncio.to_thread(worker.join, 1.0)
