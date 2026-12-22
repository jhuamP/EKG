# Protocolo geométrico y reglas provisionales

## Calibración

La escala kx/ky es px por mm. Se estima por periodicidad de cuadrícula menor y mayor en varias regiones y no se utiliza una constante por paciente. No se altera la imagen original; si la cuadrícula está inclinada o deformada, el operador debe verificar la escala y no utilizar medidas globales que no sean apropiadas. OCR local opcional identifica velocidad y ganancia, sin conservar texto extraído; valores indicados por el usuario prevalecen, incluso ante conflicto, que queda registrado. Sin velocidad o escala X no se calculan tiempos; sin ganancia quedan vacías las amplitudes P y T en mV.

La regla gráfica guarda eje, dos coordenadas en la imagen original y separación conocida (1, 5 o 10 mm). Cada eje tiene su propia fuente. Si falta la velocidad, se pueden localizar ondas por su distribución espacial y medir magnitudes verticales con sus escalas. J + 60 y J + 80 requieren calibración temporal.

## Fórmulas

- Distancia horizontal en mm = (x_final - x_inicio) / kx.
- Tiempo en segundos = distancia_mm / velocidad. En ms, multiplicar por 1000.
- Distancia vertical firmada en mm = (y_referencia - y_pico) / ky. En mV, dividir por ganancia.
- P: inicio a final, segundos; amplitud de P: referencia local a pico, mV.
- PR: inicio P a inicio QRS, ms. QRS: inicio a final, ms.
- ST: desnivel firmado en mm, con referencia PR local provisional y punto J/J+60/J+80 configurable. J+60 predeterminado provisional; si invade T, no se mide automáticamente.
- ST horizontal representa la distancia en mm desde J hasta la muestra elegida. El protocolo de duración del segmento ST sigue sin confirmar.
- T: duración en ms y amplitud firmada en mV, además de la altura histórica en mm. La referencia busca un tramo estable TP o PR. Si falta P, se etiqueta expresamente la alternativa pre-QRS provisional. El significado histórico de Onda T y Th se infiere de los encabezados; Th se registra en D2 como las alturas del candidato con mayor promedio positivo de T entre derivaciones sin alertas. No se afirma simultaneidad ni máximo global si hay derivaciones no evaluables. No confundir con duración T.
- QT: inicio QRS a final T, ms. RR: puntos ventriculares consecutivos equivalentes, ms. V distingue el extremo dominante negativo del pico R. R_siguiente conserva el nombre histórico de la referencia ventricular siguiente. Se omite el RR automático si la referencia consecutiva es ambigua.
- FC = 60/RR_s, que equivale a 1500/número de cuadrados pequeños a 25 mm/s.
- QTc principal de Fridericia = QT_ms / cbrt(RR_s). Se incluye Bazett = QT_ms / sqrt(RR_s) como valor adicional en Control. AI–AL conserva Bazett al exportar archivos anteriores y usa Fridericia en motor 2, con identificación del método por fila. No se calcula si QT o RR faltan o si QT >= RR.

La T positiva máxima del visor y de la hoja Control es el mayor valor individual entre los ciclos medibles de las doce derivaciones convencionales. La columna histórica Th conserva su criterio de promedio.

El mejor ciclo se selecciona por cobertura, presencia de P/T y disponibilidad de una segunda referencia ventricular, no por concordancia numérica con el Excel; se conservan hasta tres candidatos. Los resultados quedan explícitamente provisionales. Los campos históricos de ritmo y eje eléctrico no se rellenan hasta confirmar metodología y validación. No se asume que las columnas secuenciales son simultáneas. No se usan valores históricos para ajustar los puntos.

## Evidencia y revisión

La matriz de coordenadas es identidad. El zoom solo modifica la vista. La cuadrícula se estima mediante consenso espectral, con periodos de 1 mm y su múltiplo de 5 mm. La capa resalta trazos de cuadrícula candidatos y puede contener otros bordes. La máscara conserva tinta compatible con la trayectoria. No demuestra que cada píxel sea de una onda.

Usar Ajustes de este estudio → Aplicar y recalcular en casos antiguos. Las versiones previas conservan sus propias cifras. Arrastrar guarda al soltar sobre la señal. Hacer clic deja un borrador. La advertencia de un píxel indica sensibilidad a la resolución, no un intervalo estadístico. La puntuación ordena propuestas y no estima probabilidad de acierto.

## Validación futura imprescindible

Anotar puntos y escalas independientemente en imágenes anonimizadas con revisión experta; medir error en píxeles, mm, ms y mV, cobertura por parámetro y derivación, exactitud de identificación de etiquetas, proporción de picos truncados y concordancia. Separar conjunto de ajuste de conjunto de prueba. Comparar motores científicos bajo mismas imágenes y licencias, comprobar pesos, formato, dependencias y calibración. No aceptar una prueba sintética como validación clínica. No usar software experimental para decisiones clínicas.
