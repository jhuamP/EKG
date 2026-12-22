# ECG Medición Pro · Auditoría del motor 2
13 de diciembre de 2026 · Investigación. Requiere validación profesional.

**Resultado de aceptación parcial.** El error de inicio de T, la pérdida de complejos y la falta de anotaciones clínicas en las imágenes impiden dar por corregidos todos los límites. Conviene revisar las marcas sobre el papel antes de interpretar las cifras.

## Señal digital independiente

Se usó [QT Database 1.0.0 de PhysioNet](https://physionet.org/content/qtdb/1.0.0/) de Laguna, Mark, Goldberg y Moody, canal 0 a 250 Hz. El lector verifica la primera muestra y la suma de control de cada señal WFDB 212. Las referencias proceden de la segunda pasada manual q1c. El desarrollo se limitó a sel100, sel102, sel103, sel104 y sel114. Los otros 100 registros se reservaron por registro, sin consultar Excel. La dificultad de ambos conjuntos difiere. Las anotaciones pueden reflejar ambos canales.

Se localizaron complejos en bloques de señal con 3 s de contexto, sin indicar al detector dónde poner los picos. Se emparejó una sola vez cada referencia con la detección más próxima dentro de 100 ms. Se emparejaron 2.998 de 3.351 complejos anotados (89,5 %). La columna de concordancia incluye como fallos los puntos ausentes y usa ±40 ms como criterio exploratorio, sin pretensión clínica. No representa especificidad ni valor predictivo, pues la anotación de ciclos es selectiva.

|Punto|Disponibles / anotados|Error absoluto medio (ms)|Dentro de ±40 ms / anotados|
|---|---:|---:|---:|
|P inicio|2393 / 3067|20,01|68,0 %|
|P pico|2393 / 3067|11,86|73,9 %|
|P fin|2393 / 3067|19,20|69,9 %|
|QRS inicio|2998 / 3351|10,58|88,2 %|
|Referencia ventricular|2998 / 3351|7,61|89,4 %|
|QRS fin|2998 / 3351|13,28|85,5 %|
|T inicio|1015 / 1395|47,07|46,7 %|
|T pico|2482 / 3270|20,50|67,3 %|
|T fin|2482 / 3270|27,97|61,7 %|

|Intervalo|Disponibles|Error absoluto medio (ms)|Sesgo motor − referencia (ms)|
|---|---:|---:|---:|
|P|78,0 %|26,63|−4,30|
|PR|78,0 %|21,41|−3,18|
|QRS|89,5 %|15,71|−0,69|
|T|72,8 %|53,13|−30,98|
|QT|75,9 %|30,10|−4,89|

Los errores se calculan solo en pares disponibles. Para amplitud se comparó el pico anotado menos el valor al inicio anotado de P o al final anotado de T con el pico y la referencia estable del motor. Las diferencias medias absolutas fueron 0,035 mV en P (2055/2721) y 0,078 mV en T (2171/2905). Son aproximaciones de señal, sin una referencia experta de amplitud isoeléctrica. Se excluyeron de amplitud diez registros sin ganancia. El muestreo digital se representó a escala equivalente de 10 muestras/mm y 25 mm/s para reproducir 250 Hz, sin atribuir esos ajustes a un papel real.

En QT13/test-motor, pares.csv incluye cada error y su causa de ausencia. P_s se expresa en ms solo para comparar intervalos. metricas.json contiene por campo [total, disponibles, error absoluto medio, aciertos a 40 ms en puntos, sesgo]. Los PNG trazan en verde las referencias y en naranja las detecciones. i, p y f significan inicio, pico y final.

## Comparación de desarrollo

Se ejecutaron los núcleos de [NeuroKit2](https://pypi.org/project/neurokit2/) 0.3.0 con las mismas referencias ventriculares detectadas, sin usar los puntos expertos como entrada. Por limitaciones de dependencias se cargaron las funciones científicas del paquete de forma aislada, sin módulos de gráficos y sin el envoltorio de alto nivel. CWT utilizó PyWavelets. Se omitieron cinco bloques con menos de cuatro referencias en cada alternativa. Comparación exploratoria, sin equivalencia garantizada con las configuraciones de otras publicaciones.

|Método|Error de pico P (ms)|Error QRS (ms)|Error fin T (ms)|Error QT (ms) y pares|
|---|---:|---:|---:|---:|
|Motor 2|16,34|35,89|49,08|56,74 en 178|
|DWT|14,98|38,99|116,38|106,86 en 175|
|CWT|258,16|51,36|116,06|135,57 en 92|
|Prominencia|51,72|77,80|155,11|166,65 en 184|

Las ventanas breves, complejos negativos y la asociación de P/T entre latidos limitan la comparación. No se eligió un sustituto automático. La [evaluación de digitalización de PhysioNet 2024](https://physionet.org/content/challenge-2024/1.0.0/) es una referencia para una comparación futura con señales e imágenes emparejadas. No se ejecutó un segundo digitalizador de imágenes.

## Imágenes reales

Se procesaron por separado los 45 originales locales. Solo se guardan en este informe códigos internos por orden de carpeta, coordenadas y recortes de señal sin nombres. El lote original sigue siendo material privado. No se usó ningún resultado histórico para ajustar las cifras.

- 45/45 con ambas escalas propuestas, 43/45 con ambos parámetros OCR. Faltó la ganancia en ECG-16 y la velocidad en ECG-38. Reconocer un valor no verifica su exactitud.
- 44/45 con las doce regiones propuestas. Se localizaron 584 de 585 regiones posibles contando la tira de ritmo. Hubo ciclos en 471. El archivo sin_ciclo.csv detalla las 114 posiciones restantes, incluidas 112 sin complejo delimitable, una región ausente y un conflicto de etiqueta.
- 1089 ciclos seleccionados. De 15.246 campos posibles en esos ciclos hubo 11.198 disponibles (73,45 %) y 4048 vacíos, contando también derivados y Bazett adicional. Las regiones sin ciclo quedan fuera de ese denominador. Las causas se solapan entre resultados derivados. 527 RR carecían de una segunda referencia y 226 campos ST no tenían muestra válida antes de T.
- Se obtuvo la duración P en 813 ciclos, P amplitud 808, PR 813, QRS 1077, ST vertical 947, ST horizontal 964, T altura 916, T duración 908, T amplitud 900, QT 908, RR 555, FC 555, QTcF 517 y Bazett 517.
- En las tres tiras II de ECG-02, 10 y 31 se leyeron visualmente 46 coordenadas antes de superponer la trayectoria. Error vertical absoluto medio de 0,87 px, máximo 20,5 px en un flanco de ECG-10 a x=590. Se emparejaron 3 de 5 extremos ventriculares dentro de 15 px, con errores horizontales de 1, 0 y 1 px. Los dos restantes de ECG-31 no quedaron delimitados. Es una comprobación visual pequeña, sin anotador clínico ni patrón de referencia para las doce derivaciones.
- Los PNG control y motor muestran los recortes con ejes locales en píxeles originales, ampliados para inspección. Orígenes (382,228), (467,216) y (378,205) respectivamente. Los CSV contienen coordenadas globales. El archivo mediciones.csv incluye los resultados por ciclo. puntos.csv registra los métodos y rechazos.csv identifica cada celda vacía.

## Pruebas y reproducción

Se aprobaron 24 pruebas de Python, incluidas las de la tira real, correcciones, recalibración, huecos, independencia de ejes, estructura de Excel e historial HTTP. Chrome cargó las tres capas con HTTP 200. En una imagen sintética la modificación de dos píxeles cambió QRS de 135,97 a 119,97 ms con conservación de la propuesta inicial. Se probaron los siete interruptores y el ancho móvil de 390 px sin desbordamiento horizontal de página.

Desde el directorio del proyecto, usar Python con las dependencias del proyecto y ejecutar pytest. Para repetir la evaluación digital usar `python -m tests.validate_qt ruta_al_zip directorio_salida test` o la opción dev. Para los comparadores, instalar NeuroKit2 0.3.0 y PyWavelets en un entorno de evaluación y añadir dwt, cwt o prominence tras dev.

Las regiones se proponen para la distribución 3×4 con tira opcional. Persisten riesgos en manuscritos unidos físicamente a la curva, cuadrícula deformada, escasa resolución, señal discontinua y ondas de baja prominencia. ST horizontal indica la separación desde J a la muestra elegida. No se conoce todavía el protocolo histórico de ST. Cada base y cada etiqueta deben verificarse antes del uso científico. No hay validación clínica.
