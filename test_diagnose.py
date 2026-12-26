import unittest
from incident import explore,compile_plan
from diagnose import diagnosis,differences


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.events=[["shop",2,True],["shop",2,False]]
        self.ui=dict(view=[8,90],boxes=8,minutes=90,rows=1)
        self.db=dict(values=[2,2,30,2,2,1],orders=[[1,"shop",2,1]])

    def diff(self):
        return differences(self.ui,self.db,compile_plan(self.events)[-1])

    def test_expand(self):
        plan=explore(self.events)
        self.assertEqual(plan,self.events+[["shop",3,False],["live",1,False]])
        self.assertEqual(len(self.events),2)
        self.assertEqual(len(explore(self.events*3)),6)

    def test_capacity(self):
        events=[["live",8,False],["live",7,False]]
        self.assertEqual(explore(events),events+[["live",8,False]])

    def test_display(self):
        self.assertEqual(self.diff(),[])
        self.ui["boxes"]=6
        diff=self.diff()
        self.assertIn("渲染",diagnosis(diff,diff))
        self.assertIn("恢复",diagnosis(diff,[]))
        self.assertIn("不足",diagnosis(diff,None))

    def test_interface(self):
        self.ui.update(boxes=6,view=[6,90])
        self.assertIn("缓存",diagnosis(self.diff(),self.diff()))

    def test_storage(self):
        self.db["values"][1]=4
        self.assertIn("数据库快照",diagnosis(self.diff(),self.diff()))

    def test_changed(self):
        self.ui.update(boxes=6)
        before=self.diff()
        self.ui.update(boxes=5)
        self.assertIn("不同",diagnosis(before,self.diff()))
