# Revisión de onda T · 13 de diciembre de 2026

**Estado parcial.** Conviene revisar el inicio de T en cada ciclo. La coincidencia de dos escalas es evidencia interna de estabilidad, no una validación clínica.

El motor conserva los píxeles del original, busca la T después de QRS y compara una trayectoria filtrada a escala fina con una suavizada en el segmento posterior a QRS. Compara los picos, preserva lóbulos secundarios y descarta candidatos incompatibles sin una segunda fase. Un segmento interrumpido no se interpola. El visor detalla las diferencias en píxeles y las causas de ausencia. Cuando ambas búsquedas son posibles se combinan flancos de la misma onda. Con una sola escala queda una advertencia.

## Regresión sobre señales anotadas

Se usó el canal 0 de [PhysioNet QT Database](https://physionet.org/content/qtdb/1.0.0/) y la segunda pasada manual q1c. De los 100 registros de comparación previos se destinó 1 de cada 5, en orden de nombre, al desarrollo de T. Se reservaron los otros 80 antes de seleccionar la variante. Es una regresión sobre una base previamente utilizada. No es una nueva validación clínica externa. Se emparejaron 2428 de 2687 referencias ventriculares a ±100 ms. Las anotaciones son selectivas. Los errores son absolutos medios en milisegundos entre pares disponibles. Las cifras previas corresponden a la versión anterior del motor 2, no al código original de D.

|Medida|Antes|Ahora|Disponibles antes → ahora|Anotados|
|---|---:|---:|---:|---:|
|Inicio T|51,26|51,87|775 → 784|1082|
|Pico T|19,88|19,15|1974 → 2013|2606|
|Fin T|28,49|27,62|1974 → 2013|2606|
|Duración T|58,27|57,35|775 → 784|1082|
|QT|30,90|29,99|1974 → 2013|2606|

Dentro de ±40 ms hubo 474/1082 inicios, 1815/2606 picos y 1635/2606 finales de T. En los 758 ciclos con inicio medible por ambas versiones, el error del inicio pasó de 50,44 a 50,89 ms y el de la duración de 56,71 a 57,01 ms. En 1943 casos comunes el error del pico pasó de 18,39 a 18,32 ms y el del final de 27,03 a 26,94 ms. El cambio más claro es la mayor disponibilidad, no una mejora uniforme de precisión.

## Pruebas en imágenes

Se volvió a delinear cada una de las 45 imágenes locales usando sus trayectorias guardadas, sin leer el Excel como referencia. Se comprobó la pertenencia a la trayectoria de 15.636 puntos en 1089 ciclos. Se obtuvieron 927 duraciones de T y QT, 935 alturas en mm, 919 amplitudes en mV y 520 QTcF. Faltó duración de T en 162 ciclos. En 103 hubo interrupción o retorno sin verificar, en 42 faltaron extremos o flancos, en 9 hubo picos contradictorios y en otros 8 solo faltó velocidad. Se recalcularon además desde la imagen tres estudios con los ajustes previos, sin repetir OCR. Los códigos 02, 10 y 31 dieron 27, 26 y 23 duraciones de T respectivamente. No hay puntos de referencia de especialistas para esos originales.

Pasaron 30 pruebas de software, incluidas ondas positivas y negativas, dos escalas de muestreo, pérdida de tinta, corrección de T con recálculo de QT y QTc conservando RR, Excel, HTTP, versiones y calibración. Para repetir la regresión desde la raíz, ejecutar `python -m tests.validate_qt ruta_al_zip directorio_salida ttest`. El grupo de desarrollo utiliza tdev.

La auditoría previa describe la versión anterior. Para los estudios ya guardados, usar Ajustes de este estudio → Aplicar y recalcular. Se conserva la versión previa en el historial. No usar para decisiones clínicas.
