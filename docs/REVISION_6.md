# Continuación · revisión de alertas y ciclos ausentes

16 de diciembre de 2026 · ECG Medición Pro, motor 5

## Estado

Se revisaron los registros guardados del motor 5 y se procesaron los 47 originales otra vez. Las 426 alertas anteriores al motor 5 siguen marcadas y asociadas al mismo ciclo y derivación. El motor 5 añadió diez alertas nuevas, para un total vigente de 436. Se confirma el resumen previo de 1.128 ciclos, 985 mediciones de T y QT, 573 RR, 553 QTcF y 143 ciclos sin T y QT. No se cambió ninguna fórmula ni se escribieron resultados en los estudios originales.

[Revisión gráfica de los 143 ciclos](Evidencia_revision_6/Sin_T_QT.html) abre un visor local con filtro por ECG y derivación. Presenta la franja original, la señal extraída, el final de QRS y las propuestas de segmentación disponibles. Las propuestas son referencias para examinar la imagen. No cuentan como puntos aceptados.

## Por qué siguen vacíos 143 ciclos

| Motivo guardado por el motor | Ciclos |
|---|---:|
| Segmento interrumpido o retorno de T no verificable | 110 |
| Extremos o flancos de T no verificables | 27 |
| Picos incompatibles entre las dos escalas | 6 |

Sesenta y siete incluyen una propuesta externa completa de T. Al revisar la evidencia, una propuesta automática por sí sola no prueba el flanco ni el regreso a la línea local. Un intento de usar esa propuesta, con controles de señal y retorno, empeoró el error medio en QTDB de desarrollo. En LUDB de desarrollo el error medio de final T bajó de 20,538 a 20,515 ms y la cobertura aumentó, aunque el ensayo empeoró en QTDB. Por seguridad de la medición, el cambio se descartó. El motor instalado conserva el criterio anterior y los resultados vacíos.

## Casos pedidos

- **ECG 05** tiene cuatro ciclos sin T y QT. En V1, el candidato visible coincide con una franja de tinta de baja calidad y las dos escalas discrepan. Los otros casos están junto al borde de la región. II y III terminan pocos píxeles después del QRS.
- **ECG 07** tiene tres. V1 y aVL quedan al final de la región. En III la señal es de baja amplitud y la propuesta no muestra flancos suficientes.
- **ECG 16** tiene cuatro. V2 acaba cerca del límite de imagen. V4, aVF y V3 tienen evidencia incompleta o un retorno que no se puede verificar.
- **ECG 35** tiene uno en V6. Hay traza después del QRS, pero no hay retorno ni propuesta completa que autorice marcar el final. En II, RR sigue vacío porque el complejo inicial está cortado y el siguiente pico es ambiguo.
- **ECG 46** tiene tres en aVR, aVL y aVF. El QRS queda a 25–30 píxeles del borde de la derivación. RR continúa vacío en derivaciones donde la polaridad o una deflexión intermedia impiden validar la pareja.

El [visor de ausencias](Evidencia_revision_6/Sin_T_QT.html) permite confirmar las coordenadas y decidir visualmente si la imagen original aporta más evidencia.

## Qué ocurrió con las 436 alertas

La comparación del motor 4 al 5 emparejó las 426 alertas anteriores por ECG, derivación y referencia ventricular. El final de T quedó igual en 401 y se desplazó entre 2 y 10 píxeles en 25. El motor 5 añadió diez alertas para puntos recuperados o propuestas discrepantes. La nueva auditoría de los 47 ECG reproduce las 436 alertas vigentes. Los motivos de inicio, pico y final se solapan. Son marcas de revisión, no 436 errores comprobados.

## Prueba de una propuesta de rescate

Se ensayó una condición que solo aceptaba propuestas de segmentación con una trayectoria continua y muestras tranquilas antes y después. En los 20 ECG de desarrollo de QTDB identificó seis finales adicionales. Los errores absolutos de esos puntos fueron 60, 156, 104, 100, 48 y 0 ms. En el mismo subconjunto el error medio subió para final T de 23,175 a 23,774 ms, duración T de 32,412 a 34,120 ms y QT de 28,243 a 28,787 ms. Descarté la propuesta y no la instalé en D. Estos datos demuestran por qué no conviene llenar los huecos solo para incrementar la disponibilidad.

La variante descartada pasó sus pruebas sintéticas, pero no cumplió el criterio de regresión científica. La copia experimental se retiró. El proyecto de D conserva el motor 5, que pasa las 49 pruebas del conjunto aceptado. Además, se repitió la auditoría individual de los 47 ECG y sus CSV coinciden con los resultados motor 5 archivados.

## Archivos

- [Visor de 143 ciclos sin T y QT](Evidencia_revision_6/Sin_T_QT.html)
- [Visor de alertas y cambios de T](Evidencia_revision_6/Revision.html)
- [Tabla de alertas anteriores](Evidencia_revision_6/alertas_426.csv)
- [Pérdidas detalladas por derivación](Evidencia_revision_6/perdidas.csv)
- [Resumen de las 47 imágenes](Evidencia_revision_6/comparacion47.csv)
- [Resultados por píxel del motor 5](Evidencia_revision_6/puntos.csv)
- [Mediciones y causas](Evidencia_revision_6/mediciones.csv)
- [Cambios registrados en los 47 estudios](Evidencia_revision_6/despues.csv)
- [Pruebas de señales anotadas](Evidencia_revision_6/comparacion_anotada.csv)
- [Respaldo íntegro de los resultados previos](respaldo_previo.zip)

La medición automática permanece experimental. Las regiones de imagen truncadas y las formas de baja amplitud necesitarán marcación humana verificable o una mejor imagen original. No se extrapolaron puntos al cruzar esos límites.
