import unittest
from unittest.mock import patch
import todo


class TaskModel(unittest.TestCase):
    def test_filter_is_not_deletion(self):
        states=todo.predict(todo.DEFAULT)
        self.assertEqual(len(states[3]["visible"]),1)
        self.assertEqual(states[4]["visible"],[])
        self.assertEqual(len(states[4]["saved"]),1)
        self.assertEqual(states[5],states[6])
        self.assertEqual(states[6]["visible"],states[6]["saved"])

    def test_lost_data_detected_even_when_list_empty(self):
        state=todo.predict(todo.DEFAULT)[4]
        self.assertEqual(todo.compare(state,dict(state,saved=[])),["saved"])

    def test_edit_survives_refresh(self):
        final=todo.predict(["add:B","edit:B","reload"])[-1]
        self.assertEqual(final["saved"],[[todo.TITLES["C"],False]])

    def test_reject(self):
        for plan in [["add:B","add:B"],["add:A","clear"],["add:A","filter:Completed","toggle:A"],
                     ["add:A","shell"],["reload"]*15,["edit:B","reload"]]:
            with self.assertRaises(ValueError): todo.predict(plan)

    @patch("model_client.ask")
    def test_plan_scope(self,ask):
        ask.return_value=({"actions":todo.DEFAULT},10)
        self.assertEqual(todo.design(todo.GOAL)[0],todo.DEFAULT)
        with self.assertRaises(ValueError): todo.design("编辑任务后刷新")
        ask.return_value=({"actions":["add:B","reload"]},10)
        with self.assertRaises(ValueError): todo.design("检查完成状态")

    def test_toggle_back(self):
        state=todo.predict(["add:A","toggle:A","toggle:A","reload"])[-1]
        self.assertFalse(state["saved"][0][1])
