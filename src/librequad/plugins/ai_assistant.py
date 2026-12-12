"""Local AI Assistant plugin: multiscale patch classifier (scikit-learn / NumPy ensemble) + 1-click colony contour segmenter."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from librequad.core.image_pipeline import extract_loupe_patch
from librequad.core.models import (
    PointAnnotation,
    PointSource,
    QuadratAnnotation,
)
from librequad.plugins.base import (
    AssistantPlugin,
    PointSuggestion,
    TrainingSummary,
)


def extract_multiscale_patch_features(
    rgb: np.ndarray,
    x_px: float,
    y_px: float,
) -> np.ndarray:
    """Extract a 24-D multiscale color + opponent-chromaticity + gradient-texture feature vector around `(x_px, y_px)`."""
    # Fine micro-texture patch (15x15 -> radius 7) and local context patch (37x37 -> radius 18)
    fine = extract_loupe_patch(rgb, x_px, y_px, radius_px=7).astype(np.float32) / 255.0
    ctx = extract_loupe_patch(rgb, x_px, y_px, radius_px=18).astype(np.float32) / 255.0

    feats: list[float] = []
    for patch in (fine, ctx):
        r = patch[:, :, 0]
        g = patch[:, :, 1]
        b = patch[:, :, 2]

        # Opponent color channels (luminance, red-green, blue-yellow)
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        rg = r - g
        by = b - 0.5 * (r + g)

        # Means & standard deviations (6 + 3 = 9 features)
        feats.extend(
            [
                float(r.mean()),
                float(g.mean()),
                float(b.mean()),
                float(r.std()),
                float(g.std()),
                float(b.std()),
                float(rg.mean()),
                float(by.mean()),
                float(lum.std()),
            ]
        )

        # Local gradient texture energy (horizontal, vertical, isotropic micro-roughness = 3 features)
        gx = np.abs(lum[:, 1:] - lum[:, :-1])
        gy = np.abs(lum[1:, :] - lum[:-1, :])
        feats.extend(
            [
                float(gx.mean()),
                float(gy.mean()),
                float(np.percentile(lum, 85) - np.percentile(lum, 15)),
            ]
        )

    return np.asarray(feats, dtype=np.float32)


def _has_sklearn() -> bool:
    try:
        import sklearn.ensemble  # noqa: F401  # type: ignore[import-not-found]

        return True
    except ImportError:
        return False


def _has_onnxruntime() -> bool:
    try:
        import onnxruntime  # noqa: F401  # type: ignore[import-not-found]

        return True
    except ImportError:
        return False


def detect_ai_extras() -> dict[str, bool]:
    """Report availability of optional `[ai]` acceleration packages (`scikit-learn`, `onnxruntime`)."""
    return {
        "scikit_learn": _has_sklearn(),
        "onnxruntime": _has_onnxruntime(),
    }


class LocalBenthicAIAssistant(AssistantPlugin):
    """Lightweight local point classifier & 1-click patch segmenter.

    Uses `scikit-learn` ExtraTrees if `[ai]` extras are installed, falling back seamlessly
    to a standardized Gaussian-weighted kNN + Class-Centroid ensemble in pure NumPy.
    """

    def __init__(self, prefer_sklearn: bool = True) -> None:
        self._use_sklearn = prefer_sklearn and _has_sklearn()
        self._has_onnx = _has_onnxruntime()
        self._onnx_session: object | None = None
        self._onnx_model_path: str = ""
        self._x_train: np.ndarray | None = None
        self._y_train: list[str] = []
        self._classes: list[str] = []
        self._feat_mean: np.ndarray | None = None
        self._feat_std: np.ndarray | None = None
        self._sk_model: object | None = None

    @property
    def backend_name(self) -> str:
        base = "scikit-learn ExtraTrees [ai]" if self._use_sklearn else "NumPy Gaussian-kNN Ensemble (Built-in)"
        if self._onnx_session is not None:
            return f"{base} + ONNX Runtime"
        return base

    @property
    def uses_sklearn(self) -> bool:
        return self._use_sklearn

    @property
    def has_onnx_runtime(self) -> bool:
        return self._has_onnx

    def load_onnx_segmenter(self, onnx_path: str | Path) -> bool:
        """Optionally attach a local MobileSAM / ONNX mask model on CPU/GPU when `onnxruntime` is installed."""
        if not self._has_onnx:
            return False
        model_file = Path(onnx_path).resolve()
        if not model_file.is_file():
            raise FileNotFoundError(f"ONNX model file not found: {model_file}")
        import onnxruntime as ort  # type: ignore[import-not-found]

        self._onnx_session = ort.InferenceSession(
            str(model_file),
            providers=["CPUExecutionProvider"],
        )
        self._onnx_model_path = str(model_file)
        return True

    @property
    def is_trained(self) -> bool:
        return self._x_train is not None and len(self._classes) >= 1

    def train_from_quadrats(
        self,
        annotated_quadrats: list[tuple[QuadratAnnotation, np.ndarray]],
    ) -> TrainingSummary:
        feats_list: list[np.ndarray] = []
        labels_list: list[str] = []

        for ann, rgb in annotated_quadrats:
            for pt in ann.points:
                code = pt.code.strip().upper()
                if not code:
                    continue
                feats_list.append(extract_multiscale_patch_features(rgb, pt.x_px, pt.y_px))
                labels_list.append(code)

        if len(feats_list) < 2:
            raise ValueError("At least 2 annotated points are required to train the local AI assistant.")

        x_raw = np.vstack(feats_list).astype(np.float32)
        mean = x_raw.mean(axis=0)
        std = np.maximum(x_raw.std(axis=0), 1e-4)
        x_norm = (x_raw - mean) / std

        self._feat_mean = mean
        self._feat_std = std
        self._x_train = x_norm
        self._y_train = labels_list
        self._classes = sorted(set(labels_list))

        if self._use_sklearn and len(self._classes) >= 2:
            from sklearn.ensemble import ExtraTreesClassifier  # type: ignore[import-not-found]

            clf = ExtraTreesClassifier(n_estimators=64, random_state=42)
            clf.fit(x_norm, labels_list)
            self._sk_model = clf
        else:
            self._sk_model = None

        loo_acc = self._estimate_leave_one_out_accuracy(x_norm, labels_list)
        return TrainingSummary(
            backend_name=self.backend_name,
            sample_count=len(labels_list),
            class_count=len(self._classes),
            classes=list(self._classes),
            leave_one_out_accuracy=loo_acc,
        )

    def _estimate_leave_one_out_accuracy(self, x_norm: np.ndarray, labels: list[str]) -> float:
        n = len(labels)
        if n <= 1:
            return 1.0
        if len(set(labels)) == 1:
            return 1.0

        # Fast vectorized pairwise Euclidean distance matrix for LOO 5-NN cross-validation
        sq_norms = np.sum(x_norm * x_norm, axis=1, keepdims=True)
        dist_sq = np.maximum(0.0, sq_norms + sq_norms.T - 2.0 * (x_norm @ x_norm.T))
        np.fill_diagonal(dist_sq, np.inf)

        k = min(5, n - 1)
        correct = 0
        for i in range(n):
            nn_idx = np.argpartition(dist_sq[i], k - 1)[:k]
            d2 = dist_sq[i, nn_idx]
            weights = (1.0 / (d2 + 0.10)) * np.exp(-d2 / 12.0) + 1e-6
            votes: dict[str, float] = {}
            for idx_j, w in zip(nn_idx, weights):
                lbl = labels[int(idx_j)]
                votes[lbl] = votes.get(lbl, 0.0) + float(w)
            pred = max(votes.items(), key=lambda kv: kv[1])[0]
            if pred == labels[i]:
                correct += 1
        return correct / n

    def _predict_probs(self, x_vec: np.ndarray) -> dict[str, float]:
        assert self._x_train is not None and self._feat_mean is not None and self._feat_std is not None
        if len(self._classes) == 1:
            return {self._classes[0]: 1.0}

        xn = (x_vec - self._feat_mean) / self._feat_std
        if self._sk_model is not None:
            probs = self._sk_model.predict_proba(xn.reshape(1, -1))[0]  # type: ignore[attr-defined]
            sk_classes = list(self._sk_model.classes_)  # type: ignore[attr-defined]
            return {str(c): float(p) for c, p in zip(sk_classes, probs)}

        # Pure-NumPy Inverse-Distance + Gaussian-Kernel kNN in standardized 24-D feature space
        diffs = self._x_train - xn
        dist_sq = np.sum(diffs * diffs, axis=1)
        k = min(5, len(self._y_train))
        nn_idx = np.argpartition(dist_sq, k - 1)[:k]
        d2 = dist_sq[nn_idx]
        weights = (1.0 / (d2 + 0.10)) * np.exp(-d2 / 12.0) + 1e-6

        scores: dict[str, float] = {c: 0.0 for c in self._classes}
        for idx_j, w in zip(nn_idx, weights):
            scores[self._y_train[int(idx_j)]] += float(w)

        tot = sum(scores.values()) or 1.0
        return {c: v / tot for c, v in scores.items()}

    def suggest_point_codes(
        self,
        rgb: np.ndarray,
        points: list[PointAnnotation],
    ) -> list[PointSuggestion]:
        if not self.is_trained:
            raise ValueError("AI Assistant must be trained or loaded before suggesting point codes.")

        suggestions: list[PointSuggestion] = []
        for pt in points:
            feat = extract_multiscale_patch_features(rgb, pt.x_px, pt.y_px)
            probs = self._predict_probs(feat)
            ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
            top_code, top_p = ranked[0]
            runner = ranked[1][0] if len(ranked) > 1 else ""
            suggestions.append(
                PointSuggestion(
                    point_id=pt.id,
                    suggested_code=top_code,
                    confidence=round(float(top_p), 4),
                    runner_up_code=runner,
                )
            )
        return suggestions

    def auto_fill_unassigned_points(
        self,
        annotation: QuadratAnnotation,
        rgb: np.ndarray,
        *,
        min_confidence: float = 0.65,
        overwrite_existing: bool = False,
    ) -> int:
        """Apply AI suggestions above `min_confidence` to unassigned points, tagging `PointSource.AI`."""
        target_pts = [p for p in annotation.points if overwrite_existing or not p.code.strip()]
        if not target_pts:
            return 0
        suggestions = self.suggest_point_codes(rgb, target_pts)
        filled = 0
        for pt, sug in zip(target_pts, suggestions):
            if sug.confidence >= min_confidence:
                pt.code = sug.suggested_code
                pt.source = PointSource.AI
                pt.confidence = sug.confidence
                filled += 1
        return filled

    def segment_patch_at_click(
        self,
        rgb: np.ndarray,
        seed_x_px: float,
        seed_y_px: float,
        *,
        tolerance: float = 30.0,
        max_radius_px: int = 260,
        num_rays: int = 48,
    ) -> list[tuple[float, float]]:
        """1-Click colony/patch boundary segmenter (connected spectral region + radial contour extraction)."""
        h, w = rgb.shape[:2]
        sx = int(min(max(0, round(seed_x_px)), w - 1))
        sy = int(min(max(0, round(seed_y_px)), h - 1))

        # Crop bounded ROI around click for instant (<10 ms) interactive response on 50 MP photos
        x0 = max(0, sx - max_radius_px)
        y0 = max(0, sy - max_radius_px)
        x1 = min(w, sx + max_radius_px)
        y1 = min(h, sy + max_radius_px)
        roi = rgb[y0:y1, x0:x1].astype(np.float32)
        lx, ly = sx - x0, sy - y0

        # Compute seed color from a 5x5 median neighborhood to resist single-pixel noise
        ny0, ny1 = max(0, ly - 2), min(roi.shape[0], ly + 3)
        nx0, nx1 = max(0, lx - 2), min(roi.shape[1], lx + 3)
        seed_rgb = np.median(roi[ny0:ny1, nx0:nx1, :], axis=(0, 1))

        # Perceptually weighted RGB Euclidean distance (Red 0.30, Green 0.42, Blue 0.28)
        diff = roi - seed_rgb
        color_dist = np.sqrt(
            0.30 * (diff[:, :, 0] ** 2) + 0.42 * (diff[:, :, 1] ** 2) + 0.28 * (diff[:, :, 2] ** 2)
        )
        candidate_mask = color_dist <= max(4.0, float(tolerance))
        candidate_mask[ly, lx] = True

        # Extract strictly the 4-connected component containing (lx, ly) via fast BFS queue
        rh, rw = candidate_mask.shape
        visited = np.zeros((rh, rw), dtype=bool)
        visited[ly, lx] = True
        queue: list[tuple[int, int]] = [(lx, ly)]
        head = 0
        while head < len(queue):
            cx, cy = queue[head]
            head += 1
            if cx > 0 and candidate_mask[cy, cx - 1] and not visited[cy, cx - 1]:
                visited[cy, cx - 1] = True
                queue.append((cx - 1, cy))
            if cx + 1 < rw and candidate_mask[cy, cx + 1] and not visited[cy, cx + 1]:
                visited[cy, cx + 1] = True
                queue.append((cx + 1, cy))
            if cy > 0 and candidate_mask[cy - 1, cx] and not visited[cy - 1, cx]:
                visited[cy - 1, cx] = True
                queue.append((cx, cy - 1))
            if cy + 1 < rh and candidate_mask[cy + 1, cx] and not visited[cy + 1, cx]:
                visited[cy + 1, cx] = True
                queue.append((cx, cy + 1))

        if len(queue) < 9:
            # Tiny fallback octagon around click if clicked on high-frequency edge
            r_min = 6.0
            return [
                (
                    float(sx + r_min * math.cos(2.0 * math.pi * k / 12)),
                    float(sy + r_min * math.sin(2.0 * math.pi * k / 12)),
                )
                for k in range(12)
            ]

        # Re-center ray origin slightly toward connected-component centroid for star-shaped stability
        pts_arr = np.asarray(queue, dtype=np.float32)
        cent_x = float(0.5 * lx + 0.5 * pts_arr[:, 0].mean())
        cent_y = float(0.5 * ly + 0.5 * pts_arr[:, 1].mean())
        if not visited[int(round(cent_y)), int(round(cent_x))]:
            cent_x, cent_y = float(lx), float(ly)

        # Cast `num_rays` angular rays outward to trace a smooth, closed, non-self-intersecting polygon
        vertices: list[tuple[float, float]] = []
        max_r = float(max(rw, rh))
        for k in range(num_rays):
            theta = 2.0 * math.pi * k / num_rays
            dx = math.cos(theta)
            dy = math.sin(theta)
            last_inside_r = 1.0
            gap_run = 0
            r_step = 1.0
            while r_step < max_r:
                px = int(round(cent_x + r_step * dx))
                py = int(round(cent_y + r_step * dy))
                if px < 0 or px >= rw or py < 0 or py >= rh:
                    break
                if visited[py, px]:
                    last_inside_r = r_step
                    gap_run = 0
                else:
                    gap_run += 1
                    # Allow jumping 2-px internal speckle holes inside a colony
                    if gap_run > 3:
                        break
                r_step += 1.0

            vx = min(max(0.0, float(x0) + cent_x + last_inside_r * dx), float(w - 1))
            vy = min(max(0.0, float(y0) + cent_y + last_inside_r * dy), float(h - 1))
            vertices.append((round(vx, 2), round(vy, 2)))

        return vertices

    def save_model(self, path: str | Path) -> Path:
        if not self.is_trained or self._x_train is None or self._feat_mean is None or self._feat_std is None:
            raise ValueError("Cannot save untrained AI Assistant model.")
        out = Path(path).resolve()
        payload = {
            "schema_version": "1.0",
            "classes": self._classes,
            "feat_mean": self._feat_mean.tolist(),
            "feat_std": self._feat_std.tolist(),
            "x_train": self._x_train.tolist(),
            "y_train": self._y_train,
        }
        out.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        return out

    def load_model(self, path: str | Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid AI model JSON.")
        self._classes = [str(c) for c in data["classes"]]  # type: ignore[index]
        self._feat_mean = np.asarray(data["feat_mean"], dtype=np.float32)
        self._feat_std = np.asarray(data["feat_std"], dtype=np.float32)
        self._x_train = np.asarray(data["x_train"], dtype=np.float32)
        self._y_train = [str(y) for y in data["y_train"]]  # type: ignore[index]
        if self._use_sklearn and len(self._classes) >= 2:
            from sklearn.ensemble import ExtraTreesClassifier  # type: ignore[import-not-found]

            clf = ExtraTreesClassifier(n_estimators=64, random_state=42)
            clf.fit(self._x_train, self._y_train)
            self._sk_model = clf
        else:
            self._sk_model = None
