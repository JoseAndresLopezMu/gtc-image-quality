"""Markdown report with figures (SPEC 8): same input, same report.

The report text is in Spanish, like the rest of the documentation. It carries no generation
time, and the PNG files are written without variable metadata, so two runs on the same results
give identical files.
"""

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from astropy.visualization import ZScaleInterval
from matplotlib.figure import Figure
from numpy.typing import NDArray
from scipy import stats

from gtc_iq.analysis import (
    AIRMASS_EXPONENT,
    CONDITIONS,
    FILTER_WAVELENGTH_NM,
    Correlation,
    ExponentPair,
    FrameRecord,
    SlopeFit,
    WavelengthCheck,
    WavelengthExponent,
    correlations,
    exponent_pairs,
    fit_airmass,
    summarise_exponent,
    usable,
    wavelength_check,
    zenith_fwhm,
)
from gtc_iq.config import QCConfig
from gtc_iq.field import (
    FrameAngle,
    FrameModel,
    StarShape,
    axial_mean_deg,
    axial_spread_deg,
    compare_frames,
)

COLOURS = {"Sloan_i": "tab:orange", "Sloan_z": "tab:red"}
MARKERS = ["o", "s", "^", "D", "v", "P"]


@dataclass(frozen=True)
class QCRow:
    product_id: int
    passed: bool
    flags: str
    reasons: str


@dataclass(frozen=True)
class Unmeasured:
    product_id: int
    status: str
    reason: str


def _float(value: str) -> float | None:
    return float(value) if value else None


def read_qc(path: Path) -> dict[int, QCRow]:
    with path.open(newline="", encoding="utf-8") as handle:
        return {
            int(row["product_id"]): QCRow(
                int(row["product_id"]), row["passed"] == "True", row["flags"], row["reasons"]
            )
            for row in csv.DictReader(handle)
        }


def read_records(
    frames_csv: Path, qc: dict[int, QCRow]
) -> tuple[list[FrameRecord], list[Unmeasured]]:
    """Measured frames with their QC verdict, and the frames that could not be measured."""
    records: list[FrameRecord] = []
    unmeasured: list[Unmeasured] = []
    with frames_csv.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            product_id = int(row["product_id"])
            fwhm, airmass = _float(row["fwhm_arcsec"]), _float(row["airmass"])
            if row["status"] != "ok" or fwhm is None or airmass is None:
                reason = row["reason"] or row["status"]
                unmeasured.append(Unmeasured(product_id, row["status"], reason))
                continue
            verdict = qc.get(product_id)
            records.append(
                FrameRecord(
                    product_id=product_id,
                    filter=row["filter"],
                    date_obs=datetime.fromisoformat(row["date_obs"]),
                    airmass=airmass,
                    fwhm_arcsec=fwhm,
                    ellipticity=_float(row["ellipticity"]),
                    conditions={key: _float(row[key]) for key in CONDITIONS},
                    passed=verdict.passed if verdict is not None else True,
                )
            )
    return records, unmeasured


def _save(fig: Figure, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=110, metadata={"Software": None})
    plt.close(fig)


def _night_markers(frames: Sequence[FrameRecord]) -> dict[object, str]:
    nights = sorted({f.night for f in frames})
    return {night: MARKERS[i % len(MARKERS)] for i, night in enumerate(nights)}


