import unittest
from agent import experiment, verify


class GuardTests(unittest.TestCase):
    def test_replay(self):
        for mode, expected in [('normal','通过'),('bug','发现异常'),('timeout','通过')]:
            result,_ = experiment(mode)
            self.assertEqual(result['result'],expected)
            actions=[s['action'] for s in result['steps']]
            self.assertEqual(actions.count('submit'),2)
            if mode=='timeout':
                self.assertEqual(actions[2],'observe')
            self.assertEqual(experiment(mode,replay=actions)[0]['result'],expected)

    def test_refuse_unknown_tool(self):
        self.assertEqual(experiment('normal',policy=lambda _: 'shell')[0]['stop'],'blocked')

    def test_lost_ack(self):
        result,_=experiment('timeout', replay=['observe','submit','submit'])
        self.assertEqual(result['stop'],'blocked')
        self.assertEqual(result['result'],'无法判定')

    def test_early_stop(self):
        self.assertEqual(experiment('normal',replay=['observe'])[0]['result'],'无法判定')

    def test_incomplete(self):
        self.assertEqual(verify([]),'无法判定')
