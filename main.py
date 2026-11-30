import argparse
import os
import re
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, Error
from yuji.providers import SITES
from yuji.blinkit import Blinkit
from yuji.checkout import inspect_page, cart, login, otp
from yuji.payment import Checkout


def show(products):
    for p in products:
        print(f'{p.id:2}. {p.name} | {p.size or "size unknown"} | ₹{p.price}')
    print(f'{len(products)} visible ADD product cards.')


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', choices=SITES, default='blinkit')
    parser.add_argument('--goal')
    parser.add_argument('--dry-run', action='store_true', help='Stop before final payment; all checkout actions currently use this mode')
    parser.add_argument('--enable-payment', action='store_true', help='Allow confirmed QR generation only')
    parser.add_argument('--persistent', action='store_true', help='Keep private Chromium profile across launches')
    parser.add_argument('--shop', action='store_true', help='Guided multi-item checkout')
    parser.add_argument('--query', help='Search without Groq')
    parser.add_argument('--pickup', help='Uber pickup address or current')
    parser.add_argument('--destination', help='Uber destination address')
    parser.add_argument('--rail-action', choices=['between','schedule','live','board','stations','trains','pnr'])
    parser.add_argument('--origin')
    parser.add_argument('--train')
    parser.add_argument('--date')
    parser.add_argument('--station')
    parser.add_argument('--hours', type=int, choices=[2,4,6,8], default=4)
    args = parser.parse_args()
    intent = {}
    if args.goal and re.search(r'\bpnr\b',args.goal,re.I):
        from yuji.railway import run_railway
        run_railway('pnr')
        return
    site, query = args.site, args.query
    if args.goal:
        from yuji.agent import interpret
        intent = interpret(args.goal)
        site = intent.get('site')
        if site not in SITES: raise ValueError('Unknown service')
        query = query or intent.get('query')
        print('Suggested search:', query)
    if site == 'railway' or args.rail_action or (args.goal and site in ('trains','pnr','irctc')):
        from yuji.railway import run_railway
        action = args.rail_action or intent.get('rail_action') or ('pnr' if site=='pnr' else None)
        try:
            run_railway(action, args.origin or intent.get('origin'), args.destination or intent.get('destination'), args.train or intent.get('train'), args.date or intent.get('day'), args.station or intent.get('station'), args.hours)
        except (ValueError, RuntimeError, KeyError, TypeError) as exc:
            print('Railway enquiry incomplete:', str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'Unexpected API response format')
        return
    if site == 'uber':
        from yuji.uber import run_ride
        run_ride(args.pickup or (intent.get('pickup') if args.goal else None),
                 args.destination or (intent.get('destination') if args.goal else None) or query)
        return
    with sync_playwright() as p:
        headless = os.getenv('HEADLESS', 'false').lower() == 'true'
        width = int(os.getenv('SCREEN_WIDTH', '1280'))
        height = int(os.getenv('SCREEN_HEIGHT', '800'))
        launch_args = [] if headless else ['--start-maximized', '--window-position=0,0', f'--window-size={width},{height}']
        options = {'viewport': {'width': width, 'height': height}} if headless else {'no_viewport': True}
        browser = None
        if args.persistent:
            profile = os.getenv('YUJI_PROFILE_DIR', '.yuji-profile')
            os.makedirs(profile, mode=0o700, exist_ok=True)
            context = p.chromium.launch_persistent_context(profile, headless=headless, args=launch_args, **options)
        else:
            browser = p.chromium.launch(headless=headless, args=launch_args)
            context = browser.new_context(**options)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(SITES[site], wait_until='domcontentloaded', timeout=60000)
            print('Opened:', page.title(), page.url)
            blinkit = Blinkit(page) if site == 'blinkit' else None
            checkout = Checkout(page, dry_run=args.dry_run or not args.enable_payment) if blinkit else None
            if blinkit and query and args.shop:
                try:
                    from yuji.workflow import shop
                    shop(blinkit, checkout, args.goal or query, query)
                except (Error, AssertionError, ValueError, RuntimeError):
                    print('Guided workflow stopped; inspect before continuing. No automatic retry.')
            elif blinkit and query:
                try: show(blinkit.search(query))
                except (Error, AssertionError) as exc:
                    print('Automatic search incomplete. Set location / inspect page and retry:', type(exc).__name__)
            print('Commands: inspect, search, products, choose, add, cart, login, otp, bill, proceed, addresses, address, payment, frames, cash, upi, status, watch, verify, quantity, link, shop, confirm, pause, quit. Location/login/cart review manually in browser.')
            while True:
                try:
                    raw = input('yuji> ').strip()
                    command, _, value = raw.partition(' ')
                    command = command.lower()
                    if command == 'quit': break
                    if command == 'inspect': inspect_page(page)
                    elif command == 'watch' and checkout:
                        from yuji.monitor import watch
                        watch(checkout, int(value or '60'))
                    elif command == 'quantity' and blinkit:
                        # Use an exact product identity from a fresh explicit user selection.
                        item = blinkit.selected
                        if not item: print('Select a product first; otherwise adjust in noVNC.'); continue
                        qty = int(value)
                        if not 0 <= qty <= 10: print('Quantity must be 0–10.'); continue
                        if input(f'Set {item.name} {item.size} to {qty} packs? Type yes: ').strip().lower() != 'yes': continue
                        if not blinkit.quantity(item,qty): print('No verified quantity control. Adjust manually in noVNC.')
                    elif command == 'verify' and blinkit:
                        from yuji.cart_state import cart_items
                        from yuji.checkout import open_cart
                        open_cart(page)
                        for name,size,qty,price in cart_items(page.locator('body').inner_text()):
                            print(f'{qty} × {name} {size} | displayed ₹{price}')
                    elif command == 'link' and checkout:
                        from yuji.qr import payment_link
                        payment_link(checkout)
                    elif command == 'shop' and blinkit:
                        from yuji.workflow import shop
                        goal = value or args.goal or query
                        if not goal: print('Provide a shopping goal.'); continue
                        if value:
                            from yuji.agent import interpret
                            intent = interpret(value)
                            if intent.get('site') != 'blinkit' or not intent.get('query'):
                                print('Provide a Blinkit shopping goal.'); continue
                            query = intent['query']
                        shop(blinkit, checkout, goal, query)
                    elif command == 'cart' and blinkit: cart(page)
                    elif command == 'login' and blinkit: login(page)
                    elif command == 'otp' and blinkit: otp(page)
                    elif command in ('bill','proceed','addresses','payment','frames','cash','confirm','upi','status') and checkout:
                        getattr(checkout, command)()
                    elif command == 'address' and checkout: checkout.address(value)
                    elif command == 'pause': page.pause()
                    elif command == 'search':
                        if blinkit:
                            query = value or input('Product: ').strip()
                            if query: show(blinkit.search(query))
                        else:
                            print('Automatic search is implemented only for Blinkit; use browser manually.')
                    elif command == 'products' and blinkit: show(blinkit.refresh())
                    elif command == 'choose' and blinkit:
                        if not blinkit.products: print('Run products or search first.'); continue
                        blinkit.selected = None
                        if value.isdigit(): chosen = int(value)
                        else:
                            from yuji.agent import select_product
                            result = select_product(value or args.goal or query or input('What product do you want? '), blinkit.products)
                            print(result.get('reason', ''))
                            chosen = result.get('id')
                        blinkit.selected = next((x for x in blinkit.products if x.id == chosen), None)
                        print('Selected:', blinkit.selected.public() if blinkit.selected else 'None; clarify or choose ID.')
                    elif command == 'add' and blinkit:
                        item = blinkit.selected
                        if not item: print('Choose a product first.'); continue
                        if input(f'Add one {item.name} {item.size} at ₹{item.price}? Type yes: ').strip().lower() == 'yes':
                            if blinkit.add(item): blinkit.selected = item
                        else: print('Cancelled.')
                    else: print('Use inspect, search, products, choose [ID], add, cart, login, otp, bill, proceed, addresses, address, payment, frames, cash, upi, status, watch, verify, quantity, link, shop, confirm, pause or quit.')
                except (EOFError, KeyboardInterrupt): break
                except (Error, AssertionError, ValueError, RuntimeError) as exc:
                    print('Action incomplete:', type(exc).__name__, '(details omitted for privacy; inspect browser)')
        finally:
            context.close()
            if browser: browser.close()

if __name__ == '__main__': main()