def plot_airmass(frames: Sequence[FrameRecord], fits: Sequence[SlopeFit], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    markers = _night_markers(frames)
    for f in frames:
        ax.scatter(
            f.airmass,
            f.fwhm_arcsec,
            color=COLOURS.get(f.filter, "tab:blue"),
            marker=markers[f.night],
            s=22,
            alpha=0.8,
            edgecolors="none" if f.passed else "black",
        )
    for fit in fits:
        if fit.method != "pooled":
            continue
        members = [f for f in usable(frames) if f.filter == fit.filter]
        am = np.linspace(fit.airmass_min, fit.airmass_max, 50)
        log_am = np.log([f.airmass for f in members])
        log_fwhm = np.log([f.fwhm_arcsec for f in members])
        intercept = log_fwhm.mean() - fit.slope * log_am.mean()
        colour = COLOURS.get(fit.filter, "tab:blue")
        ax.plot(am, np.exp(intercept) * am**fit.slope, color=colour, lw=1.5)
        theory = np.exp(log_fwhm.mean() - AIRMASS_EXPONENT * log_am.mean())
        ax.plot(am, theory * am**AIRMASS_EXPONENT, color=colour, lw=1, ls="--")
    for name, colour in COLOURS.items():
        ax.plot([], [], color=colour, marker="o", ls="-", label=f"{name}: ajuste")
    ax.plot([], [], color="grey", ls="--", label="pendiente teórica 0,6")
    ax.scatter(
        [], [], facecolors="none", edgecolors="black", label="marcado por QC (fuera del ajuste)"
    )
    for night, marker in markers.items():
        ax.scatter([], [], color="grey", marker=marker, label=f"noche del {night}")
    ax.set_xlabel("Masa de aire")
    ax.set_ylabel("FWHM medida (″)")
    ax.legend(fontsize=7, loc="best")
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_time(frames: Sequence[FrameRecord], path: Path) -> None:
    nights = sorted({f.night for f in frames})
    fig, axes = plt.subplots(1, len(nights), figsize=(3.2 * len(nights), 3.6), squeeze=False)
    for ax, night in zip(axes[0], nights, strict=True):
        members = sorted((f for f in frames if f.night == night), key=lambda f: f.date_obs)
        twin = ax.twinx()
        twin.plot([f.date_obs for f in members], [f.airmass for f in members], color="grey", lw=1)
        for name, colour in COLOURS.items():
            subset = [f for f in members if f.filter == name]
            ax.plot(
                [f.date_obs for f in subset],
                [f.fwhm_arcsec for f in subset],
                "o",
                color=colour,
                ms=3,
                label=name,
            )
        ax.set_title(f"Noche del {night}", fontsize=9)
        ax.set_ylabel("FWHM medida (″)")
        twin.set_ylabel("Masa de aire (gris)", color="grey")
        ax.tick_params(axis="x", labelrotation=45, labelsize=7)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))  # type: ignore[no-untyped-call]
    axes[0][0].legend(fontsize=7)
    _save(fig, path)


def plot_conditions(frames: Sequence[FrameRecord], path: Path) -> None:
    variables = list(CONDITIONS)
    fig, axes = plt.subplots(1, len(variables), figsize=(3 * len(variables), 3.2), sharey=True)
    markers = _night_markers(frames)
    for ax, variable in zip(axes, variables, strict=True):
        for f in usable(frames):
            value = f.conditions.get(variable)
            if value is not None:
                ax.scatter(
                    value,
                    zenith_fwhm(f),
                    color=COLOURS.get(f.filter, "tab:blue"),
                    marker=markers[f.night],
                    s=12,
                    alpha=0.7,
                )
        ax.set_xlabel(CONDITIONS[variable], fontsize=8)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("FWHM corregida al cénit (″)")
    _save(fig, path)


def plot_ellipticity(frames: Sequence[FrameRecord], threshold: float, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(5, 3.2))
    values = [f.ellipticity for f in frames if f.ellipticity is not None]
    bins = np.linspace(0, max([threshold * 1.2, *values]), 30).tolist()
    for name, colour in COLOURS.items():
        subset = [f.ellipticity for f in frames if f.filter == name and f.ellipticity is not None]
        if subset:
            ax.hist(subset, bins=bins, color=colour, alpha=0.6, label=name)
    ax.axvline(threshold, color="black", ls="--", lw=1, label=f"umbral {threshold:g}")
    ax.set_xlabel("Elipticidad mediana del fotograma")
    ax.set_ylabel("Fotogramas")
    ax.legend(fontsize=8)
    _save(fig, path)


