import math

import pytest

from evalharness.calibration import (
    binary_metrics,
    cohen_kappa,
    confusion_matrix,
    select_threshold,
    spearman,
    threshold_sweep,
)


def test_kappa_textbook_example():
    # Classic 2x2 example: 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no -> po=0.7, pe=0.5, kappa=0.4
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert cohen_kappa(a, b) == pytest.approx(0.4)


def test_kappa_perfect_and_chance():
    assert cohen_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == pytest.approx(1.0)
    # Systematic disagreement on a balanced binary task -> -1
    assert cohen_kappa([0, 1, 0, 1], [1, 0, 1, 0]) == pytest.approx(-1.0)


def test_kappa_constant_raters():
    assert cohen_kappa([3, 3, 3], [3, 3, 3]) == 1.0


def test_weighted_kappa_penalises_far_disagreements_more():
    human = [1, 2, 3, 4, 5, 5]
    near = [1, 2, 3, 4, 4, 5]  # one off-by-one
    far = [1, 2, 3, 4, 1, 5]  # one off-by-four
    assert cohen_kappa(human, near, [1, 2, 3, 4, 5], "quadratic") > cohen_kappa(
        human, far, [1, 2, 3, 4, 5], "quadratic"
    )
    # Unweighted kappa can't tell them apart
    assert cohen_kappa(human, near, [1, 2, 3, 4, 5]) == pytest.approx(cohen_kappa(human, far, [1, 2, 3, 4, 5]))


def test_quadratic_kappa_known_value():
    # Hand-computed: O = [[1,1],[0,2]]/4, E from marginals (2,2)x(1,3)/16, k=2 so weights are 0/1
    # -> identical to unweighted kappa for 2 categories: po=0.75, pe=(2*1+2*3)/16=0.5 -> 0.5
    assert cohen_kappa([1, 1, 2, 2], [1, 2, 2, 2], [1, 2], "quadratic") == pytest.approx(0.5)


def test_kappa_rejects_bad_weights():
    with pytest.raises(ValueError):
        cohen_kappa([1, 2], [1, 2], weights="cubic")


def test_spearman_with_ties_matches_scipy():
    # scipy.stats.spearmanr([1,2,3,4,5],[5,6,7,8,7]) -> 0.8207826816681233
    assert spearman([1, 2, 3, 4, 5], [5, 6, 7, 8, 7]) == pytest.approx(0.8207826816681233)
    assert spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)


def test_spearman_constant_is_undefined():
    assert spearman([1, 1, 1], [1, 2, 3]) is None


def test_confusion_matrix_rows_are_human():
    m = confusion_matrix([1, 1, 2], [1, 2, 2], [1, 2])
    assert m == [[1, 1], [0, 1]]


def test_binary_metrics():
    human = [True, True, False, False]
    judge = [True, False, True, False]
    r = binary_metrics(human, judge)
    assert (r["tp"], r["fn"], r["fp"], r["tn"]) == (1, 1, 1, 1)
    assert r["precision"] == r["recall"] == r["f1"] == 0.5
    assert r["kappa"] == pytest.approx(0.0)


def test_threshold_sweep_and_selection():
    overall = [5, 4, 4, 3, 2, 5]
    policy = [False, False, False, False, False, True]  # last item has PII -> never passes
    human = [True, True, True, False, False, False]
    sweep = threshold_sweep(overall, policy, human, thresholds=(2, 3, 4, 5))
    by_t = {r["threshold"]: r for r in sweep}
    assert by_t[4]["kappa"] == pytest.approx(1.0)
    assert by_t[2]["fp"] == 2 and by_t[5]["fn"] == 2
    assert select_threshold(sweep)["threshold"] == 4
    assert not any(math.isnan(r["kappa"]) for r in sweep)


def test_select_threshold_tie_breaks_to_stricter():
    sweep = [{"threshold": 3, "kappa": 0.5, "f1": 0.7}, {"threshold": 4, "kappa": 0.5, "f1": 0.7}]
    assert select_threshold(sweep)["threshold"] == 4
