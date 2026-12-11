"""Automated tests for reproducible point sampling and native .lquad.json / .lqproj I/O."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from librequad.core.models import (
    ActiveBounds,
    ExifMetadata,
    LensCorrectionSettings,
    PerspectiveCalibration,
    PointSource,
    ProjectManifest,
    QuadratAnnotation,
    QuadratTracking,
    SamplingMethod,
    ShapeAnnotation,
    ShapeType,
    VisualFilterSettings,
)
from librequad.core.native_io import (
    load_quadrat,
    read_project_manifest,
    save_quadrat,
    write_project_manifest,
)
from librequad.core.sampling import (
    FixedPointMatrix,
    apply_sampling_to_quadrat,
    generate_simple_random_points,
    generate_stratified_random_points,
    generate_uniform_grid_points,
    load_point_matrix,
    make_point_label,
    save_point_matrix,
)


class TestSamplingAndNativeIO(unittest.TestCase):
    def test_alphabetic_and_numeric_point_labels(self) -> None:
        self.assertEqual(make_point_label(1, "alpha"), "A")
        self.assertEqual(make_point_label(26, "alpha"), "Z")
        self.assertEqual(make_point_label(27, "alpha"), "AA")
        self.assertEqual(make_point_label(52, "alpha"), "AZ")
        self.assertEqual(make_point_label(35, "numeric"), "35")

    def test_simple_random_reproducibility_and_min_distance(self) -> None:
        bounds = ActiveBounds(100.0, 50.0, 900.0, 650.0)
        pts_a, seed_a = generate_simple_random_points(bounds, count=40, seed=2026, min_distance_px=15.0)
        pts_b, seed_b = generate_simple_random_points(bounds, count=40, seed=2026, min_distance_px=15.0)
        pts_c, _ = generate_simple_random_points(bounds, count=40, seed=2027, min_distance_px=15.0)

        self.assertEqual(seed_a, 2026)
        self.assertEqual(seed_b, 2026)
        self.assertEqual([(p.x_px, p.y_px) for p in pts_a], [(p.x_px, p.y_px) for p in pts_b])
        self.assertNotEqual([(p.x_px, p.y_px) for p in pts_a], [(p.x_px, p.y_px) for p in pts_c])
        self.assertTrue(all(bounds.contains(p.x_px, p.y_px) for p in pts_a))

    def test_stratified_random_places_exact_points_per_stratum_cell(self) -> None:
        bounds = ActiveBounds(0.0, 0.0, 1000.0, 800.0)
        rows, cols, ppc = 4, 5, 3
        pts, _ = generate_stratified_random_points(bounds, rows=rows, cols=cols, points_per_cell=ppc, seed=99)

        self.assertEqual(len(pts), rows * cols * ppc)
        cell_counts: dict[tuple[int, int], int] = {}
        cell_w = bounds.width / cols
        cell_h = bounds.height / rows
        for p in pts:
            self.assertTrue(bounds.contains(p.x_px, p.y_px))
            c = min(cols - 1, int((p.x_px - bounds.x_min) // cell_w))
            r = min(rows - 1, int((p.y_px - bounds.y_min) // cell_h))
            cell_counts[(r, c)] = cell_counts.get((r, c), 0) + 1

        self.assertEqual(len(cell_counts), rows * cols)
        self.assertTrue(all(cnt == ppc for cnt in cell_counts.values()))

    def test_uniform_grid_centered_and_edge_intersections(self) -> None:
        bounds = ActiveBounds(100.0, 200.0, 500.0, 600.0)
        centered = generate_uniform_grid_points(bounds, rows=2, cols=2, centered=True)
        self.assertEqual(len(centered), 4)
        self.assertAlmostEqual(centered[0].x_px, 200.0)
        self.assertAlmostEqual(centered[0].y_px, 300.0)
        self.assertAlmostEqual(centered[3].x_px, 400.0)
        self.assertAlmostEqual(centered[3].y_px, 500.0)

        intersections = generate_uniform_grid_points(bounds, rows=2, cols=2, centered=False)
        self.assertAlmostEqual(intersections[0].x_px, 100.0)
        self.assertAlmostEqual(intersections[0].y_px, 200.0)
        self.assertAlmostEqual(intersections[3].x_px, 500.0)
        self.assertAlmostEqual(intersections[3].y_px, 600.0)

    def test_fixed_point_matrix_projection_across_resolutions(self) -> None:
        q_t0 = QuadratAnnotation(
            image_path="plot1_t0.jpg",
            image_width_px=2000,
            image_height_px=1000,
            active_bounds=ActiveBounds(200.0, 100.0, 1800.0, 900.0),
        )
        apply_sampling_to_quadrat(q_t0, SamplingMethod.STRATIFIED_RANDOM, rows=2, cols=2, points_per_cell=2, seed=7)
        matrix = FixedPointMatrix.from_annotation(q_t0, name="Plot1 Permanent Matrix")

        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "plot1.lqmatrix.json"
            save_point_matrix(matrix, mpath)
            loaded_matrix = load_point_matrix(mpath)

            q_t1 = QuadratAnnotation(
                image_path="plot1_t1.jpg",
                image_width_px=4000,
                image_height_px=2000,
                active_bounds=ActiveBounds(400.0, 200.0, 3600.0, 1800.0),
            )
            apply_sampling_to_quadrat(q_t1, SamplingMethod.FIXED_MATRIX, fixed_matrix=loaded_matrix)

            self.assertEqual(len(q_t1.points), len(q_t0.points))
            for p0, p1 in zip(q_t0.points, q_t1.points):
                self.assertAlmostEqual(p1.x_px, p0.x_px * 2.0, places=4)
                self.assertAlmostEqual(p1.y_px, p0.y_px * 2.0, places=4)

    def test_native_lquad_json_and_lqproj_lossless_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img_file = root / "photos" / "q01.jpg"
            img_file.parent.mkdir()
            img_file.write_bytes(b"stub")
            tax_file = root / "codes.lqcodes.json"
            tax_file.write_text("{}", encoding="utf-8")

            ann = QuadratAnnotation(
                image_path=str(img_file),
                image_width_px=4608,
                image_height_px=3456,
                code_file_path=str(tax_file),
                active_bounds=ActiveBounds(100.0, 100.0, 4500.0, 3350.0, grid_rows=5, grid_cols=5),
                pixels_per_cm=92.5,
                visual_filters=VisualFilterSettings(brightness=0.1, contrast=1.2, deblue_degreen=0.35),
                lens_correction=LensCorrectionSettings(enabled=True, profile_name="GoPro Hero11 Linear", k1=-0.14),
                perspective=PerspectiveCalibration(
                    enabled=True,
                    corners_px=[(110.0, 120.0), (4490.0, 115.0), (4480.0, 3340.0), (105.0, 3330.0)],
                    frame_width_cm=50.0,
                    frame_height_cm=50.0,
                    homography_3x3=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                ),
                exif=ExifMetadata(
                    datetime="2026-11-15T11:30:00",
                    gps_lat=-33.0245,
                    gps_lon=-71.5518,
                    camera_model="OM System TG-7",
                    depth_m=8.4,
                ),
                tracking=QuadratTracking(
                    site_id="Las Cruces",
                    transect_id="T02",
                    replicate="R04",
                    permanent_plot_id="LC-P04",
                    campaign_timepoint="2026-Q4",
                ),
            )
            apply_sampling_to_quadrat(ann, SamplingMethod.STRATIFIED_RANDOM, rows=3, cols=3, points_per_cell=2, seed=55)
            ann.points[0].code = "LESS"
            ann.points[0].observer = "david"
            ann.points[0].source = PointSource.AI
            ann.points[0].confidence = 0.94
            ann.shapes.append(
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.ELLIPSE,
                    vertices_px=[(1000.0, 1000.0), (1300.0, 1200.0)],
                    code="HARD",
                    area_cm2=54.3,
                    perimeter_cm=26.8,
                )
            )

            lquad_path = root / "q01.lquad.json"
            save_quadrat(ann, lquad_path)

            # Verify stored paths inside JSON are clean portable relative POSIX paths
            raw_json = lquad_path.read_text(encoding="utf-8")
            self.assertIn('"photos/q01.jpg"', raw_json)

            reloaded = load_quadrat(lquad_path)
            self.assertEqual(Path(reloaded.image_path), img_file.resolve())
            self.assertEqual(reloaded.random_seed, 55)
            self.assertAlmostEqual(reloaded.visual_filters.deblue_degreen, 0.35)
            self.assertTrue(reloaded.lens_correction.enabled)
            self.assertEqual(reloaded.lens_correction.profile_name, "GoPro Hero11 Linear")
            self.assertEqual(reloaded.perspective.frame_width_cm, 50.0)
            self.assertAlmostEqual(reloaded.exif.gps_lat or 0.0, -33.0245)
            self.assertEqual(reloaded.tracking.permanent_plot_id, "LC-P04")
            self.assertEqual(reloaded.points[0].source, PointSource.AI)
            self.assertAlmostEqual(reloaded.points[0].confidence or 0.0, 0.94)
            self.assertAlmostEqual(reloaded.shapes[0].area_cm2 or 0.0, 54.3)

            proj = ProjectManifest(
                name="Monitoreo Costero 2026",
                taxonomy_path=str(tax_file),
                quadrat_files=[str(lquad_path)],
                observers=["david"],
            )
            proj_path = root / "campana.lqproj"
            write_project_manifest(proj, proj_path)
            re_proj = read_project_manifest(proj_path)
            self.assertEqual(re_proj.name, "Monitoreo Costero 2026")
            self.assertEqual(Path(re_proj.quadrat_files[0]), lquad_path.resolve())


if __name__ == "__main__":
    unittest.main()
