"""Voice workflows run on one dedicated browser-owner thread; no terminal input."""
import os, re, time, logging
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright, expect, Error as BrowserError
from yuji.friendly import live_summary, clock, spoken_date
from yuji.voice_io import ask, print, getpass, digits
from yuji.voice_agent import route, station_options, filter_departures
from yuji.railway import RailRadar, RailRadarError, journey_date, choose, show, PNR_URL
from yuji.uber import geocode, ride_link, Place
from yuji.device_location import Fix, reverse, saved_match
from yuji.blinkit import Blinkit
from yuji.location import DeliveryLocation, matching_header
from yuji.checkout import open_cart, login, otp, OTP_SELECTOR, PHONE_SELECTOR
from yuji.payment import Checkout, exact, unique_click, bill_gap
from yuji.cart_state import cart_items, matches_cart
from yuji.qr import decode, validate_uri
from yuji.agent import shopping_plan, select_product
from yuji.intelligence import ack, queries, choose_entity, history_answer
from yuji.state import Journal
from yuji.contextual import interrupt, edit_decision
from yuji.conversation import MODES, ONBOARD, preference, turn_mode, fallback_ack, greeting, changed, locale
import httpx

class VoiceFlow:
    def __init__(self,s):
        self.s=s; self.p=None; self.context=None; self.page=None; self.checkout=None; self.rail=None; self.http=None; self.previous={}; self.payment_pending=False; self.delivery_area=None; self.stage="understand"; self.cart_uncertain=False; self.resume_expected=None; self.pending_shopping=None; self.awaiting_delivery=False
        self.journal=None; self.task=None; self.outcome='incomplete'; self.more_rail=[]; self.fix=None; self.geo_address=None; self.location_requested=False; self.explicit_delivery=False; self.address_warning=''; self.pending_delivery_query=None; self.checkout_pending=False
        self.preferred_language='auto'; self.language_mode='en-IN'; self.service_context={}; self.paused_services={}; self.active_service=None; self.paused_unrouted=None; self.resuming_unrouted=False
        self.ack_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='yuji-ack'); self.ack_future=None
    def attach_journal(self):
        self.journal=Journal(os.getenv('YUJI_STATE_DB','/profile/yuji-state.sqlite3'))
        self.s.context_observer=lambda kind,data:self.record(kind,data)
        self.s.preference_handler=self.set_preference
        self.s.interrupt_handler=lambda text,kind,prompt: bool(self.task) and interrupt(text,kind,prompt,self.stage)
        saved_language=self.journal.flag('voice_language')
        if saved_language in MODES: self.preferred_language=saved_language
        self.set_turn_language(turn_mode(self.preferred_language,''))
        self.cart_uncertain=bool(self.journal.flag('cart_uncertain')); self.payment_pending=bool(self.journal.flag('payment_pending'))
        previous=self.journal.flag('previous'); self.previous=previous if isinstance(previous,dict) else {}
        pending=self.journal.flag('pending_shopping'); self.pending_shopping=pending if isinstance(pending,dict) else None
        self.awaiting_delivery=bool(self.journal.flag('awaiting_delivery'))
        self.checkout_pending=bool(self.journal.flag('checkout_pending'))
        saved_cart=self.journal.flag('checkout_items')
        if self.checkout_pending and isinstance(saved_cart,list):
            self.resume_expected=tuple(tuple(r) for r in saved_cart if isinstance(r,list) and len(r)==3 and isinstance(r[0],str) and isinstance(r[1],str) and isinstance(r[2],int) and r[2]>0) or None
        saved=self.journal.flag('service_context'); self.service_context=saved if isinstance(saved,dict) else {}
        saved=self.journal.flag('paused_services'); self.paused_services=saved if isinstance(saved,dict) else {}
        saved=self.journal.flag('paused_unrouted'); self.paused_unrouted=saved if isinstance(saved,str) else None
        more=self.journal.flag('more_rail'); self.more_rail=more if isinstance(more,list) else []
    def set_turn_language(self,mode):
        if mode not in MODES[:-1]: return
        self.language_mode=mode
        self.s.language_mode=mode
        self.s.emit('language',language=locale(mode),mode=mode)
    def set_preference(self,mode):
        if mode not in MODES: raise ValueError('Invalid language preference')
        self.preferred_language=mode
        self.journal.flag('voice_language',mode)
        self.set_turn_language('en-IN' if mode=='auto' else mode)
        logging.getLogger('uvicorn.error').info('YUJI_LANGUAGE preference=%s',mode)
    def onboard(self):
        """Ask once per persistent profile. An actual first task is not discarded."""
        if self.journal is None: self.attach_journal()
        if self.journal.flag('voice_language') in MODES: return None
        answer=self.s.ask(ONBOARD)
        mode=preference(answer,onboarding=True)
        self.set_preference(mode or 'auto')
        if mode:
            self.say(changed(mode)); return None
        return answer
    def greeting(self): return greeting(self.language_mode)
    def record(self,kind,data):
        if self.journal and self.task: self.journal.event(self.task,kind,data)
    @property
    def stage(self): return self._stage
    @stage.setter
    def stage(self,value):
        self._stage=value
        if getattr(self,'journal',None) and self.task:
            self.journal.update(self.task,stage=value); self.record('stage',value)
    def flags(self):
        if self.journal:
            self.journal.flag('cart_uncertain',self.cart_uncertain); self.journal.flag('payment_pending',self.payment_pending)
            from yuji.state import scrub
            self.journal.flag('checkout_pending',self.checkout_pending); self.journal.flag('checkout_items',scrub(self.resume_expected) if self.checkout_pending and self.resume_expected else False)
            self.journal.flag('service_context',scrub(self.service_context)); self.journal.flag('paused_services',scrub(self.paused_services)); self.journal.flag('paused_unrouted',scrub(self.paused_unrouted) if self.paused_unrouted else False)
            self.journal.flag('previous',scrub(self.previous)); self.journal.flag('pending_shopping',scrub(self.pending_shopping) if self.pending_shopping else False); self.journal.flag('awaiting_delivery',self.awaiting_delivery); self.journal.flag('more_rail',scrub(self.more_rail[:30]))
    def mark(self,status,data=None):
        self.outcome=status
        if data is not None: self.record('verified_result',data)
    def retry_read(self,fn):
        for attempt in range(2):
            self.s.check()
            try: return fn()
            except (BrowserError,AssertionError,httpx.TransportError,RuntimeError) as e:
                # Never retry cancellations or provider auth/quota/validation failures.
                if isinstance(e,RailRadarError) or type(e).__name__=='Cancelled' or attempt or isinstance(e,RuntimeError) and 'network error' not in str(e).lower(): raise
                self.record('retry',{'stage':self.stage,'attempt':attempt+2,'error':type(e).__name__})
    def lookup(self,fn,query,kind,initial_empty=False):
        """Bounded read-only entity recovery; never guesses a result or retries a write."""
        attempts=[{'query':query,'results':[]}] if initial_empty else []; variants=[query]
        for attempt in range(1 if initial_empty else 0,3):
            self.s.check()
            if attempt>=len(variants):
                variants.extend(q for q in queries(f'{kind}: {query}',query,attempts) if q not in variants)
                if attempt>=len(variants): break
            current=variants[attempt]
            try: rows=fn(current)
            except (httpx.TransportError,RuntimeError) as e:
                if isinstance(e,RailRadarError) or isinstance(e,RuntimeError) and 'network error' not in str(e).lower(): raise
                self.record('retry',{'stage':self.stage,'query':current,'attempt':attempt+1,'error':type(e).__name__}); attempts.append({'query':current,'error':'network error'}); continue
            if rows: return rows
            attempts.append({'query':current,'results':[]}); self.record('retry',{'stage':self.stage,'query':current,'attempt':attempt+1,'reason':'no matches'})
        return []
    def entity(self,rows,query,describe,kind):
        if not rows: raise ValueError('No matching records')
        idx=choose_entity(query,[describe(r) for r in rows],kind)
        if idx is not None:
            self.record('decision',{'kind':kind,'query':query,'selected':describe(rows[idx])}); return rows[idx]
        return self.pick(rows,describe)
    def close(self):
        self.ack_pool.shutdown(wait=False,cancel_futures=True)
        if self.context: self.context.close()
        if self.p: self.p.stop()
        if self.rail: self.rail.http.close()
        if self.http: self.http.close()
        if self.journal: self.journal.close()
    def say(self,text): self.s.say(text)
    def result(self,text):
        self.say(text); self.record("result",text)
    def yes(self,text): return ask(text,'yesno')=='yes'
    def need(self,value,prompt): return value or ask(prompt)
    def pick(self,rows,describe):
        if not rows: raise ValueError('No matching results')
        for offset in range(0,len(rows),3):
            group=rows[offset:offset+3]
            for idx,row in enumerate(group,offset+1): self.say(f'Option {idx}: {describe(row)}')
            for attempt in range(3):
                val=ask(('Which option?' + (' Say more for other options.' if offset+3<len(rows) else '')) if not attempt else 'Please say an option number from '+str(offset+1)+' to '+str(offset+len(group))+'.','choice')
                if val=='more' and offset+3<len(rows): break
                if val.isdigit() and offset+1<=int(val)<=offset+len(group): return rows[int(val)-1]
            else: raise ValueError('Selection not understood')

        raise ValueError('Selection cancelled')
    def station(self,rows,q):
        rows=station_options(rows,q)
        if len(rows)==1:
            return rows[0]['code']
        return self.entity(rows,q,lambda r:r['name']+' '+r['code'],'railway station')['code']
    def railway(self,i):
        action=i.get('rail_action'); self.more_rail=[]
        if action in ('live','schedule'):
            n=digits(i.get('train') or '')
            if not i.get('train') or (n and len(n)!=5):
                self.previous={**i,'awaiting_train_number':True}
                self.say('Please tell me the full five-digit train number, or the train name.')
                self.mark('needs_input'); return
        if action=='pnr': self.say('I can take you to the official railway page to check your ticket status.'); self.s.emit('link',url=PNR_URL,label='Open PNR enquiry'); self.mark('handoff_prepared',{'kind':'PNR enquiry'}); return
        if self.rail is None: self.rail=RailRadar()
        api=self.rail
        if action=='between':
            a=i.get('origin'); b=self.need(i.get('destination'),'Which city or station are you going to?'); self.previous['destination']=b
            if not a or a.casefold()=='current':
                self.device_location(); a=self.geo_address.get('city') if self.geo_address else None
            a=self.need(a,'Which station or city are you leaving from?'); self.previous['origin']=a
            day=journey_date((i.get('day') or 'today').lower().strip(' .'))
            with ThreadPoolExecutor(max_workers=2) as pool:
                x=pool.submit(api.stations,a); y=pool.submit(api.stations,b); ra,rb=x.result(),y.result()
            if not ra: ra=self.lookup(api.stations,a,'railway station',True)
            if not rb: rb=self.lookup(api.stations,b,'railway station',True)
            a=self.station(ra,a); b=self.station(rb,b); data=self.retry_read(lambda:api.between(a,b,day)); self.previous.update(origin=a,destination=b,day=day)
            rows=filter_departures(data['trains'],i.get('departure_after'),i.get('departure_before')); self.say(f'I found {len(rows)} matching trains for {spoken_date(day)}. I can show the schedule, but I can’t check available seats yet.')
            def read(r):
                t,x,y=r['train'],r['from'],r['to']; return f'{t["name"]}, train {t["number"]}, leaves at {clock(x.get("departure"))} and arrives at {clock(y.get("arrival"))}.'
            for r in rows[:3]: self.say(read(r))
            if len(rows)>3: self.say('You can ask for more trains whenever you like.')
            self.more_rail=[read(r) for r in rows[3:]]; self.mark('completed',{'origin':a,'destination':b,'day':day,'results':[read(r) for r in rows[:20]],'scheduled_only':True})
        elif action in ('live','schedule'):
            n=self.need(i.get('train'),'Which train name or five digit number?')
            n=digits(n) or n
            if not re.fullmatch(r'[0-9]{5}',n):
                trains=self.lookup(api.trains,n,'train'); selected=trains[0] if len(trains)==1 else self.entity(trains,n,lambda r:r['name']+' '+str(r['number']),'train'); n=selected['number']
            self.previous.pop('awaiting_train_number',None); self.previous['train']=str(n)
            logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=railway action=%s train=%s',action,n)
            data=self.retry_read(lambda:getattr(api,action)(n))
            if action=='live':
                self.result(live_summary(data,self.language_mode)); self.mark('completed', {'train':str(n),'summary':live_summary(data)})
            else:
                t=data['train']; rows=data['route']; self.say(f'{t["name"]} has {len(rows)} scheduled stops. Here are the first five.')
                for r in rows[:5]: self.say(f'{r["station"]["name"]}, departure at {clock(r.get("departure"))}')
                self.more_rail=[f'{r["station"]["name"]}, arrival at {clock(r.get("arrival"))}, departure at {clock(r.get("departure"))}' for r in rows[5:]]
                if self.more_rail: self.say('Ask for more stops if you need them.')
                self.mark('completed',{'train':str(n),'name':t['name'],'stops':len(rows),'remaining':self.more_rail[:20]})
        elif action in ('board','stations','trains'):
            q=self.need(i.get('station') or i.get('train'),'Which station or train?')
            if action=='board':
                rows=api.board(self.station(api.stations(q),q))['trains']; self.say(f'I found {len(rows)} trains on the station’s board.')
                for r in rows[:5]:
                    t,stop,live=r['train'],r['stop'],r.get('live') or {}; at=live.get('expectedArrivalTime') or stop.get('arrival'); dep=live.get('expectedDepartureTime') or stop.get('departure')
                    self.say(f'{t["name"]}, arrival at {clock(at)}, departure at {clock(dep)}.')
            else:
                rows=getattr(api,action)(q); self.say(f'I found {len(rows)} matches.')
                for r in rows[:5]: self.say(f'{r.get("name","Unknown")}, {r.get("code",r.get("number",""))}.')
        else: self.say('Please ask for a train schedule, live tracking or trains between stations.'); return
        if self.outcome=='incomplete': self.mark('completed',{'action':action,'count':len(rows),'records':rows[:10]})
    def device_location(self):
        if self.location_requested: return self.fix
        self.location_requested=True
        if os.getenv('YUJI_DEVICE_LOCATION','false').lower()!='true': return None
        fix=self.s.request_location()
        if not isinstance(fix,Fix): return None
        self.fix=fix
        if self.http is None: self.http=httpx.Client(timeout=10)
        try: self.geo_address=reverse(fix,self.http)
        except (httpx.HTTPError,ValueError,TypeError,KeyError): self.geo_address=None
        return self.fix
    def share_blinkit_fix(self):
        # Only the Blinkit origin receives the user's consented device coordinates.
        if self.fix and self.context:
            self.context.set_geolocation(self.fix.playwright())
            self.context.grant_permissions(['geolocation'],origin='https://blinkit.com')
    def clear_blinkit_fix(self):
        if self.context:
            self.context.clear_permissions()
            self.context.set_geolocation(None)
    def select_delivery_address(self,entries):
        if not entries: return None
        if self.fix and not self.explicit_delivery:
            try: selected=saved_match(entries,self.fix,self.http)
            except (httpx.HTTPError,ValueError,TypeError,KeyError): selected=None
            if selected: return selected
            # One saved address may still be a different apartment or a distant address.
            # Final review explicitly names it; when GPS disagrees require a choice instead.
            if len(entries)==1:
                self.address_warning='I couldn’t match this saved address to your current location. Please confirm that this is where you want the order delivered. '
                return entries[0]
        if len(entries)==1: return entries[0]
        if self.delivery_area:
            selected,query=self.delivery_area
            matching=[row for row in entries if matching_header(row[1],selected,query)]
            if len(matching)==1: return matching[0]
        return self.pick(entries,lambda r:r[0]+', '+r[1])
    def uber(self,i):
        a=i.get('pickup')
        if not a and i.get('pickup_required'):
            a=ask('Where should the ride pick you up?')
        a=a or 'current'; b=self.need(i.get('destination'),'Where are you going?'); self.previous['destination']=b
        self.previous['pickup']=a; self.previous['pickup_required']=a.lower().strip(' .') not in ('current','current location','my current location','my location')
        if self.http is None: self.http=httpx.Client(timeout=10)
        current=a.lower().strip(' .') in ('current','current location','my current location','my location')
        if current: self.device_location()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(geocode,b,self.http); g=None if current else pool.submit(geocode,a,self.http); ends=f.result(); starts=g.result() if g else []
        if not ends: ends=self.lookup(lambda q:geocode(q,self.http),b,'ride destination',True)
        if not current and not starts: starts=self.lookup(lambda q:geocode(q,self.http),a,'ride pickup',True)
        start=None if current else self.entity(starts,a,lambda p:p.address,'ride pickup')
        if current and self.fix and self.fix.accuracy<=75:
            start=Place(self.fix.latitude,self.fix.longitude,self.geo_address['label'] if self.geo_address else 'Current location')
        end=self.entity(ends,b,lambda p:p.address,'ride destination')
        self.mark('handoff_prepared',{'destination':end.address,'booking_confirmed':False}); self.s.emit('link',url=ride_link(os.environ['UBER_CLIENT_ID'],end,start),label='Continue in Uber'); self.say(f'Your ride to {end.address} is ready to review in Uber, from {start.address if start else "your current location"}. Check the pickup, fare and confirm there.')
    def browser(self):
        if self.page: return
        self.p=sync_playwright().start(); profile=os.getenv('YUJI_PROFILE_DIR','/profile'); os.makedirs(profile,exist_ok=True)
        headless=os.getenv('HEADLESS','false').lower()=='true'
        self.context=self.p.chromium.launch_persistent_context(profile,headless=headless,**({'viewport':{'width':1280,'height':800}} if headless else {'no_viewport':True,'args':['--start-maximized']}))
        self.page=self.context.pages[0] if self.context.pages else self.context.new_page()
    def shopping(self,goal,plan=None,delivery_location=None,add_only=False):
        if self.payment_pending: self.say('A payment was initiated in this session. Check its status before starting another order.'); return
        if self.cart_uncertain:
            self.stage='cart'; self.browser(); self.page.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
            if self.page.get_by_role('banner').get_by_text('My Cart',exact=True).count()==1 and self.page.get_by_role('banner').get_by_text(re.compile(r'\d+ items?\s*₹')).count()==0:
                # Open the cart and require an explicit empty-cart message; never infer from header alone.
                target=self.page.get_by_role('banner').get_by_text('My Cart',exact=True); self.s.check(); target.click(timeout=5000)
                empty=self.page.get_by_text(re.compile(r'^(?:Your cart is empty|Your cart is currently empty|You have no items in your cart)$',re.I)).filter(visible=True)
                try: expect(empty).to_be_visible(timeout=3500); self.cart_uncertain=False
                except (AssertionError,BrowserError): pass
            if self.cart_uncertain:
                self.say('There may be items left in your Blinkit cart. Say check my cart to hear what is there. I won’t add duplicates.'); return
        self.stage='plan'; plan=plan or shopping_plan(goal)
        if plan['question']:
            # Model output is not automatically a user-facing question. Replan with safe defaults.
            plan=shopping_plan(goal+' (Use one standard pack unless quantity or size is explicitly specified. Only ask if product identity or a hard constraint is unresolved.)')
        if plan['question']:
            q=plan['question']
            if 'clarifying question' in q.lower(): q='Which product did you mean?'
            reply=ask(q); plan=shopping_plan(goal+' Clarification: '+reply)
        if plan['question']: self.say('I still couldn’t identify the product. Tell me its name or brand.'); return
        self.pending_shopping={'site':'blinkit','goal':goal,'plan':plan,'add_only':add_only}; self.flags(); self.record('shopping_plan',plan)

        self.stage='open_blinkit'; self.explicit_delivery=bool(delivery_location); self.browser(); p=self.page
        for attempt in range(2):
            self.s.check()
            try: p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000); break
            except BrowserError:
                if attempt: raise
        checkout=Checkout(p,dry_run=True); self.checkout=checkout; blinkit=Blinkit(p)
        self.stage='location'
        # First user-facing shopping step: delivery locality, before any product lookup.
        location=DeliveryLocation(p,self.s,ask,self.say,self.pick); location.resolve=lambda rows,q:self.entity(rows,q,str,'delivery locality'); location.replan=lambda q,attempts:queries(q,q,attempts)
        if delivery_location and delivery_location.casefold()=='current':
            delivery_location=None
        if delivery_location:
            current=location.current()
            if isinstance(current,tuple) and len(current)==2 and location.matches(current[0],delivery_location,delivery_location):
                self.delivery_area=current; delivery_location=None
        if not self.delivery_area and not delivery_location:
            current=location.current()
            if isinstance(current,tuple) and len(current)==2: self.delivery_area=current
        if not delivery_location and not self.delivery_area: self.device_location()
        gps_query=self.geo_address['query'] if self.geo_address and not delivery_location and not self.delivery_area else None
        # Never silently change store/location with an existing cart.
        cart_visible=p.get_by_role('banner').get_by_text(re.compile(r'^\d+ items?\s*₹[\d,.]+$',re.I)).count()==1
        if delivery_location or not self.delivery_area or not location.verified(*self.delivery_area):
            if (self.resume_expected or cart_visible) and (delivery_location or not self.delivery_area):
                self.say('Your cart still has items. Finish or review it before changing the delivery area.'); return
            self.awaiting_delivery=True; self.flags()
            query=delivery_location or gps_query or (self.delivery_area[1] if self.delivery_area else self.pending_delivery_query) or ask('Where should I deliver your groceries? Say your area and city, or PIN code.')
            self.pending_delivery_query=query
            self.delivery_area=None
            if gps_query and not delivery_location: self.share_blinkit_fix()
            location.allow_reprompt=False
            try: self.delivery_area=location.set(query)
            finally:
                if gps_query and not delivery_location: self.clear_blinkit_fix()
            self.awaiting_delivery=False; self.pending_delivery_query=None; self.flags(); self.record('location_verified',{'verified':True})
        else: pass  # already verified; no repeated locality announcement
        self.awaiting_delivery=False; self.flags()
        if location.store_closed() is True or 'store closed' in location.header().lower(): self.say('Blinkit shows the store is currently closed for this area. No order started.'); return
        self.record('location_ready_for_search',{'verified':True})
        logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=search location_verified=true')
        self.say('I’ll look for your items now. This may take a moment.')
        expected=list(self.resume_expected or ())
        # If an existing cart is visible, check it before adding anything. Do not silently buy its contents.
        existing=p.get_by_role('banner').get_by_text(re.compile(r'^\d+ items?\s*₹[\d,.]+$',re.I))
        if expected or existing.count()==1:
            self.stage='cart'; open_cart(p); current=cart_items(p.locator('body').inner_text())
            if not matches_cart(current,expected):
                description=', '.join(f'{q} {n}, {z}' for n,z,q,_ in current)
                if not current: raise ValueError('Existing cart contents not verified')
                # New additions are reversible; review the entire cart before payment.
                expected=[(n,z,q) for n,z,q,_ in current]; self.resume_expected=tuple(expected)
            p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
            if not location.verified(*self.delivery_area): self.stage='location'; raise ValueError('Delivery area changed')
        for item_index,req in enumerate(plan['items']):
            # Keep the unfinished item (not credentials or completed items) for spoken corrections.
            self.pending_shopping={'site':'blinkit','goal':goal,'query':req['query'],'requirement':req['requirement'],'plan':{'question':None,'items':plan['items'][item_index:]},'add_only':add_only}; self.flags()
            self.stage='search'; self.s.check(); item=None; result={}; completed_search=False; products=[]
            variants=[req['query']]+[q for q in req.get('alternatives',[]) if q!=req['query']]
            attempts=[]
            for idx in range(3):
                self.stage='search'; self.s.check()
                if idx>=len(variants):
                    variants.extend(q for q in queries(req['requirement'],req['query'],attempts) if q not in variants)
                    if idx>=len(variants): variants.append(req['query'])
                query=variants[idx]; self.record('search_attempt',{'attempt':idx+1,'query':query})
                if idx:
                    p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
                    if not location.verified(*self.delivery_area):
                        self.stage='location'
                        if self.cart_uncertain or expected: raise ValueError('Location changed after cart mutation')
                        # One read-only reload to recover a transient location widget.
                        p.reload(wait_until='domcontentloaded',timeout=15000)
                        if not location.verified(*self.delivery_area):
                            self.awaiting_delivery=True; self.flags()
                            raise ValueError('Delivery area lost during search recovery; original shopping plan retained')
                    self.stage='search'
                logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=search attempt=%s',idx+1)
                try: products=blinkit.search(query)
                except (BrowserError,AssertionError):
                    attempts.append({'query':query,'error':'search unavailable'}); continue
                completed_search=True
                attempts.append({'query':query,'results':[x.public() for x in products[:30]]})
                if not products: continue
                self.stage='select'; requirement=req['requirement'] if len(plan['items'])>1 else req['requirement']+'; original request: '+goal
                result=select_product(requirement,products)
                item=next((x for x in products if x.id==result.get('id')),None)
                self.record('product_decision',{'requirement':req['requirement'],'decision':result,'selected':item.public() if item and hasattr(item,'public') else None})
                if item: break
            if not item:
                if not completed_search: self.stage='search'; raise ValueError('No verified search results')
                reason=result.get('reason','')
                if products and isinstance(reason,str) and reason.endswith('?') and reason.lower()!='clarifying question?':
                    detail=ask(reason); result=select_product(req['requirement']+' '+detail,products); item=next((x for x in products if x.id==result.get('id')),None)
                if not item: self.say('I couldn’t find '+req['query']+' right now. You can tell me a different brand or flavour.'); return
            qty=req['packs']
            if any(n==item.name and z==item.size for n,z,_ in expected):
                self.pending_shopping={'site':'blinkit','goal':goal,'plan':{'question':None,'items':plan['items'][item_index+1:]},'add_only':add_only} if item_index+1<len(plan['items']) else None
                self.checkout_pending=bool(expected and not add_only); self.flags()
                self.say(f'{item.name} is already in your cart. I haven’t added it twice.'); continue
            self.stage='add'; self.s.check(); self.cart_uncertain=True; self.resume_expected=None; self.flags(); self.record('mutation_started',{'name':item.name,'size':item.size,'quantity':qty})
            logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=add mutation_started=true')
            if not blinkit.add(item): raise ValueError('Addition not verified. Check existing cart before retrying.')
            self.stage='quantity'
            if qty>1 and not blinkit.quantity(item,qty): self.say('I couldn’t set the quantity safely. Your cart may contain the first pack.'); return
            expected.append((item.name,item.size,qty))
            self.stage='cart'; open_cart(p)
            if not matches_cart(cart_items(p.locator('body').inner_text()),expected): raise ValueError('Cart differs from requested items')
            self.cart_uncertain=False; self.resume_expected=tuple(expected); self.checkout_pending=bool(expected and not add_only); self.pending_shopping={'site':'blinkit','goal':goal,'plan':{'question':None,'items':plan['items'][item_index+1:]},'add_only':add_only} if item_index+1<len(plan['items']) else None; self.flags(); self.record('verified_cart',expected)
            self.say(f'I’ve added {qty} {item.name}, {item.size}, to your cart.')
            if req is not plan['items'][-1]:
                p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
                if not location.verified(*self.delivery_area): self.stage='location'; raise ValueError('Delivery area changed')
        self.pending_shopping=None; self.awaiting_delivery=False; self.checkout_pending=bool(expected and not add_only); self.flags()
        if add_only: self.mark('cart_verified',{'items':expected}); return
        if expected:
            self.mark('cart_verified',{'items':expected}); self.finish_cart(expected)
    def auth_state(self):
        p=self.page
        otp_count=p.locator(OTP_SELECTOR).count()
        if otp_count==4: return 'otp'
        if (isinstance(otp_count,int) and otp_count>0) or exact(p,'OTP Verification').is_visible() is True: return 'loading'
        if p.locator(PHONE_SELECTOR).is_visible() is True: return 'phone'
        if exact(p,'Login to Proceed').is_visible() is True: return 'login'
        if exact(p,'Select delivery address').is_visible() is True: return 'address'
        if exact(p,'Proceed To Pay').is_visible() is True: return 'bill'
        if exact(p,'Proceed').is_visible() is True: return 'proceed'
        return 'loading'
    def wait_checkout_state(self, allowed, attempts=60):
        # Poll actual visible controls, not a fixed sleep or an LLM guess.
        for _ in range(attempts):
            self.s.check(); state=self.auth_state()
            if state in allowed: return state
            self.page.wait_for_timeout(250)
        return None
    def authenticate_cart(self):
        p=self.page; self.stage='login'; state=self.auth_state()
        ready=('proceed','address','bill')
        if state=='loading': state=self.wait_checkout_state(ready+('login','phone','otp'))
        if state in ready: return True
        if state in ('login','phone'):
            # A malformed voice capture never causes an OTP submission or a
            # return to the general task router between capture attempts.
            if login(p,confirm=False) is False: return False
            if self.wait_checkout_state(('otp',))!='otp':
                self.say('I couldn’t find the verification screen. Your cart is saved.'); return False
            state='otp'
        if state=='otp':
            if otp(p,confirm=False) is False: return False
            self.say('I’ll check your sign-in and continue with your order.')
        # The OTP modal can close before cart/auth state is updated. Do not
        # treat disappearance alone as success or send another code.
        state=self.wait_checkout_state(ready)
        if not state and self.auth_state()=='loading':
            # Cart may have closed on successful login. Reopen once, read only.
            try: open_cart(p)
            except (BrowserError,AssertionError): pass
            state=self.wait_checkout_state(ready,attempts=20)
        if not state:
            self.say('I couldn’t confirm sign-in yet. Your cart is saved.'); return False
        logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=login verified=true next=address')
        return True
    def finish_cart(self,expected):
        p=self.page; checkout=Checkout(p,dry_run=True); self.checkout=checkout; self.address_warning=''
        self.resume_expected=tuple(expected); self.checkout_pending=True; self.flags()
        self.stage="cart"
        # A resumed login may already have an authentication modal open.
        # Never navigate away or resend an OTP merely to open the cart.
        auth_open=self.auth_state() in ('phone','otp')
        if not auth_open: open_cart(p)
        def verify():
            rows=cart_items(p.locator('body').inner_text());
            if not matches_cart(rows,expected): raise ValueError('Cart differs from requested items')
            return rows
        if not auth_open: verify()
        if not self.authenticate_cart(): return
        # Account login may merge in an existing cart: reverify before any approval.
        self.stage='cart'; verify()
        self.stage='address'; selected=None
        state=self.wait_checkout_state(('proceed','address','bill'))
        if state=='proceed':
            checkout.proceed(); state='address'
        if state=='address':
            from yuji.payment import saved_addresses
            entries=saved_addresses(p.locator('body').inner_text())
            if not entries: self.say('Your cart is ready, but Blinkit needs a complete delivery address. Adding a new full delivery address by voice isn’t supported yet. I’ll keep your cart ready.'); return
            selected=self.select_delivery_address(entries)
            if not selected: self.say('I’ll keep your cart ready until we have the right delivery address.'); return
            if entries!=saved_addresses(p.locator('body').inner_text()): raise ValueError('Address list changed')
            self.s.check(); unique_click(exact(p,selected[1]))
        if not self.wait_checkout_state(('bill',)):
            self.say('I couldn’t finish selecting the delivery address. I’ll stop before payment.'); return
        logging.getLogger('uvicorn.error').info('YUJI_PROGRESS stage=address verified=true next=bill')
        self.stage='bill'; verify(); bill=checkout.bill()
        if bill_gap(bill)!=0: self.say('I couldn’t confirm the total matches the charges. I haven’t requested payment.'); return
        text=p.locator('body').inner_text(); start=text.rfind('Delivering to '); end=text.find('Proceed To Pay',start)
        if start<0 or end<0: raise ValueError('Address not verified')
        address=text[start:end].split('Change')[0].strip(); amount=bill['Grand total']
        norm=lambda v: ' '.join(re.findall(r'\w+',v.casefold()))
        if selected and norm(selected[1]) not in norm(address):
            self.say('Blinkit is showing a different delivery address. I haven’t requested payment.'); return
        summary='; '.join(f'{q} of {n}, {z}' for n,z,q in expected)
        if not self.yes(f'{self.address_warning}Your order is {summary}. {address}. The total including charges is {amount} rupees. Shall I get the payment ready?'):
            self.checkout_pending=False; self.flags(); return
        # Approval applies only to the exact verified cart, full address and amount.
        verify(); current_bill=checkout.bill(); now=p.locator('body').inner_text(); a=now.rfind('Delivering to '); b=now.find('Proceed To Pay',a)
        if a<0 or b<0 or now[a:b].split('Change')[0].strip()!=address or current_bill!=bill:
            self.say('The delivery address or charges changed. I haven’t requested payment.'); return
        if os.getenv('YUJI_ENABLE_PAYMENT','false').lower()!='true': self.checkout_pending=False; self.flags(); self.say('Your cart is ready. This is a test, so I haven’t requested payment.'); self.mark('cart_verified',{'items':expected,'payment_requested':False}); return
        self.stage='payment'; self.s.check(); self.payment_pending=True; self.checkout_pending=False; self.flags(); unique_click(exact(p,'Proceed To Pay')); expect(exact(p,'Select Payment Method')).to_be_visible(timeout=15000)
        # Recheck address and item count on the payment page; full item identity was checked immediately before navigation.
        summary=p.locator('body').inner_text(); address_line=address.splitlines()[-1].strip()
        normalize=lambda t: re.sub(r'[^\w]+',' ',t.lower()).strip()
        if not normalize(address_line) or normalize(address_line) not in normalize(summary): self.say('Could not verify the delivery address on payment page. No payment initiated.'); return
        count=re.search(r'My Cart\s+(\d+) items?',summary,re.I)
        if not count or int(count.group(1))!=sum(q for _,_,q in expected): self.say('Payment page item count is not verified. No payment initiated.'); return
        # The immediately preceding explicit final-cart approval already authorizes preparing the payment link.
        candidates=[exact(f,'Generate QR') for f in p.frames]; candidates=[x for x in candidates if x.count()]
        if len(candidates)!=1:
            options=[exact(f,'UPI') for f in p.frames]; options=[x for x in options if x.count()==1 and x.is_visible()]
            if len(options)==1:
                unique_click(options[0]); candidates=[exact(f,'Generate QR') for f in p.frames]; candidates=[x for x in candidates if x.count()]
        if len(candidates)!=1: self.say('UPI QR control unavailable. No payment initiated.'); return
        self.s.check(); self.payment_pending=True; unique_click(candidates[0]); self.say('I’m getting your UPI payment ready.')
        values=[]
        for _ in range(8):
            self.s.check(); values=decode(p.screenshot(timeout=5000))
            if len(values)==1: break
            p.wait_for_timeout(350)
        if len(values)!=1: self.say('No unique QR decoded. Do not generate another request blindly.'); return
        params=validate_uri(values[0],amount); self.say(f'Payment request shows payee {params["pn"]} and {params["am"]} rupees. Verify both in your trusted UPI app. Never speak your PIN.')
        self.s.emit('link',url=values[0],label='Open UPI payment app'); self.say('Payment link ready. Payment is not yet confirmed.'); self.mark('payment_pending',{'amount':str(amount),'payment_confirmed':False})
    def edit_cart(self,request):
        if self.payment_pending or self.cart_uncertain:
            self.say('Please check the existing cart or payment before changing items.'); return
        self.stage='cart'; self.browser(); p=self.page
        if self.auth_state() in ('phone','otp'):
            self.say('Please finish or cancel sign-in before changing the cart.'); return
        p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
        loc=DeliveryLocation(p,self.s,ask,self.say,self.pick)
        area=self.delivery_area or loc.current()
        if not area or not loc.verified(*area):
            self.say('I couldn’t verify the delivery area. I haven’t changed the cart.'); return
        self.delivery_area=area; open_cart(p); rows=cart_items(p.locator('body').inner_text())
        actual=tuple((n,z,q) for n,z,q,_ in rows)
        if self.resume_expected and not matches_cart(rows,self.resume_expected):
            self.say('The cart has changed. Please review it before changing quantities.'); return
        edit=edit_decision(request,rows)
        if not edit:
            self.say('Which cart item and how many packs should remain? I haven’t changed anything.'); return
        name,size,old,desired=edit
        if old==desired:
            self.say('That quantity is already in your cart.'); return
        # Search from the verified store, then find an exact existing product card.
        was_checkout=self.checkout_pending; p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
        if not loc.verified(*area): raise ValueError('Delivery area changed before editing')
        from types import SimpleNamespace
        product=SimpleNamespace(name=name,size=size)
        blinkit=Blinkit(p); blinkit.search(name,existing_product=product)
        self.stage='quantity'; self.s.check(); self.cart_uncertain=True; self.checkout_pending=False; self.flags()
        if not blinkit.quantity(product,desired,expected_current=old):
            self.say('I couldn’t verify the quantity change. Please check your cart before retrying.'); return
        expected=tuple((n,z,desired if (n,z)==(name,size) else q) for n,z,q in actual if (n,z)!=(name,size) or desired)
        self.stage='cart'
        if expected:
            open_cart(p)
            if not matches_cart(cart_items(p.locator('body').inner_text()),expected): raise ValueError('Edited cart differs from expected contents')
        else:
            target=p.get_by_role('banner').get_by_text(re.compile(r'^My Cart$',re.I)); self.s.check(); unique_click(target)
            empty=p.get_by_text(re.compile(r'^(?:Your cart is empty|Your cart is currently empty|You have no items in your cart)$',re.I)).filter(visible=True)
            expect(empty).to_be_visible(timeout=5000)
        self.cart_uncertain=False; self.resume_expected=expected or None; self.checkout_pending=bool(expected and was_checkout); self.flags()
        self.record('verified_cart',expected); self.mark('cart_verified',{'items':expected})
        self.say(f'Your cart now has {desired} packs of {name}, {size}.' if desired else f'I removed {name}, {size}, from your cart.')
        if self.checkout_pending and not self.pending_shopping: self.finish_cart(expected)

    def cart_command(self,action):
        if self.payment_pending:
            self.say('A payment may already be active. Please check its status first.'); return
        if self.pending_shopping:
            self.say('Your shopping list is not finished yet. Say continue my order first.'); return
        self.stage='cart'; self.browser(); p=self.page
        # Resume the verified original order directly, including an open login modal.
        if self.checkout_pending and self.resume_expected and not self.cart_uncertain and self.delivery_area and self.auth_state() in ('phone','otp'):
            self.finish_cart(self.resume_expected); return
        # Cart may already be open; do not throw away the checkout state unnecessarily.
        if not self.delivery_area or not DeliveryLocation(p,self.s,ask,self.say,self.pick).verified(*self.delivery_area):
            p.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
            loc=DeliveryLocation(p,self.s,ask,self.say,self.pick)
            if not self.delivery_area:
                self.delivery_area=loc.current()
            if not self.delivery_area or not loc.verified(*self.delivery_area):
                self.stage='location'; self.say('I couldn’t verify the delivery area for this cart. I haven’t changed your items.'); return
        open_cart(p); rows=cart_items(p.locator('body').inner_text())
        actual=tuple((n,z,q) for n,z,q,_ in rows)
        if not actual: self.say('Your cart is empty or I couldn’t verify its contents.'); return
        if self.cart_uncertain:
            if not self.yes('Your cart has '+', '.join(f'{q} {n}, {z}' for n,z,q in actual)+'. Keep these items?'): return
        # A resumed order must match the original verified cart.
        if self.checkout_pending and self.resume_expected and not matches_cart(rows,self.resume_expected):
            self.say('Your cart changed since your order. Please review it before checkout.'); return
        # Explicit checkout requests review the live cart in the final approval, not twice.
        self.resume_expected=actual; self.cart_uncertain=False; self.pending_shopping=None; self.awaiting_delivery=False; self.flags()
        if action=='login' and not self.checkout_pending:
            if self.authenticate_cart():
                self.say('You’re signed in. Your cart is ready for checkout.'); self.mark('completed',{'signed_in':True})
            return
        self.device_location()
        # Existing cart locality takes precedence over the current device location.
        if self.geo_address and self.delivery_area and not matching_header(self.delivery_area[0],self.geo_address['query'].split(',')[0],self.geo_address['query']):
            self.explicit_delivery=True
        self.finish_cart(actual)

    def run(self,text):
        if self.journal is None: self.attach_journal()
        mode=preference(text)
        if mode:
            self.set_preference(mode); self.say(changed(mode)); return
        self.set_turn_language(turn_mode(self.preferred_language,text,self.language_mode))
        self.fix=None; self.geo_address=None; self.location_requested=False; self.explicit_delivery=False
        self.task=self.journal.start(text); self.outcome='incomplete'; self.stage='understand'; self.active_service=None; self.resuming_unrouted=False
        try:
            self.execute(text)
            self.s.check(); self.journal.update(self.task,status='needs_reconciliation' if self.outcome=='incomplete' and (self.cart_uncertain or self.payment_pending) else self.outcome)
        except BaseException as e:
            if type(e).__name__=='Paused' and self.stage=='understand' and not self.resuming_unrouted:
                self.paused_unrouted=text
            if type(e).__name__=='Cancelled' and not getattr(getattr(self.s,'closed',None),'is_set',lambda:False)():
                if self.active_service=='blinkit':
                    self.pending_shopping=None; self.awaiting_delivery=False; self.pending_delivery_query=None; self.checkout_pending=False
                elif self.active_service in ('railway','uber'):
                    self.paused_services.pop(self.active_service,None)
            self.journal.update(self.task,status='needs_reconciliation' if self.cart_uncertain or self.payment_pending else 'paused' if type(e).__name__ in ('Paused','ReplyTimeout') else 'cancelled' if type(e).__name__=='Cancelled' else 'failed'); self.record('error',{'stage':self.stage,'type':type(e).__name__,**({'status':e.status,'code':e.code} if isinstance(e,RailRadarError) else {})}); raise
        finally:
            if self.active_service in ('railway','uber'):
                self.service_context[self.active_service]=self.previous.copy()
                if self.outcome in ('completed','handoff_prepared','needs_input'): self.paused_services.pop(self.active_service,None)
                elif self.active_service in self.paused_services: self.paused_services[self.active_service]=self.previous.copy()
            self.flags(); self.task=None; self.fix=None; self.geo_address=None; self.active_service=None
    def execute(self,text):
        history=[r for r in self.journal.context() if r['id']!=self.task]
        relevant=[r for r in self.journal.find(text) if r['id']!=self.task and not any(x['id']==r['id'] for x in history)]
        context={'previous':self.previous,'pending_shopping':self.pending_shopping,'awaiting_delivery':self.awaiting_delivery,'verified_cart':self.resume_expected,'checkout_pending':self.checkout_pending,'payment_pending':self.payment_pending,'cart_uncertain':self.cart_uncertain,'history':self.journal.compact(history[:8]+relevant[:5]),'has_more_rail':bool(self.more_rail),'service_context':self.service_context,'paused_services':self.paused_services,'has_paused_unrouted':bool(self.paused_unrouted),'preferred_language':self.preferred_language,'current_language':self.language_mode}
        ack_start=time.monotonic(); ack_reason='empty'
        try:
            # A wall-clock deadline also covers slow DNS/connect/read phases.
            # Never queue multiple old acknowledgements after a slow provider.
            if self.ack_future is not None and not self.ack_future.done():
                raise TimeoutError('Previous acknowledgement still running')
            self.ack_future=self.ack_pool.submit(ack,text,{'previous':self.previous.copy(),'awaiting_delivery':self.awaiting_delivery,'checkout_pending':self.checkout_pending,'preferred_language':self.preferred_language,'current_language':self.language_mode})
            spoken=self.ack_future.result(timeout=1.5)
        except Exception as exc: spoken=''; ack_reason=type(exc).__name__
        ack_language=getattr(spoken,'language',None)
        if self.preferred_language=='auto' and ack_language in MODES[:-1]: self.set_turn_language(ack_language)
        elif ack_language in MODES[:-1] and ack_language!=self.preferred_language: spoken=''; ack_reason='language_mismatch'
        self.say(spoken or fallback_ack(self.language_mode))
        logging.getLogger('uvicorn.error').info('YUJI_ACK status=%s elapsed_ms=%d language=%s reason=%s','ok' if spoken else 'fallback',int((time.monotonic()-ack_start)*1000),self.language_mode,'-' if spoken else ack_reason)
        self.s.check()
        for attempt in range(2):
            try: i=route(text,context); break
            except ValueError:
                if attempt: raise
                self.record('retry',{'stage':'understand','attempt':2,'reason':'invalid structured plan'})
        tool=i['tool'];
        if tool in ('shopping','resume_shopping','cart_edit','cart','login','checkout','location','payment_status','payment_resolved'): self.active_service='blinkit'
        logging.getLogger('uvicorn.error').info('YUJI_ROUTE tool=%s action=%s',tool,i.get('rail_action') or '-')
        self.journal.update(self.task,plan=i,parent=i.get('parent_task') if any(r['id']==i.get('parent_task') for r in history) else None); self.record('decision',i); self.s.check()
        if self.preferred_language=='auto' and i.get('language') in MODES[:-1]: self.set_turn_language(i['language'])
        if tool=='language_preference':
            self.set_preference(i['preference']); self.say(changed(i['preference'])); self.mark('completed'); return
        # A location reply is a continuation, not a fresh grocery request. The
        # saved validated plan is authoritative; no new shopping inference from an address.
        if tool in ('resume_shopping','location') and self.awaiting_delivery and self.pending_shopping:
            old=self.pending_shopping
            requested=i.get('delivery_location')
            if requested and requested.casefold()=='current':
                self.device_location(); requested=self.geo_address['query'] if self.geo_address else None
            if not requested: requested=self.pending_delivery_query or ask('Which delivery area should I use?')
            self.shopping(old['goal'],old.get('plan'),requested,old.get('add_only',False)); return
        if tool=='resume_shopping':
            if self.checkout_pending and self.resume_expected and not self.pending_shopping:
                self.cart_command('checkout'); return
            if not self.pending_shopping:
                self.say('There is no unfinished shopping request.'); return
            old=self.pending_shopping
            self.shopping(old['goal'],old.get('plan'),i.get('delivery_location'),old.get('add_only',False)); return
        if tool=='history':
            records={r['id']:r for r in history+self.journal.find(text) if r['id']!=self.task}; answer=history_answer(text,self.journal.compact(list(records.values())[:18]),self.language_mode); self.say(answer); self.mark('completed'); return
        if tool=='clarify': self.say(i.get('question') or 'Could you say that another way?'); self.mark('needs_input'); return
        if tool=='railway_more':
            if not self.more_rail: self.say('I don’t have any more saved results for that search.'); self.mark('needs_input'); return
            for line in self.more_rail[:3]: self.result(line)
            self.more_rail=self.more_rail[3:]; self.mark('completed'); return
        if tool=='resume_unrouted':
            if self.resuming_unrouted or not self.paused_unrouted:
                self.say('There is no request paused before planning.'); self.mark('needs_input'); return
            self.resuming_unrouted=True; saved=self.paused_unrouted
            try:
                self.execute(saved)
            except BaseException:
                # Retain only until a verified service checkpoint owns the request.
                if self.stage!='understand': self.paused_unrouted=None
                raise
            else: self.paused_unrouted=None
            return
        if tool=='resume_service':
            service=i.get('resume_service'); saved=self.paused_services.get(service)
            if not saved: self.say('There is no paused request for that service.'); self.mark('needs_input'); return
            i=saved.copy(); tool=service
        if tool in ('railway','uber'):
            if tool=='uber' and i.get('pickup') and i['pickup'].lower().strip(' .') not in ('current','current location','my current location','my location'):
                i={**i,'pickup_required':True}
            self.active_service=tool; self.previous=i.copy(); self.paused_services[tool]=i.copy(); self.flags(); self.stage=tool
            (self.railway if tool=='railway' else self.uber)(i); return
        if tool=='cart_edit': self.edit_cart(text); return
        if tool in ('login','checkout'): self.cart_command(tool); return
        if tool=='payment_status':
            self.stage='status'; self.browser(); Checkout(self.page).status(); self.mark('status_checked'); return
        if tool=='payment_resolved':
            if self.payment_pending and self.yes('Have you verified in Blinkit that the previous payment is resolved, with no pending charge?'):
                self.payment_pending=False; self.cart_uncertain=False; self.resume_expected=None; self.flags(); self.mark('user_reported_resolved'); return
            return
        if tool=='cart':
            self.stage='cart'; self.browser(); self.page.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000); open_cart(self.page)
            rows=cart_items(self.page.locator('body').inner_text()); actual=tuple((n,z,q) for n,z,q,_ in rows)
            self.say('Your cart contains '+', '.join(f'{q} of {n}, {z}' for n,z,q in actual)+'. I haven’t changed anything.'); self.mark('cart_verified',{'items':actual})
            if self.cart_uncertain and not self.payment_pending and self.yes('Keep these items and continue shopping?'):
                self.resume_expected=actual; self.cart_uncertain=False; self.pending_shopping=None; self.flags()
            return
        if tool=='location':
            if self.cart_uncertain or self.payment_pending or self.resume_expected:
                self.say('There may be items or a payment in progress. Let’s check the cart before changing delivery areas.'); return
            self.stage='location'; self.browser(); self.page.goto('https://blinkit.com/',wait_until='domcontentloaded',timeout=20000)
            loc=DeliveryLocation(self.page,self.s,ask,self.say,self.pick); loc.resolve=lambda rows,q:self.entity(rows,q,str,'delivery locality'); loc.replan=lambda q,attempts:queries(q,q,attempts)
            query=i.get('delivery_location'); current=not query or query.casefold()=='current'
            if current:
                self.device_location(); query=self.geo_address['query'] if self.geo_address else None
            if not query: query=ask('Where should I deliver your groceries instead?')
            if current and self.geo_address: self.share_blinkit_fix()
            try: self.delivery_area=loc.set(query)
            finally:
                if current and self.geo_address: self.clear_blinkit_fix()
            self.mark('completed'); return
        if tool=='shopping':
            if not self.awaiting_delivery or not self.pending_shopping: self.pending_delivery_query=None
            self.previous={'site':'blinkit'}
            old=self.pending_shopping if self.awaiting_delivery and i.get('delivery_location') and not i.get('append_to_order') else None
            plan=(old or {}).get('plan') or i.get('shopping_plan'); goal=(old or {}).get('goal') or text
            add_only=old.get('add_only',False) if old else i.get('add_only',False)
            if self.pending_shopping and not old:
                if not i.get('append_to_order'):
                    self.say('You have an unfinished shopping request. Say continue my order, or add the new item to that order.'); self.mark('needs_input'); return
                existing=self.pending_shopping; base=existing.get('plan')
                if not base or base.get('question') or not base.get('items'):
                    self.say('Please continue your unfinished shopping request before adding another item.'); return
                from yuji.agent import validate_plan
                extra=plan or shopping_plan(text)
                plan=validate_plan({'question':None,'items':base['items']+extra['items']})
                goal=existing['goal']+'; additional request: '+text; add_only=existing.get('add_only',False)
            elif i.get('append_to_order') and self.checkout_pending: add_only=False
            self.pending_shopping={'site':'blinkit','goal':goal,'plan':plan,'add_only':add_only}; self.flags()
            requested=i.get('delivery_location')
            if (requested or '').casefold()=='current':
                self.device_location()
                if not self.geo_address: requested=ask('I couldn’t get your current location. Where should I deliver your groceries?')
                else: requested=None
            self.shopping(goal,plan,requested,add_only); return
        raise ValueError('Unknown tool')
