"""Blinkit delivery locality selection using only visible, verified UI controls."""
import re
import logging
import unicodedata
import time
from yuji.voice_io import digits
from yuji.autonomy import location_query, exact_place
from yuji.intent_repairs import pin_attempt
from yuji.intelligence import same_locality

FIELD = 'input[placeholder="search delivery location" i]:visible'
RESULTS = '[class*="LocationSearchList__LocationDetailContainer"]:visible, [role="option"]:visible'
ADDRESS = '[class*="LocationBar__Address"]:visible'
WIDGET = '[class*="LocationBar__Container"]:visible'
LOG = logging.getLogger("uvicorn.error")
CHANGE = '[class*="LocationBar__Container"]:visible, [class*="LocationBar__Address"]:visible'

def clean_location(text):
    text = location_query(text)
    is_pin,pin = pin_attempt(text)
    if is_pin:
        if len(pin) == 6 and pin[0] != '0': return pin
        raise ValueError('PIN must have six digits')
    if not 3 <= len(text) <= 180: raise ValueError('Please say an area, landmark or six-digit PIN code.')
    return text

def words(text):
    return set(''.join(c if unicodedata.category(c)[0] in 'LMN' else ' ' for c in unicodedata.normalize('NFKC',text).casefold()).split()) - {'india','delivery','minutes','minute','mins','min','store','closed','select','location','search','login','cart','my','in','to','the'}

def conflicting_pins(a,b):
    pins=lambda text:set(re.findall(r'(?<!\d)[1-9]\d{5}(?!\d)',text or ''))
    x,y=pins(a),pins(b)
    return bool(x and y and x.isdisjoint(y))

def matching_header(header, selected, query):
    if conflicting_pins(header,selected) or conflicting_pins(header,query): return False
    if re.search(r'select location',header,re.I): return False
    # A selected result should share a specific locality token with the header.
    # Do not accept a broad query as a substitute for the selected locality.
    first = re.split(r'[,\n]',selected,maxsplit=1)[0] if selected else ''
    tokens=words(first)
    # Some results flatten the locality + city into one line. A repeated city
    # is not additional locality evidence. Preserve the complete primary name.
    if tokens and tokens <= words(header): return True
    # Results sometimes append city/state without line breaks while the header
    # shows only the requested locality. Require both selected and header to
    # contain the complete multi-word locality, not a shared city token.
    primary=words(re.split(r'[,\n]',query or '',maxsplit=1)[0])
    return bool(len(primary)>=2 and primary <= tokens and primary <= words(header))


def preferred_locality(rows, query):
    """Treat identical primary locality + duplicate city words as one area."""
    exact=exact_place(rows,query,str)
    if exact: return exact
    q=words(re.split(r'[,\n]',query,maxsplit=1)[0])
    if len(q)<2: return None
    matches=[r for r in rows if words(re.split(r'[,\n]',r,maxsplit=1)[0])==q]
    if len(matches)==1: return matches[0]
    if matches and len({frozenset(words(r)) for r in matches})==1: return min(matches,key=len)
    return None

