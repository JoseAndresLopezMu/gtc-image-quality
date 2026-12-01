from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from gtc_iq.analysis import FrameRecord
from gtc_iq.config import QCConfig
from gtc_iq.field import StarShape
from gtc_iq.report import FieldRow, QCRow, Unmeasured, save_thumbnail, write_report

START = datetime(2025, 7, 20, 0, 30)


def _frames() -> list[FrameRecord]:
    frames: list[FrameRecord] = []
    for i in range(12):
        name = "Sloan_i" if i % 2 else "Sloan_z"
        airmass = 1.1 + 0.05 * i
        frames.append(
            FrameRecord(
                product_id=i,
                filter=name,
                date_obs=START + timedelta(minutes=3 * i),
                airmass=airmass,
                fwhm_arcsec=(1.0 if name == "Sloan_i" else 0.955) * airmass**0.6,
                ellipticity=0.05 + 0.01 * (i % 3),
                conditions={"wind_speed_ms": 7.0 + 0.1 * i, "focus": 12.0},
                passed=i != 5,
            )
        )
    return frames


def _qc(frames: list[FrameRecord]) -> dict[int, QCRow]:
    rows = {f.product_id: QCRow(f.product_id, True, "", "") for f in frames}
    rows[5] = QCRow(5, False, "high_ellipticity", "ellipticity 0.25 > 0.2: guiding")
    return rows


def _write(out: Path) -> Path:
    frames = _frames()
    return write_report(
        out,
        frames,
        [Unmeasured(99, "missing", "no file"), Unmeasured(98, "ok", "only 0 usable stars")],
        _qc(frames),
        QCConfig(),
        "qc:\n  max_ellipticity: 0.2\n",
        "abc123",
        "0.1.0",
    )


def test_report_has_every_section_and_figure(tmp_path: Path) -> None:
    text = _write(tmp_path).read_text(encoding="utf-8")
    for heading in (
        "## Datos",
        "## FWHM frente a masa de aire",
        "## Dependencia con la longitud de onda",
        "## Condiciones de la cabecera",
        "## Control de calidad",
        "## Tabla por fotograma",
        "## Configuración usada",
    ):
        assert heading in text
    for figure in ("fwhm_airmass.png", "fwhm_time.png", "fwhm_conditions.png", "ellipticity.png"):
        assert (tmp_path / figure).stat().st_size > 0
        assert f"({figure})" in text
    assert "`abc123`" in text
    assert "| 5 | high_ellipticity | ellipticity 0.25 > 0.2: guiding |" in text
    assert "- 99: missing, no file" in text
    assert "- 98: only 0 usable stars" in text
    assert "max_ellipticity: 0.2" in text
    # The flagged frame stays out of the fits: 6 Sloan_z and 5 Sloan_i.
    assert "| Sloan_i | todas juntas | 5 |" in text
    assert "| Sloan_z | todas juntas | 6 |" in text


def test_same_input_gives_identical_files(tmp_path: Path) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    _write(first)
    _write(second)
    for path in sorted(first.iterdir()):
        assert path.read_bytes() == (second / path.name).read_bytes(), path.name


def test_thumbnail(tmp_path: Path) -> None:
    image = np.random.default_rng(0).normal(100, 5, (600, 400))
    save_thumbnail(image, "5: high_ellipticity", tmp_path / "thumb.png")
    assert (tmp_path / "thumb.png").read_bytes().startswith(b"\x89PNG")


def _field_rows() -> list[FieldRow]:
    rows = []
    for i in range(6):
        night = "2025-07-19" if i < 3 else "2025-07-28"
        rows.append(
            FieldRow(
                product_id=100 + i,
                night=night,
                filter="Sloan_i",
                passed=True,
                n_stars=60 + i,
                coherent_e=0.05 + 0.01 * i,
                angle_deg=40.0 + i,
                coherence=0.8,
                radial=0.0,
                fwhm_gradient=0.02,
                gradient_low=0.0,
                gradient_high=0.04,
                fwhm_inner_arcsec=1.0,
                fwhm_outer_arcsec=1.02,
                hours_into_night=12.5 + 0.1 * i,
                rotator_deg=-80.0 + i,
                parallactic_deg=10.0 + i,
                wind_speed_ms=5.0 + i,
                elevation_deg=50.0,
                exptime_s=100.0,
            )
        )
    return rows


def test_field_section_is_deterministic(tmp_path: Path) -> None:
    frames = _frames()
    stars = {
        r.product_id: [StarShape(10.0 * k, 5.0 * k, 4.0, 0.1, 0.5) for k in range(60)]
        for r in _field_rows()
    }
    texts = []
    for name in ("a", "b"):
        path = write_report(
            tmp_path / name,
            frames,
            [],
            _qc(frames),
            QCConfig(),
            "",
            "abc",
            "0.1.0",
            field=_field_rows(),
            field_stars=stars,
        )
        texts.append(path.read_text(encoding="utf-8"))
    assert texts[0] == texts[1]
    assert "## Forma de las estrellas en el campo" in texts[0]
    assert "| fijo en el detector" in texts[0]
    for figure in ("field_maps.png", "field_angles.png"):
        assert (tmp_path / "a" / figure).read_bytes() == (tmp_path / "b" / figure).read_bytes()
