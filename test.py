from playwright.sync_api import sync_playwright
from pathlib import Path
import base64,json
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--no-sandbox'])
 p=b.new_page(accept_downloads=True)
 for w in (390,1250):
  p.set_viewport_size({'width':w,'height':870})
  p.goto(Path("Studio.html").resolve().as_uri())
  assert p.inner_text('#total')=='24.9시간'
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
  p.fill('#mins','30')
  assert '초과' in p.inner_text('#state')
  p.fill('#clip','0')
  assert p.is_hidden('#result')
  p.fill('#clip','5')
  p.fill('#elapsed','30');p.fill('#kept','3');p.click('#use')
  assert p.inner_text('#total')=='60.0시간'
  with p.expect_download() as dl:p.click('#save')
  assert '60.0시간' in dl.value.path().read_text()
 d=dict(cpu='Test CPU',gpu=['RTX 3060, 12288, 9000, 555'],ram=32,disk=570)
 p.set_content(Path('Studio.html').read_text().replace('PC_DATA_HERE',base64.b64encode(json.dumps(d).encode()).decode()))
 assert 'RTX 3060' in p.inner_text('#pc')
 print('PASS')
