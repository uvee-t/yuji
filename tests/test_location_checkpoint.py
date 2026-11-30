"""Regression tests for the reported location-selected-but-search-never-starts case."""
from unittest import TestCase
from unittest.mock import MagicMock, patch
from decimal import Decimal
from yuji.location import DeliveryLocation, ADDRESS, WIDGET, FIELD, RESULTS
from yuji.voice_flow import VoiceFlow
from yuji.blinkit import Product

class LocationCheckpointTests(TestCase):
    def test_widget_without_semantic_banner(self):
        page=MagicMock(); address=MagicMock(); address.count.return_value=1; address.inner_text.return_value='Example locality, City'
        page.locator.return_value=address
        loc=DeliveryLocation(page,MagicMock(),MagicMock(),MagicMock(),MagicMock())
        self.assertEqual(loc.header(),'Example locality, City'); page.get_by_role.assert_not_called()

    def test_abbreviated_label_continues_after_one_click(self):
        page=MagicMock(); field=MagicMock(); field.count.return_value=1
        row=MagicMock(); row.inner_text.return_value='Example Town State, India'
        results=MagicMock(); results.all.return_value=[row]
        page.locator.side_effect=lambda s:field if s==FIELD else results
        loc=DeliveryLocation(page,MagicMock(),MagicMock(),MagicMock(),MagicMock()); loc.open=MagicMock(); loc.header=MagicMock(return_value='Example Town'); loc.observed=MagicMock(return_value='Example Town'); loc.allow_reprompt=False
        loc.resolve=MagicMock(return_value=row.inner_text.return_value); loc.suggestions=MagicMock(return_value=[row.inner_text.return_value]); loc.wait=MagicMock(side_effect=[[row.inner_text.return_value],False]);
        with patch('yuji.location.same_locality',return_value=True) as model:
            result=loc.set('Example Town State'); self.assertEqual(result,('Example Town State, India','Example Town State')); row.click.assert_called_once(); loc.ask.assert_not_called(); page.reload.assert_not_called()
            self.assertTrue(loc.matches('Example Town',*result)); model.assert_called_once()

    def test_conflicting_pins_rejected_even_if_model_would_accept(self):
        loc=DeliveryLocation(MagicMock(),MagicMock(),MagicMock(),MagicMock(),MagicMock())
        with patch('yuji.location.same_locality',return_value=True) as model:
            self.assertFalse(loc.matches('Example Town 123456','Example Town 654321','Example Town')); model.assert_not_called()

    def test_selector_still_open_not_verified(self):
        loc=DeliveryLocation(MagicMock(),MagicMock(),MagicMock(),MagicMock(),MagicMock()); loc.field=MagicMock(); loc.field.return_value.count.return_value=1; loc.wait=MagicMock(return_value=False)
        with patch('yuji.location.same_locality',return_value=True) as model:
            self.assertFalse(loc.verified('Example locality','Example locality')); model.assert_not_called()

    def test_different_location_stops(self):
        loc=DeliveryLocation(MagicMock(),MagicMock(),MagicMock(),MagicMock(),MagicMock())
        with patch('yuji.location.same_locality',return_value=False) as model:
            for _ in range(5): self.assertFalse(loc.matches('Other city','Example locality, City','Example locality'))
            model.assert_called_once()

    def test_store_closed_separate_from_address(self):
        p=MagicMock(); address=MagicMock(); address.count.return_value=1; address.inner_text.return_value='Example Town'; widget=MagicMock(); widget.count.return_value=1; widget.inner_text.return_value='Store Closed Example Town'
        p.locator.side_effect=lambda s: widget if s==WIDGET else address
        loc=DeliveryLocation(p,MagicMock(),MagicMock(),MagicMock(),MagicMock())
        self.assertEqual(loc.header(),'Example Town'); self.assertTrue(loc.store_closed())

    @patch.dict('os.environ',{'YUJI_DEVICE_LOCATION':'false'})
    def test_reuse_already_selected_location_and_continue_original_order(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.finish_cart=MagicMock(); item=Product(1,'Milk','1 ltr','60','card'); plan={'question':None,'items':[{'query':'milk','requirement':'one litre milk','packs':1}]}
        with patch('yuji.voice_flow.DeliveryLocation') as loc,patch('yuji.voice_flow.Blinkit') as blink,patch('yuji.voice_flow.select_product',return_value={'id':1}),patch('yuji.voice_flow.ask') as ask,patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[('Milk','1 ltr',1,Decimal('60'))]):
            loc.return_value.current.return_value=('Example Town','Example Town'); loc.return_value.matches.return_value=True; loc.return_value.verified.return_value=True; loc.return_value.header.return_value='Example Town'; loc.return_value.store_closed.return_value=False
            blink.return_value.search.return_value=[item]; blink.return_value.add.return_value=True
            f.shopping('order one litre of milk',plan,'Example Town State')
            f.s.request_location.assert_not_called(); ask.assert_not_called(); loc.return_value.set.assert_not_called(); blink.return_value.search.assert_called_once_with('milk'); blink.return_value.add.assert_called_once_with(item); f.finish_cart.assert_called_once()

    def test_gps_off_by_default(self):
        import os
        f=VoiceFlow(MagicMock())
        with patch.dict(os.environ,{},clear=True): self.assertIsNone(f.device_location())
        f.s.request_location.assert_not_called()
