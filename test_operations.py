import unittest
from unittest.mock import patch
import operations as op


class Orders(unittest.TestCase):
    def test_example(self):
        summary,detail,note=op.reconcile(op.EXAMPLE)
        self.assertIn("待确认 1",summary)
        self.assertIn("#38",note)
        self.assertIn("#39",detail)
        self.assertNotIn("#39",note)
        self.assertIn("#40",detail)

    def test_ask(self):
        with self.assertRaisesRegex(ValueError,"网店还是直播"):
            op.reconcile("第20团 单号 RPbd4b3c81 2件")
        with self.assertRaises(ValueError):
            op.reconcile("第19团 网店 单号 RP9ac80beb 2件，帮我重新下单")

    def test_dedup(self):
        row=op.EXAMPLE.splitlines()[1]
        self.assertIn("核对 1 个",op.reconcile(row+"\n"+row)[0])
        self.assertIn("互相冲突",op.reconcile(row+"\n"+row.replace("2件","3件"))[2])

    @patch("operations.fetch",side_effect=ConnectionError)
    def test_offline(self,fetch):
        with self.assertRaises(ConnectionError): op.reconcile(op.EXAMPLE,True)

    @patch("operations.fetch")
    def test_absent_and_ambiguous(self,fetch):
        fetch.return_value={(19,"RP9ac80beb"):[],(20,"RPbd4b3c81"):[(1,"shop",2),(2,"shop",2)]}
        note=op.reconcile(op.EXAMPLE,True)[2]
        self.assertIn("未查到",note)
        self.assertIn("多条记录",note)
        self.assertNotIn("历史快照",note)
