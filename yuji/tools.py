"""Small provider-neutral tool registry and local timing instrumentation."""
from yuji.voice_io import print, input
from time import perf_counter

class Tools:
    def __init__(self):
        self.registry = {}
    def register(self, name, fn):
        self.registry[name] = fn
    def run(self, name, *args, **kwargs):
        start = perf_counter()
        try:
            return self.registry[name](*args, **kwargs)
        finally:
            print(f'[timing] {name}: {(perf_counter()-start)*1000:.0f} ms')
