import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from parking.testcases import TESTS


class ParkingTests(unittest.TestCase):
    pass

for _name, _fn in TESTS:
    def _make(fn):
        def test(self):
            ok, detail = fn(); self.assertTrue(ok, detail)
        return test
    setattr(ParkingTests, "test_" + "".join(c if c.isalnum() else "_" for c in _name.lower()), _make(_fn))

if __name__ == "__main__":
    unittest.main(verbosity=2)
