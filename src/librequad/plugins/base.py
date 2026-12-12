"""Clean plugin contract for optional local AI / computer-vision assistants."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from librequad.core.models import PointAnnotation, QuadratAnnotation


@dataclass(slots=True)
class TrainingSummary:
    """Summary metrics returned after fitting a local point classifier on user quadrats."""

    backend_name: str
    sample_count: int
    class_count: int
    classes: list[str]
    leave_one_out_accuracy: float


@dataclass(slots=True)
class PointSuggestion:
    """Top predicted category code and calibrated confidence [0..1] for one point."""

    point_id: int
    suggested_code: str
    confidence: float
    runner_up_code: str = ""


class AssistantPlugin(ABC):
    """Base contract for optional point-suggestion and click-to-polygon segmentation plugins."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Human-readable active backend identifier (e.g. 'scikit-learn ExtraTrees' or 'NumPy kNN-Prototype')."""

    @property
    @abstractmethod
    def is_trained(self) -> bool:
        """Return True if the classifier has been trained or loaded."""

    @abstractmethod
    def train_from_quadrats(
        self,
        annotated_quadrats: list[tuple[QuadratAnnotation, np.ndarray]],
    ) -> TrainingSummary:
        """Train local patch classifier from `(QuadratAnnotation, rgb_array)` pairs."""

    @abstractmethod
    def suggest_point_codes(
        self,
        rgb: np.ndarray,
        points: list[PointAnnotation],
    ) -> list[PointSuggestion]:
        """Predict codes and confidence scores for `points` on `rgb`."""

    @abstractmethod
    def segment_patch_at_click(
        self,
        rgb: np.ndarray,
        seed_x_px: float,
        seed_y_px: float,
        *,
        tolerance: float = 28.0,
        max_radius_px: int = 260,
    ) -> list[tuple[float, float]]:
        """Trace a closed planar polygon `[(x, y), ...]` around the benthic patch/colony at `(seed_x_px, seed_y_px)`."""

    @abstractmethod
    def save_model(self, path: str | Path) -> Path:
        """Persist trained local classifier parameters to disk."""

    @abstractmethod
    def load_model(self, path: str | Path) -> None:
        """Load trained local classifier parameters from disk."""
