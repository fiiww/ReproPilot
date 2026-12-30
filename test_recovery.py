import unittest
from unittest.mock import patch
import os
import todo
import agent
import cleanup


class Recovery(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(todo.local_plan(todo.GOAL),todo.DEFAULT)
        for goal in ["不要清理已完成任务","清理已完成后删除全部","刷新","编辑后清理已完成"]:
            with self.assertRaises(ValueError): todo.local_plan(goal)
        for actions in [todo.DEFAULT[:-1],todo.DEFAULT[:3]+todo.DEFAULT[4:],["add:B","reload"]]:
            with self.assertRaises(ValueError): todo.check_cleanup(actions)

    def test_hidden_ack(self):
        r=dict(ack="blind",injected=False,path=False,final=None,events=[],steps=[])
        for i,(op,state) in enumerate(zip(todo.DEFAULT,todo.predict(todo.DEFAULT)),1):
            r["events"].append(dict(step=i,tool=op,outcome="unknown" if i==5 else "ok"))
            if i==5: break
            r["steps"].append(dict(action=op,actual=state,diff=[]))
        r["events"].append(dict(step=5,tool="inspect",outcome="unknown"))
        self.assertTrue(cleanup.audit(todo.DEFAULT,r))
        r["events"][-1]["tool"]="clear"
        self.assertFalse(cleanup.audit(todo.DEFAULT,r))

    @patch("agent.mkdtemp")
    @patch.dict(os.environ,DEEPSEEK_API_KEY="mock")
    @patch("agent.decide",side_effect=["submit","submit"])
    def test_free_choice_only(self,decide,mkdir):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            mkdir.return_value=tmp
            r,_=agent.experiment("timeout",model=True,skip_forced=True)
        self.assertEqual(decide.call_count,2)
        self.assertEqual([s["origin"] for s in r["decisions"]],["rule","model","rule","model","rule"])
        self.assertEqual(r["result"],"通过")

    def test_archived_unnecessary_observe(self):
        for mode,steps in [("bug",["observe","submit"]),("timeout",["observe","submit","observe"])]:
            r,_=agent.experiment(mode,replay=steps+["observe"])
            self.assertEqual(r["stop"],"blocked")
            self.assertEqual(r["result"],"无法判定")
