"""Low-risk defaults, context-aware repairs and bounded search alternatives."""
import re
import unicodedata

def meaningful_words(value):
    return set(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKC',value).casefold()))-{'the','of','in','at','india','indian','junction','jn'}

def location_query(value):
    return re.sub(r'^(?:please\s+)?(?:deliver(?:\s+it)?\s+to|send(?:\s+it)?\s+to|delivery\s+at)\s+','',value.strip(' .!?'),flags=re.I)

def exact_place(rows, query, label):
    """Prefer one exact primary locality; never pick an arbitrary first result."""
    q=meaningful_words(location_query(query)); matches=[]
    for row in rows:
        primary=re.split(r'[,\n]',label(row),maxsplit=1)[0]
        p=meaningful_words(primary)
        if q and p==q:
            matches.append(row)
    return matches[0] if len(matches)==1 else None

def unsupported_script(text):
    return any('\u0400'<=c<='\u052f' for c in text)

def no_speech(result):
    segs=getattr(result,'segments',None) or []
    def get(s,k,d): return s.get(k,d) if isinstance(s,dict) else getattr(s,k,d)
    return bool(segs) and all(get(s,'no_speech_prob',0)>.60 and get(s,'avg_logprob',0)<-.65 for s in segs)


def exact_product(requirement, query, products):
    """Fast path for unambiguous full-name matches, not loose similarity guesses."""
    from decimal import Decimal, InvalidOperation
    if re.search(r'\d|₹|\b(?:under|below|less|budget|rupees?|without|free|no|not|organic|vegan|gluten|sugar|salt|allergy|cheapest|largest|smallest)\b',requirement,re.I): return None
    ignored={'a','an','one','pack','packet','packets','packs','please','order','add','get','me','any','standard','of','normal','regular','affordable'}
    norm=lambda v: meaningful_words(v)-ignored
    required=norm(requirement)|norm(query)
    if len(required)<2: return None
    matches=[p for p in products if isinstance(getattr(p,'name',None),str) and required==norm(p.name)]
    if not matches: return None
    try: return min(matches,key=lambda p:Decimal(p.price))
    except (InvalidOperation,TypeError): return None


def supported_speech_language(result):
    """Reject clear unsupported-language detections; missing metadata is not failure."""
    language=str(getattr(result,'language','') or '').lower().strip()
    return language in ('','en','english','hi','hindi','hinglish','pa','punjabi','ur','urdu')
