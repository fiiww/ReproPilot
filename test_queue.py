"""Tests use isolated local tickets and archived teaching data only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import investigation as inv
import review_queue as q


class QueueTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"q.sqlite"
        self.case=inv.extract(inv.EXAMPLES[1].replace("团","团直播"))
        self.report=inv.run(self.case)
        self.key=q.create(self.report,False,self.path)

    def decision(self,operation="approve",**kwargs):
        return q.decide(self.key,1,operation,path=self.path,**kwargs)

    def test_once(self):
        self.assertEqual(q.create(self.report,False,self.path),self.key)
        self.assertEqual(self.decision()["state"],"已撤销重复申请")
        with self.assertRaises(ValueError): self.decision()
        self.assertEqual(len(q.tickets(self.path)),1)
        self.assertEqual(len(q.tickets(self.path)[0]["history"]),2)

    def test_mismatch(self):
        other=inv.run(dict(self.case,qty=3))
        with self.assertRaises(ValueError): q.create(other,False,self.path)
        with self.assertRaises(ValueError): q.create(self.report,True,self.path)

    def test_change(self):
        def changed(c,live): return dict(self.report,issues=["新差异"])
        r=self.decision(query=changed)
        self.assertEqual(r["state"],q.PENDING)
        self.assertEqual(r["history"][-2]["report"]["issues"],[])
        self.assertEqual(q.decide(self.key,2,"approve",path=self.path,query=changed)["state"],q.HOLD)

    def test_offline(self):
        def fail(*_): raise ConnectionError()
        with self.assertRaises(ConnectionError): self.decision(query=fail)
        self.assertEqual(q.tickets(self.path)[0]["revision"],1)

    def test_conflict(self):
        def other_window(*_):
            self.decision("reject",note="人工确认无需补导")
            return self.report
        with self.assertRaises(ValueError): self.decision(query=other_window)
        self.assertEqual(q.tickets(self.path)[0]["state"],"已驳回申请")

    def test_block(self):
        with self.assertRaises(ValueError): self.decision("reject")
        key=q.create(inv.run(inv.extract(inv.EXAMPLES[0])),False,self.path)
        r=q.decide(key,1,"approve",path=self.path)
        self.assertEqual(r["state"],q.HOLD)
        self.assertIn("暂停",q.describe(r))
