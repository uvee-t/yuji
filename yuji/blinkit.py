"""Blinkit adapter based on the supplied live accessibility snapshots."""
from yuji.voice_io import check as check_cancel
from yuji.voice_io import print, input, note
import re
from urllib.parse import urlsplit, parse_qs
from dataclasses import dataclass, asdict
from playwright.sync_api import expect

SEARCH_NAME = 'Search for atta dal and more'
CARD = re.compile(r'^\s*- button "(.+ ₹[\d,.]+(?: ₹[\d,.]+)* ADD)":?$', re.M)
PRICE = re.compile(r'₹([\d,]+(?:\.\d+)?)')
SIZE = re.compile(r'((?:\d+\s*x\s*)?\d+(?:\.\d+)?\s*(?:ltr|litres?|ml|kg|g|gm|grams?|pcs|pc|packs?))$', re.I)

@dataclass(frozen=True)
class Product:
    id: int
    name: str
    size: str
    price: str
    accessible_name: str

    def public(self):
        return {k:v for k,v in asdict(self).items() if k != 'accessible_name'}


def query_url_matches(url, query):
    parsed=urlsplit(url)
    if parsed.hostname not in ('blinkit.com','www.blinkit.com') or parsed.scheme!='https' or not parsed.path.startswith('/s/'): return False
    norm=lambda t: ' '.join(re.findall(r'\w+',t.casefold()))
    return any(norm(v)==norm(query) for key in ('q','query','search') for v in parse_qs(parsed.query).get(key,[]))

def parse_products(snapshot):
    products = []
    seen = set()
    for match in CARD.finditer(snapshot):
        label = match.group(1)
        if label in seen: continue
        seen.add(label)
        price = PRICE.search(label)
        title = re.sub(r'^\d+% OFF\s+', '', label[:price.start()].strip())
        title = re.sub(r'^\d+\s+mins?\s+', '', title, flags=re.I)
        size = SIZE.search(title)
        products.append(Product(len(products)+1, title[:size.start()].strip() if size else title,
                                size.group(1) if size else '', price.group(1).replace(',', ''), label))
    return products


