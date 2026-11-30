"""Constrained conversational routing with context and exact provider records."""
import json, os, re
from datetime import datetime
from zoneinfo import ZoneInfo
from yuji.speech import cloud
from yuji.intelligence import decide
from yuji.voice_io import digits

SYSTEM="""You are Yuji, a voice-first assistant in India. Select a registered tool for the current goal. Understand English, Hindi and Hinglish, including casual expressions and speech recognition mistakes. Use the current request, active workflow, previous decisions and dated task history. Do not replay completed actions when asked about them. For historical questions choose history. For requests to refresh old information, use the referenced prior task fields and the appropriate live tool. For cart review, login, checkout and changing delivery locality choose their dedicated tools, not shopping. If checkout_pending is true, a request to sign in or resume must use login or checkout and preserve the verified cart, never ask for a new shopping list. Authentication is collected privately inside the workflow. If the user asks to cancel or not perform a purchase, never choose shopping or checkout; choose clarify with a brief cancellation acknowledgment. For explicit removal or quantity change of an existing cart item use cart_edit, never shopping. For adding a different product to an existing order use shopping and set append_to_order=true; do not replace unresolved items. Return append_to_order (boolean) for shopping. Use service_context to resolve references to previous railway or Uber tasks even after another service was used. Do not treat a request to remove an item as a new purchase. For unclear requests ask only a material question; search and make low-risk choices first. Never ask for optional product size or pack count; default one affordable normal pack. Preserve explicit constraints, infer likely phonetic corrections using context, not fixed brand rules. Generate concise search terms and up to two alternate searches per item; never relax a hard requirement. Preserve user-specified location and date; default railway date today only when no prior applicable date; default Uber pickup current. Do not guess a delivery location. Leave delivery_location null if omitted; use a previously verified locality or ask once inside the shopping workflow. IMPORTANT: an order with a missing delivery area is still tool=shopping, with shopping_items populated; NEVER emit a standalone clarify question for a missing delivery area, authentication, address or checkout. The workflow collects those slots. A locality-only answer to a pending shopping location question is not checkout, cart or login. Device GPS is disabled in this deployment; never invent coordinates. Normalize spoken locality names across scripts when supported, preserving specific locality and city. Return an object with tool (shopping, resume_shopping, resume_service, resume_unrouted, cart_edit, cart, login, checkout, location, payment_status, payment_resolved, railway, railway_more, uber, history, language_preference, clarify), site, query, delivery_location, pickup, destination, origin, train, day, station, rail_action (between,schedule,live,board,stations,trains,pnr), question, shopping_items (array of {query,requirement,packs,alternatives:[string]}), add_only (boolean), departure_after, departure_before (HH:MM), language (en-IN, hi-IN or hinglish), preference (en-IN, hi-IN, hinglish or auto; only for language_preference), parent_task (existing task id or null), reason (short decision rationale). Missing fields null. For a standalone request to change the conversation language use language_preference, not a service tool. Do not change preference because of the language of a normal task. Respect context.preferred_language when explicitly selected; when auto, infer response language from current request, preserve current language for ambiguous short replies. Write clarification questions in the chosen response language. Set add_only true only if the user explicitly asks just to add to cart or not to check out. Requests to order, buy or deliver must proceed through checkout (add_only false). For shopping preserve exact brand/flavour/diet/size/budget and use pack counts not weight. For follow-ups carry only unresolved items unless the user explicitly requests another. If awaiting_delivery is true and the request supplies the missing locality, choose resume_shopping and set delivery_location, without creating shopping_items or changing the original task. For an explicit request to resume unfinished shopping choose resume_shopping. A new unrelated task may use another tool. Use resume_service with resume_service=railway or uber ONLY when the user explicitly wants to resume a paused request for that service; use context.paused_services. Never replay a completed handoff. If context.has_paused_unrouted and the user explicitly asks to continue the last request that was paused before planning, choose resume_unrouted. For an explicit pickup from a prior Uber task that is marked pickup_required but the actual pickup is missing, ask rather than silently defaulting to current. Railway tool semantics are strict: railway with rail_action=live for a new tracking/status/delay request or a request to refresh an existing train; railway with rail_action=schedule for a timetable; railway_more ONLY when the user explicitly wants additional entries from the previously spoken list, such as additional trains or stops. A train name or number in a tracking request is a new live query, never pagination, even when history contains railway_more. Preserve the exact train number heard, including leading zeroes and incomplete numbers; do not guess missing digits. When previous.awaiting_train_number is true, a train name or complete number supplied as the answer resumes previous.rail_action, unless the user explicitly changes the task. For railway city-level search preserve city until live station resolution; leave origin null if absent and use current only if the user asks for current location. If origin is missing, use relevant conversation context or ask for the departure city. Never approve financial action, invent results, or execute a tool outside this list."""
TOOLS={'shopping','resume_shopping','resume_service','resume_unrouted','cart_edit','cart','login','checkout','location','payment_status','payment_resolved','railway','railway_more','uber','history','language_preference','clarify'}
RAIL_ACTIONS={'between','schedule','live','board','stations','trains','pnr'}

def explicit_train_number(text):
    """Validate explicit numeric train identifiers, not intent or product vocabulary.

    Preserve the user's identifier over a model-invented correction. Only match
    an explicitly labeled number; do not confuse dates, quantities or station names.
    """
    m=re.search(r'(?i)\btrain\s+(?:number|no\.?|#)\s*[:#]?\s*([0-9०-९]+(?:[ \t]+[0-9०-९]+)*)\b',text)
    return digits(m.group(1)) if m else ''

