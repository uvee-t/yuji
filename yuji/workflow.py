"""Guided multi-item workflow; stop at uncertain states, never retry mutations."""
from yuji.agent import select_product, shopping_plan
from yuji.checkout import open_cart, login, otp, OTP_SELECTOR
from yuji.payment import exact
from yuji.cart_state import cart_items, matches_cart
from yuji.tools import Tools
from playwright.sync_api import expect


def shop(blinkit, checkout, goal, query=None):
    page = blinkit.page
    checkout.review = None
    if checkout.payment_started:
        print('Existing payment attempt; check status before a new workflow.'); return
    tools = Tools()
    for name, fn in [('plan',shopping_plan),('search',blinkit.search),('select',select_product),('add',blinkit.add),('cart',open_cart),('bill',checkout.bill)]:
        tools.register(name,fn)
    plan = tools.run('plan',goal)
    if plan['question']:
        print('Please clarify:',plan['question']); return
    print('Shopping plan:',plan['items'])
    if input('Is this the intended shopping list? Type yes: ').strip().lower() != 'yes': return
    expected=[]
    for request in plan['items']:
        products = tools.run('search',request['query'])
        result = tools.run('select',request['requirement'],products)
        item = next((p for p in products if p.id == result.get('id')),None)
        if item is None:
            print('Please clarify:',result.get('reason','No unique match')); return
        qty=request['packs']
        print(f'Found {item.name} {item.size}, ₹{item.price} per pack; requested {qty}.')
        if input('Add this product? Type yes: ').strip().lower() != 'yes': return
        if not tools.run('add',item):
            print('Addition not verified. Inspect cart before continuing.'); return
        if qty > 1:
            if not blinkit.quantity(item,qty):
                print('Quantity controls not reliably identified. Set quantity in noVNC, then confirm.')
                if input('Quantity set correctly? Type yes: ').strip().lower() != 'yes': return
        expected.append((item.name,item.size,qty))
    tools.run('cart',page)
    try:
        rows=cart_items(page.locator('body').inner_text())
        for name,size,qty,price in rows: print(f'{qty} × {name} {size} | displayed ₹{price}')
        if not matches_cart(rows,expected):
            print('Cart differs from intended items/quantities. Resolve manually before checkout.'); return
    except ValueError as exc:
        print(str(exc),'; review cart manually.'); return
    if input('Confirm verified cart? Type yes: ').strip().lower() != 'yes': return
    if exact(page,'Login to Proceed').is_visible():
        login(page)
        try: expect(page.locator(OTP_SELECTOR)).to_have_count(4,timeout=12000)
        except AssertionError: print('OTP screen not ready; continue manually.'); return
        otp(page)
    if exact(page,'Proceed').is_visible():
        checkout.proceed()
        checkout.address('')
    if not exact(page,'Proceed To Pay').is_visible():
        print('Finish address selection in noVNC, then run payment.'); return
    # Recheck cart after authentication/address changes.
    try:
        if not matches_cart(cart_items(page.locator('body').inner_text()),expected):
            print('Cart changed after address selection. Review manually.'); return
    except ValueError:
        print('Cart could not be reverified; review manually.'); return
    checkout.payment()
    if exact(page,'Select Payment Method').is_visible():
        print('Payment page ready. Run upi, then link. Payment authorization remains in your UPI app.')
