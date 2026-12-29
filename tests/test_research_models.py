import math
import unittest

from research_models import (
    brier_score, dixon_coles_score_matrix, dixon_coles_tau, elo_expected_score,
    elo_update, ewma, isotonic_calibrator_fit, isotonic_calibrator_predict,
    log_loss, poisson_score_matrix,
)


class ResearchModelTests(unittest.TestCase):
    def test_poisson_matrix_is_normalized_and_tail_is_included(self):
        matrix = poisson_score_matrix(1.45, 1.10, max_goals=9)
        self.assertEqual(len(matrix), 10)
        self.assertEqual(len(matrix[0]), 10)
        self.assertAlmostEqual(math.fsum(map(math.fsum, matrix)), 1.0, places=12)
        self.assertTrue(all(value >= 0 for row in matrix for value in row))

    def test_zero_rate_is_a_valid_degenerate_distribution(self):
        matrix = poisson_score_matrix(0, 1.2, max_goals=8)
        self.assertAlmostEqual(math.fsum(matrix[0]), 1.0, places=12)
        self.assertAlmostEqual(math.fsum(row[0] for row in matrix), math.exp(-1.2), places=12)

    def test_dixon_coles_only_changes_low_score_cells_and_normalizes(self):
        base = poisson_score_matrix(1.4, 1.1, max_goals=9)
        adjusted = dixon_coles_score_matrix(1.4, 1.1, -0.08, max_goals=9)
        self.assertNotAlmostEqual(base[0][0], adjusted[0][0])
        for h, a in ((0, 0), (0, 1), (1, 0), (1, 1)):
            self.assertNotAlmostEqual(base[h][a], adjusted[h][a])
        self.assertAlmostEqual(math.fsum(map(math.fsum, adjusted)), 1.0, places=12)
        self.assertAlmostEqual(dixon_coles_tau(2, 2, 1.4, 1.1, -0.08), 1.0)

    def test_dixon_coles_rejects_negative_probability_factor(self):
        with self.assertRaises(ValueError):
            dixon_coles_score_matrix(4, 4, -1.0)

    def test_elo_expected_score_and_update(self):
        self.assertAlmostEqual(elo_expected_score(1500, 1500), 0.5)
        self.assertGreater(elo_expected_score(1500, 1500, home_advantage=60), 0.5)
        self.assertGreater(elo_update(1500, 1500, 1), 1500)
        self.assertLess(elo_update(1500, 1500, 0), 1500)

    def test_ewma_weights_recent_values_more_heavily(self):
        self.assertAlmostEqual(ewma([0, 0, 10], 0.5), 7.5)
        self.assertAlmostEqual(ewma([1, 2, 3], 1.0), 3.0)

    def test_brier_score(self):
        self.assertAlmostEqual(brier_score([0.8, 0.2], [1, 0]), 0.04)

    def test_log_loss_is_finite_and_penalizes_confident_misses(self):
        self.assertGreater(log_loss([0.99, 0.01], [0, 1]), log_loss([0.6, 0.4], [0, 1]))
        self.assertTrue(math.isfinite(log_loss([0, 1], [0, 1])))

    def test_isotonic_calibrator_is_monotone_and_predicts_in_range(self):
        knots = isotonic_calibrator_fit([0.1, 0.2, 0.3, 0.4], [1, 0, 0, 1])
        values = [isotonic_calibrator_predict(knots, p) for p in (0.05, 0.15, 0.25, 0.35, 0.9)]
        self.assertEqual(values, sorted(values))
        self.assertTrue(all(0 <= value <= 1 for value in values))

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            poisson_score_matrix(-0.1, 1.0)
        with self.assertRaises(ValueError):
            ewma([], 0.5)
        with self.assertRaises(ValueError):
            brier_score([1.2], [1])


if __name__ == "__main__":
    unittest.main()
