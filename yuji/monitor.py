"""Bounded read-only polling; visible labels are evidence, not a payment receipt."""
from yuji.voice_io import print, input
from time import monotonic
from yuji.payment import exact


def watch(checkout, seconds=60):
    if not checkout.payment_started:
        print('No payment attempt in this session.'); return
    seconds=max(1,min(180,int(seconds)))
    deadline=monotonic()+seconds
    labels=('Order placed successfully','Order confirmed','Payment successful','Payment failed','Payment pending')
    previous=set()
    while monotonic()<deadline:
        found=set()
        for f in checkout.page.frames:
            for label in labels:
                try:
                    if exact(f,label).count(): found.add(label)
                except Exception: pass
        for label in sorted(found-previous): print('Observed:',label)
        previous=found
        if found & {'Order placed successfully','Order confirmed','Payment failed'}: break
        checkout.page.wait_for_timeout(1000)
    print('Verify order ID and payment in Blinkit order history. Do not retry an uncertain payment.')
