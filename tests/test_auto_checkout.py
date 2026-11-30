"""Generic authentication checkpoints; no live provider or secret needed."""
from decimal import Decimal
from unittest import TestCase
from unittest.mock import MagicMock, patch
from yuji.voice_flow import VoiceFlow
from yuji.voice_io import session
from yuji.checkout import login, otp, OTP_SELECTOR
from yuji.state import Journal


class AutoCheckoutTests(TestCase):
    def flow(self):
        f=VoiceFlow(MagicMock()); f.page=MagicMock(); f.journal=Journal(':memory:')
        self.addCleanup(f.close)
        return f

    def test_invalid_phone_capture_retries_privately_and_sends_once(self):
        p=MagicMock(); p.locator.return_value.is_visible.return_value=True
        token=session.set(MagicMock()); self.addCleanup(session.reset,token)
        with patch('yuji.checkout.getpass',side_effect=['9876','9876543210']) as capture,patch('yuji.checkout.expect'),patch('yuji.checkout.input') as confirm,patch('yuji.checkout.note'):
            self.assertTrue(login(p,confirm=False)); self.assertEqual(capture.call_count,2); confirm.assert_not_called()
            p.locator.return_value.fill.assert_called_once_with('9876543210'); p.get_by_text.return_value.click.assert_called_once()

    def test_invalid_phone_exhaustion_never_submits(self):
        p=MagicMock(); p.locator.return_value.is_visible.return_value=True
        token=session.set(MagicMock()); self.addCleanup(session.reset,token)
        with patch('yuji.checkout.getpass',return_value='123') as capture,patch('yuji.checkout.expect'),patch('yuji.checkout.note'):
            self.assertFalse(login(p,confirm=False)); self.assertEqual(capture.call_count,3)
            p.locator.return_value.fill.assert_not_called(); p.get_by_text.return_value.click.assert_not_called()

    def test_otp_recognition_retries_before_single_entry(self):
        p=MagicMock(); p.locator.return_value.count.return_value=4
        token=session.set(MagicMock()); self.addCleanup(session.reset,token)
        with patch('yuji.checkout.getpass',side_effect=['12','1234']) as capture,patch('yuji.checkout.expect'),patch('yuji.checkout.note'):
            self.assertTrue(otp(p,confirm=False)); self.assertEqual(capture.call_count,2); self.assertEqual(p.locator.return_value.nth.return_value.fill.call_count,4)

    def test_delayed_sign_in_waits_without_duplicate_requests(self):
        f=self.flow(); f.auth_state=MagicMock(side_effect=['login','loading','otp','otp','loading','loading','proceed'])
        with patch('yuji.voice_flow.login',return_value=True) as request,patch('yuji.voice_flow.otp',return_value=True) as submit:
            self.assertTrue(f.authenticate_cart()); request.assert_called_once(); submit.assert_called_once()
            self.assertEqual(f.page.wait_for_timeout.call_count,4)

    def test_existing_otp_resumes_without_requesting_another(self):
        f=self.flow(); f.auth_state=MagicMock(side_effect=['otp','loading','bill'])
        with patch('yuji.voice_flow.login') as request,patch('yuji.voice_flow.otp',return_value=True) as submit:
            self.assertTrue(f.authenticate_cart()); request.assert_not_called(); submit.assert_called_once()

    def test_unverified_otp_never_continues_or_retries(self):
        f=self.flow(); f.auth_state=MagicMock(return_value='otp')
        with patch('yuji.voice_flow.login') as request,patch('yuji.voice_flow.otp',return_value=None) as submit:
            self.assertFalse(f.authenticate_cart()); request.assert_not_called(); submit.assert_called_once(); self.assertEqual(f.page.wait_for_timeout.call_count,60)

    def test_pending_login_resumes_original_checkout(self):
        f=self.flow(); f.checkout_pending=True; f.delivery_area=('Area','Area'); f.resume_expected=(('Bread','400 g',1),); f.auth_state=MagicMock(return_value='phone'); f.finish_cart=MagicMock()
        f.cart_command('login'); f.finish_cart.assert_called_once_with(f.resume_expected); f.page.goto.assert_not_called()

    def test_checkpoint_persists_verified_cart_not_credentials(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'YUJI_STATE_DB':d+'/state.db'}):
            f=VoiceFlow(MagicMock()); f.attach_journal(); f.checkout_pending=True; f.resume_expected=(('Bread','400 g',1),); f.flags(); f.close()
            g=VoiceFlow(MagicMock()); g.attach_journal(); self.assertTrue(g.checkout_pending); self.assertEqual(g.resume_expected,(('Bread','400 g',1),)); g.close()

    def test_login_cart_change_stops_before_payment(self):
        f=self.flow(); f.auth_state=MagicMock(return_value='login'); f.authenticate_cart=MagicMock(return_value=True); f.yes=MagicMock()
        with patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',side_effect=[[('Bread','400 g',1,Decimal('20'))],[('Other','400 g',1,Decimal('20'))]]),patch('yuji.voice_flow.unique_click') as click:
            with self.assertRaises(ValueError): f.finish_cart([('Bread','400 g',1)])
            f.yes.assert_not_called(); click.assert_not_called()

    def test_approval_then_payment_page_no_extra_prompt(self):
        f=self.flow(); p=f.page; expected=[('Bread','400 g',1)]; f.auth_state=MagicMock(return_value='bill'); f.yes=MagicMock(return_value=True); address='House A, Example locality'
        # Cart parser consumes the same DOM text in this simulation, so allow
        # the final payment screen to be returned after the navigation click.
        phase={'payment':False}
        p.locator.return_value.inner_text.side_effect=lambda: f'My Cart\n1 items\nDelivering to Home, {address}' if phase['payment'] else f'Delivering to Home, {address}\nProceed To Pay'
        p.frames=[MagicMock()]; bill={'Items total':Decimal('20'),'Delivery charge':Decimal('0'),'Handling charge':Decimal('0'),'Grand total':Decimal('20')}
        def exact(_,label):
            x=MagicMock(); x.count.return_value=1; x.is_visible.return_value=True; x.label=label; return x
        def click(x):
            if x.label=='Proceed To Pay': phase['payment']=True
        with patch('yuji.voice_flow.open_cart'),patch('yuji.voice_flow.cart_items',return_value=[('Bread','400 g',1,Decimal('20'))]),patch('yuji.voice_flow.Checkout') as checkout,patch('yuji.voice_flow.exact',side_effect=exact),patch('yuji.voice_flow.unique_click',side_effect=click) as clicks,patch('yuji.voice_flow.expect'),patch('yuji.voice_flow.decode',return_value=['upi://pay?test']),patch('yuji.voice_flow.validate_uri',return_value={'pn':'Example','am':'20'}),patch.dict('os.environ',{'YUJI_ENABLE_PAYMENT':'true'}):
            checkout.return_value.bill.return_value=bill; f.finish_cart(expected)
        f.yes.assert_called_once(); self.assertEqual([c.args[0].label for c in clicks.call_args_list],['Proceed To Pay','Generate QR']); self.assertTrue(f.payment_pending); self.assertFalse(f.checkout_pending)
