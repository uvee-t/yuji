"""Deterministic spoken summaries; no extra model call or invented facts."""
from datetime import datetime
import re

def clock(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',value): return 'a time not yet available'
    return datetime.strptime(value,'%H:%M').strftime('%I:%M %p').lstrip('0')

def spoken_date(value):
    try: return datetime.fromisoformat(value).strftime('%B %d').replace(' 0',' ')
    except (ValueError,TypeError): return str(value)

def live_summary(data, language='en-IN'):
    if language in ('hi-IN','hinglish'): return _localized_live(data,language)
    loc=data.get('currentLocation') or {}; nxt=data.get('nextHalt') or {}
    name=loc.get('stationName'); status=str(loc.get('status') or '').casefold().replace('_','-').replace(' ','-')
    if name and str(name).lower()!='unknown':
        if status in ('at-station','arrived','at-halt'): first=f'Your train is at {name} station.'
        elif status in ('departed','departure','left'): first=f'Your train has left {name}.'
        else: first=f'The latest update puts your train near {name}.'
        if data.get('isLive') is not True: first='The last available estimate: '+first[0].lower()+first[1:]
    else: first='I couldn’t get the train’s current location.'
    delay=data.get('delayMinutes'); sentences=[first]
    if type(delay) in (int,float):
        if delay==0: sentences.append('It’s running on time.')
        elif delay>0: sentences.append(f'It’s running {delay:g} minutes late.')
        else: sentences.append(f'It’s running {abs(delay):g} minutes early.')
    else: sentences.append('I don’t have a delay update yet.')
    if nxt.get('stationName') and str(nxt['stationName']).lower()!='unknown': sentences.append(f'The next stop is {nxt["stationName"]}.')
    if data.get('isLive') is not True: sentences.append('This is an estimate, not a live update.')
    return ' '.join(sentences)


def _localized_live(data,language):
    """Render the same typed RailRadar fields without LLM inference."""
    h=language=='hi-IN'
    loc=data.get('currentLocation') or {}; nxt=data.get('nextHalt') or {}
    name=loc.get('stationName'); status=str(loc.get('status') or '').casefold().replace('_','-').replace(' ','-')
    if name and str(name).lower()!='unknown':
        if status in ('at-station','arrived','at-halt'):
            first=f'आपकी ट्रेन {name} स्टेशन पर है।' if h else f'Aapki train {name} station par hai.'
        elif status in ('departed','departure','left'):
            first=f'आपकी ट्रेन {name} से निकल चुकी है।' if h else f'Aapki train {name} se nikal chuki hai.'
        else:
            first=f'आखिरी अपडेट के अनुसार आपकी ट्रेन {name} के पास है।' if h else f'Latest update ke hisaab se aapki train {name} ke paas hai.'
        if data.get('isLive') is not True:
            first=('आखिरी उपलब्ध अनुमान: ' if h else 'Last available estimate: ')+first
    else: first='ट्रेन की मौजूदा स्थिति नहीं मिली।' if h else 'Train ki current location nahi mili.'
    delay=data.get('delayMinutes'); sentences=[first]
    if type(delay) in (int,float):
        if delay==0: sentences.append('ट्रेन समय पर चल रही है।' if h else 'Train time par chal rahi hai.')
        elif delay>0: sentences.append(f'ट्रेन {delay:g} मिनट देर से चल रही है।' if h else f'Train {delay:g} minutes late chal rahi hai.')
        else: sentences.append(f'ट्रेन {abs(delay):g} मिनट पहले चल रही है।' if h else f'Train {abs(delay):g} minutes early chal rahi hai.')
    else: sentences.append('देरी की जानकारी अभी नहीं है।' if h else 'Delay ki update abhi nahi hai.')
    if nxt.get('stationName') and str(nxt['stationName']).lower()!='unknown':
        sentences.append(f'अगला स्टॉप {nxt["stationName"]} है।' if h else f'Agla stop {nxt["stationName"]} hai.')
    if data.get('isLive') is not True:
        sentences.append('यह अनुमान है, लाइव अपडेट नहीं।' if h else 'Ye estimate hai, live update nahi.')
    return ' '.join(sentences)

STAGE_MESSAGES={
 'understand':'I couldn’t understand that request properly. Could you say it another way?',
 'railway':'I couldn’t get the railway information just now. You can ask me again in a moment.',
 'uber':'I couldn’t find the ride details just now. Please try again in a moment.',
 'open_blinkit':'I couldn’t open Blinkit. Nothing was added or charged.',
 'location':'I couldn’t confirm your delivery area on Blinkit. I’ve kept your shopping request. Say your area again or ask me to continue.',
 'plan':'I couldn’t work out your shopping list. Please tell me the items again.',
 'search':'I couldn’t get reliable product results from Blinkit. I haven’t retried any cart additions.',
 'select':'I couldn’t find a product that reliably matches your request.',
 'add':'I couldn’t confirm whether the item was added. Say check my cart to hear what’s there. I won’t add anything twice.',
 'quantity':'I couldn’t verify the quantity. I won’t change it again without checking the cart.',
 'cart':'I couldn’t verify the cart contents. I won’t proceed to checkout.',
 'login':'I couldn’t finish signing in to Blinkit. No payment was initiated by this step.',
 'address':'I couldn’t confirm the delivery address. I won’t proceed to payment.',
 'bill':'I couldn’t confirm the final bill. I won’t proceed to payment.',
 'payment':'I couldn’t confirm the payment step. Please check the existing payment or order before trying again.',
 'status':'I couldn’t check the current order or cart status.',
}
