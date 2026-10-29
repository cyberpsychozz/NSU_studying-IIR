"""ROC, paired circular block bootstrap, and confidence bands.

Only NumPy is required. Plotting and notebook settings stay in the notebook.
"""

from dataclasses import dataclass
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import csv

import numpy as np


@dataclass(frozen=True)
class RocCurve:
    fpr: np.ndarray
    tpr: np.ndarray
    auc: float


@dataclass(frozen=True)
class BootstrapResult:
    original: tuple[RocCurve, ...]
    grid: np.ndarray
    tpr: np.ndarray  # repetitions × features × grid points
    auc: np.ndarray  # repetitions × features
    block_hours: int


def load_station(archive_path, station, year, columns):
    """Read one calendar year; retain missing hours so blocks use clock time."""
    dates, values = [], []
    with ZipFile(archive_path) as archive:
        members = [name for name in archive.namelist()
                   if name.endswith('.csv') and f'_{station}_' in name]
        if len(members) != 1:
            raise ValueError(f'Expected one CSV for {station}; found {len(members)}.')
        with archive.open(members[0]) as raw:
            for row in csv.DictReader(TextIOWrapper(raw, encoding='utf-8')):
                if int(row['year']) != year:
                    continue
                date = (f"{year}-{int(row['month']):02}-{int(row['day']):02}"
                        f"T{int(row['hour']):02}")
                dates.append(np.datetime64(date, 'h'))
                values.append([np.nan if row[name] in ('NA', '') else float(row[name])
                               for name in columns])
    dates = np.asarray(dates)
    if len(dates) < 2 or not np.all(np.diff(dates) == np.timedelta64(1, 'h')):
        raise ValueError('Expected a nonempty, ordered, hourly calendar year.')
    return dates, np.asarray(values)


def _prepare(labels, scores):
    order = np.argsort(-scores, kind='stable')
    stops = np.r_[np.flatnonzero(np.diff(scores[order])), len(scores) - 1]
    return order, stops, labels[order]


def _weighted_curve(prepared, weights):
    order, stops, positive = prepared
    sorted_weights = weights[order]
    tp = np.cumsum(sorted_weights * positive)[stops]
    fp = np.cumsum(sorted_weights * ~positive)[stops]
    if tp[-1] == 0 or fp[-1] == 0:
        raise ValueError('Both classes must have positive weight.')
    fpr = np.r_[0.0, fp / fp[-1]]
    tpr = np.r_[0.0, tp / tp[-1]]
    return RocCurve(fpr, tpr, float(np.trapezoid(tpr, fpr)))


def roc_curve(labels, scores, weights=None):
    """All distinct score thresholds; ties share one threshold and half AUC credit."""
    labels = np.asarray(labels)
    scores = np.asarray(scores, dtype=float)
    if labels.ndim != 1 or scores.shape != labels.shape:
        raise ValueError('Labels and scores must be equal-length vectors.')
    if set(np.unique(labels)) != {0, 1} or not np.isfinite(scores).all():
        raise ValueError('Expected both binary classes and finite scores.')
    weights = np.ones(len(labels)) if weights is None else np.asarray(weights)
    if weights.shape != labels.shape or not np.isfinite(weights).all() or (weights < 0).any():
        raise ValueError('Weights must be finite, nonnegative, and match labels.')
    return _weighted_curve(_prepare(labels.astype(bool), scores), weights)


def roc_on_grid(curve, grid):
    """Interpolate the ROC polygon, including diagonal segments caused by ties.

    At repeated FPR values, take the upper end of a vertical segment. Keeping
    the original coordinates also preserves the lower end of the next segment.
    """
    return np.interp(grid, curve.fpr, curve.tpr)


def circular_indices(n_hours, block_hours, rng):
    """Resample fixed-length consecutive blocks; block_hours=1 is IID sampling."""
    if not 1 <= block_hours <= n_hours:
        raise ValueError('Block length must be between 1 and the series length.')
    starts = rng.integers(n_hours, size=int(np.ceil(n_hours / block_hours)))
    return ((starts[:, None] + np.arange(block_hours)) % n_hours).ravel()[:n_hours]


def bootstrap_roc(labels, scores, valid_hours, grid, *, repeats, block_hours, seed):
    """Paired block bootstrap: every feature uses the same resampled hours.

    Score ordering is computed once. Repeated hours become integer weights;
    this is exactly equivalent to physically duplicating the sampled rows.
    """
    labels = np.asarray(labels, dtype=bool)
    scores = np.asarray(scores, dtype=float)
    valid_hours = np.asarray(valid_hours, dtype=bool)
    grid = np.asarray(grid, dtype=float)
    if scores.ndim != 2 or scores.shape[0] != len(labels) or valid_hours.sum() != len(labels):
        raise ValueError('Scores, labels, and valid-hour mask have inconsistent sizes.')
    if len(np.unique(labels)) != 2 or not np.isfinite(scores).all() or repeats < 2:
        raise ValueError('Expected finite scores, both classes, and at least two repetitions.')
    if grid.ndim != 1 or len(grid) < 2 or (np.diff(grid) <= 0).any() or grid[0] < 0 or grid[-1] > 1:
        raise ValueError('The FPR grid must increase within [0, 1].')
    prepared = [_prepare(labels, column) for column in scores.T]
    original = tuple(_weighted_curve(item, np.ones(len(labels))) for item in prepared)
    tpr = np.empty((repeats, scores.shape[1], len(grid)))
    auc = np.empty((repeats, scores.shape[1]))
    rng = np.random.default_rng(seed)
    accepted = attempts = 0
    while accepted < repeats:
        attempts += 1
        if attempts > 2 * repeats:
            raise ValueError('Too many single-class bootstrap samples; revise the data period.')
        indices = circular_indices(len(valid_hours), block_hours, rng)
        weights = np.bincount(indices, minlength=len(valid_hours))[valid_hours]
        if weights[labels].sum() == 0 or weights[~labels].sum() == 0:
            continue
        for feature, item in enumerate(prepared):
            curve = _weighted_curve(item, weights)
            tpr[accepted, feature] = roc_on_grid(curve, grid)
            auc[accepted, feature] = curve.auc
        accepted += 1
    return BootstrapResult(original, grid, tpr, auc, block_hours)


def confidence_bands(result, alpha, kind='simultaneous'):
    """Approximate coverage 1-alpha, separately for each feature.

    pointwise: percentile intervals separately at each FPR.
    simultaneous: sup-norm bootstrap band over the specified FPR grid.
    This is not joint coverage across all six features.
    """
    if not 0 < alpha < 1:
        raise ValueError('ALPHA must lie strictly between 0 and 1.')
    if kind == 'pointwise':
        return np.quantile(result.tpr, [alpha / 2, 1 - alpha / 2], axis=0)
    if kind != 'simultaneous':
        raise ValueError("BAND_KIND must be 'pointwise' or 'simultaneous'.")
    center = np.array([roc_on_grid(curve, result.grid) for curve in result.original])
    deviations = np.max(np.abs(result.tpr - center[None, :, :]), axis=2)
    radius = np.quantile(deviations, 1 - alpha, axis=0)
    return np.clip(center - radius[:, None], 0, 1), np.clip(center + radius[:, None], 0, 1)


def lag_correlation(values, lag):
    """Pairwise-complete correlation at an actual clock-hour lag."""
    left, right = values[:-lag], values[lag:]
    valid = np.isfinite(left) & np.isfinite(right)
    return float(np.corrcoef(left[valid], right[valid])[0, 1])
