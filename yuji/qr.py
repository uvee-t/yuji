"""Local QR decoding. Never synthesize or modify a payment URI."""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit, parse_qs
import re


def validate_uri(uri, amount):
    if len(uri) > 4096 or any(c.isspace() or ord(c)<32 for c in uri):
        raise ValueError('Invalid URI')
    u = urlsplit(uri)
    if u.scheme != 'upi' or u.netloc != 'pay' or u.path or u.fragment:
        raise ValueError('Not a supported UPI payment URI')
    p = parse_qs(u.query, keep_blank_values=True, strict_parsing=True)
    if any(len(v)!=1 for v in p.values()):
        raise ValueError('Duplicate URI parameters')
    p = {k:v[0] for k,v in p.items()}
    if not re.fullmatch(r'[A-Za-z0-9._-]+@[A-Za-z0-9._-]+', p.get('pa','')) or not p.get('pn'):
        raise ValueError('Missing payee identity')
    if p.get('cu') != 'INR' or not re.fullmatch(r'\d+(?:\.\d{1,2})?',p.get('am','')):
        raise ValueError('Missing fixed INR amount')
    if Decimal(p['am']) != Decimal(str(amount)) or Decimal(p['am']) <= 0:
        raise ValueError('Amount mismatch')
    if not p.get('tr'):
        raise ValueError('Missing transaction reference')
    return p


def decode(image):
    import cv2
    import numpy as np
    pixels = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)
    if pixels is None: return []
    detector = cv2.QRCodeDetector()
    found = set()
    try:
        ok, values, _, _ = detector.detectAndDecodeMulti(pixels)
        if ok: found.update(v for v in values if v)
    except cv2.error: pass
    if not found:
        value, _, _ = detector.detectAndDecode(pixels)
        if value: found.add(value)
    return sorted(found)


def payment_link(checkout):
    if checkout.dry_run or not checkout.payment_started or not checkout.review:
        print('Generate a reviewed QR in enabled payment mode first.'); return
    page = checkout.page
    if not page.get_by_text('Select Payment Method', exact=True).is_visible():
        print('Payment page no longer visible.'); return
    from urllib.parse import urlsplit
    if urlsplit(page.url).hostname != 'blinkit.com':
        print('Unexpected origin.'); return
    if input('Is the original generated QR still visible, unexpired and unpaid? Type yes: ').strip().lower() != 'yes': return
    # Capture only the rendered browser viewport; bytes never written to disk.
    values = decode(page.screenshot(timeout=10000))
    if len(values)!=1:
        print('No unique QR decoded. Make the QR fully visible in noVNC and retry link (not upi).'); return
    try: params = validate_uri(values[0], checkout.review[1]['Grand total'])
    except ValueError as e:
        print('Link unavailable:', str(e)); return
    print('QR payee:', repr(params['pn']), 'UPI address:', repr(params['pa']), 'Amount:', params['am'], 'INR')
    print('Verify payee and transaction in your trusted UPI app. QR may be expired or restricted; never pay twice.')
    if input('Show original payment URI locally? Type SHOW: ').strip() == 'SHOW':
        print(values[0])
        print('Private session-specific link. Do not share logs. Payment is not confirmed.')