class DeliveryLocation:
    def __init__(self,page,session,ask,say,pick):
        self.page=page; self.session=session; self.ask=ask; self.say=say; self.pick=pick; self.resolve=None; self.replan=None; self.allow_reprompt=True; self.checked_label=None; self.semantic_checks=set()
    def header(self):
        # Read only the actual location control, not arbitrary banner text. Some
        # responsive versions do not expose a semantic banner at all.
        for selector in (ADDRESS, WIDGET):
            target=self.page.locator(selector)
            if target.count()!=1: continue
            text=target.inner_text(timeout=3000).strip()
            if selector==WIDGET:
                text=re.sub(r'^(?:store closed|delivery in\s+\d+\s*(?:mins?|minutes?)|deliver to)\s*','',text,flags=re.I).strip()
            if text and not re.search(r'select location|choose location|search delivery location',text,re.I):
                return text
        return ''
    def store_closed(self):
        # Availability is independent of successful locality selection.
        for selector in (WIDGET, ADDRESS):
            widget=self.page.locator(selector)
            if widget.count()==1 and re.search(r'\bstore closed\b',widget.inner_text(timeout=3000),re.I): return True
        return False
    def field(self): return self.page.locator(FIELD)
    def observed(self):
        if self.field().count(): return None
        label=self.header()
        return label if isinstance(label,str) and label and words(label) else None
    def current(self):
        label=self.wait(self.observed,5)
        return (label,label) if label else None
    def matches(self,label,selected,query):
        if not label or conflicting_pins(label,selected) or conflicting_pins(label,query): return False
        if matching_header(label,selected,query): return True
        # Previously accepted widget label can be reused; never use a global
        # city match or a model answer in place of a visible location widget.
        if self.checked_label and self.checked_label==(label,selected,query): return True
        key=(label,selected,query)
        if key in self.semantic_checks or len(self.semantic_checks)>=3: return False
        self.semantic_checks.add(key)
        self.session.check()
        try: ok=same_locality(selected,label,query)
        except Exception as exc:
            LOG.info('YUJI_LOCATION semantic_check_unavailable error=%s',type(exc).__name__); return False
        self.session.check()
        if ok:
            self.checked_label=key
            LOG.info('YUJI_LOCATION verified method=equivalent_widget_label')
        return ok
    def verified(self,selected,query):
        label=self.observed()
        if label and (matching_header(label,selected,query) or self.checked_label==(label,selected,query)): return True
        if self.wait(lambda: self.field().count()==0 and matching_header(self.header(),selected,query),4): return True
        return self.matches(self.observed(),selected,query)
    def wait(self,fn,seconds=8):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            self.session.check()
            result=fn()
            if result: return result
            self.page.wait_for_timeout(150)
        return None
    def open(self):
        if self.wait(lambda:self.field().count()==1,2): return
        banner=self.page.get_by_role('banner')
        target=banner.get_by_text('Select Location',exact=True)
        if target.count()!=1 or not target.is_visible():
            # Prefer the enclosing location widget; address only if container absent.
            target=self.page.locator(WIDGET)
            if target.count()==0: target=self.page.locator(ADDRESS)
        if target.count()!=1 or not target.is_visible(): raise ValueError('Delivery location selector not recognized.')
        self.session.check(); target.click(timeout=5000)
        if not self.wait(lambda:self.field().count()==1): raise ValueError('Delivery location selector not recognized.')
    def suggestions(self):
        rows=self.page.locator(RESULTS)
        values=[]
        for row in rows.all():
            label=row.inner_text(timeout=1500).strip()
            if label and len(label)<=500: values.append(label)
        return values if values else None
    def set(self,query):
        self.open(); original=query; attempted=[]; alternatives=[]
        for attempt in range(3):
            try: query=clean_location(query)
            except ValueError:
                if not self.allow_reprompt: raise
                query=self.ask('Please say all six PIN code digits, one at a time, or tell me your area and city.'); continue
            field=self.field()
            if field.count()!=1: raise ValueError('Delivery location selector not recognized.')
            field.fill(''); self.page.wait_for_timeout(200); field.fill(query)
            # Debounce and wait for a stable set of visible choices. Never click first blindly.
            self.page.wait_for_timeout(700)
            rows=self.wait(self.suggestions)
            if rows:
                self.page.wait_for_timeout(300); rows=self.suggestions() or []
            if rows:
                # Collapse equivalent locality labels, not distinct landmarks.
                selected=preferred_locality(rows,query) or (self.resolve(rows[:8],query) if self.resolve else (rows[0] if len(rows)==1 else self.pick(rows[:8],lambda x:' '.join(x.splitlines()))))
                if not self.resolve and len(rows)==1 and not preferred_locality(rows,query) and self.ask('Blinkit found '+ ' '.join(selected.splitlines())+'. Use this delivery area?','yesno')!='yes':
                    query=self.ask('Which area or PIN code should I use instead?'); continue
                current=self.page.locator(RESULTS)
                matches=[r for r in current.all() if r.inner_text(timeout=1500).strip()==selected]
                if len(matches)!=1: raise ValueError('Delivery location results changed.')
                self.session.check(); matches[0].click(timeout=5000)
                ready=self.wait(lambda:self.field().count()==0 and matching_header(self.header(),selected,query),6)
                if not ready: ready=self.matches(self.observed(),selected,query)
                if not ready and not self.allow_reprompt and not self.observed():
                    # Check again after a read-only reload, without selecting an address again.
                    self.page.reload(wait_until='domcontentloaded',timeout=15000)
                    ready=self.wait(lambda:self.field().count()==0 and matching_header(self.header(),selected,query),6)
                    if not ready: ready=self.matches(self.observed(),selected,query)
                LOG.info('YUJI_LOCATION selection_result verified=%s selector_open=%s widget_present=%s',bool(ready),bool(self.field().count()),bool(self.header()))
                if not ready:
                    # No blind second click. The next spoken locality can resume the pending order.
                    raise ValueError('Blinkit did not verify the selected delivery location.')
                self.say('Great, I’ll use '+selected.splitlines()[0]+'.')
                return selected,query
            attempted.append({'query':query,'results':[]})
            if self.replan and attempt<2 and not query.isdigit():
                if not alternatives: alternatives=[x for x in self.replan(original,attempted) if x not in {a['query'] for a in attempted}]
                if alternatives: query=alternatives.pop(0); continue
            if attempt<2:
                if not self.allow_reprompt: continue
                query=self.ask('I couldn’t find that area. Could you tell me a nearby landmark or the PIN code?')
        raise ValueError('Could not find a delivery location.')
