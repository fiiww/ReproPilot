import unittest
from unittest.mock import patch
from scout import read_state,suggest


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.fields=[["占用小时","2"],["预约记录","1"],["受理次数","2"]]

    def test_counter_order(self):
        self.assertEqual(read_state(self.fields),[1,2,2])

    def test_ambiguous_or_missing(self):
        for fields in [self.fields[:2],self.fields+self.fields, self.fields[:2]+[["受理次数","?"]]]:
            with self.assertRaises(ValueError):
                read_state(fields)

    @patch.dict("os.environ",{"DEEPSEEK_API_KEY":"test"})
    @patch("scout.urllib.request.urlopen")
    @patch("scout.json.load")
    def test_model_cannot_invent_button(self,load,urlopen):
        for content in ['{"index":-1}','{"index":true}','{"index":1}','{"index":"shell"}']:
            load.return_value={"usage":{"total_tokens":1},"choices":[{"message":{"content":content}}]}
            with self.assertRaises(ValueError):
                suggest("预约",["申请"],[],[])
