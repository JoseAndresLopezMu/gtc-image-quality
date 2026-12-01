"""Streamlit panel over the published results of gtc-image-quality.

It only reads the tables and figures that `scripts/build_space.py` copies into `data/`:
nothing is measured here. The measurements come from `gtc-iq measure`, `qc` and `report`.
"""

from datetime import timedelta
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "data"
REPO = "https://github.com/JoseAndresLopezMu/gtc-image-quality"

st.set_page_config(page_title="Calidad de imagen de OSIRIS+ (GTC)", layout="wide")


@st.cache_data
def load_frames() -> pd.DataFrame:
    frames = pd.read_csv(DATA / "frames.csv", parse_dates=["date_obs"])
    qc = pd.read_csv(DATA / "qc.csv", keep_default_na=False)
    frames = frames.merge(qc, on="product_id", how="left")
    frames["passed"] = frames["passed"].astype(str) == "True"
    # A night starts at noon, so frames after midnight belong to the evening before.
    since_noon = frames["date_obs"] - timedelta(hours=12)
    frames["night"] = since_noon.dt.date.astype(str)
    # Hour UT counted from the evening, so 25 is 01:00 of the next day and nights overlap.
    frames["night_hour"] = 12 + (since_noon - since_noon.dt.normalize()).dt.total_seconds() / 3600
    frames["filter"] = frames["filter"].fillna("—")
    return frames


@st.cache_data
def load_stars() -> pd.DataFrame:
    return pd.read_csv(DATA / "stars.csv.gz")


@st.cache_data
def load_field() -> pd.DataFrame:
    path = DATA / "field.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["product_id"])


frames = load_frames()
# "ok" frames with no usable star have no FWHM: they count as not measured, as in the report.
measured = frames[(frames["status"] == "ok") & frames["fwhm_arcsec"].notna()]

st.title("Calidad de imagen de OSIRIS+ en el GTC")
st.markdown(
    "FWHM, elipticidad y control de calidad de **fotogramas crudos reales** de OSIRIS+ "
    "del archivo público del Gran Telescopio Canarias. "
    f"Código, especificación y bitácora en [GitHub]({REPO})."
)

tab_summary, tab_analysis, tab_explore, tab_qc, tab_method = st.tabs(
    ["Resumen", "Análisis", "Explorar fotogramas", "Control de calidad", "Método"]
)

