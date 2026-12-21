"""A host application's torch defaults must not change the CPU float32 fits."""

from __future__ import annotations

import pytest
from rcp_core.irt import BradleyTerryEstimator, RaschEstimator, fit_calibration

torch = pytest.importorskip("torch")

_VERDICTS = {
    "a": {"C1": 1, "C2": 1, "C3": 1, "C4": 0, "C5": 1},
    "b": {"C1": 1, "C2": 0, "C3": 0, "C4": 1, "C5": 0},
    "c": {"C1": 0, "C2": 0, "C3": 1, "C4": 0, "C5": 0},
}


def _bradley_terry():
    model = BradleyTerryEstimator(doc_ids=list(_VERDICTS))
    model.add_comparison("a", "b", soft_label=0.75)
    model.add_comparison("b", "c")
    model.fit_lbfgs()
    return model.get_scores_with_se(list(_VERDICTS))


def _rasch():
    model = RaschEstimator(doc_ids=list(_VERDICTS))
    for doc, verdict in _VERDICTS.items():
        model.add_criteria(doc, verdict)
    model.fit_lbfgs()
    return model.get_scores()


def _tournament():
    # Include the per-judge parameters and observation counts in the comparison.
    rows = [(doc, verdict, "first") for doc, verdict in _VERDICTS.items()]
    rows.append(("b", _VERDICTS["a"], "second"))
    return fit_calibration(
        {"q": rows}, mode="tournament", bt_scores={"q": {"a": 1.0, "b": 0.0, "c": -1.0}}, judges="pooled"
    )


@pytest.mark.parametrize("fit", [_bradley_terry, _rasch, _tournament])
@pytest.mark.parametrize(
    ("dtype", "device"),
    [(torch.float16, "cpu"), (torch.bfloat16, "cpu"), (torch.float64, "cpu"), (torch.float32, "meta")],
)
def test_fit_is_independent_of_torch_defaults(fit, dtype, device) -> None:
    expected = fit()
    original = torch.get_default_dtype()
    try:
        torch.set_default_dtype(dtype)
        # The meta device catches accidental allocations on the caller's device without a GPU.
        with torch.device(device):
            assert fit() == expected
            assert torch.get_default_dtype() == dtype
            assert torch.empty(0).device.type == device
    finally:
        torch.set_default_dtype(original)
