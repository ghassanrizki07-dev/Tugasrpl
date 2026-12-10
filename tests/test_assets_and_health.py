import json
import os
import unittest
from unittest.mock import patch

from app import app


class TestAssetVersionAndHealth(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_health_reports_commit(self):
        with patch.dict(os.environ, {"VERCEL_GIT_COMMIT_SHA": "abcdef1234567890"}):
            data = json.loads(self.client.get("/api/health").data)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["commit"], "abcdef1")

    def test_health_commit_is_local_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VERCEL_GIT_COMMIT_SHA", None)
            data = json.loads(self.client.get("/api/health").data)
        self.assertEqual(data["commit"], "local")

    def test_login_page_assets_are_versioned(self):
        with patch.dict(os.environ, {"VERCEL_GIT_COMMIT_SHA": "abcdef1234567890"}):
            html = self.client.get("/login").get_data(as_text=True)
        self.assertIn("css/style.css?v=abcdef1", html)


if __name__ == "__main__":
    unittest.main()
