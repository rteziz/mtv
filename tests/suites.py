"""Select homework unittest suites without loading unrelated project stages."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_hw_tests(command='all'):
    groups = {'test-parser': ['hw2'], 'test-semantic': ['hw3'],
              'test-ir': ['hw4'], 'test-hw6': ['hw6']}.get(command, ['hw2','hw3','hw4','hw6'])
    result = unittest.TestSuite()
    for group in groups:
        result.addTests(unittest.TestLoader().discover(str(ROOT/'tests'/group),
                        pattern='test_*.py', top_level_dir=str(ROOT)))
    return result
