"""Read-only RailRadar client. No browser or LLM needed for explicit commands."""
from yuji.voice_io import print, input
import os, re, time, logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import httpx

PNR_URL = 'https://www.indianrail.gov.in/enquiry/PNR/PnrEnquiry.html?locale=en'

def code(value):
    value = value.strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{1,10}', value): raise ValueError('Invalid station code')
    return value

def number(value):
    if not re.fullmatch(r'[0-9]{5}', str(value)): raise ValueError('Enter a five-digit train number')
    return str(value)

def journey_date(value):
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date()
    if not value or value == 'today': return today.isoformat()
    if value == 'tomorrow': return (today + timedelta(days=1)).isoformat()
    return date.fromisoformat(value).isoformat()

class RailRadarError(RuntimeError):
    """Safe structured failure; never retain raw provider messages or credentials."""
    def __init__(self, status=None, code='UNKNOWN', remaining_min=None, remaining_month=None):
        self.status=status; self.code=code
        self.remaining_min=remaining_min; self.remaining_month=remaining_month
        super().__init__(f'RailRadar quota/rate limit reached' if status==429 else f'RailRadar request failed ({status or "transport"}, {code})')
    @property
    def retryable(self):
        return self.code=='TRANSPORT' or (self.status in (500,502,503,504) and self.code!='DB_SCHEMA_ERROR')
    def spoken(self):
        if self.status==429:
            if self.remaining_month==0: return 'My railway data allowance for this month has run out. You can still check the train on the official railway enquiry site.'
            if self.remaining_min==0: return 'The railway service has a temporary request limit. Please try again in a minute.'
            return 'The railway data service has reached its usage limit. I can’t retrieve a fresh update right now.'
        if self.status in (401,403): return 'I can’t access the railway data service with the current account. You can still check the official railway enquiry site.'
        if self.code=='TRAIN_NOT_FOUND': return 'I couldn’t find a train with that number. Please check the train number.'
        if self.code=='TRAIN_NOT_RUNNING': return 'The railway service says there is no running service for the requested journey date. I can’t confirm a current position.'
        if self.code in ('LIVE_DATA_UNAVAILABLE','API:DATA_NOT_AVAILABLE') or self.status==404: return 'The railway service doesn’t have the requested information right now. I can’t confirm a live position from it.'
        if self.status==400 or self.status==422: return 'The railway service couldn’t accept that request. I don’t have a verified result.'
        return 'The railway data service isn’t responding properly right now. I couldn’t get a verified update.'

# Only documented codes are logged; unknown provider text is never printed.
_SAFE_CODES=frozenset('UNAUTHORIZED FORBIDDEN HISTORICAL_NOT_INCLUDED VALIDATION_ERROR VALIDATION:INVALID_INPUT VALIDATION:MISSING_PARAMETER INVALID_DATE TRAIN_NOT_FOUND STATION_NOT_FOUND NOT_FOUND LIVE_DATA_UNAVAILABLE API:DATA_NOT_AVAILABLE TRAIN_NOT_RUNNING TOO_MANY_REQUESTS INTERNAL_ERROR DB_ERROR NETWORK:TIMEOUT DB_SCHEMA_ERROR SERVICE_UNAVAILABLE DB_CONNECTION_ERROR JOURNEY_UNAVAILABLE COACH_DATA_UNAVAILABLE'.split())
def _rail_error(response):
    try: body=response.json()
    except ValueError: body={}
    err=body.get('error') if isinstance(body,dict) else None
    code=err.get('code') if isinstance(err,dict) else None
    code=code if isinstance(code,str) and code in _SAFE_CODES else 'UNKNOWN'
    def remaining(header):
        val=response.headers.get(header,'')
        return int(val) if re.fullmatch(r'[0-9]{1,12}',val) else None
    return RailRadarError(response.status_code,code,remaining('X-RateLimit-Remaining-Min'),remaining('X-RateLimit-Remaining-Month'))

class RailRadar:
    def __init__(self, key=None, transport=None):
        key = key or os.getenv('RAILRADAR_API_KEY')
        if not key: raise ValueError('Set RAILRADAR_API_KEY in .env')
        self.http = httpx.Client(base_url='https://api.railradar.in/v1/', headers={'Authorization': 'Bearer '+key}, timeout=12, transport=transport, follow_redirects=False)
        self.cache = {}
    def __enter__(self): return self
    def __exit__(self, *args): self.http.close()
    def get(self, path, params=None, ttl=0):
        k = (path, tuple(sorted((params or {}).items())))
        now = time.monotonic()
        if ttl and k in self.cache and now-self.cache[k][0]<ttl: return self.cache[k][1]
        for attempt in range(1,3):
            try:
                r=self.http.get(path,params=params)
                failure=None if r.status_code==200 else _rail_error(r)
            except httpx.TransportError:
                failure=RailRadarError(code='TRANSPORT')
            if failure is None: break
            logging.getLogger('uvicorn.error').warning('YUJI_RAIL_HTTP status=%s code=%s remaining_min=%s remaining_month=%s attempt=%s retry=%s',failure.status or 'transport',failure.code,failure.remaining_min,failure.remaining_month,attempt,failure.retryable and attempt==1)
            if attempt==2 or not failure.retryable: raise failure from None
            time.sleep(1)
        try: body = r.json()
        except ValueError: raise RailRadarError(200,'INVALID_RESPONSE') from None
        if not isinstance(body,dict) or body.get('success') is not True or 'data' not in body: raise RailRadarError(200,'UNSUCCESSFUL_RESPONSE')
        data = body['data']
        if ttl: self.cache[k]=(now,data)
        return data
    def stations(self,q): return self.get('lookup/search/stations', {'q':q,'limit':10}, ttl=3600)
    def trains(self,q): return self.get('lookup/search/trains', {'q':q,'limit':10}, ttl=3600)
    def between(self,a,b,day):
        a,b=code(a),code(b)
        if a==b: raise ValueError('Choose different stations')
        return self.get(f'trains/between/{a}/{b}', {'date':journey_date(day)})
    def schedule(self,n): return self.get(f'trains/{number(n)}', {'haltsOnly':'true'}, ttl=3600)
    def live(self,n): return self.get(f'trains/{number(n)}/live')
    def board(self,s,hours=4):
        if hours not in (2,4,6,8): raise ValueError('Hours must be 2, 4, 6 or 8')
        return self.get(f'stations/{code(s)}/live', {'hours':hours})

