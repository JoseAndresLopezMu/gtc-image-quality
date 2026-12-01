"""Shape of the stars across the field (SPEC 5.6).

A guiding, tracking or wind error moves the whole image, so every star is stretched in the same
direction. Off-axis optical aberrations stretch stars radially or tangentially, more towards the
edge. These functions measure which pattern a frame shows. Angles are axial (a stretch at 10
degrees is the same as one at 190), so they are averaged as doubled angles.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats

MIN_STARS = 50  # SPEC 12, decision 13


@dataclass(frozen=True)
class StarShape:
    x: float
    y: float
    fwhm_px: float
    ellipticity: float
    theta_rad: float  # major axis from +x (FITS axis 1) towards +y


@dataclass(frozen=True)
class FieldShape:
    n_stars: int
    coherent_e: float  # modulus of the mean ellipticity vector
    angle_deg: float  # its direction on the detector, in [0, 180)
    coherence: float  # 0: random orientations, 1: all aligned
    radial: float  # +1 radial, -1 tangential, 0 no pattern
    fwhm_gradient: float  # relative FWHM change per 1000 px from the centre
    gradient_low: float
    gradient_high: float
    fwhm_inner_px: float
    fwhm_outer_px: float


def _doubled(stars: Sequence[StarShape]) -> tuple[np.ndarray, np.ndarray]:
    e = np.array([s.ellipticity for s in stars])
    return e, e * np.exp(2j * np.array([s.theta_rad for s in stars]))


def field_shape(
    stars: Sequence[StarShape], center: tuple[float, float], min_stars: int = MIN_STARS
) -> FieldShape | None:
    """Field metrics of one frame, or None with fewer than min_stars stars."""
    if len(stars) < min_stars:
        return None
    e, vectors = _doubled(stars)
    mean = vectors.mean()
    x = np.array([s.x for s in stars]) - center[0]
    y = np.array([s.y for s in stars]) - center[1]
    phi = np.arctan2(y, x)
    theta = np.array([s.theta_rad for s in stars])
    total = float(e.sum())
    radial = float((e * np.cos(2 * (theta - phi))).sum() / total) if total else 0.0
    coherence = float(abs(vectors.sum()) / total) if total else 0.0

    r = np.hypot(x, y) / 1000
    fwhm = np.array([s.fwhm_px for s in stars])
    fit = stats.linregress(r, fwhm)
    half = float(stats.t.ppf(0.975, len(stars) - 2)) * float(fit.stderr)
    median = float(np.median(fwhm))
    inner = fwhm[r <= np.quantile(r, 1 / 3)]
    outer = fwhm[r >= np.quantile(r, 2 / 3)]
    return FieldShape(
        n_stars=len(stars),
        coherent_e=float(abs(mean)),
        angle_deg=math.degrees(float(np.angle(mean)) / 2) % 180,
        coherence=coherence,
        radial=radial,
        fwhm_gradient=float(fit.slope) / median,
        gradient_low=(float(fit.slope) - half) / median,
        gradient_high=(float(fit.slope) + half) / median,
        fwhm_inner_px=float(np.median(inner)),
        fwhm_outer_px=float(np.median(outer)),
    )


def axial_mean_deg(angles_deg: Iterable[float], weights: Iterable[float] | None = None) -> float:
    a = np.radians(np.asarray(list(angles_deg), dtype=float))
    w = None if weights is None else np.asarray(list(weights), dtype=float)
    return math.degrees(float(np.angle(np.average(np.exp(2j * a), weights=w))) / 2) % 180


def axial_spread_deg(angles_deg: Iterable[float], weights: Iterable[float] | None = None) -> float:
    """Circular standard deviation of axial angles, in degrees.

    0 when all angles are equal. It is capped at 90 degrees: opposite directions cancel to a
    mean length that is zero only up to rounding, and the formula would otherwise blow up.
    """
    a = np.radians(np.asarray(list(angles_deg), dtype=float))
    w = None if weights is None else np.asarray(list(weights), dtype=float)
    length = min(1.0, float(abs(np.average(np.exp(2j * a), weights=w))))
    if length < 1e-12:
        return 90.0
    return min(90.0, math.degrees(math.sqrt(-2 * math.log(length)) / 2))


def parallactic_angle_deg(hour_angle_deg: float, dec_deg: float, latitude_deg: float) -> float:
    """Angle between the north and the direction to the zenith, east of north."""
    h, d, lat = (math.radians(v) for v in (hour_angle_deg, dec_deg, latitude_deg))
    return math.degrees(
        math.atan2(math.sin(h), math.tan(lat) * math.cos(d) - math.sin(d) * math.cos(h))
    )


@dataclass(frozen=True)
class FrameAngle:
    night: str
    angle_deg: float  # coherent elongation on the detector
    weight: float  # coherent ellipticity
    rotator_deg: float | None
    parallactic_deg: float | None


@dataclass(frozen=True)
class FrameModel:
    name: str
    description: str
    n_frames: int
    spread_all_deg: float  # all nights together
    spread_by_night: dict[str, float]


MODELS: dict[str, tuple[str, int, int]] = {
    # name: (description, sign of the rotator, sign of the parallactic angle)
    "detector": ("fijo en el detector (y en el cielo, con IPA constante)", 0, 0),
    "rotator+": ("gira con el rotador (+ROTANG)", 1, 0),
    "rotator-": ("gira con el rotador (-ROTANG)", -1, 0),
    "parallactic+": ("ligado a la elevación (+ángulo paraláctico)", 0, 1),
    "parallactic-": ("ligado a la elevación (-ángulo paraláctico)", 0, -1),
}


def compare_frames(frames: Sequence[FrameAngle]) -> list[FrameModel]:
    """How tightly the elongation angles cluster if the effect is fixed in each frame.

    The sign conventions of ROTANG and of the detector orientation are not in the header, so
    both signs are tried. The model with the smallest spread across nights is the frame the
    effect is most likely tied to; with few nights this is evidence, not proof.
    """
    out: list[FrameModel] = []
    for name, (description, s_rot, s_par) in MODELS.items():
        usable = [
            f
            for f in frames
            if (s_rot == 0 or f.rotator_deg is not None)
            and (s_par == 0 or f.parallactic_deg is not None)
        ]
        if len(usable) < 2:
            continue

        def shifted(f: FrameAngle, s_rot: int = s_rot, s_par: int = s_par) -> float:
            return f.angle_deg + s_rot * (f.rotator_deg or 0.0) + s_par * (f.parallactic_deg or 0.0)

        nights = sorted({f.night for f in usable})
        out.append(
            FrameModel(
                name=name,
                description=description,
                n_frames=len(usable),
                spread_all_deg=axial_spread_deg(
                    [shifted(f) for f in usable], [f.weight for f in usable]
                ),
                spread_by_night={
                    n: axial_spread_deg(
                        [shifted(f) for f in usable if f.night == n],
                        [f.weight for f in usable if f.night == n],
                    )
                    for n in nights
                },
            )
        )
    return out
