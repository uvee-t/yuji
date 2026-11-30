"""Conservative checkout navigation; never authorize online payment."""
from yuji.voice_io import check as check_cancel
from yuji.voice_io import print, input, note
import re
from decimal import Decimal
from playwright.sync_api import expect
from yuji.checkout import open_cart


def unique_click(locator):
    check_cancel()
    expect(locator).to_have_count(1, timeout=5000)
    expect(locator).to_be_visible(timeout=5000)
    expect(locator).to_be_enabled(timeout=5000)
    check_cancel(); locator.click(timeout=5000)


def exact(page, label):
    return page.get_by_text(label, exact=True).filter(visible=True)


def bill_from_text(text):
    result = {}
    for label in ('Items total', 'Delivery charge', 'Handling charge', 'Small cart charge', 'Surge charge', 'Tip', 'Donation', 'Grand total'):
        matches = re.findall(r'(?im)^'+re.escape(label)+r'\s*\n?\s*₹\s*([\d,]+(?:\.\d{1,2})?)\s*$', text)
        if len(matches) == 1:
            result[label] = Decimal(matches[0].replace(',', ''))
    return result


class Checkout:
    def __init__(self, page, dry_run=True):
        self.page = page
        self.review = None
        self.dry_run = dry_run
        self.payment_started = False

    def bill(self):
        open_cart(self.page)
        text = self.page.locator('body').inner_text()
        start = text.rfind('Bill details')
        if start < 0: raise ValueError('Cart bill not found')
        text = text[start:]
        result = bill_from_text(text)
        if 'Grand total' not in result: raise ValueError('Grand total not uniquely found')
        for k,v in result.items(): note(f'{k}: ₹{v}')
        gap = bill_gap(result)
        if gap is None or gap != 0: note(f'WARNING: bill not reconciled (unexplained difference: {gap}); inspect additional charges.')
        return result

    def proceed(self):
        self.review = None
        open_cart(self.page)
        if exact(self.page, 'Login to Proceed').count():
            print('Authenticate with login and otp first.'); return
        unique_click(exact(self.page, 'Proceed'))
        expect(exact(self.page, 'Select delivery address')).to_be_visible(timeout=10000)
        note('Address panel opened.')

    def addresses(self):
        expect(exact(self.page, 'Select delivery address')).to_be_visible(timeout=5000)
        text = self.page.locator('body').inner_text()
        entries = saved_addresses(text)
        for i,(label, address) in enumerate(entries,1):
            print(f'{i}. {label} — {address}')
        print('Local display only; do not share addresses.')
        return entries

    def address(self, value):
        self.review = None
        entries = self.addresses()
        if not value: value = input('Address number: ').strip()
        if not value.isdigit() or not 1 <= int(value) <= len(entries):
            print('Choose a displayed numeric address ID.'); return
        label, address = entries[int(value)-1]
        print(f'{label} — {address}')
        if input('Select this address? Type yes: ').strip().lower() != 'yes': return
        if entries != saved_addresses(self.page.locator('body').inner_text()):
            print('Address list changed; select again.'); return
        target = exact(self.page, address)
        if target.count() != 1:
            print('Address text not unique; select manually in noVNC.'); return
        unique_click(target)
        print('Verify resulting delivery address; complete any edit form manually.')

    def payment(self):
        self.review = None
        open_cart(self.page)
        expect(self.page.get_by_text(re.compile(r'^Delivering to .+')).filter(visible=True)).to_have_count(1, timeout=5000)
        result = self.bill()
        text = self.page.locator('body').inner_text()
        start = text.rfind('Delivering to ')
        end = text.find('Proceed To Pay', start)
        if start < 0 or end < 0: raise ValueError('Delivery summary missing')
        print(text[start:end])
        if input('Is this exact delivery address correct? Type yes: ').strip().lower() != 'yes': return
        self.review = (text[start:end], result)
        unique_click(exact(self.page, 'Proceed To Pay'))
        expect(exact(self.page, 'Select Payment Method')).to_be_visible(timeout=15000)
        print('Payment page reached. No payment authorized.')
        self.frames()

    def frames(self):
        # Allowlisted labels only, never dump payment inputs, QR data, or frame URLs.
        labels = ('UPI','Scan QR to pay','Generate QR','Cash','Cash on Delivery','Pay on Delivery','Pay Now','Place Order')
        for i,frame in enumerate(self.page.frames):
            found=[]
            for label in labels:
                try:
                    if exact(frame,label).count(): found.append(label)
                except Exception: pass
            print(f'Frame {i}: '+(', '.join(found) or 'No recognized payment labels'))

    def cash(self):
        self.review = None
        expect(exact(self.page, 'Select Payment Method')).to_be_visible(timeout=5000)
        candidates = []
        for frame in self.page.frames:
            for label in ('Cash','Cash on Delivery','Pay on Delivery'):
                loc = exact(frame,label)
                if loc.count(): candidates.append(loc)
        if len(candidates) != 1:
            print('Cash control missing or ambiguous; inspect in noVNC.'); return
        unique_click(candidates[0])
        print('Cash section clicked; availability and final amount must be verified in noVNC. No order submitted.')

    def confirm(self):
        print('Review actual delivery address, items, quantities, payment method and final payable total in noVNC. The payment page may not expose the full total to automation.')
        print('Dry-run checkpoint: no order submitted. Final payment/order button remains user-operated until its behavior is verified.')

    def upi(self):
        if not exact(self.page, 'Select Payment Method').is_visible():
            print('Open payment page first.'); return
        targets = [exact(f,'Generate QR') for f in self.page.frames]
        targets = [t for t in targets if t.count()]
        if len(targets) != 1 or targets[0].count() != 1:
            print('QR control missing or ambiguous. Expand UPI manually; run frames.'); return
        if self.dry_run:
            print('Dry run: QR control located. No payment initiated.'); return
        if self.payment_started:
            print('Payment attempt already made in this session; check status, do not retry.'); return
        if not self.review or bill_gap(self.review[1]) != 0:
            print('No reconciled cart review. Return to cart and run payment again.'); return
        print('Prior cart total:', self.review[1]['Grand total'])
        print('Prior address:', self.review[0])
        print('Verify current address, items, quantity, and exact payable amount in noVNC. If not visible or changed, stop.')
        if input('Type the exact current payable amount in INR (or blank to cancel): ').strip() != str(self.review[1]['Grand total']):
            print('Amount not confirmed; stopping.'); return
        if input('Generate payment QR for this reviewed order? Type GENERATE: ').strip() != 'GENERATE': return
        self.payment_started = True
        unique_click(targets[0])
        print('QR requested once. Authorize only in your trusted UPI app. Never enter PIN here.')

    def status(self):
        # No credential or QR extraction; no automatic retries or success inference.
        for label in ('Payment successful','Order placed successfully','Payment failed','Payment pending','Order confirmed'):
            if any(exact(f,label).count() for f in self.page.frames):
                print('Visible status label:', label)
        print('Verify the actual order in Blinkit order history. No success inferred from navigation.')


def bill_gap(result):
    required = ('Items total','Delivery charge','Handling charge','Grand total')
    if not all(k in result for k in required): return None
    return result['Grand total'] - sum(v for k,v in result.items() if k != 'Grand total')


def saved_addresses(text):
    if 'Your saved address' not in text: return []
    lines = [x.strip() for x in text.rsplit('Your saved address',1)[1].splitlines() if x.strip()]
    # Observed layout: label followed by full address on one line. Fail closed on other layouts.
    if len(lines)%2: return []
    return [(lines[i],lines[i+1]) for i in range(0,len(lines),2) if len(lines[i+1])>10]

