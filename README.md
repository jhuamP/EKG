# ECG Medición Pro

Aplicación local de investigación para medir distancias sobre imágenes originales de ECG.

## Abrir en Windows

Ejecute **ABRIR.bat** en la carpeta que contiene `server.py`. Abra un estudio de la barra lateral o elija imágenes y pulse **Analizar automáticamente**. El servidor escucha en http://127.0.0.1:8501. Para utilizar otro puerto, ejecute `ABRIR.bat --port 8502`. Ctrl+C cierra el servidor.

El iniciador busca el entorno de Python junto a `server.py` y en la carpeta superior de esta instalación. Si el entorno virtual no puede iniciarse, admite un intérprete Python 3.12 compatible indicado en la variable `ECG_PYTHON` o en el archivo local `workspace/python-local.txt` y utiliza los paquetes del proyecto. Para una instalación nueva use **INSTALAR_Y_ABRIR.bat** con Python 3.12 instalado. **PRUEBAS.bat** ejecuta las pruebas.

## Revisar un ECG

1. La barra lateral identifica los estudios por nombre y código. Elija derivación, ciclo y cota. El mejor ciclo automático lleva la indicación de calidad. Los puntos y cotas se dibujan en coordenadas de la imagen original.
2. Revise en la tabla los dos extremos, el eje, los píxeles, los mm y la fórmula. En los valores pendientes aparece la causa del ciclo activo. RR usa dos referencias ventriculares consecutivas. La altura T máxima indica la derivación y el ciclo.
3. Si la cuadrícula requiere ajuste, abra **Calibrar sobre la imagen original**, elija X o Y y una separación de 1, 5 o 10 mm. Aumente el zoom y marque los dos cruces. Repita para el otro eje si es necesario. Los ajustes numéricos y los de velocidad y ganancia están en **Nuevo análisis**. Use **Reanalizar con ajustes** para aplicarlos al estudio seleccionado.
4. Para cambiar un punto, selecciónelo, haga clic en el original y pulse **Guardar corrección**. Para cambiar la zona de señal, use **Redefinir región** y marque dos esquinas. Redefinir una región vuelve a extraer los ciclos de esa derivación. Recalibrar conserva las marcas corregidas.
5. **Descargar Excel** exporta todos los estudios. La hoja Control contiene coordenadas, resultados y causas. Las hojas históricas conservan su estructura.

## Persistencia y alcance

El SHA-256 identifica los originales de `workspace/<hash>/original`. Las revisiones se archivan como `previous_*.json`. Conserve los originales y respalde el espacio local. El OCR utiliza Tesseract instalado en el equipo. La aplicación calcula cada parámetro con las escalas y los puntos que requiere.

El motor propone distribuciones de tres filas por cuatro columnas y una tira larga opcional. Utiliza tinta conectada, alineación de filas y etiquetas legibles. Las superposiciones, los cambios de formato y las ondas de escasa amplitud requieren revisión. Las reglas están en `docs/PROTOCOLO.md`. El informe con observaciones sobre ECG reales se conserva en el equipo original. Estas mediciones requieren validación clínica independiente.

## Compartir avances en Render

El repositorio contiene el código y un ejemplo sintético generado por el motor. La compilación Docker instala Tesseract, NumPy, SciPy y OpenCV. La aplicación arranca con el ejemplo cargado y permite analizar imágenes, revisar puntos, recalibrar y exportar. El espacio de demostración es común a los revisores que tienen la contraseña.

1. En GitHub cree un repositorio privado vacío y suba la rama `main` del proyecto.
2. En Render seleccione **New → Blueprint**, conecte únicamente ese repositorio y aplique `render.yaml`. El plan configurado es **Free**. Render proporciona HTTPS y el nombre de host.
3. Abra la URL del servicio. El usuario es `demo`. La contraseña generada está en **Environment → ECG_DEMO_PASSWORD**. Comparta la URL y las credenciales con los revisores por un canal privado.
4. Para mostrar una mejora, confirme los cambios de código y haga push a la rama conectada. Render despliega el nuevo commit automáticamente con la configuración predeterminada.

Use material sintético o anonimizado. En el plan gratuito las cargas y correcciones son temporales y pueden perderse en un reinicio o despliegue. El ejemplo inicial se regenera al arrancar sobre almacenamiento vacío. Para un equipo que necesite conservar las revisiones, Render admite un disco persistente en un plan de pago montado en `/data/demo` con permisos de escritura para el usuario del contenedor. Los archivos originales del equipo local siguen en `workspace/`, excluido tanto del repositorio como de la imagen Docker.
