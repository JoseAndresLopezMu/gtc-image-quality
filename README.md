# gtc-image-quality

Herramienta de línea de comandos que mide la calidad de imagen de OSIRIS+ en el Gran Telescopio Canarias (GTC) con datos reales de su archivo público. Para cada fotograma mide la FWHM, la elipticidad, el fondo del cielo y la saturación. Marca los fotogramas dudosos con un motivo explicable y relaciona la calidad medida con la masa de aire, el filtro y las condiciones que registra la cabecera.

**Panel interactivo con los resultados:** [huggingface.co/spaces/JoseAndresLopez/gtc-image-quality](https://huggingface.co/spaces/JoseAndresLopez/gtc-image-quality). Permite filtrar por noche y filtro, ver el mapa de FWHM y elipticidad de las estrellas de cada fotograma, y las miniaturas y los motivos de los fotogramas marcados.

La especificación está en [docs/SPEC.md](docs/SPEC.md) y el registro de cada paso, con los errores y las decisiones, en [docs/bitacora.md](docs/bitacora.md).

## Resultados

Se midieron 239 fotogramas crudos de OSIRIS+ en Sloan g, r, i y z de siete noches de 2025, con masa de aire de 1,04 a 2,03. Se habla siempre de FWHM medida en la imagen, no de seeing: incluye la turbulencia, el telescopio, el enfoque y el guiado.

- **Medidas validadas.** Con estrellas sintéticas de FWHM y elipticidad conocidas, el error es como mucho del 1,7 % en FWHM y de 0,011 en elipticidad. Con datos reales coinciden con los productos reducidos del propio GTC (DRAGO): diferencias del −0,3 % y +0,1 % en FWHM en los dos fotogramas comparados.
- **Control de calidad.** 45 fotogramas marcados, cada uno con su motivo. Los 25 de las cuatro primeras noches se revisaron a mano uno a uno; de los 20 nuevos se revisaron los motivos y una muestra de miniaturas. Entre ellos hay:
  - 10 sin filtro en la cabecera;
  - 9 con muy pocas estrellas útiles (un campo pobre, con una galaxia a alta latitud galáctica);
  - un salto del telescopio durante la exposición (todas las estrellas dobles);
  - estrellas hinchadas y una caída de transparencia con la traza de un satélite;
  - fondos altos con la Luna llena a 18° del objeto y con el Sol llegando al crepúsculo.
- **Masa de aire.** Entre noches, la FWHM crece con la masa de aire con pendientes de 0,77 (Sloan i, intervalo del 95 % de 0,49 a 1,04) y 0,68 (Sloan z, de 0,37 a 0,99), compatibles con el 0,6 de la teoría de la turbulencia. Dentro de una misma noche la turbulencia cambia más que la masa de aire, y la pendiente no se puede medir. En g y r la masa de aire apenas varía y el ajuste no tiene sentido.
- **Longitud de onda.** La teoría de Kolmogorov predice FWHM ∝ λ^−0,2. Solo con i y z (un 4,5 % de efecto esperado) no se veía: el cociente z/i salía 1,022 ± 0,017. Al añadir tres bloques con g, r, i y z la misma noche, y comparando parejas de filtros tomadas con menos de 10 minutos de diferencia, **el efecto aparece**:
  - exponente de −0,31 (IC 95 % de −0,37 a −0,18) con 48 parejas;
  - entre g y z, con el doble de longitud de onda, −0,31 (de −0,43 a −0,15).

  En las dos noches con más parejas sale más pronunciado (−0,38 y −0,37), lo que sería compatible con una escala externa de la turbulencia finita, que reduce más la FWHM en el rojo. Con pocas noches queda como hipótesis.
- **Condiciones.** Correlaciones exploratorias de la FWHM con el viento, la elevación, el foco y la humedad, y de cada variable con la hora. Con pocas noches no permiten hablar de causas, pero muestran cómo se haría con el histórico del telescopio.
- **Forma en el campo.** En los 147 fotogramas con al menos 50 estrellas:
  - las estrellas están estiradas en la misma dirección en todo el campo (coherencia de 0,59 a 0,97 por noche y filtro);
  - no hay patrón radial (de −0,05 a 0,13), y la FWHM cambia muy poco del centro al borde (entre −3,4 % y +4,0 % por cada 1000 px);
  - la dirección es estable dentro de cada noche y la misma en todos los filtros de la misma noche, pero cambia de una noche a otra. Ningún marco (detector, rotador o elevación) la deja fija en todas las noches: con tres noches encajaba mejor el detector y con cinco, el marco del telescopio con el signo contrario;
  - la elipticidad común crece con la elevación (ρ = 0,50 mezclando noches).

  Es compatible con el seguimiento o el guiado de cada noche, quizá más difícil cerca del cénit, y no con una aberración óptica fija. Es una hipótesis, no un diagnóstico.

![FWHM frente a masa de aire](docs/img/fwhm_airmass.png)

![FWHM y masa de aire a lo largo de cada noche](docs/img/fwhm_time.png)

![Vectores de elipticidad en el campo: un fotograma por noche](docs/img/field_maps.png)

## Uso

Requiere Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run gtc-iq fetch   --manifest data/manifest.csv --data data/raw      # unos 1,5 GB; comprueba los SHA-256
uv run gtc-iq measure --manifest data/manifest.csv --data data/raw --out results/frames.csv \
                      --stars results/stars.csv --jobs 8
uv run gtc-iq qc      --frames results/frames.csv --config config.yaml --out results/qc.csv
uv run gtc-iq field   --stars results/stars.csv --frames results/frames.csv --qc results/qc.csv \
                      --data data/raw --out results/field.csv
uv run gtc-iq report  --frames results/frames.csv --qc results/qc.csv --config config.yaml \
                      --manifest data/manifest.csv --data data/raw --out reports/ \
                      --field results/field.csv --stars results/stars.csv
```

El informe queda en `reports/report.md`. El panel se prepara con `uv run python space/build.py --out <carpeta>`: copia las tablas y las figuras (nunca los FITS) y genera un Space estático que ejecuta `space/app.py` en el navegador con stlite. Con el mismo manifiesto, el informe sale idéntico byte a byte. Para usar otros bloques del archivo, `gtc-iq manifest` construye el manifiesto a partir del CSV que exporta el formulario de búsqueda (sección 8 de la SPEC).

## Cómo lo construí

**Especificación antes que código.** Escribí primero la [especificación](docs/SPEC.md): el problema, qué medir y cómo validarlo, qué queda fuera y los riesgos. Antes de escribir una línea de medida leí cabeceras reales del archivo para no suponer claves. Cada desviación de la especificación se discute y queda registrada como decisión en su sección 12. Por ejemplo, medir sobre los crudos en lugar de sobre los productos reducidos, después de ver que estos solo se descargan en ZIP de 133 MB por fotograma.

**Pasos pequeños y revisados.** El trabajo se hizo en siete pasos: especificación; descarga y lectura de cabeceras; medidas con imágenes sintéticas; datos reales y control de calidad; análisis e informe; forma de las estrellas en el campo; y una segunda tanda de datos con cuatro filtros para resolver la pregunta de la longitud de onda. Cada paso termina con tests en verde, se revisa antes de subirlo y se anota en la [bitácora](docs/bitacora.md), incluidos los errores.

**Validar contra algo conocido.** Las medidas se validaron en dos niveles. Con estrellas sintéticas de respuesta conocida, con un criterio de aceptación fijado de antemano. Con datos reales, contra los productos reducidos del propio observatorio. Con eso aparecieron errores que no se habrían visto mirando solo los números: el ajuste partía de la estrella vecina más brillante en el 42 % de los recortes, la elipticidad por momentos que pedía la especificación no cumplía el criterio, y el ruido del fondo no se debía al viñeteo, como supuse al principio, sino a estrellas débiles no resueltas del plano galáctico. Los errores de código se reprodujeron primero con un test y después se corrigieron.

**Reglas explicables.** El control de calidad son reglas configurables, no un modelo opaco. Cada marca cita el valor medido y el umbral, y las reglas comparan cada fotograma con el resto de su noche y su filtro. Los umbrales se ajustaron al ver los datos reales y la decisión quedó documentada. Por ejemplo, la regla de saturación marcaba un filtro entero por una propiedad del campo, no por un fallo de los fotogramas.

**Honestidad con los resultados.** Los resultados que no salen como dice la teoría (la pendiente dentro de cada noche, el cociente entre filtros) se muestran con su intervalo y se dejan como preguntas abiertas, sin forzar una explicación.

**Ingeniería.** Python 3.12 con uv, astropy y photutils, typer, pydantic y matplotlib. Tipado estricto con mypy, ruff y 101 tests sin red ni ficheros reales, todo en CI. Los FITS no se versionan: un manifiesto con la URL y el SHA-256 de cada producto permite reproducir exactamente los mismos datos.

## Limitaciones

- Sin flat: válido para FWHM y elipticidad, pero el nivel del fondo solo se compara dentro de una noche y filtro (SPEC 3).
- Siete noches no bastan para separar causas. Con el histórico del archivo se podría repetir el análisis a gran escala.
- Dos estrellas a menos de unas 1,5 FWHM se detectan como una sola. Lo mitiga usar la mediana de muchas estrellas.

## Datos

Datos públicos del Archivo Científico del GTC, en el Centro de Astrobiología (CAB, INTA-CSIC): https://gtc.sdc.cab.inta-csic.es/gtc/. Los programas y bloques usados están en `data/manifest.csv`.