def choose(rows, field):
    if not isinstance(rows,list): raise RuntimeError('Unexpected search result format')
    rows=[r for r in rows if isinstance(r,dict) and r.get(field) and r.get('isActive',True)]
    if not rows: raise ValueError('No matching records')
    for i,r in enumerate(rows,1): print(f'{i}. {r.get("name","Unknown")} ({r[field]})')
    choice=input('Select number (blank cancels): ').strip()
    if not choice.isdigit() or not 1<=int(choice)<=len(rows): raise ValueError('Selection cancelled or invalid')
    return rows[int(choice)-1][field]

def show(data, action):
    print('Source: RailRadar (independent railway data provider). Times in IST.')
    if action=='between':
        rows=data['trains']; print(f'{len(rows)} direct scheduled trains returned; not seat availability.')
        for r in rows:
            t,a,b=r['train'],r['from'],r['to']; print(f'{t["number"]} {t["name"]}: {a.get("departure","unknown")} {a["code"]} → {b.get("arrival","unknown")} {b["code"]} (train journey day {b.get("day","?")})')
    elif action=='schedule':
        t=data['train']; print(t['number'],t['name'], 'Running days:', ', '.join(t.get('runDays',[])))
        for r in data['route']:
            print(f'{r["station"]["name"]}: arrival {r.get("arrival","—")} (day {r.get("arrivalDay","—")}), departure {r.get("departure","—")} (day {r.get("departureDay","—")})')
    elif action=='live':
        print('Tracking estimate, not guaranteed GPS fix. Live:',data.get('isLive','unknown'), 'Mode:',data.get('trackingMode','unknown'))
        loc=data.get('currentLocation') or {}; nxt=data.get('nextHalt') or {}
        print('Location:',loc.get('stationName','unknown'),loc.get('status','unknown'))
        print('Delay (minutes):',data.get('delayMinutes','unknown'),'Next halt:',nxt.get('stationName','unknown'))
    elif action=='board':
        for r in data['trains']:
            t,s,l=r['train'],r['stop'],r.get('live') or {}; print(t['number'],t['name'],'scheduled',s.get('arrival'),s.get('departure'),'estimated',l.get('expectedArrivalTime'),l.get('expectedDepartureTime'),'status',l.get('type','unknown'))
    else:
        for r in data: print(r.get('name','Unknown'),r.get('code',r.get('number','unknown')))

def run_railway(action, origin=None, destination=None, train=None, day=None, station=None, hours=4):
    if action=='pnr':
        print('PNR API not verified for this plan. Check privately on the official railway enquiry site:'); print(PNR_URL); return
    if action not in ('between','schedule','live','board','stations','trains'): raise ValueError('Choose a railway action: between, schedule, live, board, stations, trains, pnr')
    with RailRadar() as api:
        start=time.monotonic()
        if action=='between':
            origin=origin or input('From station name/code: ').strip(); destination=destination or input('To station name/code: ').strip()
            if not origin or not destination: raise ValueError('Both stations required')
            with ThreadPoolExecutor(max_workers=2) as pool:
                f=pool.submit(api.stations,origin); g=pool.submit(api.stations,destination)
                a,b=f.result(),g.result()
            print('Pickup railway station:'); a=choose(a,'code'); print('Destination railway station:'); b=choose(b,'code')
            day=journey_date(day or input('Journey date (today/tomorrow/YYYY-MM-DD): ').strip()); print('Departure date:',day); data=api.between(a,b,day)
        elif action in ('schedule','live'):
            train=train or input('Train number/name: ').strip()
            if not re.fullmatch(r'[0-9]{5}',train): train=choose(api.trains(train),'number')
            data=getattr(api,action)(train)
        elif action=='board': data=api.board(choose(api.stations(station or input('Station: ').strip()),'code'),hours)
        else: data=getattr(api,action)(station or train or input('Search: ').strip())
        show(data,action); print(f'[timing] railway workflow including selections: {(time.monotonic()-start)*1000:.0f} ms')
