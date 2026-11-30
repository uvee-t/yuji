import unittest
from unittest.mock import MagicMock, patch
from yuji.location import DeliveryLocation, clean_location, matching_header
from yuji.voice_io import command, normalize

class LocationTests(unittest.TestCase):
    def test_spoken_pin_and_header(self):
        self.assertEqual(clean_location('one four four four zero one'),'144401')
        self.assertEqual(clean_location('एक चार चार चार शून्य एक'),'144401')
        self.assertTrue(matching_header('Delivery in 8 minutes\nPhagwara, Punjab, India','Phagwara\nPunjab, India','144401'))
        self.assertFalse(matching_header('Delivery in 8 minutes\nJalandhar, Punjab, India','Phagwara\nPunjab, India','144401'))
        self.assertFalse(matching_header('Select Location','Phagwara','Phagwara'))
    def fixture(self, ready=True):
        page=MagicMock(); session=MagicMock(); field=MagicMock(); field.count.return_value=1
        selected=MagicMock(); selected.inner_text.return_value='Phagwara\nPunjab, India'
        results=MagicMock(); results.all.return_value=[selected]
        page.locator.side_effect=lambda selector: field if selector.startswith('input') else results
        ask=MagicMock(return_value='yes'); say=MagicMock(); pick=MagicMock()
        location=DeliveryLocation(page,session,ask,say,pick)
        location.open=MagicMock(); location.wait=MagicMock(side_effect=[['Phagwara\nPunjab, India'],ready]); location.suggestions=MagicMock(return_value=['Phagwara\nPunjab, India'])
        return location,field,selected,ask,say
    def test_set_one_exact_match_without_redundant_confirmation(self):
        loc,field,selected,ask,say=self.fixture()
        self.assertEqual(loc.set('Phagwara'),('Phagwara\nPunjab, India','Phagwara'))
        field.fill.assert_called_with('Phagwara'); ask.assert_not_called(); selected.click.assert_called_once(); say.assert_called_once()
    def test_unverified_location_fails_closed(self):
        loc,field,selected,ask,say=self.fixture(False)
        with self.assertRaisesRegex(ValueError,'did not verify'): loc.set('Phagwara')
        say.assert_not_called()
    def test_casual_voice_and_negation(self):
        self.assertEqual(command('Bhai, ruk zara'),'pause')
        self.assertEqual(command('phir se bolo'),'repeat')
        self.assertIsNone(command('stop at Delhi'))
        self.assertEqual(normalize('Haa yaar, kar de','yesno'),'yes')
        self.assertEqual(normalize('Haa yaar, mat kar','yesno'),'no')
        self.assertEqual(normalize('dusra wala','choice'),'2')

if __name__=='__main__': unittest.main()
