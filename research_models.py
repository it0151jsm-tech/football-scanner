"""Research-backed football model utilities kept separate from the live baseline.

These functions are experimental building blocks. They do not replace the production
Poisson/EV formulas until walk-forward backtests and calibration checks support that.
No third-party dependency is required.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence


def _finite_nonnegative(value: float, name: str) -> float:
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative")
    return value


def _poisson_pmf(k: int, rate: float) -> float:
    if k < 0:
        return 0.0
    if rate == 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-rate + k * math.log(rate) - math.lgamma(k + 1))


def poisson_score_matrix(lambda_home: float, lambda_away: float, max_goals: int = 10) -> list[list[float]]:
    """Independent Poisson score probabilities, with the last row/column as a tail bucket."""
    lh = _finite_nonnegative(lambda_home, "lambda_home")
    la = _finite_nonnegative(lambda_away, "lambda_away")
    if type(max_goals) is not int or max_goals < 1 or max_goals > 30:
        raise ValueError("max_goals must be an integer between 1 and 30")
    # Explicit scores 0..max_goals-1, then a bucket for max_goals or more.
    def probabilities(rate: float) -> list[float]:
        exact = [_poisson_pmf(k, rate) for k in range(max_goals)]
        tail = max(0.0, 1.0 - math.fsum(exact))
        return exact + [tail]
    home, away = probabilities(lh), probabilities(la)
    return [[h * a for a in away] for h in home]


def dixon_coles_tau(home_goals: int, away_goals: int, lambda_home: float,
                    lambda_away: float, rho: float) -> float:
    """Low-score Dixon-Coles correction factor."""
    lh = _finite_nonnegative(lambda_home, "lambda_home")
    la = _finite_nonnegative(lambda_away, "lambda_away")
    rho = float(rho)
    if not math.isfinite(rho):
        raise ValueError("rho must be finite")
    if home_goals == 0 and away_goals == 0:
        factor = 1.0 - lh * la * rho
    elif home_goals == 0 and away_goals == 1:
        factor = 1.0 + lh * rho
    elif home_goals == 1 and away_goals == 0:
        factor = 1.0 + la * rho
    elif home_goals == 1 and away_goals == 1:
        factor = 1.0 - rho
    else:
        factor = 1.0
    if factor < 0:
        raise ValueError("rho produces a negative score probability")
    return factor


def dixon_coles_score_matrix(lambda_home: float, lambda_away: float,
                             rho: float, max_goals: int = 10) -> list[list[float]]:
    """Dixon-Coles matrix with low-score adjustment and normalized tail buckets."""
    base = poisson_score_matrix(lambda_home, lambda_away, max_goals)
    adjusted = [row[:] for row in base]
    # The four corrected cells are all explicit cells when max_goals >= 2.
    for h, a in ((0, 0), (0, 1), (1, 0), (1, 1)):
        adjusted[h][a] *= dixon_coles_tau(h, a, lambda_home, lambda_away, rho)
    total = math.fsum(math.fsum(row) for row in adjusted)
    if total <= 0 or not math.isfinite(total):
        raise ValueError("Dixon-Coles matrix has no valid probability mass")
    return [[value / total for value in row] for row in adjusted]


def elo_expected_score(rating: float, opponent_rating: float, home_advantage: float = 0.0) -> float:
    """Expected score on the Elo 0..1 scale; home advantage is in Elo points."""
    values = (float(rating), float(opponent_rating), float(home_advantage))
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Elo inputs must be finite")
    exponent = max(-20.0, min(20.0, (values[1] - values[0] - values[2]) / 400.0))
    return 1.0 / (1.0 + 10.0 ** exponent)


def elo_update(rating: float, opponent_rating: float, actual_score: float,
               k_factor: float = 20.0, home_advantage: float = 0.0) -> float:
    """Update one team's Elo rating; actual_score is 1, 0.5, or 0."""
    actual = float(actual_score)
    k = float(k_factor)
    if actual not in (0.0, 0.5, 1.0) or not math.isfinite(k) or k <= 0:
        raise ValueError("actual_score must be 0, 0.5, or 1 and k_factor must be positive")
    expected = elo_expected_score(rating, opponent_rating, home_advantage)
    return float(rating) + k * (actual - expected)


