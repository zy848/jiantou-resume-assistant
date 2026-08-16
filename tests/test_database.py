from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from resume_assistant.database import AppDatabase


class DatabaseTests(unittest.TestCase):
    def test_job_variant_and_application_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            database = AppDatabase(str(Path(directory) / "test.db"))
            job = database.create_job({"company": "Example", "title": "Product Manager", "description": "AI and analytics", "source": "boss"})
            self.assertEqual(job["workflow_state"], "captured")
            self.assertEqual(job["application_status"], "draft")
            self.assertEqual(job["source"], "boss")

            analysis = {"match_score": 78, "keywords": ["AI"]}
            job = database.save_analysis(job["id"], analysis, "test")
            self.assertEqual(job["workflow_state"], "analyzed")
            self.assertEqual(job["analysis"]["match_score"], 78)

            job = database.save_variant(job["id"], {"summary": "Tailored"})
            self.assertEqual(job["workflow_state"], "variant_ready")
            self.assertEqual(job["variants"][0]["content"]["summary"], "Tailored")

            job = database.save_application(job["id"], "interview", "Round one")
            self.assertEqual(job["application_status"], "interview")
            self.assertEqual(database.dashboard()["counts"]["interview"], 1)

            deleted = database.delete_job(job["id"])
            self.assertTrue(deleted["deleted"])
            self.assertEqual(database.dashboard()["counts"]["total"], 0)
            with self.assertRaisesRegex(ValueError, "岗位不存在"):
                database.get_job(job["id"])


if __name__ == "__main__":
    unittest.main()
