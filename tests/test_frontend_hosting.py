import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


class FrontendHostingTest(unittest.TestCase):
    def test_built_pages_and_api_share_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / "dist"
            (dist / "assets").mkdir(parents=True)
            (dist / "index.html").write_text("<html>CampusSense</html>", encoding="utf-8")
            (dist / "assets" / "app.js").write_text("export {};", encoding="utf-8")
            app = create_app(f"sqlite:///{root / 'test.db'}", dist)
            try:
                with TestClient(app) as client:
                    self.assertIn("CampusSense", client.get("/").text)
                    self.assertEqual(client.get("/login-preview").status_code, 200)
                    self.assertEqual(client.get("/assets/app.js").status_code, 200)
                    self.assertEqual(client.get("/api/v1/system/health").json(), {"status": "ok"})
                    self.assertEqual(client.get("/api/v1/classrooms").json(), [])
                    self.assertEqual(client.get("/api/v1/missing").status_code, 404)
            finally:
                app.state.engine.dispose()
