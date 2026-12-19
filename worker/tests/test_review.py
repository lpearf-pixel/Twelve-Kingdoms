import re
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from worker.queue import Queue
from worker.review import make_review_server


class ReviewServerTests(unittest.TestCase):
    def test_loopback_page_shows_image_and_persists_decision(self):
        with tempfile.TemporaryDirectory() as temp:
            queue = Queue(Path(temp) / "queue.sqlite3")
            review_id = queue.add_review(
                character_id="C001", image_id="AC14552",
                source_url="https://example.invalid/source",
                image_url="https://example.invalid/image.jpg", variant_id="school",
                concern="identity", evidence="known profile", recommendation="compare",
            )
            server = make_review_server(queue)
            self.assertEqual(server.server_address[0], "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_address[1]}/"
                with urlopen(url) as response:
                    html = response.read().decode()
                self.assertIn("https://example.invalid/image.jpg", html)
                token = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
                request = Request(url, data=urlencode({
                    "csrf": token, "review_id": review_id, "decision": "APPROVE",
                }).encode(), method="POST")
                with urlopen(request) as response:
                    self.assertEqual(response.status, 200)
                self.assertEqual(queue.get_review(review_id)["status"], "APPROVE")
            finally:
                server.shutdown()
                thread.join()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
