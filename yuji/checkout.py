"""Checkout helpers. Never submit a final order or log credentials."""
from yuji.voice_io import check as check_cancel
from yuji.voice_io import print, input, note
import re
from yuji.voice_io import getpass, session
from playwright.sync_api import expect, Error as BrowserError


def inspect_page(page):
    body = page.locator('body')
    snapshot = body.aria_snapshot(timeout=10000)
    # Never print input values, including authentication fields.
    if page.locator('input:visible').count() and any(x in body.inner_text().lower() for x in ('otp', 'verification code', 'log in or sign up')):
        print('Authentication screen: input values omitted.')
        snapshot = ''
    if snapshot.strip():
        print(snapshot[:30000])
    else:
        print('Accessibility snapshot empty or sensitive; visible text fallback:')
        # Redact phone-like strings and numeric OTP-like tokens on auth screens.
        text = body.inner_text(timeout=10000)
        if any(x in text.lower() for x in ('otp', 'verification code', 'log in or sign up')):
            text = re.sub(r'\b\d{4,15}\b', '[redacted]', text)
        print(text[:20000])
    print('Visible input metadata (no values):')
    print(page.locator('input:visible').evaluate_all("els => els.map(e => ({type:e.type, placeholder:e.placeholder, autocomplete:e.autocomplete, maxlength:e.getAttribute('maxlength'), ariaLabel:e.getAttribute('aria-label')}))"))


def open_cart(page):
    bill = page.get_by_text('Bill details', exact=True)
    if bill.is_visible(): return
    banner = page.get_by_role('banner')
    # Header text observed after adding a product; require a unique match.
    target = banner.get_by_text(re.compile(r'^(?:My Cart|\d+ items?\s*₹[\d,.]+)$', re.I))
    expect(target).to_have_count(1, timeout=5000)
    target.click(timeout=5000)
    expect(bill).to_be_visible(timeout=10000)


def cart(page):
    open_cart(page)
    text = page.locator('body').inner_text(timeout=10000)
    # Only print the cart section when its boundaries are detectable.
    start = text.rfind('My Cart')
    end = text.find('Login to Proceed', start)
    if start >= 0 and end >= 0:
        print(text[start:end+len('Login to Proceed')])
    else:
        print('Cart is open. Use inspect for visible text; cart boundaries not verified.')


PHONE_SELECTOR = 'input[placeholder="Enter mobile number"]:visible'


def private_digits(prompt, pattern, invalid):
    # Retry recognition only, never resend a submitted OTP or login request.
    for attempt in range(3 if session.get() is not None else 1):
        check_cancel()
        value = getpass(prompt if attempt == 0 else 'I missed some digits. '+prompt).strip()
        if not value: return None
        if re.fullmatch(pattern, value): return value
        note('Invalid digit count or format.', invalid if attempt == 2 else None)
    return None


def login(page, confirm=True):
    phone = page.locator(PHONE_SELECTOR)
    if not phone.is_visible():
        open_cart(page)
        target = page.get_by_text('Login to Proceed', exact=True)
        expect(target).to_have_count(1, timeout=5000)
        target.click(timeout=5000)
    expect(phone).to_be_visible(timeout=10000)
    number = private_digits('Your 10-digit mobile number (hidden; blank cancels): ', r'[6-9]\d{9}', 'I couldn’t capture all ten digits. Your cart is saved.')
    if not number: return False
    if confirm and input('Request login OTP for your number? Type yes: ').strip().lower() != 'yes': return
    check_cancel(); phone.fill(number)
    del number
    submit = page.get_by_text('Continue', exact=True)
    expect(submit).to_have_count(1, timeout=5000)
    check_cancel(); submit.click(timeout=5000)
    note('Continue clicked. Check browser for verification screen. Use inspect for field metadata; use otp to enter the code privately.', 'I’ve requested the verification code.')
    return True


OTP_SELECTOR = 'input[type="tel"][autocomplete="one-time-code"][maxlength="1"]:visible'


def otp(page, confirm=True):
    heading = page.get_by_text('OTP Verification', exact=True)
    fields = page.locator(OTP_SELECTOR)
    if not heading.is_visible() or fields.count() != 4:
        note('Expected the observed four-field OTP screen. Do not submit; inspect browser.', 'I couldn’t find the verification code screen.')
        return
    code = private_digits('Enter the 4-digit OTP (hidden; blank cancels): ', r'[0-9]{4}', 'I couldn’t capture all four digits. Your cart is saved.')
    if not code: return False
    if confirm and input('Submit this verification code? Type yes: ').strip().lower() != 'yes':
        return
    try:
        for i, digit in enumerate(code):
            if fields.count() != 4 or not heading.is_visible():
                note('Verification screen changed. Check browser; do not retry blindly.', 'The verification screen changed. I’ll stop here to avoid submitting twice.'); return
            field = fields.nth(i)
            expect(field).to_be_editable(timeout=3000)
            check_cancel(); field.fill(digit, timeout=3000)
        try:
            expect(heading).not_to_be_visible(timeout=12000)
        except AssertionError:
            note('Verification screen remains open. Check for an error or explicit submit control in browser. No automatic retry.', 'Blinkit hasn’t accepted the code yet.')
            return
        note('OTP screen closed. Verify signed-in checkout state in browser; login not yet confirmed.')
        return True
    except (BrowserError, AssertionError):
        note('OTP entry interrupted. Check browser; do not retry blindly.', 'I couldn’t finish entering the code.')
    finally:
        del code
