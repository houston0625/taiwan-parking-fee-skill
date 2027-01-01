#!/usr/bin/env python3
import runpy
import unittest
from pathlib import Path
anomalies = runpy.run_path(str(Path(__file__).with_name("report-source-health.py")))["anomalies"]
class HealthTests(unittest.TestCase):
    def setUp(self):
        self.registry = [{"id":"a","api_documentation":"https://example.org/docs"}]
    def test_healthy(self):
        self.assertEqual(anomalies([{"id":"a","classification":"page_reachable_candidate"},
          {"id":"a:api-doc","classification":"page_reachable_needs_inspection"}], self.registry), [])
    def test_anomaly(self):
        rows = [{"id":"a","classification":"redirect_needs_verification"},
                {"id":"a:api-doc","classification":"network_or_tls_error"}]
        self.assertEqual(anomalies(rows,self.registry),rows)
    def test_incomplete(self):
        with self.assertRaises(ValueError): anomalies([],self.registry)
if __name__ == "__main__": unittest.main()
