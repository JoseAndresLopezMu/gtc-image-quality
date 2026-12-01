---
title: Calidad de imagen de OSIRIS+ (GTC)
colorFrom: indigo
colorTo: gray
sdk: static
app_file: index.html
pinned: false
short_description: FWHM, elipticidad y control de calidad de OSIRIS+ en el GTC
---

# Calidad de imagen de OSIRIS+ en el GTC

Panel con los resultados de [gtc-image-quality](https://github.com/JoseAndresLopezMu/gtc-image-quality): FWHM, elipticidad y control de calidad de 239 fotogramas crudos reales de OSIRIS+ en cuatro filtros del archivo público del Gran Telescopio Canarias, y su relación con la masa de aire, el filtro y las condiciones de la cabecera.

El panel es la aplicación de Streamlit del repositorio ejecutada en el navegador con [stlite](https://github.com/whitphx/stlite): no hay servidor, y la primera carga tarda unos segundos. Solo muestra resultados ya calculados. El código de medida, la especificación, la bitácora y los tests están en el repositorio de GitHub.

Datos: Archivo Científico del GTC, Centro de Astrobiología (CAB, INTA-CSIC), https://gtc.sdc.cab.inta-csic.es/gtc/