class Blinkit:
    def __init__(self, page):
        self.page = page
        self.products = []
        self.selected = None

    def search(self, query, existing_product=None):
        self.products = []
        self.selected = None
        check_cancel()
        # Accept the observed search box plus visible search placeholders. Never fill an unrelated textbox.
        def search_field():
            known=self.page.get_by_role('textbox',name=SEARCH_NAME,exact=True).filter(visible=True)
            if known.count()==1: return known
            return self.page.locator('input[placeholder*="search" i]:visible:not([placeholder*="location" i])')
        field=search_field()
        if field.count()!=1:
            link=self.page.locator('a[href="/s/"]:visible')
            expect(link).to_have_count(1,timeout=8000)
            link.click(timeout=8000)
            field=self.page.locator('input[placeholder*="search" i]:visible:not([placeholder*="location" i])')
            # The known accessibility name may come from a placeholder or label.
            known=self.page.get_by_role('textbox',name=SEARCH_NAME,exact=True).filter(visible=True)
            field=known.or_(field)
        expect(field).to_have_count(1,timeout=8000)
        expect(field).to_be_editable(timeout=8000)
        before_url=self.page.url
        check_cancel(); field.fill(query); field.press('Enter')
        # The result title can differ in punctuation/case/spacing, but must still match the requested query.
        tokens=re.findall(r'\w+',query)
        if not tokens: raise ValueError('Empty search query')
        phrase=r'\W+'.join(map(re.escape,tokens))
        pattern=re.compile(r'^(?:Showing results for|Search results for|Results for)\s*["“\']?'+phrase+r'["”\']?\s*$',re.I)
        heading=self.page.get_by_role('button',name=pattern).or_(self.page.get_by_text(pattern)).filter(visible=True)
        try: expect(heading.first).to_be_visible(timeout=5000)
        except AssertionError:
            # A changed, explicitly matching search URL is also evidence of navigation.
            # Never accept a stale result list merely because a search box has text.
            if self.page.url==before_url or not query_url_matches(self.page.url,query): raise
        # A verified search can legitimately have no addable results (out of stock, etc.).
        cards=self.page.get_by_role('button',name=re.compile(r'₹.* ADD$')).filter(visible=True)
        if existing_product is not None:
            name=re.escape(existing_product.name+' '+existing_product.size)
            cards=cards.or_(self.page.get_by_role('button',name=re.compile(name+r' ₹[\d,.]+(?: ₹[\d,.]+)* \d+$',re.I)).filter(visible=True))
        empty=self.page.get_by_text(re.compile(r'^(?:No results found|No products found|No items found|No matching products)$',re.I)).filter(visible=True)
        expect(cards.first.or_(empty.first).first).to_be_visible(timeout=10000)
        check_cancel()
        return self.refresh()

    def refresh(self):
        self.selected = None
        self.products = parse_products(self.page.locator('body').aria_snapshot(timeout=10000))
        return self.products

    def add(self, product):
        # Refresh the label just before clicking: ETA and discount text can change.
        self.selected = None
        self.products = []
        fresh = parse_products(self.page.locator('body').aria_snapshot(timeout=10000))
        matches = [p for p in fresh if (p.name, p.size, p.price) ==
                   (product.name, product.size, product.price)]
        if len(matches) != 1:
            note('ADD stopped before click: selected name, size and price no longer uniquely match. Run products and choose again.')
            return
        card = self.page.get_by_role('button', name=matches[0].accessible_name, exact=True)
        try:
            expect(card).to_have_count(1, timeout=5000)
        except AssertionError:
            note('ADD stopped before click: product card is missing or ambiguous. Run products again.')
            return
        add = card.get_by_role('button', name='ADD', exact=True)
        try:
            expect(add).to_have_count(1, timeout=5000)
            expect(add).to_be_visible(timeout=5000)
            expect(add).to_be_enabled(timeout=5000)
        except AssertionError:
            note('ADD stopped before click: ADD control missing, ambiguous, hidden or disabled. Inspect browser.')
            return
        note('ADD: unique product and control verified; clicking once.')
        from playwright.sync_api import Error
        try:
            check_cancel(); add.click(timeout=10000)
        except Error:
            note('ADD click outcome uncertain. Check My Cart before attempting another addition.')
            return
        try:
            expect(card).to_have_count(0, timeout=5000)
            note('Product control changed. Verify quantity in My Cart; addition not yet confirmed.')
            return True
        except AssertionError:
            note('Click returned but ADD state did not change. Check My Cart; do not retry blindly.')

    def quantity(self, product, desired, expected_current=None):
        """Only click controls with explicit accessible increase/decrease labels."""
        if type(desired) is not int or not 0 <= desired <= 10:
            raise ValueError('Quantity must be between 0 and 10')
        name = re.escape(product.name + ' ' + product.size)
        pattern = re.compile(r'^(?:\d+% OFF\s+)?(?:\d+\s+mins?\s+)?'+name+r' ₹[\d,.]+(?: ₹[\d,.]+)* (\d+)$',re.I)
        for step in range(11):
            cards = self.page.get_by_role('button',name=pattern)
            if cards.count()!=1: return False
            snapshot=cards.aria_snapshot()
            m=re.search(r'^- button "(.+)"',snapshot,re.M)
            current=pattern.fullmatch(m.group(1)) if m else None
            if not current: return False
            count=int(current.group(1))
            if step==0 and expected_current is not None and count!=expected_current: return False
            if count==desired: return True
            label=re.compile(r'^(increase(?: quantity)?|add one|\+)$' if desired>count else r'^(decrease(?: quantity)?|remove one|−|-)$',re.I)
            control=cards.get_by_role('button',name=label)
            if control.count()!=1 or not control.is_visible() or not control.is_enabled(): return False
            check_cancel(); control.click(timeout=5000)
            if desired==0 and count==1:
                expect(self.page.get_by_role('button',name=re.compile(name+r' ₹.* ADD$',re.I))).to_be_visible(timeout=5000)
                return True
            expected=count+(1 if desired>count else -1)
            next_pattern=re.compile(pattern.pattern.replace(r'(\d+)$',str(expected)+'$'),re.I)
            expect(self.page.get_by_role('button',name=next_pattern)).to_have_count(1,timeout=5000)
        return False
