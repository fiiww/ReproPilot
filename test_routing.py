from pathlib import Path
import tempfile
import unittest
import investigation as inv
import routing_eval


class RoutingReplay(unittest.TestCase):
    def test_three_synthetic_answers(self):
        answers=iter([dict(ref="RP9ac80beb",channel="网店",qty=3,batch=19),
                      dict(action="request_source"),dict(action="check_stock")])
        with tempfile.TemporaryDirectory() as folder:
            result=routing_eval.experiment(lambda *_:(next(answers),0),Path(folder))
        self.assertEqual(len(result["calls"]),3)
        self.assertTrue(all(r["passed"] for r in result["results"]))

    def test_uncertain_balance_cannot_close(self):
        r=inv.run(inv.extract(routing_eval.STOCK))
        self.assertTrue(r["issues"])
        with self.assertRaises(ValueError):
            inv.followup(r,False,lambda *_:({"action":"summarize"},1))
        confirmed,_=inv.update(r["case"],"查库存")
        self.assertIn("页面与接口",inv.render(inv.run(confirmed)))

    def test_timeout_never_retried(self):
        calls=[]
        def fail(*_):
            calls.append(1)
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(TimeoutError):
                routing_eval.experiment(fail,Path(folder))
        self.assertEqual(len(calls),1)
