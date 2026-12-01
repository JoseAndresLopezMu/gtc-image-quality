import math

import numpy as np
import pytest

from gtc_iq.field import (
    FrameAngle,
    StarShape,
    axial_mean_deg,
    axial_spread_deg,
    compare_frames,
    field_shape,
    parallactic_angle_deg,
)
from gtc_iq.measure import measure_frame
from gtc_iq.synthetic import StarSpec, make_frame

CENTER = (1000.0, 1000.0)


def _grid(n: int = 12, step: float = 150.0) -> list[tuple[float, float]]:
    offset = CENTER[0] - step * (n - 1) / 2
    return [(offset + step * i, offset + step * j) for i in range(n) for j in range(n)]


def test_same_stretch_everywhere_is_coherent_and_not_radial() -> None:
    stars = [StarShape(x, y, 4.0, 0.10, math.radians(30)) for x, y in _grid()]
    shape = field_shape(stars, CENTER)
    assert shape is not None
    assert shape.coherence > 0.9
    assert shape.coherent_e == pytest.approx(0.10)
    assert shape.angle_deg == pytest.approx(30, abs=5)
    assert abs(shape.radial) < 0.1


def test_radial_stretch_growing_outwards_is_radial_and_not_coherent() -> None:
    stars = []
    for x, y in _grid():
        dx, dy = x - CENTER[0], y - CENTER[1]
        r = math.hypot(dx, dy)
        stars.append(StarShape(x, y, 4.0, 0.2 * r / 1200, math.atan2(dy, dx)))
    shape = field_shape(stars, CENTER)
    assert shape is not None
    assert shape.radial > 0.8
    assert shape.coherence < 0.2


def test_round_stars_have_no_coherent_ellipticity() -> None:
    shape = field_shape([StarShape(x, y, 4.0, 0.0, 0.0) for x, y in _grid()], CENTER)
    assert shape is not None
    assert shape.coherent_e < 0.02


def test_fwhm_gradient_relative_to_the_median() -> None:
    slope_px = 0.2  # px per 1000 px from the centre
    stars = [
        StarShape(x, y, 4.0 + slope_px * math.hypot(x - CENTER[0], y - CENTER[1]) / 1000, 0.0, 0.0)
        for x, y in _grid()
    ]
    shape = field_shape(stars, CENTER)
    assert shape is not None
    median = float(np.median([s.fwhm_px for s in stars]))
    assert shape.fwhm_gradient == pytest.approx(slope_px / median, rel=1e-6)
    assert shape.gradient_low <= shape.fwhm_gradient <= shape.gradient_high
    assert shape.fwhm_outer_px > shape.fwhm_inner_px


def test_too_few_stars_give_nothing() -> None:
    stars = [StarShape(x, y, 4.0, 0.1, 0.0) for x, y in _grid(n=7)]  # 49 stars
    assert field_shape(stars, CENTER) is None


def test_axial_angles_wrap_at_180_degrees() -> None:
    assert axial_mean_deg([170, 10]) == pytest.approx(0, abs=1e-6) or axial_mean_deg(
        [170, 10]
    ) == pytest.approx(180, abs=1e-6)
    assert axial_mean_deg([20, 40]) == pytest.approx(30)
    assert axial_spread_deg([25, 25, 205]) == pytest.approx(0, abs=1e-6)
    assert axial_spread_deg([0, 90]) == 90.0


def test_parallactic_angle_on_the_meridian_and_to_the_west() -> None:
    assert parallactic_angle_deg(0, 10, 28.76) == pytest.approx(0)  # south of the zenith
    assert abs(parallactic_angle_deg(0, 50, 28.76)) == pytest.approx(180)  # north of it
    assert parallactic_angle_deg(30, 10, 28.76) > 0  # west of the meridian


def test_effect_fixed_to_the_rotator_is_found() -> None:
    frames = []
    for night, rotators in (("n1", (-90, -80, -70)), ("n2", (-40, -35, -30))):
        frames += [FrameAngle(night, (25 - rot) % 180, 0.1, rot, 0.0) for rot in rotators]
    models = {m.name: m for m in compare_frames(frames)}
    assert models["rotator+"].spread_all_deg == pytest.approx(0, abs=1e-6)
    assert models["detector"].spread_all_deg > 15


def test_measured_synthetic_frame_recovers_the_stretch_direction() -> None:
    # End to end: draw stars stretched at 30 degrees, measure them with the real code and check
    # that the field analysis gets the same angle back (SPEC 5.6 validation).
    stars = [
        StarSpec(40 + 55 * (i % 6), 40 + 55 * (i // 6), 2e5, 4.5, 0.15, math.radians(30))
        for i in range(36)
    ]
    image = make_frame((360, 360), stars, seed=3)
    measured = measure_frame(image, np.zeros(image.shape, dtype=bool), 0.25)
    shapes = [
        StarShape(s.x, s.y, s.fwhm_px, s.ellipticity_fit, s.theta_rad) for s in measured.stars
    ]
    shape = field_shape(shapes, (180.0, 180.0), min_stars=20)
    assert shape is not None
    assert shape.angle_deg == pytest.approx(30, abs=5)
    assert shape.coherence > 0.9
    assert shape.coherent_e == pytest.approx(0.15, abs=0.02)
