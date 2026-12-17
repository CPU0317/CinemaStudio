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
  assert '외부 예시' in p.inner_text('#basis')
  p.fill('#elapsed','30');p.fill('#kept','0');p.click('#use')
  assert '확인하세요' in p.inner_text('#msg') and p.inner_text('#total')=='49.8시간'
  p.fill('#kept','3');p.click('#use');p.click('#use')
  assert p.inner_text('#total')=='60.0시간' and p.input_value('#tries')=='1'
  assert '실측 평균' in p.inner_text('#basis') and p.get_attribute('#tries','readonly') is not None
  assert '30분 (현재)' in p.inner_text('#rows')
  assert p.evaluate("document.getElementById('msg').getBoundingClientRect().width>=150")  # 좁은 화면에서 안내 문구가 세로로 찌그러지지 않는다
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
  with p.expect_download() as dl:p.click('#save')
  txt=dl.value.path().read_text(encoding='utf-8-sig')
  for sel in ('#total','#cap','#detail','#basis','#state'):assert p.inner_text(sel) in txt,sel
  p.fill('#clip','4')
  assert '해제' in p.inner_text('#msg') and p.input_value('#secs')=='166' and p.input_value('#tries')=='3'
  assert '외부 예시' in p.inner_text('#basis') and p.get_attribute('#tries','readonly') is None
 d=dict(cpu='Test CPU',gpu=['RTX 3060, 12288, 9000, 555'],ram=32,disk=570)
 p.goto('about:blank')  # 같은 전역에 document.write하면 const 재선언 오류가 난다
 p.set_content(Path('Studio.html').read_text().replace('PC_DATA_HERE',base64.b64encode(json.dumps(d).encode()).decode()))
 assert 'RTX 3060' in p.inner_text('#pc')
 print('PASS')
