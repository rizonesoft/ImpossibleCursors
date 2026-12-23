import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import website
from common.test_common import Drift, Pages     # noqa: F401  the tests of the site kit


class Site(Pages):
    build = staticmethod(website.build)


del Pages     # it runs as Site, with the pages of this repository

if __name__ == "__main__":
    unittest.main()
