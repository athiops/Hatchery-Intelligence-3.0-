"""Inspection-process identification: what a recording regime permits."""
from .identification import (SourceMetadata, Verdict, classify, deconvolve,
                             feasible_delay_set, horizon_risk_bounds, min_probe_rate)

__all__ = ["SourceMetadata", "Verdict", "classify", "deconvolve",
           "feasible_delay_set", "horizon_risk_bounds", "min_probe_rate"]
