"""Optional real Chromium static UI smoke test; run from the project root."""
from pathlib import Path
import os, shutil
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    executable=os.getenv('YUJI_TEST_CHROMIUM') or shutil.which('chromium')
    browser=p.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content((root/'web/index.html').read_text())
    page.add_style_tag(content=(root/'web/style.css').read_text())
    page.add_script_tag(content=(root/'web/app.js').read_text())
    assert page.get_by_role('button',name='Start Yuji').count()==1
    assert page.get_by_role('button',name='Pause task').is_disabled()
    assert page.get_by_role('status').inner_text()=='Ready to connect'
    assert page.get_by_role('button',name='End voice session').is_disabled()
    page.keyboard.press('Tab'); assert page.evaluate('document.activeElement.textContent')=='Skip to voice controls'
    page.get_by_role('button',name='High contrast: off').click(); assert page.locator('html').get_attribute('data-contrast')=='true'
    page.get_by_role('button',name='Vibration: off').click(); assert page.get_by_role('button',name='Vibration: on').get_attribute('aria-pressed')=='true'
    page.get_by_role('button',name='Automatic listening: on').click(); assert page.get_by_role('button',name='Automatic listening: off').get_attribute('aria-pressed')=='false'
    page.get_by_role('button',name='High contrast: on').click()
    page.get_by_role('button',name='Vibration: on').click()
    page.get_by_role('button',name='Automatic listening: off').click()
    for width in (320,360,390,768,1440):
        page.set_viewport_size({'width':width,'height':844}); assert not page.evaluate('document.documentElement.scrollWidth > innerWidth'), width
    page.set_viewport_size({'width':390,'height':844})
    if os.getenv('YUJI_UI_SCREENSHOT'): page.screenshot(path=os.environ['YUJI_UI_SCREENSHOT'],full_page=True)
    assert not errors, errors
    browser.close()
print('Chromium UI smoke: accessible control names, keyboard focus, toggles, 5 viewport widths, no page errors.')
