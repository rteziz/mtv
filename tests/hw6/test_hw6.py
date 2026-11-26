"""HW6 specifications checked against the existing compiler and HW5 examples."""
import unittest

from hw6.check_examples import check_examples


class HW6Tests(unittest.TestCase):
    def test_examples_before_after_and_hw5_bridge(self):
        result = check_examples()
        self.assertTrue(result['ok'])
        self.assertEqual(result['hw5_comparison_cases'], 3**4 * 3 + 3**4)
        self.assertEqual(result['rejected_precondition_executions'], 4)
        self.assertEqual(result['ir_executions'], 2 * result['total_cases'])
        self.assertTrue(all(result['cases'].values()))


if __name__ == '__main__':
    unittest.main()