def ewma(values: Iterable[float], alpha: float) -> float:
    """Recency-weighted mean; values are chronological (oldest to newest)."""
    alpha = float(alpha)
    if not math.isfinite(alpha) or not 0 < alpha <= 1:
        raise ValueError("alpha must be in (0, 1]")
    data = [float(value) for value in values]
    if not data:
        raise ValueError("values must not be empty")
    if not all(math.isfinite(value) for value in data):
        raise ValueError("values must be finite")
    result = data[0]
    for value in data[1:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def brier_score(probabilities: Sequence[float], outcomes: Sequence[int]) -> float:
    """Mean squared probability error for binary outcomes."""
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("probabilities and outcomes must have equal non-zero length")
    pairs = [(float(p), int(y)) for p, y in zip(probabilities, outcomes)]
    if any(not math.isfinite(p) or not 0 <= p <= 1 for p, _ in pairs):
        raise ValueError("probabilities must be finite and within [0, 1]")
    if any(y not in (0, 1) for _, y in pairs):
        raise ValueError("outcomes must be binary")
    return math.fsum((p - y) ** 2 for p, y in pairs) / len(pairs)


def log_loss(probabilities: Sequence[float], outcomes: Sequence[int], epsilon: float = 1e-15) -> float:
    """Mean binary log loss with numerical clipping."""
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("probabilities and outcomes must have equal non-zero length")
    eps = float(epsilon)
    if not 0 < eps < 0.5:
        raise ValueError("epsilon must be in (0, 0.5)")
    pairs = [(float(p), int(y)) for p, y in zip(probabilities, outcomes)]
    if any(not math.isfinite(p) or not 0 <= p <= 1 for p, _ in pairs):
        raise ValueError("probabilities must be finite and within [0, 1]")
    if any(y not in (0, 1) for _, y in pairs):
        raise ValueError("outcomes must be binary")
    return -math.fsum(y * math.log(min(1 - eps, max(eps, p))) +
                      (1 - y) * math.log(min(1 - eps, max(eps, 1 - p)))
                      for p, y in pairs) / len(pairs)


def isotonic_calibrator_fit(probabilities: Sequence[float], outcomes: Sequence[int]) -> list[tuple[float, float]]:
    """Fit monotone calibration knots with pool-adjacent-violators (PAVA)."""
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("probabilities and outcomes must have equal non-zero length")
    rows = sorted((float(p), int(y)) for p, y in zip(probabilities, outcomes))
    if any(not math.isfinite(p) or not 0 <= p <= 1 for p, _ in rows):
        raise ValueError("probabilities must be finite and within [0, 1]")
    if any(y not in (0, 1) for _, y in rows):
        raise ValueError("outcomes must be binary")
    # Aggregate equal x values first, then merge adjacent blocks violating monotonicity.
    blocks: list[list[float]] = []
    for x, y in rows:
        if blocks and blocks[-1][0] == x:
            blocks[-1][1] += y
            blocks[-1][2] += 1
        else:
            blocks.append([x, float(y), 1.0])
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][1] / blocks[i][2] <= blocks[i + 1][1] / blocks[i + 1][2]:
            i += 1
            continue
        blocks[i][0] = blocks[i + 1][0]  # right edge of pooled interval
        blocks[i][1] += blocks[i + 1][1]
        blocks[i][2] += blocks[i + 1][2]
        del blocks[i + 1]
        i = max(0, i - 1)
    return [(block[0], block[1] / block[2]) for block in blocks]


def isotonic_calibrator_predict(knots: Sequence[tuple[float, float]], probability: float) -> float:
    """Apply fitted isotonic knots using piecewise-constant interpolation."""
    if not knots:
        raise ValueError("knots must not be empty")
    p = float(probability)
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError("probability must be within [0, 1]")
    ordered = sorted((float(x), float(y)) for x, y in knots)
    if any(not 0 <= x <= 1 or not 0 <= y <= 1 for x, y in ordered):
        raise ValueError("calibration knots must be within [0, 1]")
    for x, y in ordered:
        if p <= x:
            return y
    return ordered[-1][1]
