# SPDX-License-Identifier: EUPL-1.2
import unittest
from grounded_qwen import FIXTURES, literal, suite
from benchmark_cases import QUERY, retrieve, task


class Grounded(unittest.TestCase):
    def test_literal(self):
        for row,text in zip(FIXTURES,("AQ385, 47 TB [S2].","VR887, 24 posti [S3].")):
            self.assertTrue(all(literal(text,row).values()))
            for bad in (text+" [S4]",text+" "+row[-1][0],text[1:],text.split("[")[0]):
                self.assertFalse(all(literal(bad,row).values()))

    def test_evidence(self):
        rows=list(suite())
        self.assertEqual(len(rows),3)
        self.assertEqual(len({m[0]["content"] for _,m,_ in rows}),1)
        for label,messages,score in rows:
            self.assertNotRegex(messages[0]["content"],r"AQ385|VR887|JX7429|north|Orion|Lario")
            self.assertFalse(all(score("").values()))
        original=task("rag",retrieve("rag",QUERY)["hits"])[0]
        self.assertEqual(rows[-1][1][1],original[1])
        self.assertTrue(all(rows[-1][2]("JX7429 16:40 [north]").values()))
        self.assertFalse(all(rows[-1][2]("JX7429 16:40 [north] MT1583").values()))


if __name__=="__main__":
    unittest.main()
