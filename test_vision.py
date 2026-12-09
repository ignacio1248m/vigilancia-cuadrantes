import unittest

from vision import RuleState, evaluate

BASE = {"rectangulo": [.25, .25, .75, .75], "segundos": 1, "cantidad": 2}
OUTSIDE = (1, .1, .5, .9)
INSIDE = (1, .5, .5, .9)
SECOND = (2, .55, .55, .8)


class RuleTests(unittest.TestCase):
    def test_ingreso_and_reentry(self):
        rule = {**BASE, "evento": "ingreso"}
        state = RuleState()
        self.assertEqual(evaluate(rule, state, [INSIDE], 0), [])
        self.assertEqual(evaluate(rule, state, [OUTSIDE], .2), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], .4), [.9])
        self.assertEqual(evaluate(rule, state, [INSIDE], .6), [])
        self.assertEqual(evaluate(rule, state, [OUTSIDE], .8), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], 1), [.9])

    def test_permanencia_once_per_episode(self):
        rule = {**BASE, "evento": "permanencia"}
        state = RuleState()
        self.assertEqual(evaluate(rule, state, [INSIDE], 0), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], .5), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], 1), [.9])
        self.assertEqual(evaluate(rule, state, [INSIDE], 1.5), [])

    def test_concentracion_resets(self):
        rule = {**BASE, "evento": "concentracion"}
        state = RuleState()
        self.assertEqual(evaluate(rule, state, [INSIDE, SECOND], 0), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], .5), [])
        self.assertEqual(evaluate(rule, state, [INSIDE, SECOND], 1), [])
        self.assertEqual(evaluate(rule, state, [INSIDE, SECOND], 2), [.8])
        self.assertEqual(evaluate(rule, state, [INSIDE, SECOND], 3), [])

    def test_track_discontinuity_is_not_crossing(self):
        rule = {**BASE, "evento": "ingreso"}
        state = RuleState()
        self.assertEqual(evaluate(rule, state, [OUTSIDE], 0), [])
        self.assertEqual(evaluate(rule, state, [INSIDE], 2), [])


if __name__ == "__main__":
    unittest.main()
