"""Explicit, thread-local workflow I/O. CLI stays unchanged outside voice sessions."""
import builtins
import contextvars
import re
from getpass import getpass as cli_getpass
from urllib.parse import urlsplit

session = contextvars.ContextVar('voice_session', default=None)

def check():
    s=session.get()
    if s is not None: s.check()
DIGITS = dict(zip('zero one two three four five six seven eight nine'.split(), '0123456789'))
DIGITS.update({'oh':'0','o':'0','shunya':'0','ek':'1','do':'2','teen':'3','char':'4','chaar':'4','paanch':'5','panch':'5','chhe':'6','saat':'7','aath':'8','nau':'9','शून्य':'0','एक':'1','दो':'2','तीन':'3','चार':'4','पाँच':'5','पांच':'5','छह':'6','सात':'7','आठ':'8','नौ':'9'})

def digits(text):
    parts = re.sub(r'[,.!?।-]+',' ',text.lower()).split()
    parts=[p.translate(str.maketrans('०१२३४५६७८९','0123456789')) for p in parts]
    if not parts: return ''
    if any(not (p.isascii() and p.isdigit()) and p not in DIGITS for p in parts): return ''
    return ''.join(DIGITS.get(p,p) for p in parts)

def command(text):
    t=' '.join(re.sub(r'[,.!?।]+',' ',text.casefold()).split())
    t=re.sub(r'^(?:bhai|yaar|hey yuji|yuji)\s+','',t)
    t=re.sub(r'\s+(?:bhai|yaar|please|zara)$','',t)
    if t in ('wait','pause','pause task','hold on','ruk','ruk ja','ruko','ruk jao','रुको','रुक जाओ'): return 'pause'
    if t in ('stop','cancel','cancel task','stop task','rehne de','bas','बस','रहने दो','बंद करो','नहीं रहने दो','nahi rehne de'): return 'cancel'
    if t in ('repeat','repeat that','say it again','phir se bolo','phir se bolna','dobara bolo','फिर से बोलो','दोबारा बोलो'): return 'repeat'
    return None

def normalize(text, kind):
    text = text.strip()
    if kind in ('digits','choice'):
        if kind=='choice':
            if text.lower().strip(' .!?') in ('more','more options','next options','aur','aur batao','और'): return 'more'
            text=re.sub(r'^(?:(?:please|go with|go for|choose|select|take|i choose|i want|option|number|the)\s+)+', '', text,flags=re.I)
            text=re.sub(r'\s+(?:wala|waala|वाला|number|bhai|yaar)$','',text.strip(' .!?'),flags=re.I)
            ordinals={'first':'1','second':'2','third':'3','fourth':'4','fifth':'5','pehla':'1','dusra':'2','doosra':'2','teesra':'3','पहला':'1','दूसरा':'2','तीसरा':'3','एक':'1','दो':'2','तीन':'3'}
            text=ordinals.get(text.lower().strip(' .!?'),text)
        return digits(text)
    if kind == 'yesno':
        t=' '.join(re.sub(r'[,.!?।]+',' ',text.casefold()).split())
        t=re.sub(r'\b(?:bhai|yaar)\b',' ',t); t=' '.join(t.split())
        return 'yes' if t in ('yes','confirm','yes confirm','yes please','haan','haa','han','ha','haan kar de','haa kar de','haan kar do','haa kar do','haan kar dijiye','haan theek hai','haan ji','ha ji','haan bilkul','yes go ahead','go ahead','हाँ','हां','हाँ कर दो','हां कर दो','हाँ कर दीजिए','हाँ जी','हां जी','हाँ बिल्कुल','ਹਾਂ') else 'no'
    return text

def ask(prompt='', kind='text', private=False):
    s = session.get()
    if s is None: return cli_getpass(prompt) if private else builtins.input(prompt)
    prompt=prompt.replace('Type yes:', 'Say yes to confirm, or no to cancel.').replace('type yes:', 'say yes to confirm, or no to cancel.').replace('(hidden; blank cancels)', '(say digits individually, or say cancel)')
    return normalize(s.ask(prompt,kind,private),kind)

def input(prompt=''):
    kind = 'yesno' if 'type yes' in prompt.lower() else 'choice' if 'number' in prompt.lower() and 'train number' not in prompt.lower() else 'text'
    return ask(prompt, kind)

def getpass(prompt=''):
    return ask(prompt, 'digits', True)

def print(*args, sep=' ', end='\n', **kwargs):
    s = session.get()
    if s is None: return builtins.print(*args,sep=sep,end=end,**kwargs)
    text = sep.join(map(str,args))
    if text.startswith('[timing]'): s.emit('metric', text=text); return
    u = urlsplit(text) if text.startswith(('https://','upi://')) else None
    if u and (u.hostname in ('m.uber.com','www.indianrail.gov.in') or (u.scheme=='upi' and u.netloc=='pay')):
        s.emit('link', url=text, label='Continue in Uber' if u.hostname=='m.uber.com' else 'Open railway enquiry' if u.scheme=='https' else 'Open UPI app'); return
    s.say(text)


def note(cli_text, user_text=None):
    """Keep developer-facing fixed messages out of voice; preserve CLI output."""
    s=session.get()
    if s is None: builtins.print(cli_text)
    elif user_text: s.say(user_text)
