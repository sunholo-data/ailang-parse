from pathlib import Path
import sys
import tempfile
import unittest

from scaling import contract, measure, metrics


class ScalingTests(unittest.TestCase):
    def test_wall_throughput_and_cpu_cost_are_distinct(self):
        # Two workers each complete 50 documents in a shared 10 second window.
        result = metrics(50, 10, [6, 3], [1024, 3072], [50, 50])
        self.assertEqual(result["docs_per_second"], 10)
        self.assertEqual(result["core_hours_per_million"], 25)
        self.assertEqual(result["peak_rss_mib_by_worker"], [1, 3])

    def test_partial_batch_cannot_inflate_throughput(self):
        with self.assertRaises(ValueError):
            metrics(50, 10, [6, 3], [1024, 3072], [49, 50])

    @unittest.skipUnless(sys.platform == "linux", "Linux wait4 RSS accounting")
    def test_worker_rejects_truncated_document(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            contract(directory, 1)
            self.assertEqual(measure(directory, 1, 1)["documents"], 1)
            (directory / "contract-1.docx").write_bytes(b"PK")
            with self.assertRaises(RuntimeError):
                measure(directory, 1, 1)
