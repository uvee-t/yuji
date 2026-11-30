import unittest
from yuji.voice_io import digits, normalize
from yuji.voice_agent import station_options, filter_departures
from yuji.speech import transcribe
from unittest.mock import patch
import io,wave

class VoiceTests(unittest.TestCase):
    def test_digits(self):
        self.assertEqual(digits('nine eight zero one'), '9801')
        self.assertEqual(digits('nine unclear one'),'')
    def test_confirmation(self):
        self.assertEqual(normalize('yes please','yesno'),'yes')
        self.assertEqual(normalize('yes but not now','yesno'),'no')
    def test_station(self):
        rows=[{'code':'NDLS','name':'New Delhi'},{'code':'DLI','name':'Delhi Jn'},{'code':'NJP','name':'New Jalpaiguri'}]
        self.assertEqual(len(station_options(rows,'Delhi')),2)
        self.assertEqual(station_options(rows,'NDLS')[0]['code'],'NDLS')
        self.assertEqual(station_options(rows,'New Delhi')[0]['code'],'NDLS')
    def test_time_windows(self):
        rows=[{'from':{'departure':t}} for t in ('02:00','06:00','12:00','23:00')]
        self.assertEqual(len(filter_departures(rows,'05:00','12:00')),1)
        self.assertEqual(len(filter_departures(rows,'21:00','05:00')),2)
    def test_bad_audio(self):
        with self.assertRaises(Exception): transcribe(b'not wave')
    def test_private_never_cloud(self):
        b=io.BytesIO()
        with wave.open(b,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0'*3200)
        with patch('yuji.speech.cloud') as cloud, patch('yuji.speech.local_model',side_effect=RuntimeError('no model')):
            with self.assertRaises(Exception): transcribe(b.getvalue(),True)
            cloud.assert_not_called()
