import unittest
from agent import experiment, allowed
from tasks import parse_task


class Plans(unittest.TestCase):
    def test_targets(self):
        for text, expected in [('同一课程报名三次',('class',3)),('订单连续提交4次',('shop',4)),
                               ('ArtFlow 导入同一订单两次',('artflow',2))]:
            self.assertEqual(parse_task(text),expected)

    def test_reject(self):
        for text in ['报名五次','报名12次','报名三次下单两次','支付订单两次','提交两次','不要报名三次']:
            with self.assertRaises(ValueError):
                parse_task(text)

    def test_long_plan(self):
        for mode, result, writes in [('normal','通过',4),('bug','发现异常',2),
                                     ('timeout','通过',4),('unknown','无法判定',1)]:
            report,_=experiment(mode,repeats=4)
            self.assertEqual(report['result'],result)
            self.assertEqual(sum(s['action']=='submit' for s in report['steps']),writes)

    def test_no_resubmit_after_uncertainty(self):
        steps=[dict(action='observe',state=[0,0]),dict(action='submit',state=None)]
        self.assertEqual(allowed(steps),['observe'])
        self.assertEqual(allowed(steps+[dict(action='observe',state=None)]),['finish'])
