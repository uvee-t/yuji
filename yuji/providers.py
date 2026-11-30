from urllib.parse import urlencode

SITES = {
    'blinkit': 'https://blinkit.com/',
    'zepto': 'https://www.zepto.com/',
    'railway': 'https://enquiry.indianrail.gov.in/ntes/',
    'trains': 'https://enquiry.indianrail.gov.in/ntes/',
    'pnr': 'https://www.indianrail.gov.in/',
    'irctc': 'https://www.irctc.co.in/',
    'uber': 'https://m.uber.com/',
}

# Provider-specific API clients belong here once access is approved.
def uber_link():
    return SITES['uber']
