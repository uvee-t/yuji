import sys, types, unittest, struct, wave, io, time
from unittest.mock import patch
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import server
from yuji.voice_io import ask

class FakeFlow:
    def __init__(self,s): self.s=s
    def run(self,text):
        self.s.say('Task received.')
        val=ask('Speak the four digits.','digits',True)
        if val=='1234': self.s.say('Private step complete.')
    def close(self): pass

class SocketTests(unittest.TestCase):
    def setUp(self):
        # A disconnected session retains the single-user lock until its worker exits.
        deadline=time.monotonic()+2
        while server.lock.locked() and time.monotonic()<deadline: time.sleep(.02)
        self.assertFalse(server.lock.locked())
    def test_voice_roundtrip_private(self):
        module=types.ModuleType('yuji.voice_flow'); module.VoiceFlow=FakeFlow
        calls=[]
        def stt(data,private): calls.append(private); return 'one two three four' if private else 'test railway'
        client=TestClient(server.app,base_url='http://localhost:8008')
        with patch.dict(sys.modules,{'yuji.voice_flow':module}),patch('server.transcribe',stt):
            with client.websocket_connect('/voice',headers={'origin':'http://localhost:8008','host':'localhost:8008'}) as ws:
                first=ws.receive_json(); self.assertEqual(first['type'],'prompt')
                ws.send_bytes(first['id'].encode()+b'audio')
                events=[]
                while True:
                    e=ws.receive_json(); events.append(e)
                    if e['type']=='prompt': break
                self.assertTrue(e['private']); ws.send_bytes(e['id'].encode()+b'private audio')
                while True:
                    e=ws.receive_json(); events.append(e)
                    if e['type']=='prompt': break
                self.assertEqual(calls,[False,True]); self.assertNotIn('one two three four',str(events)); self.assertIn('Private step complete.',str(events))
    def test_reject_cross_origin(self):
        with TestClient(server.app,base_url='http://localhost:8008') as client:
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect('/voice',headers={'origin':'https://evil.example','host':'localhost:8008'}): pass

class BusyFlow:
    def __init__(self,s): self.s=s
    def run(self,text):
        import time
        self.s.say('Working on task.')
        while True:
            self.s.check(); time.sleep(.01)
    def close(self): pass

class InterruptTests(unittest.TestCase):
    def test_busy_voice_control_local_and_cancel(self):
        module=types.ModuleType('yuji.voice_flow'); module.VoiceFlow=BusyFlow
        calls=[]
        def stt(data,private,control=False):
            calls.append((private,control)); return 'stop' if control else 'test railway'
        client=TestClient(server.app,base_url='http://localhost:8008')
        with patch.dict(sys.modules,{'yuji.voice_flow':module}),patch('server.transcribe',stt):
            with client.websocket_connect('/voice',headers={'origin':'http://localhost:8008','host':'localhost:8008'}) as ws:
                first=ws.receive_json(); ws.send_bytes(first['id'].encode()+b'audio')
                while ws.receive_json().get('text')!='Working on task.': pass
                ws.send_bytes(b'0'*32+b'interruption')
                events=[]
                while True:
                    e=ws.receive_json(); events.append(e)
                    if e['type']=='prompt': break
                self.assertEqual(calls,[(False,False),(False,True)])
                self.assertTrue(any(e['type']=='say' and e['text'].startswith('Stopped.') for e in events))
