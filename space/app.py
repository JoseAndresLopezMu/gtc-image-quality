"""Streamlit panel over the published results of gtc-image-quality.

It only reads the tables and figures that `scripts/build_space.py` copies into `data/`:
nothing is measured here. The measurements come from `gtc-iq measure`, `qc` and `report`.
"""

from datetime import timedelta
from pathlib import Path

import altair as alt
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
        "- **Masa de aire:** entre noches, pendientes de 0,74 (Sloan i, IC 95 % 0,60-0,88) y "
        "0,49 (Sloan z, 0,26-0,72), compatibles con el 0,6 de la teoría de la turbulencia. "
        "Dentro de una noche, la turbulencia cambia más que el efecto de la masa de aire.\n"
        "- **Longitud de onda:** se esperaba z/i = 0,955 y se mide 1,022 ± 0,018 con 28 "
        "parejas. Queda como pregunta abierta.\n"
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
            colour_by = field.radio(
                "Color",
                ["fwhm_arcsec", "ellipticity_fit"],
                horizontal=True,
                format_func=lambda c: "FWHM (″)" if c == "fwhm_arcsec" else "Elipticidad",
            )
            fmap = (
                alt.Chart(mine)
                .mark_circle(size=25)
                .encode(
                    x=alt.X("x:Q", title="x (px)"),
                    y=alt.Y("y:Q", title="y (px)"),
                    color=alt.Color(f"{colour_by}:Q", scale=alt.Scale(scheme="viridis")),
                    tooltip=["x", "y", "fwhm_arcsec", "ellipticity_fit"],
                )
                .properties(height=420, title=f"Mapa en el campo: {len(mine)} estrellas")
            )
            field.altair_chart(fmap, width="stretch")
            cx, cy = mine["x"].median(), mine["y"].median()
            r = ((mine["x"] - cx) ** 2 + (mine["y"] - cy) ** 2) ** 0.5
            inner = mine.loc[r <= r.quantile(1 / 3), "fwhm_arcsec"].median()
            outer = mine.loc[r >= r.quantile(2 / 3), "fwhm_arcsec"].median()
            field.caption(
                f"FWHM mediana en el tercio central: {inner:.2f}″; en el tercio exterior: "
                f"{outer:.2f}″. Un problema de guiado deforma todas las estrellas igual; uno "
                "óptico cambia con la posición. Es una exploración, no un diagnóstico."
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
**Datos.** Fotogramas crudos de OSIRIS+ en Sloan i y z de cuatro noches de 2025, del Archivo
Científico del GTC (CAB, INTA-CSIC). Un manifiesto con la URL y el SHA-256 de cada producto
permite descargar exactamente los mismos datos.

**Medida.** Resta del overscan y recorte con las claves de la cabecera, detección de estrellas
aisladas y no saturadas, ajuste de un perfil de Moffat a cada una y mediana por fotograma.

**Validación.** Primero con estrellas sintéticas de FWHM y elipticidad conocidas, con un criterio
de aceptación fijado de antemano. Después, contra los productos reducidos del propio GTC.

**Control de calidad.** Reglas configurables y explicables (pocas estrellas, elipticidad alta,
FWHM anómala, fondo alto, saturación), no un modelo opaco.

**Limitaciones.** Sin flat: válido para FWHM y elipticidad, pero el fondo solo se compara dentro
de una noche y filtro. Cuatro noches no bastan para separar causas.

Especificación, bitácora con cada decisión y error, y 86 tests en [GitHub]({REPO}).
"""
    )
