"""Run HW2/HW3/HW4/HW6 suites after their move into tests/hwN."""
import unittest
from tests.suites import load_hw_tests

if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(load_hw_tests())
    raise SystemExit(0 if result.wasSuccessful() else 1)
