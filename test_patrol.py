from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest

from patrol import scan, detail, filter_items, save
from patrol_data import demo, load, material_gaps


class PatrolTest(unittest.TestCase):
    def setUp(self):
        self.s=demo()
        self.items=scan(self.s)

    def test_priority(self):
        self.assertEqual([x.level for x in self.items],[0]*4+[1]*5+[2])
        self.assertEqual(self.items[0].ids,(102,))
        self.assertFalse(any(107 in x.ids for x in self.items))
        self.assertIn("净流水",detail(self.s,101))

    def test_pool_once_and_no_unsafe_advice(self):
        pools=[x for x in self.items if x.target=="共享池 7"]
        self.assertEqual(len(pools),1)
        self.assertIn("应占 10",pools[0].evidence)
        self.assertFalse(any(x.level==2 and 105 in x.ids for x in self.items))
        self.assertEqual(self.items[-1].ids,(109,))

    def test_no_page_limit(self):
        rows=[replace(self.s.rows[-1],id=i,ref=str(i)) for i in range(150)]
        s=replace(self.s,rows=rows)
        self.assertEqual(len([x for x in scan(s) if x.level==2]),150)

    def test_channel(self):
        self.assertFalse(filter_items(self.items,"同号"))
        rows=[replace(self.s.rows[0],channel="live"),*self.s.rows[1:]]
        self.assertEqual(len(filter_items(scan(replace(self.s,rows=rows)),"同号")),2)

    def test_deadlines(self):
        now=self.s.now
        def payment(due):
            row=replace(self.s.rows[1],due=due)
            return filter_items(scan(replace(self.s,rows=[row])),"付款")
        self.assertEqual(payment(now)[0].level,0)
        self.assertEqual(payment(now+timedelta(minutes=1))[0].level,1)
        self.assertFalse(payment(now+timedelta(days=1)))
        self.assertIn("缺失",payment(None)[0].title)

    def test_after_sale(self):
        for state in ("RETURNED","REFUNDED"):
            row=replace(self.s.rows[-1],state=state)
            s=replace(self.s,rows=[row])
            self.assertFalse(any(row.id in x.ids for x in scan(s)))
            self.assertIn("已消耗",detail(s,row.id))

    def test_supply(self):
        materials=[dict(name="花边",per=50,stock=120,pack=100,unit="厘米")]
        self.assertIn("缺 30 厘米，按包装需 1 包",material_gaps(3,materials,False)[0])
        self.assertFalse(material_gaps(3,materials,True))
        self.assertFalse(material_gaps(2,materials,False))

    def test_filter(self):
        self.assertEqual(len(filter_items(self.items,"今天需要优先处理什么")),9)
        self.assertEqual(len(filter_items(self.items,"发货")),3)
        with self.assertRaises(ValueError): filter_items(self.items,"xxx")
        with self.assertRaises(ValueError): load(-1)

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path=save(self.s,self.items[-1:],"<script>",Path(folder))
            html=path.read_text(encoding="utf8")
            self.assertIn("&lt;script&gt;",html)
            self.assertIn("查询订单",html)
            data=json.loads(path.with_name("items.json").read_text(encoding="utf8"))
            self.assertEqual([x["ids"] for x in data["items"]],[[109]])
