"""Start.cmd와 start.ps1의 형식 검사.

이 환경에는 Windows PowerShell이 없어 실행은 검증하지 못한다. 대신 Windows에서
깨지기 쉬운 부분(인코딩, 줄바꿈, 파일 이름, Studio.html과의 약속)을 고정한다.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.cmd = (ROOT / 'Start.cmd').read_bytes()
        self.ps1 = (ROOT / 'start.ps1').read_bytes()

    def test_cmd_is_ascii_crlf(self):
        # cmd는 콘솔 코드 페이지로 배치 파일을 읽으므로 한국어를 넣지 않는다.
        self.cmd.decode('ascii')
        self.assertNotIn(b'\n', self.cmd.replace(b'\r\n', b''))

    def test_cmd_runs_ps1_next_to_it(self):
        text = self.cmd.decode('ascii')
        self.assertIn('-ExecutionPolicy Bypass -File "%~dp0start.ps1"', text)
        self.assertIn('if errorlevel 1 pause', text)

    def test_ps1_is_utf8_bom_crlf(self):
        # Windows PowerShell 5.1은 BOM이 없으면 한국어를 시스템 코드 페이지로 잘못 읽는다.
        self.assertTrue(self.ps1.startswith(b'\xef\xbb\xbf'))
        self.ps1.decode('utf-8')
        self.assertNotIn(b'\n', self.ps1.replace(b'\r\n', b''))

    def test_ps1_matches_studio_contract(self):
        text = self.ps1.decode('utf-8-sig')
        self.assertIn("'Studio.html'", text)
        self.assertIn("'MyStudio.html'", text)
        self.assertIn("Replace('PC_DATA_HERE'", text)
        for key in ('cpu', 'ram', 'disk', 'gpu'):
            self.assertRegex(text, r'\$pc\.' + key + r'\s*=')
        self.assertIn('--query-gpu=name,memory.total,memory.free,driver_version', text)
        studio = (ROOT / 'Studio.html').read_text(encoding='utf-8')
        self.assertEqual(studio.count('PC_DATA_HERE'), 1)

    def test_ps1_failures_exit_nonzero(self):
        # Start.cmd는 종료 코드 1일 때만 창을 멈춰 안내문을 보여 준다.
        text = self.ps1.decode('utf-8-sig')
        self.assertIn('exit 1', text)
        self.assertRegex(text, r'trap\s*\{\s*Stop-Studio')

    def test_ps1_braces_balance(self):
        text = re.sub(r"'[^'\r\n]*'|\"[^\"\r\n]*\"|#[^\r\n]*", '', self.ps1.decode('utf-8-sig'))
        self.assertEqual(text.count('{'), text.count('}'))
        self.assertEqual(text.count('('), text.count(')'))


if __name__ == '__main__':
    unittest.main()
