"""Parse only the observed cart layout; unknown layouts fail closed."""
import re
from decimal import Decimal
from collections import Counter


def cart_items(text):
    start = text.rfind('My Cart')
    end = text.find('Bill details', start)
    if start < 0 or end < 0:
        raise ValueError('Cart boundaries not found')
    lines = [x.strip() for x in text[start:end].splitlines() if x.strip()]
    shipment = [re.fullmatch(r'Shipment of (\d+) items?', x) for x in lines]
    counts = [int(x.group(1)) for x in shipment if x]
    if len(counts) != 1:
        raise ValueError('Unknown shipment layout')
    rows = []
    for i in range(len(lines)-5):
        name, size, price, minus, qty, plus = lines[i:i+6]
        if (re.fullmatch(r'₹[\d,]+(?:\.\d+)?', price) and minus == 'U' and plus == '5'
                and re.fullmatch(r'[1-9]\d*', qty)):
            rows.append((name, size, int(qty), Decimal(price[1:].replace(',', ''))))
    if not rows or sum(x[2] for x in rows) != counts[0]:
        raise ValueError('Cart rows or shipment count could not be verified')
    return rows


def matches_cart(rows, expected):
    actual = Counter()
    wanted = Counter()
    for name, size, qty, _ in rows:
        actual[(name,size)] += qty
    for name, size, qty in expected:
        wanted[(name,size)] += qty
    return actual == wanted
