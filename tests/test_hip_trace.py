# SPDX-License-Identifier: EUPL-1.2
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from hip_trace import summarize


class Trace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.api = Path(temp.name)/"api.csv"
        self.kernels = Path(temp.name)/"kernels.csv"
        self.api.write_text("Function,Process_Id,Correlation_Id,Start_Timestamp,End_Timestamp\n"
                            "hipGraphLaunch,7,9,0,2000\nhipStreamSynchronize,7,12,4000,16000\n"
                            "hipDeviceSynchronize,7,13,16000,17000\n")
        self.header = "Agent_Id,Correlation_Id,Start_Timestamp,End_Timestamp\n"

    def test_graph_overlap(self):
        self.kernels.write_text(self.header+"3,9,7000,10000\n3,9,1000,8000\n3,11,12000,15000\n")
        r = summarize(self.api,self.kernels)
        self.assertEqual((r["kernelUnionMs"],r["kernelGapsMs"]),(.012,.002))
        self.assertEqual((r["syncDuringKernelMs"],r["syncOutsideKernelsMs"]),(.009,.004))
        self.assertEqual((r["correlatedKernels"],r["medianAfterLaunchUs"]),(2,2.5))

    def test_invalid_or_mixed(self):
        for rows in ("","3,2,3000,0\n","1,5,0,2000\n2,9,0,4000\n"):
            self.kernels.write_text(self.header+rows)
            with self.assertRaises(ValueError):
                summarize(self.api,self.kernels)


if __name__=="__main__":
    unittest.main()
