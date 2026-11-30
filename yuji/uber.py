"""Official Uber universal links; never requests or charges for a ride."""
from yuji.voice_io import print, input
import json
import math
import os
from dataclasses import dataclass
from urllib.parse import urlencode


@dataclass(frozen=True)
class Place:
    latitude: float
    longitude: float
    address: str

    def __post_init__(self):
        if not (math.isfinite(self.latitude) and math.isfinite(self.longitude)
                and -90 <= self.latitude <= 90 and -180 <= self.longitude <= 180):
            raise ValueError('Invalid coordinates')
        if not self.address.strip():
            raise ValueError('Address required')

    def payload(self):
        return json.dumps({'latitude': self.latitude, 'longitude': self.longitude,
                           'addressLine1': self.address}, ensure_ascii=False, separators=(',', ':'))


def ride_link(client_id: str, destination: Place, pickup: Place | None = None):
    if not client_id.strip():
        raise ValueError('Set UBER_CLIENT_ID to your application client ID')
    # Omit pickup for user-selected/current pickup in Uber itself.
    params = {'client_id': client_id.strip(), 'drop[0]': destination.payload()}
    if pickup is not None:
        params['pickup'] = pickup.payload()
    return 'https://m.uber.com/looking?' + urlencode(params)


def geocode(query, client):
    key = os.getenv('GEOAPIFY_API_KEY', '').strip()
    if not key:
        raise ValueError('Set GEOAPIFY_API_KEY or enter coordinates manually')
    response = client.get('https://api.geoapify.com/v1/geocode/search', params={
        'text': query, 'format': 'json', 'limit': 5, 'apiKey': key,
        'filter': 'countrycode:in'}, timeout=8)
    response.raise_for_status()
    return [Place(float(r['lat']), float(r['lon']), r['formatted'])
            for r in response.json().get('results', []) if r.get('formatted') and 'lat' in r and 'lon' in r]


def choose_place(query, client):
    query = query or input('Place or full address (blank cancels): ').strip()
    if not query:
        raise ValueError('Cancelled')
    if not os.getenv('GEOAPIFY_API_KEY', '').strip():
        print('No geocoding key. Enter verified coordinates for:', query)
        lat, lon = input('Latitude,longitude: ').split(',')
        return Place(float(lat), float(lon), query)
    print('Looking up place...')
    results = geocode(query, client)
    if not results:
        raise ValueError('No matches; retry with a more specific address')
    for i, p in enumerate(results, 1):
        print(f'{i}. {p.address} ({p.latitude}, {p.longitude})')
    choice = input('Select matching place number (blank cancels): ').strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(results):
        raise ValueError('No valid place selected')
    return results[int(choice)-1]


def run_ride(pickup=None, destination=None):
    import httpx
    client_id = os.getenv('UBER_CLIENT_ID', '').strip()
    if not client_id:
        print('Set UBER_CLIENT_ID in .env (no secret or token needed).')
        return
    try:
        with httpx.Client() as client:
            pickup = pickup or input('Pickup address, or type current to choose pickup in Uber: ').strip()
            if not pickup:
                return
            start = None if pickup.lower() in ('current', 'my location', 'current location', 'my current location') else choose_place(pickup, client)
            end = choose_place(destination, client)
        print('Pickup:', start.address if start else 'Choose/confirm current location in Uber')
        print('Destination:', end.address)
        print('Uber will show live prices and request your booking confirmation.')
        if input('Prepare this ride link? Type yes: ').strip().lower() != 'yes':
            return
        print('Open this link on your phone (contains trip locations; share privately):')
        print(ride_link(client_id, end, start))
        print('Ride prepared, NOT booked.')
    except (ValueError, KeyError, TypeError, httpx.HTTPError, EOFError, KeyboardInterrupt):
        print('Ride preparation stopped. Check the location, API configuration or connection and retry. No booking made.')
