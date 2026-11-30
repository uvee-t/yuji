"""Bounded, per-utterance Sarvam realtime STT. No credentials or audio in logs."""
import asyncio
import base64
import json
import logging
import os
import time
from urllib.parse import urlencode
from websockets.asyncio.client import connect
from yuji.speech import SpeechError
from yuji.autonomy import unsupported_script

LOG = logging.getLogger('uvicorn.error')
MAX_PCM = 960000  # 30 seconds mono 16 kHz linear16


def enabled():
    return os.getenv('YUJI_STREAM_STT', 'true').lower() == 'true'


def final_text(event):
    text = event.get('text')
    if not isinstance(text, str):
        raise SpeechError('stream_invalid_final')
    lang = str(event.get('language') or '').lower().split('-')[0]
    try: conf = float(event.get('language_confidence'))
    except (TypeError,ValueError): conf = None
    if lang and lang not in ('en','hi','pa','ur','unknown','auto') and isinstance(conf,(int,float)) and conf >= .85:
        return ''
    text = text.strip()[:4000]
    if unsupported_script(text) or text.casefold().strip(' .!?') in ('thank you for watching','thanks for watching','subscribe','to be continued'):
        return ''
    return text


class StreamingTurn:
    def __init__(self, pending, valid):
        self.pending = pending
        self.valid = valid
        self.frames = asyncio.Queue(maxsize=1024)
        self.size = 0
        self.ended = False
        self.end_sent = False
        self.end_time = None
        self.task = asyncio.create_task(self.run())

    def feed(self, chunk):
        if self.ended or self.task.done() or not self.valid():
            return False
        if not chunk or len(chunk)%2 or len(chunk)>16000 or self.size+len(chunk)>MAX_PCM or self.frames.full():
            self.cancel()
            return False
        self.size += len(chunk)
        self.frames.put_nowait(chunk)
        return True

    def finish(self):
        if not self.ended:
            self.ended = True
            if not self.task.done() and not self.frames.full():
                self.frames.put_nowait(None)
            elif not self.task.done():
                self.cancel()

    def cancel(self):
        self.ended = True
        if not self.task.done(): self.task.cancel()
        # Drain unforwarded audio, including on disconnect.
        while not self.frames.empty(): self.frames.get_nowait()

    async def run(self):
        start = time.monotonic()
        key = os.getenv('SARVAM_API_KEY','').strip()
        if not key: raise SpeechError('missing_sarvam_key')
        lang = os.getenv('SARVAM_STT_LANGUAGE','unknown')
        if lang == 'unknown': lang = 'auto'
        if lang not in ('auto','en-IN','hi-IN','pa-IN','ur-IN'): raise SpeechError('invalid_language_setting')
        url = 'wss://api.sarvam.ai/speech-to-text-realtime/ws?' + urlencode(dict(model=os.getenv('SARVAM_STT_MODEL','saaras:v4'),language_code=lang,stream_type='fast',mode='codemix',endpointing='manual',encoding='linear16',sample_rate=16000))
        async def exchange(sock):
            async def send_audio():
                await sock.send(json.dumps({'event':'speech_start'}))
                while True:
                    chunk = await self.frames.get()
                    if not self.valid(): raise SpeechError('stream_stale_prompt')
                    if chunk is None:
                        self.end_sent = True
                        self.end_time = time.monotonic()
                        await sock.send(json.dumps({'event':'speech_end'}))
                        return
                    await sock.send(json.dumps({'event':'audio_input','audio':base64.b64encode(chunk).decode('ascii')}))
            sender = asyncio.create_task(send_audio())
            async def receive_final():
                while True:
                    obj = json.loads(await sock.recv())
                    if not isinstance(obj,dict): raise SpeechError('stream_invalid_event')
                    event = obj.get('event')
                    if event == 'error':
                        code=obj.get('code')
                        if code not in ('invalid_request','invalid_model','invalid_subscription_key','inactivity_timeout','chunk_too_large','rate_limit_exceeded','quota_exceeded'): code='provider_error'
                        raise SpeechError('stream_'+code)
                    if event == 'transcript.final':
                        if not self.end_sent or obj.get('utterance_idx') != 0: raise SpeechError('stream_early_or_wrong_final')
                        return final_text(obj)
                    # Partial results never drive actions, and are not logged or persisted.
            receiver = asyncio.create_task(receive_final())
            try:
                done,_ = await asyncio.wait((sender,receiver),return_when=asyncio.FIRST_COMPLETED)
                if sender in done: sender.result()
                if receiver in done: return receiver.result()
                return await asyncio.wait_for(receiver,4.0)
            finally:
                for task in (sender,receiver): task.cancel()
                await asyncio.gather(sender,receiver,return_exceptions=True)
        try:
            async with asyncio.timeout(35):
                async with connect(url,additional_headers={'api-subscription-key':key},open_timeout=3,close_timeout=.5,max_size=262144) as sock:
                    text = await exchange(sock)
            LOG.info('YUJI_STT_STREAM status=%s elapsed_ms=%d audio_ms=%d final_ms=%d','ok' if text else 'empty',int((time.monotonic()-start)*1000),self.size//32,int((time.monotonic()-self.end_time)*1000))
            return text
        except SpeechError: raise
        except Exception as exc:
            raise SpeechError('stream_'+type(exc).__name__) from None

    async def result(self):
        self.finish()
        try:
            return await asyncio.wait_for(asyncio.shield(self.task),5.0)
        except asyncio.CancelledError:
            if not self.task.cancelled(): raise
            raise SpeechError('stream_cancelled') from None
        finally:
            self.dispose()

    def dispose(self):
        self.cancel()
        # Consume exceptions even if the browser abandons the capture.
        self.task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
