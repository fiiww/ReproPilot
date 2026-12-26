"""Opt-in tests use Chromium and the bundled fixture. Never call a model."""
import os
import tempfile
import unittest
from pathlib import Path
from booking_run import investigate
from scout import ROOT, audit


@unittest.skipUnless(os.getenv("REPRO_BROWSER_TESTS")=="1","opt in to browser tests")
class BrowserChecks(unittest.TestCase):
    def test_no_blind_retry(self):
        for layout,reason,clicks in (("silent","missing second acknowledgement",2),
                                     ("ambiguous","ambiguous",0)):
            r,_=audit(layout,True,"rules")
            self.assertEqual(r["stop"],reason)
            self.assertEqual(r["result"],"无法判定")
            self.assertEqual(sum("action" in s for s in r["steps"]),clicks)

    def test_separate_builds(self):
        (ROOT/"runs").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"runs") as directory:
            old=Path(directory)/"before.html"
            new=Path(directory)/"after.html"
            html=(ROOT/"booking.html").read_text(encoding="utf8")
            old.write_text(html.replace("query.has('bug')","true"),encoding="utf8")
            new.write_text(html.replace("query.has('bug')","false"),encoding="utf8")
            result,path=investigate("wizard",page=old,fixed_page=new)
            self.assertEqual(result,"发现异常 → 复测通过")
            self.assertTrue((path/"issue.md").exists())
            new.write_text(html.replace("使用排练厅","选择新的排练厅"),encoding="utf8")
            result,_=investigate("wizard",page=old,fixed_page=new)
            self.assertEqual(result,"发现异常 → 复测无法判定")