def save_thumbnail(image: NDArray[np.float64], title: str, path: Path) -> None:
    step = max(1, max(image.shape) // 500)
    small = image[::step, ::step]
    low, high = ZScaleInterval().get_limits(small)
    fig, ax = plt.subplots(figsize=(4, 4))
    ax.imshow(small, origin="lower", cmap="gray", vmin=low, vmax=high)
    ax.set_title(title, fontsize=8)
    ax.set_axis_off()
    _save(fig, path)


def _num(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _airmass_section(fits: Sequence[SlopeFit]) -> list[str]:
    lines = [
        "| Filtro | Ajuste | Fotogramas | Noches | Masa de aire | Pendiente (IC 95 %) "
        "| ¿Incluye 0,6? | Cambio esperado |",
        "|---|---|---|---|---|---|---|---|",
    ]
    names = {"pooled": "todas juntas", "within_night": "dentro de cada noche"}
    for fit in fits:
        lines.append(
            f"| {fit.filter} | {names[fit.method]} | {fit.n_frames} | {fit.n_nights} "
            f"| {_num(fit.airmass_min)}-{_num(fit.airmass_max)} "
            f"| {_num(fit.slope)} ({_num(fit.ci_low)} a {_num(fit.ci_high)}) "
            f"| {'sí' if fit.contains_theory else 'no'} | {_num(100 * fit.expected_change, 0)} % |"
        )
    return lines


def _exponent_rows(items: Sequence[WavelengthExponent]) -> list[str]:
    lines = [
        "| Parejas de | Parejas | Exponente (IC 95 %) | ¿Incluye −0,2? |",
        "|---|---|---|---|",
    ]
    for item in items:
        lines.append(
            f"| {item.label} | {item.n_pairs} | {_num(item.exponent)} "
            f"({_num(item.ci_low)} a {_num(item.ci_high)}) "
            f"| {'sí' if item.contains_theory else 'no'} |"
        )
    return lines


def _wavelength_section(
    check: WavelengthCheck | None, exponents: Sequence[WavelengthExponent]
) -> list[str]:
    lines = [
        "La teoría de Kolmogorov predice FWHM ∝ λ^−0,2. Cada fotograma se compara con el "
        "fotograma más cercano en el tiempo de un filtro más rojo, si se tomó con menos de 10 "
        "minutos de diferencia, ambos corregidos al cénit. El exponente de cada pareja es "
        "Δlog FWHM / Δlog λ; se da la mediana con un intervalo bootstrap del 95 %. Longitudes "
        "de onda centrales de la tabla de OSIRIS+: "
        + ", ".join(f"{name} {_num(nm, 1)} nm" for name, nm in FILTER_WAVELENGTH_NM.items())
        + ".",
        "",
    ]
    if exponents:
        lines += _exponent_rows(exponents)
    else:
        lines.append("No hay suficientes parejas de filtros distintos cercanas en el tiempo.")
    if check is not None:
        short, long = check.short_filter, check.long_filter
        lines += [
            "",
            f"Solo {long} frente a {short} ({check.n_pairs} parejas): cociente observado "
            f"{_num(check.observed_ratio, 3)} ± {_num(check.observed_error, 3)}, esperado "
            f"{_num(check.expected_ratio, 3)}. Entre estos dos filtros el efecto esperado es de "
            "un 4,5 %, menor que el cambio de la turbulencia entre dos fotogramas.",
        ]
    return lines


def _correlation_section(items: Sequence[Correlation]) -> list[str]:
    lines = [
        "| Filtro | Variable | Fotogramas | ρ con la FWHM al cénit | p | ρ con la hora |",
        "|---|---|---|---|---|---|",
    ]
    for c in items:
        rho = "—" if np.isnan(c.rho_fwhm) else _num(c.rho_fwhm)
        p = "—" if np.isnan(c.p_value) else _num(c.p_value, 3)
        rho_time = "—" if np.isnan(c.rho_time) else _num(c.rho_time)
        lines.append(
            f"| {c.filter} | {CONDITIONS[c.variable]} | {c.n_frames} | {rho} | {p} | {rho_time} |"
        )
    return lines


FIELD_FIELDS = [
    "product_id",
    "night",
    "filter",
    "passed",
    "n_stars",
    "coherent_e",
    "angle_deg",
    "coherence",
    "radial",
    "fwhm_gradient",
    "gradient_low",
    "gradient_high",
    "fwhm_inner_arcsec",
    "fwhm_outer_arcsec",
    "hours_into_night",
    "rotator_deg",
    "parallactic_deg",
    "wind_speed_ms",
    "elevation_deg",
    "exptime_s",
]


@dataclass(frozen=True)
class FieldRow:
    """One line of field.csv (SPEC 5.6)."""

    product_id: int
    night: str
    filter: str
    passed: bool
    n_stars: int
    coherent_e: float
    angle_deg: float
    coherence: float
    radial: float
    fwhm_gradient: float
    gradient_low: float
    gradient_high: float
    fwhm_inner_arcsec: float
    fwhm_outer_arcsec: float
    hours_into_night: float
    rotator_deg: float | None
    parallactic_deg: float | None
    wind_speed_ms: float | None
    elevation_deg: float | None
    exptime_s: float


def read_field(path: Path) -> list[FieldRow]:
    with path.open(encoding="utf-8") as handle:
        return [
            FieldRow(
                product_id=int(r["product_id"]),
                night=r["night"],
                filter=r["filter"],
                passed=r["passed"] == "True",
                n_stars=int(r["n_stars"]),
                coherent_e=float(r["coherent_e"]),
                angle_deg=float(r["angle_deg"]),
                coherence=float(r["coherence"]),
                radial=float(r["radial"]),
                fwhm_gradient=float(r["fwhm_gradient"]),
                gradient_low=float(r["gradient_low"]),
                gradient_high=float(r["gradient_high"]),
                fwhm_inner_arcsec=float(r["fwhm_inner_arcsec"]),
                fwhm_outer_arcsec=float(r["fwhm_outer_arcsec"]),
                hours_into_night=float(r["hours_into_night"]),
                rotator_deg=_float(r["rotator_deg"]),
                parallactic_deg=_float(r["parallactic_deg"]),
                wind_speed_ms=_float(r["wind_speed_ms"]),
                elevation_deg=_float(r["elevation_deg"]),
                exptime_s=float(r["exptime_s"]),
            )
            for r in csv.DictReader(handle)
        ]


def plot_field_maps(
    rows: Sequence[FieldRow], stars: dict[int, list[StarShape]], path: Path
) -> list[int]:
    """Ellipticity vectors of the frame with most stars of each night. Returns the frames."""
    chosen: list[FieldRow] = []
    for night in sorted({r.night for r in rows}):
        candidates = [r for r in rows if r.night == night and r.product_id in stars]
        if candidates:
            chosen.append(max(candidates, key=lambda r: (r.n_stars, -r.product_id)))
    fig, axes = plt.subplots(1, max(1, len(chosen)), figsize=(5 * max(1, len(chosen)), 5))
    axes_list = np.atleast_1d(axes)
    scale = 800  # pixels per unit of ellipticity
    most = 400  # stars drawn per panel, evenly taken, so the vectors stay readable
    for ax, row in zip(axes_list, chosen, strict=False):
        shapes = stars[row.product_id]
        shapes = shapes[:: max(1, len(shapes) // most)]
        x = np.array([s.x for s in shapes])
        y = np.array([s.y for s in shapes])
        e = np.array([s.ellipticity for s in shapes])
        th = np.array([s.theta_rad for s in shapes])
        u, v = e * np.cos(th) * scale, e * np.sin(th) * scale
        ax.quiver(
            x,
            y,
            u,
            v,
            angles="xy",
            scale_units="xy",
            scale=1,
            headwidth=0,
            headlength=0,
            headaxislength=0,
            pivot="middle",
            width=0.003,
            color="tab:blue",
        )
        ax.set_aspect("equal")
        ax.set_title(
            f"{row.night} · {row.product_id} ({row.filter})\n"
            f"{row.n_stars} estrellas · e coherente {row.coherent_e:.3f} · "
            f"{row.angle_deg:.0f}°"
        )
        ax.set_xlabel("x (px)")
        ax.set_ylabel("y (px)")
    for ax in axes_list[len(chosen) :]:
        ax.axis("off")
    fig.suptitle(f"Vectores de elipticidad (un segmento de e = 0,1 mide {0.1 * scale:.0f} px)")
    _save(fig, path)
    return [r.product_id for r in chosen]


def plot_field_angles(rows: Sequence[FieldRow], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    markers = {
        name: MARKERS[i % len(MARKERS)] for i, name in enumerate(sorted(FILTER_WAVELENGTH_NM))
    }
    for i, night in enumerate(sorted({r.night for r in rows})):
        for name in sorted({r.filter for r in rows}):
            members = [r for r in rows if r.night == night and r.filter == name]
            if members:
                ax.scatter(
                    [r.hours_into_night for r in members],
                    [r.angle_deg for r in members],
                    s=[400 * r.coherent_e for r in members],
                    marker=markers.get(name, "o"),
                    color=f"C{i}",
                    label=f"{night} {name}",
                    alpha=0.8,
                )
    ax.set_ylim(0, 180)
    ax.set_xlabel("Horas desde el mediodía del día de la noche")
    ax.set_ylabel("Ángulo del estiramiento en el detector (°)")
    ax.set_title("Dirección del estiramiento común (tamaño: elipticidad coherente)")
    ax.legend(fontsize=8)
    _save(fig, path)


def _field_section(rows: Sequence[FieldRow], models: Sequence[FrameModel]) -> list[str]:
    lines = [
        "| Filtro | Noche | Fotogramas | e coherente | Coherencia | Alineación radial "
        "| Gradiente de FWHM por 1000 px | Ángulo medio (°) | Dispersión del ángulo (°) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name in sorted({r.filter for r in rows}):
        for night in sorted({r.night for r in rows}):
            m = [r for r in rows if r.filter == name and r.night == night]
            if not m:
                continue
            weights = [r.coherent_e for r in m]
            lines.append(
                f"| {name} | {night} | {len(m)} "
                f"| {_num(float(np.median([r.coherent_e for r in m])), 3)} "
                f"| {_num(float(np.median([r.coherence for r in m])))} "
                f"| {_num(float(np.median([r.radial for r in m])))} "
                f"| {_num(100 * float(np.median([r.fwhm_gradient for r in m])), 1)} % "
                f"| {axial_mean_deg([r.angle_deg for r in m], weights):.0f} "
                f"| {axial_spread_deg([r.angle_deg for r in m], weights):.0f} |"
            )
    lines += [
        "",
        "**¿A qué está ligado el ángulo?** Dispersión del ángulo si el efecto estuviera fijo en "
        "cada marco (ponderada por la elipticidad coherente). Cuanto menor, mejor encaja. Se "
        "prueban los dos signos porque la cabecera no fija la convención.",
        "",
        "| Marco | Fotogramas | Todas las noches (°) | Por noche (°) |",
        "|---|---|---|---|",
    ]
    for model in sorted(models, key=lambda m: m.spread_all_deg):
        per_night = ", ".join(f"{n}: {v:.0f}" for n, v in model.spread_by_night.items())
        lines.append(
            f"| {model.description} | {model.n_frames} | {model.spread_all_deg:.0f} | {per_night} |"
        )
    lines += [
        "",
        "**Elipticidad coherente frente a las condiciones** (Spearman, todos los fotogramas):",
        "",
        "| Variable | ρ | p | Fotogramas |",
        "|---|---|---|---|",
    ]
    variables: list[tuple[str, list[tuple[float, float]]]] = [
        (
            "Velocidad del viento",
            [(r.wind_speed_ms, r.coherent_e) for r in rows if r.wind_speed_ms is not None],
        ),
        (
            "Elevación",
            [(r.elevation_deg, r.coherent_e) for r in rows if r.elevation_deg is not None],
        ),
        ("Tiempo de exposición", [(r.exptime_s, r.coherent_e) for r in rows]),
    ]
    for label, pairs in variables:
        xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
        if len(pairs) >= 5 and len(set(xs)) > 1:
            result = stats.spearmanr(xs, ys)
            p_value = float(result.pvalue)
            shown = "< 0,001" if p_value < 0.001 else _num(p_value, 3)
            lines.append(f"| {label} | {_num(float(result.statistic))} | {shown} | {len(pairs)} |")
    lines += [
        "",
        "Estas correlaciones mezclan noches: si una noche tuvo a la vez poco viento y mucha "
        "elipticidad, sale una correlación fuerte aunque dentro de cada noche no la haya. "
        "Dentro de cada noche, con la velocidad del viento:",
        "",
    ]
    for night in sorted({r.night for r in rows}):
        clean = [
            (r.wind_speed_ms, r.coherent_e)
            for r in rows
            if r.night == night and r.wind_speed_ms is not None
        ]
        if len(clean) >= 5 and len({w for w, _ in clean}) > 1:
            rho = float(stats.spearmanr([w for w, _ in clean], [e for _, e in clean]).statistic)
            lines.append(f"- {night}: ρ = {_num(rho)} ({len(clean)} fotogramas).")
    return lines


def _field_report(
    out_dir: Path, rows: Sequence[FieldRow], stars: dict[int, list[StarShape]]
) -> list[str]:
    models = compare_frames(
        [
            FrameAngle(r.night, r.angle_deg, r.coherent_e, r.rotator_deg, r.parallactic_deg)
            for r in rows
        ]
    )
    plot_field_angles(rows, out_dir / "field_angles.png")
    lines = [
        "## Forma de las estrellas en el campo (SPEC 5.6)",
        "",
        "Un fallo de guiado o de seguimiento, o el viento, estira todas las estrellas en la misma "
        "dirección (coherencia cercana a 1). Las aberraciones ópticas de campo dan un patrón "
        "radial o tangencial que crece hacia el borde (alineación radial de +1 o -1). Solo "
        f"fotogramas con al menos 50 estrellas: {len(rows)}. El centro es el del área útil del "
        "detector, porque el eje óptico no está en la cabecera.",
        "",
        *_field_section(rows, models),
        "",
        "![Ángulo del estiramiento a lo largo de cada noche](field_angles.png)",
        "",
    ]
    if stars:
        plot_field_maps(rows, stars, out_dir / "field_maps.png")
        lines += ["![Vectores de elipticidad en el campo](field_maps.png)", ""]
    return lines


def write_report(
    out_dir: Path,
    frames: list[FrameRecord],
    unmeasured: list[Unmeasured],
    qc: dict[int, QCRow],
    config: QCConfig,
    config_text: str,
    manifest_sha256: str,
    version: str,
    thumbnails: dict[int, Path] | None = None,
    field: Sequence[FieldRow] | None = None,
    field_stars: dict[int, list[StarShape]] | None = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    fits = fit_airmass(frames)
    check = wavelength_check(frames)
    pairs = exponent_pairs(frames)
    groups: list[tuple[str, list[ExponentPair]]] = [("todas las noches", list(pairs))]
    groups += [
        (f"la noche {night}", [p for p in pairs if p.night == night])
        for night in sorted({p.night for p in pairs})
    ]
    groups += [
        (f"{a} y {b}", [p for p in pairs if (p.short_filter, p.long_filter) == (a, b)])
        for a, b in sorted({(p.short_filter, p.long_filter) for p in pairs})
    ]
    exponents = [
        summary
        for label, members in groups
        if (summary := summarise_exponent(label, members)) is not None
    ]
    corr = correlations(frames)
    plot_airmass(frames, fits, out_dir / "fwhm_airmass.png")
    plot_time(frames, out_dir / "fwhm_time.png")
    plot_conditions(frames, out_dir / "fwhm_conditions.png")
    plot_ellipticity(frames, config.max_ellipticity, out_dir / "ellipticity.png")

    flagged = [row for row in qc.values() if not row.passed]
    nights = sorted({f.night for f in frames})
    lines = [
        "# Informe de calidad de imagen de OSIRIS+",
        "",
        f"Versión de gtc-image-quality: {version}. SHA-256 del manifiesto: `{manifest_sha256}`.",
        "",
        "Se habla de FWHM medida en la imagen, no de seeing: incluye la turbulencia, el "
        "telescopio, el enfoque y el guiado.",
        "",
        "## Datos",
        "",
        f"- Fotogramas medidos: {len(frames)}; sin medir: {len(unmeasured)}; marcados por el "
        f"control de calidad: {len(flagged)}. Los marcados no entran en los ajustes.",
        f"- Noches: {', '.join(str(n) for n in nights)}.",
        "",
        "| Filtro | Noche | Fotogramas | Masa de aire | FWHM mediana (″) |",
        "|---|---|---|---|---|",
    ]
    for name in sorted({f.filter for f in frames}):
        for night in nights:
            members = [f for f in frames if f.filter == name and f.night == night]
            if members:
                am = [f.airmass for f in members]
                fwhm = float(np.median([f.fwhm_arcsec for f in members]))
                lines.append(
                    f"| {name} | {night} | {len(members)} | {_num(min(am))}-{_num(max(am))} "
                    f"| {_num(fwhm)} |"
                )
    lines += [
        "",
        "## FWHM frente a masa de aire (SPEC 5.5)",
        "",
        'Ajuste de log(FWHM) frente a log(masa de aire). "Todas juntas" mezcla las noches; '
        '"dentro de cada noche" da a cada noche su propio nivel y solo usa cómo cambia la FWHM '
        "con la masa de aire a lo largo de la noche. La teoría de la turbulencia predice 0,6. "
        "La última columna es el cambio de FWHM que predice la teoría en ese rango.",
        "",
        *_airmass_section(fits),
        "",
        "![FWHM frente a masa de aire](fwhm_airmass.png)",
        "",
        "![FWHM y masa de aire a lo largo de cada noche](fwhm_time.png)",
        "",
        "## Dependencia con la longitud de onda",
        "",
        *_wavelength_section(check, exponents),
        "",
        "## Condiciones de la cabecera (exploratorio)",
        "",
        "Correlación de Spearman de cada variable con la FWHM corregida al cénit, y de la misma "
        "variable con la hora. Si una variable cambia a lo largo de la noche (ρ con la hora "
        "alto), su correlación con la FWHM puede deberse a cualquier otra cosa que también "
        "cambie con la hora. Con pocas noches no se pueden separar causas.",
        "",
        *_correlation_section(corr),
        "",
        "![FWHM frente a las condiciones](fwhm_conditions.png)",
        "",
        "## Elipticidad",
        "",
        "![Histograma de elipticidad](ellipticity.png)",
        "",
    ]
    if field:
        lines += _field_report(out_dir, field, field_stars or {})
    lines += [
        "## Control de calidad",
        "",
    ]
    if flagged:
        lines += ["| Producto | Reglas | Motivos |", "|---|---|---|"]
        for row in sorted(flagged, key=lambda r: r.product_id):
            lines.append(f"| {row.product_id} | {row.flags} | {row.reasons} |")
        for product_id, path in sorted((thumbnails or {}).items()):
            lines += ["", f"![Producto {product_id}]({path.name})"]
    else:
        lines.append("Ningún fotograma marcado.")
    if unmeasured:
        lines += ["", "Sin medir:", ""]
        lines += [
            f"- {u.product_id}: {u.reason}"
            if u.status == "ok"
            else f"- {u.product_id}: {u.status}, {u.reason}"
            for u in unmeasured
        ]
    lines += [
        "",
        "## Tabla por fotograma",
        "",
        "| Producto | Filtro | Hora (UT) | Masa de aire | FWHM (″) | FWHM al cénit (″) "
        "| Elipticidad | Viento (m/s) | Control |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for f in sorted(frames, key=lambda f: f.date_obs):
        ell = "—" if f.ellipticity is None else _num(f.ellipticity, 3)
        wind = f.conditions.get("wind_speed_ms")
        lines.append(
            f"| {f.product_id} | {f.filter} | {f.date_obs:%Y-%m-%d %H:%M} | {_num(f.airmass)} "
            f"| {_num(f.fwhm_arcsec)} | {_num(zenith_fwhm(f))} | {ell} "
            f"| {'—' if wind is None else _num(wind, 1)} | {'ok' if f.passed else 'marcado'} |"
        )
    lines += ["", "## Configuración usada", "", "```yaml", config_text.rstrip(), "```", ""]
    path = out_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
