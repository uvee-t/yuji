"""Audio is never persisted. Secrets use local recognition only."""
import io, json, os, wave, logging, time, math
from array import array
import httpx
from yuji.autonomy import no_speech, unsupported_script, supported_speech_language
from functools import lru_cache

@lru_cache(maxsize=1)
def cloud():
    from groq import Groq
    return Groq(timeout=15, max_retries=0)

@lru_cache(maxsize=1)
def local_model():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    return Model(os.getenv('VOSK_MODEL_DIR','/models/vosk-model-small-en-us-0.15'))

LOG = logging.getLogger('uvicorn.error')

class SpeechError(RuntimeError):
    """Only safe reason codes; never include provider payload or user speech."""

@lru_cache(maxsize=1)
def sarvam_client():
    return httpx.Client(timeout=httpx.Timeout(8.0, connect=3.0), limits=httpx.Limits(max_connections=4, max_keepalive_connections=2))

def sarvam_transcribe(data):
    key = os.getenv('SARVAM_API_KEY', '').strip()
    if not key:
        raise SpeechError('missing_sarvam_key')
    model = os.getenv('SARVAM_STT_MODEL', 'saaras:v4')
    lang = os.getenv('SARVAM_STT_LANGUAGE', 'unknown')
    if lang not in ('unknown','en-IN','hi-IN','pa-IN','ur-IN'):
        raise SpeechError('invalid_language_setting')
    start=time.monotonic()
    try:
        r = sarvam_client().post('https://api.sarvam.ai/speech-to-text', headers={'api-subscription-key':key}, files={'file':('speech.wav',data,'audio/wav')}, data={'model':model,'mode':'codemix','language_code':lang})
        r.raise_for_status()
        obj=r.json()
    except httpx.HTTPStatusError as e:
        raise SpeechError('sarvam_http_'+str(e.response.status_code)) from None
    except httpx.TimeoutException:
        raise SpeechError('sarvam_timeout') from None
    except httpx.RequestError:
        raise SpeechError('sarvam_network') from None
    except (ValueError, TypeError):
        raise SpeechError('sarvam_invalid_response') from None
    if not isinstance(obj,dict) or not isinstance(obj.get('transcript'),str):
        raise SpeechError('sarvam_invalid_response')
    text=obj['transcript'].strip()
    code=str(obj.get('language_code') or '').lower()
    probability=obj.get('language_probability')
    # Do not discard code-mixed or native-script speech on uncertain language ID.
    # Reject clearly unsupported speech; avoid false triggers from silence.
    if code and code.split('-')[0] not in ('en','hi','pa','ur','unknown') and isinstance(probability,(int,float)) and probability>=.85:
        text=''
    if unsupported_script(text): text=''
    LOG.info('YUJI_STT provider=sarvam status=%s elapsed_ms=%d', 'ok' if text else 'empty', int((time.monotonic()-start)*1000))
    return text[:4000]

def groq_transcribe(data):
    r=cloud().audio.transcriptions.create(file=('speech.wav',data),model=os.getenv('GROQ_STT_FALLBACK_MODEL','whisper-large-v3'),temperature=0,response_format='verbose_json')
    text=r.text.strip()
    if no_speech(r) or not supported_speech_language(r) or unsupported_script(text): return ''
    return text

def ordinary_speech(data):
    try:
        return sarvam_transcribe(data)
    except SpeechError as exc:
        LOG.warning('YUJI_STT provider=sarvam status=error reason=%s',str(exc))
        # Explicit opt-in only: audio otherwise goes to one provider. Empty
        # transcripts are silence/unclear speech, not a reason to upload twice.
        if os.getenv('YUJI_STT_FALLBACK','false').lower()!='true': raise
        start=time.monotonic()
        text=groq_transcribe(data)
        LOG.info('YUJI_STT provider=groq_fallback status=%s elapsed_ms=%d','ok' if text else 'empty',int((time.monotonic()-start)*1000))
        return text

def transcribe(data, private=False, control=False):
    if len(data)>1_100_000: raise ValueError('Audio too long')
    with wave.open(io.BytesIO(data),'rb') as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate()) != (1,2,16000): raise ValueError('Expected mono 16 kHz WAV')
        if not 1600 <= w.getnframes() <= 480000: raise ValueError('Audio length invalid')
        pcm=w.readframes(w.getnframes())
    if private or control:
        from vosk import KaldiRecognizer
        grammar=['stop','cancel','cancel task','stop task','wait','pause','pause task','hold on','repeat','repeat that','say it again','[unk]'] if control else ['zero','one','two','three','four','five','six','seven','eight','nine','oh','cancel','stop','pause','wait','repeat','[unk]']
        rec=KaldiRecognizer(local_model(),16000,json.dumps(grammar))
        if control: rec.SetWords(True)
        pieces=[]; words=[]
        for i in range(0,len(pcm),8000):
            if rec.AcceptWaveform(pcm[i:i+8000]):
                result=json.loads(rec.Result()); pieces.append(result.get('text','')); words.extend(result.get('result',[]))
        result=json.loads(rec.FinalResult()); pieces.append(result.get('text','')); words.extend(result.get('result',[]))
        if control and (not words or any(w.get('conf',0)<.80 or w.get('word')=='[unk]' for w in words)): return ''
        return ' '.join(pieces).strip()
    # Quiet captures are ignored before making a network request. Private
    # digits and busy cancellation use the local path above, never this one.
    samples=array('h'); samples.frombytes(pcm)
    if __import__('sys').byteorder!='little': samples.byteswap()
    if not samples or math.sqrt(sum(x*x for x in samples)/len(samples)) < 65:
        return ''
    text=ordinary_speech(data)
    if text.casefold().strip(' .!?') in ('thank you for watching','thanks for watching','subscribe','to be continued'): return ''
    return text
