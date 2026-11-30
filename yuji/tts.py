"""Sarvam speech synthesis for assistant output only. No audio or text on disk."""
import base64
import logging
import os
import time
import io
import wave
from functools import lru_cache

import httpx

LOG = logging.getLogger('uvicorn.error')


class TTSError(RuntimeError):
    """Safe reason code only; never include text or provider payload."""


@lru_cache(maxsize=1)
def tts_client():
    return httpx.Client(timeout=httpx.Timeout(6.0, connect=2.5),
                        limits=httpx.Limits(max_connections=2, max_keepalive_connections=2))


def synthesize(text, language='en-IN'):
    if os.getenv('YUJI_TTS_PROVIDER', 'sarvam').strip().lower() != 'sarvam':
        raise TTSError('disabled')
    key = os.getenv('SARVAM_API_KEY', '').strip()
    if not key:
        raise TTSError('missing_sarvam_key')
    if not isinstance(text, str) or not text.strip() or len(text) > 2500:
        raise TTSError('invalid_text')
    if language not in ('en-IN', 'hi-IN'):
        raise TTSError('invalid_language')
    try:
        pace = float(os.getenv('SARVAM_TTS_PACE', '1'))
        rate = int(os.getenv('SARVAM_TTS_SAMPLE_RATE', '24000'))
        if not 0.5 <= pace <= 2 or rate not in (8000,16000,22050,24000,32000,44100,48000):
            raise ValueError()
    except ValueError:
        raise TTSError('invalid_audio_settings') from None
    payload = {'text': text, 'language_code': language,
               'model': os.getenv('SARVAM_TTS_MODEL', 'bulbul:v4-flash'),
               'speaker': os.getenv('SARVAM_TTS_SPEAKER', 'aparna_hi_kyc'),
               'pace': pace, 'speech_sample_rate': rate,
               'output_audio_codec': 'wav', 'enable_preprocessing': True}
    start = time.monotonic()
    try:
        r = tts_client().post('https://api.sarvam.ai/text-to-speech',
                              headers={'api-subscription-key': key}, json=payload)
        r.raise_for_status()
        audios = r.json()['audios']
        if not isinstance(audios, list) or len(audios) != 1 or not isinstance(audios[0], str) or len(audios[0]) > 24_000_000:
            raise ValueError()
        audio = base64.b64decode(audios[0], validate=True)
        with wave.open(io.BytesIO(audio), 'rb') as wav:
            if wav.getnframes() < 1 or wav.getframerate() != rate or wav.getnchannels() not in (1,2):
                raise ValueError()
            if len(wav.readframes(wav.getnframes())) != wav.getnframes() * wav.getnchannels() * wav.getsampwidth():
                raise ValueError()
    except httpx.HTTPStatusError as exc:
        raise TTSError('sarvam_http_'+str(exc.response.status_code)) from None
    except httpx.TimeoutException:
        raise TTSError('sarvam_timeout') from None
    except httpx.RequestError:
        raise TTSError('sarvam_network') from None
    except (ValueError, TypeError, KeyError, IndexError, wave.Error, EOFError):
        raise TTSError('invalid_audio_response') from None
    LOG.info('YUJI_TTS provider=sarvam status=ok elapsed_ms=%d', int((time.monotonic()-start)*1000))
    return audio


async def stream_pcm(text, language='en-IN'):
    """Yield raw mono signed little-endian PCM; no whole-file buffering."""
    if os.getenv('YUJI_TTS_PROVIDER','sarvam').lower() != 'sarvam': raise TTSError('disabled')
    key = os.getenv('SARVAM_API_KEY','').strip()
    if not key: raise TTSError('missing_sarvam_key')
    if not isinstance(text,str) or not text.strip() or len(text)>2500 or language not in ('en-IN','hi-IN'): raise TTSError('invalid_text_or_language')
    try:
        pace=float(os.getenv('SARVAM_TTS_PACE','1')); rate=int(os.getenv('SARVAM_TTS_SAMPLE_RATE','24000'))
        if not .5<=pace<=2 or rate not in (8000,16000,22050,24000): raise ValueError()
    except ValueError: raise TTSError('invalid_stream_settings') from None
    payload={'text':text,'language_code':language,'model':os.getenv('SARVAM_TTS_MODEL','bulbul:v4-flash'),'speaker':os.getenv('SARVAM_TTS_SPEAKER','aparna_hi_kyc'),'pace':pace,'speech_sample_rate':rate,'output_audio_codec':'linear16','enable_preprocessing':True}
    start=time.monotonic(); count=0; first=True
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8,connect=3)) as client:
            async with client.stream('POST','https://api.sarvam.ai/text-to-speech/stream',headers={'api-subscription-key':key},json=payload) as response:
                response.raise_for_status()
                if response.headers.get('content-type','').split(';')[0].strip().lower()!='audio/pcm': raise TTSError('invalid_stream_codec')
                async for chunk in response.aiter_bytes():
                    if not chunk: continue
                    count+=len(chunk)
                    if count>rate*2*180: raise TTSError('stream_audio_limit')
                    if first:
                        LOG.info('YUJI_TTS_STREAM status=first_audio elapsed_ms=%d',int((time.monotonic()-start)*1000)); first=False
                    yield chunk
                if not count or count%2: raise TTSError('invalid_stream_length')
                LOG.info('YUJI_TTS_STREAM status=ok elapsed_ms=%d audio_ms=%d',int((time.monotonic()-start)*1000),int(count*500/rate))
    except httpx.HTTPStatusError as exc: raise TTSError('sarvam_http_'+str(exc.response.status_code)) from None
    except httpx.TimeoutException: raise TTSError('sarvam_timeout') from None
    except httpx.RequestError: raise TTSError('sarvam_network') from None
