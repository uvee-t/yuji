"""Semantic task switching and cart editing, with a closed action vocabulary."""
from yuji.intelligence import decide
from yuji.voice_io import normalize, command


def interrupt(request, kind, prompt, stage):
    # Exact approvals/choices must retain their existing deterministic behavior.
    if command(request) or kind=='yesno' and normalize(request,'yesno')=='yes' or kind=='choice' and normalize(request,'choice'):
        return False
    # Common negative answers must not trigger another task or a model call.
    if kind=='yesno' and request.strip().casefold().strip('.!?') in ('no','no thanks','nahi','nahin','नहीं','नही'):
        return False
    try:
        result=decide('Classify a spoken reply to the active prompt. Return {"switch":true} ONLY for a clear explicit NEW service request, a request to modify the existing shopping cart, or an explicit request to resume a different task. A location, number, product clarification, address selection, refusal, approval, or ordinary answer is NOT a switch. Do not perform any tool or authorize payment. When uncertain return false.', {'request':request,'prompt_kind':kind,'stage':stage,'prompt':prompt[:300] if kind=='text' and stage in ('location','plan','railway','uber') else None}, timeout=3)
        return result.get('switch') is True
    except Exception:
        return False


def edit_decision(request, rows):
    candidates=[{'id':i,'name':n,'size':z,'quantity':q} for i,(n,z,q,_) in enumerate(rows)]
    result=decide('Resolve an explicit request to REMOVE or CHANGE THE NUMBER OF PACKS of one existing cart item, using only these live candidates. Return {"id":integer or null,"quantity":integer or null}. Quantity is the final absolute pack count, 0 means remove. For an explicitly relative change calculate from the supplied quantity. Never interpret weight/volume as pack count. For multiple ambiguous items or unclear quantity return null. Do not substitute or add a different item. Do not approve checkout.',{'request':request,'candidates':candidates})
    idx,qty=result.get('id'),result.get('quantity')
    if type(idx) is not int or not 0<=idx<len(rows) or type(qty) is not int or not 0<=qty<=10: return None
    n,z,q,_=rows[idx]
    # Independent verification: the only allowed mutation is the user's explicit request.
    check=decide('Verify that this exact item and final pack count implement the explicit user request without substitution. Return {"matches":true} only if unambiguous; otherwise false. A removal must be explicit, and an absolute or relative quantity must be supported by the request.',{'request':request,'item':candidates[idx],'desired_quantity':qty},timeout=5)
    return (n,z,q,qty) if check.get('matches') is True else None
