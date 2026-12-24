import re
import unittest

import app

CSS = (app.ROOT / "brand/forgepoint.css").read_text()
PAGE = (app.ROOT / "index.html").read_text()


class Brand(unittest.TestCase):
    def test_only_listed_files_are_served(self):
        for path, (mime, file) in app.ASSETS.items():
            self.assertEqual(app.answer(path, ""), (200, mime, file.read_bytes()))
        for path in ("/brand/Usage.md", "/brand/../app.py", "/brand/", "/brand/fonts/OFL.txt"):
            self.assertEqual(app.answer(path, "")[0], 404)

    def test_page_uses_the_kit_values(self):
        values = lambda text: dict(re.findall(r"(--fp-[\w-]+): ([^;]+);", text))
        self.assertEqual(values(PAGE), values(CSS))
        self.assertIn((app.ROOT / "brand/logos/forgepoint-on-dark.svg").read_text().strip(), PAGE)

    def test_page_loads_nothing_remote(self):
        self.assertEqual(set(re.findall(r"url\(([^)]+)\)", PAGE)) - set(app.ASSETS), set())
        self.assertEqual(set(re.findall(r"https?://[^\"' <]+", PAGE)), {"http://www.w3.org/2000/svg"})


if __name__ == "__main__":
    unittest.main()