def route(text, previous=None):
    context=previous or {}
    payload={'today_ist':datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat(),'context':context,'request':text}
    if context.get('awaiting_delivery') and context.get('pending_shopping'):
        # Resolve the open slot BEFORE the global router. A reply to a location
        # question must not accidentally route into cart, login or checkout.
        slot=decide('A shopping workflow is waiting for a delivery locality. Interpret this utterance in that context. Return JSON {"kind":"locality|resume|new_task|unclear", "delivery_location":string or null}. A locality-only utterance (any script) is locality; transliterate to a concise searchable Latin-script place name and preserve its city or PIN. A request to resume is resume. Only choose new_task for an explicit different goal, cancellation, a conversation language change, or instruction to change tasks; never infer checkout merely from the pending shopping context. If uncertain use unclear. Do not invent a locality.',{'request':text,'pending_shopping':context['pending_shopping']})
        kind=slot.get('kind')
        loc=slot.get('delivery_location')
        if kind=='locality' and isinstance(loc,str) and 3<=len(loc.strip())<=180:
            return {'tool':'resume_shopping','site':'blinkit','delivery_location':loc.strip()}
        if kind=='resume': return {'tool':'resume_shopping','site':'blinkit'}
        if kind!='new_task': return {'tool':'clarify','site':'clarify','question':'Which area and city should I use for your order?'}
    # Resume an explicitly requested train identifier slot without re-routing
    # a bare digit sequence as a new conversation goal.
    prior=context.get('previous') or {}
    if not prior.get('awaiting_train_number') and not context.get('awaiting_delivery'):
        rail=(context.get('service_context') or {}).get('railway') or {}
        if rail.get('awaiting_train_number'): prior=rail
    if prior.get('awaiting_train_number') and prior.get('rail_action') in ('live','schedule'):
        n=digits(text)
        if n:
            return {'tool':'railway','site':'railway','rail_action':prior['rail_action'],'train':n}
    obj=decide(SYSTEM,payload)
    if obj.get('tool')=='clarify':
        # One reconsideration, not an unbounded loop. In particular, a model
        # must not end a recognizable shopping request to ask for its address.
        obj=decide(SYSTEM+' Reconsider this initial clarification. If the goal identifies a product or service, return the executable tool with known slots; the workflow handles missing delivery locality, login and checkout. Keep clarify only if an essential goal/entity itself is genuinely unknown.',{**payload,'previous_decision':obj})
    # A second, isolated semantic check prevents historical tool choices from
    # turning a new train query into pagination. No fixed train names/IDs.
    if obj.get('tool')=='railway_more':
        evidence=explicit_train_number(text)
        checked=decide(SYSTEM+' Independently classify the CURRENT utterance. Your first decision proposed railway_more. Do not repeat that decision unless the utterance explicitly requests additional entries from an earlier result list. Return a complete corrected tool plan if it is a fresh lookup, live tracking, schedule, history or another request. For actual pagination only, also return pagination_confirmed=true. An explicit numbered train lookup is not pagination. A partial train number must be preserved, not expanded.',{'request':text,'context':{'previous':context.get('previous'),'has_more_rail':context.get('has_more_rail',False)},'explicit_train_number':evidence or None})
        if checked.get('tool')=='railway_more' and (checked.get('pagination_confirmed') is not True or evidence):
            raise ValueError('Unverified railway pagination')
        obj=checked
    tool=obj.get('tool')
    if tool not in TOOLS: raise ValueError('Invalid tool')
    allowed=('query','delivery_location','pickup','destination','origin','train','day','station','rail_action','question','language','preference','requirement','departure_after','departure_before','parent_task','reason','resume_service')
    result={k:v for k,v in obj.items() if k in allowed and isinstance(v,str) and len(v)<=600}
    if tool=='resume_service' and result.get('resume_service') not in ('railway','uber'): raise ValueError('Invalid resume service')
    if tool=='language_preference' and result.get('preference') not in ('en-IN','hi-IN','hinglish','auto'): raise ValueError('Invalid language preference')
    if tool=='railway':
        if result.get('rail_action') not in RAIL_ACTIONS: raise ValueError('Invalid railway action')
        if result['rail_action'] in ('live','schedule'):
            explicit=explicit_train_number(text)
            if explicit: result['train']=explicit
    result['tool']=tool; result['site']='blinkit' if tool in ('shopping','resume_shopping','cart_edit','cart','login','checkout','location','payment_status','payment_resolved') else tool
    if tool=='shopping':
        from yuji.agent import validate_plan
        result['add_only']=obj.get('add_only') is True
        if obj.get('append_to_order') is True: result['append_to_order']=True
        try: result['shopping_plan']=validate_plan({'items':obj.get('shopping_items'),'question':None})
        except ValueError: pass
    return result

def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',s.lower()))

def station_options(rows,query):
    """Never silently choose between multiple stations in a city."""
    q=norm(query)
    rows=[r for r in rows if isinstance(r,dict) and r.get('code') and r.get('isActive',True)]
    codes=[r for r in rows if norm(r['code'])==q]
    if len(codes)==1: return codes
    exact=[r for r in rows if norm(r.get('name',''))==q]
    if len(exact)==1: return exact
    matches=[r for r in rows if q and (' '+q+' ') in (' '+norm(r.get('name',''))+' ')]
    return matches or rows


def filter_departures(rows, after=None, before=None):
    def minutes(value):
        if not isinstance(value,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',value): raise ValueError('Invalid departure time')
        h,m=map(int,value.split(':')); return h*60+m
    a=minutes(after) if after else None; b=minutes(before) if before else None
    if a is None and b is None: return rows
    result=[]
    for r in rows:
        try: t=minutes(r['from'].get('departure'))
        except (ValueError,KeyError,TypeError): continue
        if a is not None and b is not None and a>b:
            valid=t>=a or t<b
        else: valid=(a is None or t>=a) and (b is None or t<b)
        if valid: result.append(r)
    return result
