"""Short-lived, permission-based device location. Never persist raw coordinates."""
from dataclasses import dataclass
import math, os, re

@dataclass(frozen=True)
class Fix:
    latitude: float
    longitude: float
    accuracy: float

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict): return None
        vals=[data.get(k) for k in ('latitude','longitude','accuracy')]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in vals): return None
        lat,lon,acc=vals
        if not (-90<=lat<=90 and -180<=lon<=180 and 0<acc<=500): return None
        return cls(lat,lon,acc)

    def playwright(self):
        return {'latitude':self.latitude,'longitude':self.longitude,'accuracy':self.accuracy}


def distance(fix,lat,lon):
    a,b=map(math.radians,(fix.latitude,lat)); dl=math.radians(lon-fix.longitude)
    h=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(dl/2)**2
    return 6371000*2*math.asin(min(1,math.sqrt(max(0,h))))


def reverse(fix,client):
    key=os.getenv('GEOAPIFY_API_KEY','').strip()
    if not key: return None
    r=client.get('https://api.geoapify.com/v1/geocode/reverse',params={'lat':fix.latitude,'lon':fix.longitude,'format':'json','limit':1,'apiKey':key},timeout=7)
    r.raise_for_status(); rows=r.json().get('results',[])
    if not rows or rows[0].get('country_code','').lower()!='in': return None
    row=rows[0]; city=row.get('city') or row.get('town') or row.get('county')
    # Use a specific locality or road, not a whole city, where available.
    local=row.get('suburb') or row.get('district') or row.get('street') or row.get('village')
    if not local and not row.get('postcode'): return None
    parts=list(dict.fromkeys(str(x).strip() for x in (local,city,row.get('state'),row.get('postcode')) if x))
    return {'query':', '.join(parts),'label':row.get('formatted') or ', '.join(parts),'city':city,'postcode':row.get('postcode')}


def saved_match(entries,fix,client):
    """Only a unique, high-confidence nearby building match is automatic.
    A geocoder cannot infer apartment/floor or distinguish occupants.
    Saved addresses are sent to the configured geocoding provider only for this check.
    """
    key=os.getenv('GEOAPIFY_API_KEY','').strip()
    if not key or fix.accuracy>75 or not 1<=len(entries)<=8: return None
    matches=[]; unknown=False
    for entry in entries:
        # Remove phone-like strings, retaining six-digit postal codes.
        text=re.sub(r'(?<!\d)(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)', '', entry[1])
        r=client.get('https://api.geoapify.com/v1/geocode/search',params={'text':text,'format':'json','limit':3,'filter':'countrycode:in','apiKey':key},timeout=6)
        r.raise_for_status(); rows=r.json().get('results',[])
        distances=[]
        for row in rows:
            rank=row.get('rank') or {}; p=Fix.parse({'latitude':row.get('lat'),'longitude':row.get('lon'),'accuracy':1})
            if p and row.get('country_code','').lower()=='in' and row.get('result_type') in ('building','amenity') and float(rank.get('confidence') or 0)>=.8:
                distances.append(distance(fix,p.latitude,p.longitude))
        if not distances: unknown=True; continue
        if min(distances)<=max(60,fix.accuracy+25): matches.append(entry)
    return matches[0] if len(matches)==1 and not unknown else None