with tab_summary:
    cols = st.columns(4)
    cols[0].metric("Fotogramas", len(frames))
    cols[1].metric("Medidos", len(measured))
    cols[2].metric("Marcados por QC", int((~frames["passed"]).sum()))
    cols[3].metric("Noches", frames["night"].nunique())
    table = (
        measured.groupby(["filter", "night"])
        .agg(
            fotogramas=("product_id", "size"),
            masa_aire_min=("airmass", "min"),
            masa_aire_max=("airmass", "max"),
            fwhm_mediana_arcsec=("fwhm_arcsec", "median"),
            elipticidad_mediana=("ellipticity", "median"),
        )
        .round(2)
        .reset_index()
        .rename(columns={"filter": "filtro", "night": "noche"})
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.markdown(
        "- **Validación:** con estrellas sintéticas de respuesta conocida, error máximo del "
        "1,7 % en FWHM y de 0,011 en elipticidad. Con datos reales, diferencias del −0,3 % y "
        "+0,1 % en FWHM frente a los productos reducidos del propio GTC (DRAGO).\n"
        "- **Masa de aire:** entre noches, pendientes de 0,77 (Sloan i, IC 95 % 0,49-1,04) y "
        "0,68 (Sloan z, 0,37-0,99), compatibles con el 0,6 de la teoría de la turbulencia. "
        "Dentro de una noche, la turbulencia cambia más que el efecto de la masa de aire.\n"
        "- **Longitud de onda:** la teoría predice FWHM ∝ λ^−0,2. Solo con i y z no se veía "
        "(efecto esperado del 4,5 %). Con parejas de filtros g, r, i y z tomadas con menos de "
        "10 minutos de diferencia, **el efecto aparece**: exponente de −0,31 (IC 95 % de −0,37 a "
        "−0,18) con 48 parejas, y −0,31 entre g y z. Más pronunciado en las dos noches con más "
        "parejas (−0,38 y −0,37).\n"
        "- Se habla de FWHM medida en la imagen, no de seeing: incluye turbulencia, "
        "telescopio, enfoque y guiado."
    )

with tab_analysis:
    st.caption("Figuras del informe generado con `gtc-iq report` (mismo resultado byte a byte).")
    figures = [
        ("fwhm_airmass.png", "FWHM frente a masa de aire, con el ajuste por filtro"),
        ("fwhm_time.png", "FWHM y masa de aire a lo largo de cada noche"),
        ("fwhm_conditions.png", "FWHM corregida al cénit frente a las condiciones de la cabecera"),
        ("ellipticity.png", "Distribución de la elipticidad"),
    ]
    for name, caption in figures:
        st.image(str(DATA / name), caption=caption)
    if (DATA / "field_maps.png").exists():
        st.subheader("Forma de las estrellas en el campo")
        st.markdown(
            "Un fallo de guiado o de seguimiento, o el viento, estira todas las estrellas en la "
            "misma dirección; las aberraciones ópticas de campo dan un patrón radial o "
            "tangencial que crece hacia el borde. En los 147 fotogramas con al menos 50 "
            "estrellas, el estiramiento es **común a todo el campo** (coherencia de 0,59 a 0,97 "
            "por noche y filtro), **sin patrón radial** (−0,05 a 0,13) y con la FWHM casi igual "
            "en el centro y en el borde. La dirección es estable dentro de cada noche y la misma "
            "en todos los filtros de esa noche, pero cambia de una noche a otra, y ningún marco "
            "(detector, rotador o elevación) la deja fija en todas. La elipticidad común crece "
            "con la elevación (ρ = 0,50). Es **compatible con el seguimiento o el guiado de cada "
            "noche**, no con una aberración fija. Es una hipótesis, no un diagnóstico."
        )
        st.image(
            str(DATA / "field_maps.png"), caption="Vectores de elipticidad: un fotograma por noche"
        )
        st.image(
            str(DATA / "field_angles.png"),
            caption="Dirección del estiramiento común a lo largo de cada noche",
        )

with tab_explore:
    left, right = st.columns([1, 3])
    nights = sorted(measured["night"].unique())
    filters = sorted(measured["filter"].unique())
    chosen_nights = left.multiselect("Noche", nights, default=nights)
    chosen_filters = left.multiselect("Filtro", filters, default=filters)
    only_flagged = left.checkbox("Solo marcados por QC")
    view = measured[measured["night"].isin(chosen_nights) & measured["filter"].isin(chosen_filters)]
    if only_flagged:
        view = view[~view["passed"]]
    view = view.assign(estado=view["passed"].map({True: "válido", False: "marcado"}))

    chart = (
        alt.Chart(view)
        .mark_point(size=60, filled=True)
        .encode(
            x=alt.X(
                "night_hour:Q",
                title="Hora UT de la noche (24 = medianoche)",
                scale=alt.Scale(zero=False),
            ),
            y=alt.Y("fwhm_arcsec:Q", title="FWHM (″)", scale=alt.Scale(zero=False)),
            color=alt.Color("night:N", title="Noche"),
            shape=alt.Shape("filter:N", title="Filtro"),
            opacity=alt.condition("datum.estado == 'válido'", alt.value(0.9), alt.value(0.35)),
            tooltip=[
                "product_id",
                "night",
                "filter",
                "airmass",
                "fwhm_arcsec",
                "ellipticity",
                "flags",
            ],
        )
        .properties(height=320)
        .interactive()
    )
    right.altair_chart(chart, width="stretch")
    right.caption(
        f"{len(view)} fotogramas. Los marcados por QC salen más claros. "
        "Pasa el ratón por un punto para ver su identificador."
    )

    if not view.empty:
        # The frame with most stars first, so the field map has something to show.
        ordered = view.sort_values("n_used", ascending=False)["product_id"].tolist()
        product = st.selectbox(
            "Fotograma (ordenados por número de estrellas)",
            ordered,
            format_func=lambda p: (
                f"{p} · {view.loc[view.product_id == p, 'filter'].iloc[0]} · "
                f"FWHM {view.loc[view.product_id == p, 'fwhm_arcsec'].iloc[0]:.2f}″"
            ),
        )
        row = view[view["product_id"] == product].iloc[0]
        info, field = st.columns([1, 2])
        info.markdown(
            f"**{product}** · {row['filter']} · {row['exptime_s']:.0f} s · "
            f"masa de aire {row['airmass']:.2f}\n\n"
            f"- FWHM: {row['fwhm_arcsec']:.2f}″ ({row['fwhm_px']:.2f} px)\n"
            f"- Elipticidad: {row['ellipticity']:.3f}\n"
            f"- Estrellas usadas: {row['n_used']:.0f}\n"
            f"- Viento: {row['wind_speed_ms']:.1f} m/s · humedad {row['humidity_pct']:.0f} %\n"
            f"- Control de calidad: {'válido' if row['passed'] else row['reasons']}"
        )
        thumb = DATA / f"thumb_{product}.png"
        if thumb.exists():
            info.image(str(thumb))

        stars = load_stars()
        mine = stars[stars["product_id"] == product].copy()
        if len(mine) >= 10:
            mine["fwhm_arcsec"] = mine["fwhm_px"] * row["pixel_scale_arcsec"]
            labels = {
                "vectors": "Vectores de elipticidad",
                "fwhm_arcsec": "Color: FWHM (″)",
                "ellipticity_fit": "Color: elipticidad",
            }
            view_as = field.radio("Mapa", list(labels), horizontal=True, format_func=labels.get)
            # Same pixels per unit on both axes, or the stretch angle would look wrong.
            size_x, size_y = float(mine["x"].max()) + 40, float(mine["y"].max()) + 40
            chart_w = 520
            chart_h = round(chart_w * size_y / size_x)
            axes = {
                "x": alt.X("x:Q", title="x (px)", scale=alt.Scale(domain=[0, size_x], nice=False)),
                "y": alt.Y("y:Q", title="y (px)", scale=alt.Scale(domain=[0, size_y], nice=False)),
            }
            title = f"Mapa en el campo: {len(mine)} estrellas"
            if view_as == "vectors":
                length = 800  # pixels per unit of ellipticity
                dx = mine["ellipticity_fit"] * length * np.cos(mine["theta_rad"]) / 2
                dy = mine["ellipticity_fit"] * length * np.sin(mine["theta_rad"]) / 2
                segments = mine.assign(x=mine["x"] - dx, y=mine["y"] - dy)
                segments = segments.assign(x2=mine["x"] + dx, y2=mine["y"] + dy)
                fmap = (
                    alt.Chart(segments)
                    .mark_rule(strokeWidth=1.2)
                    .encode(**axes, x2="x2:Q", y2="y2:Q", tooltip=["ellipticity_fit"])
                    .properties(
                        width=chart_w, height=chart_h, title=title + " (e = 0,1 mide 80 px)"
                    )
                )
            else:
                fmap = (
                    alt.Chart(mine)
                    .mark_circle(size=25)
                    .encode(
                        **axes,
                        color=alt.Color(f"{view_as}:Q", scale=alt.Scale(scheme="viridis")),
                        tooltip=["x", "y", "fwhm_arcsec", "ellipticity_fit"],
                    )
                    .properties(width=chart_w, height=chart_h, title=title)
                )
            field.altair_chart(fmap, width="content")
            metrics = load_field()
            metrics = metrics[metrics["product_id"] == product]
            if not metrics.empty:
                m = metrics.iloc[0]
                field.caption(
                    f"Elipticidad común {m['coherent_e']:.3f} a {m['angle_deg']:.0f}° · "
                    f"coherencia {m['coherence']:.2f} (0 al azar, 1 todas iguales) · "
                    f"alineación radial {m['radial']:+.2f} · FWHM en el centro "
                    f"{m['fwhm_inner_arcsec']:.2f}″ y en el borde {m['fwhm_outer_arcsec']:.2f}″."
                )
            else:
                field.caption(
                    "Menos de 50 estrellas: sin medidas del campo (SPEC 12, decisión 13)."
                )
        else:
            field.info("Este fotograma tiene muy pocas estrellas para dibujar el mapa.")

with tab_qc:
    flagged = frames[~frames["passed"]].sort_values(["night", "product_id"])
    st.markdown(
        f"**{len(flagged)} fotogramas marcados.** Cada marca cita el valor medido y el umbral; "
        "las reglas comparan cada fotograma con el resto de su noche y su filtro. Todos se "
        "revisaron a mano."
    )
    st.dataframe(
        flagged[["product_id", "night", "filter", "flags", "reasons"]].rename(
            columns={"night": "noche", "filter": "filtro", "flags": "reglas", "reasons": "motivo"}
        ),
        hide_index=True,
        width="stretch",
    )
    with_thumbs = [p for p in flagged["product_id"] if (DATA / f"thumb_{p}.png").exists()]
    grid = st.columns(3)
    for i, product in enumerate(with_thumbs):
        flags = flagged.loc[flagged["product_id"] == product, "flags"].iloc[0]
        grid[i % 3].image(str(DATA / f"thumb_{product}.png"), caption=f"{product}: {flags}")

with tab_method:
    st.markdown(
        f"""
**Datos.** 239 fotogramas crudos de OSIRIS+ en Sloan g, r, i y z de siete noches de 2025,
del Archivo
Científico del GTC (CAB, INTA-CSIC). Un manifiesto con la URL y el SHA-256 de cada producto
permite descargar exactamente los mismos datos.

**Medida.** Resta del overscan y recorte con las claves de la cabecera, detección de estrellas
aisladas y no saturadas, ajuste de un perfil de Moffat a cada una y mediana por fotograma.

**Validación.** Primero con estrellas sintéticas de FWHM y elipticidad conocidas, con un criterio
de aceptación fijado de antemano. Después, contra los productos reducidos del propio GTC.

**Control de calidad.** Reglas configurables y explicables (pocas estrellas, elipticidad alta,
FWHM anómala, fondo alto, saturación), no un modelo opaco.

**Limitaciones.** Sin flat: válido para FWHM y elipticidad, pero el fondo solo se compara dentro
de una noche y filtro. Siete noches no bastan para separar causas.

Especificación, bitácora con cada decisión y error, y 101 tests en [GitHub]({REPO}).
"""
    )
