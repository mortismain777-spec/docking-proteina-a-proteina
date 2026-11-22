# Estado de la primera versión

[English](../en/validation.md) | **Español** · [Guía principal](../../README.es.md)

Este documento conserva comprobaciones históricas. Las secciones posteriores actualizan los límites de la primera versión; las comprobaciones de software no validan predicciones científicas.

## Reorganización del 12 de noviembre de 2026

Se creó un respaldo privado verificado antes de modificar una copia nueva. La implementación se agrupó en `docking_matrix/`, con pruebas, fixtures, ejemplos y documentación en carpetas propias. Se conservaron los tres comandos de entrada, los formatos de CSV/JSON, las claves históricas y los jobnames.

Las 50 pruebas anteriores y seis comprobaciones de comandos, monitor, bibliotecas y formato nativo pasan en un entorno independiente. Las tres estructuras originales y sus tres copias preparadas del panel PD-1/PD-L1/CD80 coinciden por SHA-256. La construcción de pestañas, etiquetas, columnas, ejemplo y apertura del lote coincide entre ambas versiones. Se comprobó la sintaxis objetivo Python 3.9, sin ejecutar el intérprete 3.9.

La ejecución local real descubrió dos problemas previos: FFTW ausente y truncamiento de nombres largos por el ejecutable. La dependencia se instaló desde Ubuntu oficial; el adaptador nuevo comprueba bibliotecas y ejecuta desde la carpeta del par con nombres relativos cortos. Los fallos previos se conservaron como evidencia. La referencia numérica local se obtiene invocando directamente el binario, porque el adaptador original falló; esa referencia no debe describirse como una ejecución correcta de la app antigua.

La comparación terminó el 12 de noviembre y se volvió a verificar el 21 de noviembre de 2026. Se repitieron las 50 pruebas anteriores y las 56 reorganizadas, la preparación sin red y la lectura de HTML/PDB reales archivados. Coincidieron pares, columnas y scores. Se verificaron 20 comparaciones de modelos (cinco por par y procedimiento), con los mismos átomos y coordenadas, además de integridad de archivos y conservación de coordenadas en las copias para visor.

| Par humano | HDOCK web anterior | HDOCK web reorganizado | HDOCKlite directo | HDOCKlite reorganizado |
| --- | ---: | ---: | ---: | ---: |
| PD-1 / PD-L1, positivo | -269.56 | -269.56 | -224.31 | -224.31 |
| PD-1 / CD80, negativo contextual | -248.20 | -248.20 | -246.59 | -246.59 |

La referencia local es el binario directo, porque la app antigua no completó ese cálculo. La coincidencia local no representa dos ejecuciones correctas de la app antigua y la nueva. El servidor y el cálculo local utilizan procedimientos distintos; sus scores no se mezclan en un ranking único.

El orden web coincide con el ensayo experimental de referencia; el local favorece el negativo contextual y no discrimina estos dos controles mediante el score. Dos pares no permiten estimar sensibilidad/especificidad ni validar un predictor general de interacción. Los modelos no incluyen glicanos ni las fusiones Ig del ensayo. Los datos negativos se describen, pero no se muestran, en [Freeman et al. (2000)](https://pmc.ncbi.nlm.nih.gov/articles/PMC2193311/). Las pruebas verifican el funcionamiento y la conservación de resultados del software, no la afinidad de las proteínas.

Los lotes privados, tokens, configuraciones personales y archivos de modelos se conservan fuera de la distribución del código.

Consulta [arquitectura.md](arquitectura.md) para el mapa de módulos y el procedimiento de desarrollo.

Fecha de revisión: 30 de octubre de 2026.

Comprobaciones realizadas con Python 3.12 en Windows:

- 12 pruebas automatizadas correctas (`python -W error::ResourceWarning -m unittest -v`). Incluyen generación de matriz y controles, fallos parciales, resolución ambigua, descarga simulada, scores, exportación, subproceso real de prueba, reanudación y conciliación de tokens.
- Compilación de los módulos y análisis de sintaxis compatible con Python 3.9. No se ejecutó la suite en un intérprete 3.9.
- Tkinter abre la aplicación y construye sus tres pestañas sin excepciones. La captura de pantalla nativa falló en el entorno de prueba, por lo que queda pendiente la revisión visual manual.
- Consulta real a UniProt: `EGFR`, TaxID 9606, entrada curada `P00533`.
- Descarga real desde AlphaFold: `P69905`; PDB validado y SHA-256 calculado. Para esta prueba se incorporaron las CA confiables de Windows a un bundle temporal manteniendo verificación TLS.

Límites pendientes de comprobar:

- No se enviaron trabajos reales a HDOCK ni se instaló el motor externo en el entorno de prueba. El adaptador de CLI se ejercitó con un motor simulado.
- El parseo de scores se probó con HTML sintético representativo, no con una página de resultados real capturada de HDOCK. Ante un formato distinto se conserva la URL y el score vacío.
- No se realizó validación científica del protocolo ni de los controles. La albúmina y la ubiquitina son referencias provisionales.

Antes de un lote grande, instalar el motor según el README y comprobar un único par y su score manualmente en HDOCK. Mantener los datos del lote fuera del control de versiones.

## Actualización del 1 de noviembre de 2026

- Se instaló el motor externo, Playwright y Chromium; el usuario envió correctamente dos trabajos a HDOCK y recibió sus tokens.
- Se corrigió la lectura de scores presentados en filas y se verificó con las páginas reales de los dos trabajos.
- Se sustituyó la etiqueta RBP por Ligando en la interfaz, ejemplos y exportaciones. CSV y lotes anteriores siguen siendo compatibles y conservan sus identificadores, estructuras, tokens y scores.
- 15 pruebas automatizadas correctas. Se abrió el lote anterior en la aplicación y se comprobó la columna Ligando con sus dos scores conservados, sin modificar ese lote ni enviar nuevos trabajos.
- El navegador puede instalarse dentro del proyecto; el adaptador utiliza esa ruta cuando existe para evitar depender de la caché de otro contexto de ejecución.

Esta actualización valida el funcionamiento del flujo, no la interpretación científica de los scores ni la idoneidad de los controles.

## Panel experimental PD-1 / PD-L1 / CD80

Se añadió selección opcional de albúmina y ubiquitina para los lotes nuevos, recorte mediante columnas opcionales `residuo_inicio,residuo_fin` y selección del modelo canónico exacto cuando AlphaFold devuelve isoformas adicionales.

Se verificó con descargas reales el panel humano Q15116 (25–170), Q9NZQ7 (19–238) y P33681 (35–242): tres estructuras preparadas, dos pares, cero errores, sin PDB locales y sin enviar nuevos trabajos. El CSV y el protocolo de este panel documentan el negativo reportado por Freeman et al. (2000), los constructos y los límites de extrapolación a modelos sin glicanos ni fusiones Ig.

Las nuevas pruebas cubren selección de isoforma, recorte, cobertura de residuos, validación de límites, exclusión de referencias y protección de un lote cuando cambia su rango. El panel está preparado para una prueba exploratoria; todavía no se ha ejecutado docking para él.

## Modo local, descarga y notificaciones

- 30 pruebas automatizadas correctas, incluidas preparación de átomos pesados y geometría, extracción de modelos, conservación de coordenadas, aislamiento de los motores, reanudación y avisos sin duplicados ni avisos durante la espera.
- Descarga real de cinco modelos para cada uno de dos trabajos HDOCK terminados (10 originales y 10 copias para visor), sin reenviar trabajos ni modificar el lote original. Se verificó apertura estructural en ChimeraX 1.12 mediante su interfaz de línea de comandos.
- El seguimiento se lanzó como proceso separado; leyó los trabajos, guardó resultados/tablas y finalizó al tener los modelos disponibles. Se probó la exclusión de monitores duplicados y persistencia de avisos por token.
- Windows-Toasts instalado en el entorno virtual. La API de Windows aceptó un aviso de prueba; la visualización final depende de las preferencias de Windows y no se fuerza habilitando notificaciones del sistema.
- Se revisó visualmente la pestaña de ejecución mediante captura nativa. La aplicación abre modos local/servidor, conserva los scores del lote histórico y muestra las nuevas etiquetas.
- La preparación del panel PD-1/PD-L1/CD80 se verificó con estructuras reales: 146/220/208 residuos, tres copias de trabajo, dos pares y cero errores. Se registraron estadísticas pLDDT y dimensiones.
- El adaptador local ejecutó subprocesos simulados de hdock/createpl, produjo PDB y reanudó sin mezclar tokens del servidor. Los ejecutables oficiales HDOCKlite se descargaron fuera del código distribuido. **No se ha verificado todavía un cálculo HDOCKlite real en este equipo**: requiere completar WSL/Ubuntu y su primer inicio, con elevación/reinicio si Windows lo solicita.

La preparación automatiza limpieza, selección inequívoca y trazabilidad. No garantiza dominios biológicamente adecuados, reconstrucción de regiones ausentes, glicanos, protonación específica, minimización ni validación experimental. HDOCKlite usa búsqueda global; no se presenta una grid box ficticia ni se equipara su protocolo al híbrido del servidor.

## Obtención alternativa de estructuras — 0.3.0

- 41 pruebas automatizadas correctas, incluidas las 30 regresiones anteriores. Se cubren 404 de predicción frente a 404 de descarga PDB, fallos temporales sin fallback, número total de reintentos/Retry-After, RefSeq con versión, identidad de secuencia, numeración de dominios, límites sin truncamiento, caché corrupta, reutilización offline, archivos locales con confianza NA y reportes parciales sin bitácora de docking.
- POST real al endpoint oficial de ESMFold con una secuencia pública de ubiquitina: HTTP 200 y PDB válido. GET al mismo endpoint devolvió 403; por eso no se bloquean predicciones basándose en un sondeo GET que no es compatible con su método de uso.
- Flujo real NCBI RefSeq NP_061828.1 → subsecuencia 77–152 → ESMFold: 76 residuos, numeración original restaurada y confianza media normalizada 90.5395/100. El porcentaje de residuos bajo 50 es 1.3158%. La respuesta utiliza B-factors 0–1; se registra esa inferencia y se normalizan sólo las métricas, conservando el PDB. Hay una prueba de regresión para esa diferencia de escala.
- En el mismo lote técnico se descargó AlphaFold Q15116 (25–170): 146 residuos y pLDDT medio 85.9441. Se preparó un par, sin enviar ni calcular docking. Esta combinación verifica software; no se propone como interacción positiva o control.
- Ambas estructuras reales se recuperaron de caché con un cliente que rechaza acceso de red: dos aciertos, cero llamadas. Se probó apertura de GUI con fallback desactivado y las 18 columnas de resultados; se revisó visualmente la casilla y el botón de detención en la pestaña de proteínas.
- No se garantiza disponibilidad futura ni longitud máxima oficial del servicio; 400 residuos es un límite conservador de la aplicación. No se ha instalado un predictor local. La validación no demuestra calidad de interfaces ni afinidades.

## Configuración y proveedores gratuitos — 0.4.0

- 50 pruebas automatizadas correctas: las 41 anteriores y pruebas de orden elegido, proveedor desactivado, respaldo tras 504, opción de detener ante fallo temporal, caché ordenada, no-fallback, mapeo SIFTS, rechazo de mutaciones/huecos, separación GMQE/pLDDT, persistencia de política y vista histórica sin mutación de jobnames.
- Descargas reales para P69905, región 2–142: PDB 1BZ1 cadena A (resolución 1.59 Å) y modelo SWISS-MODEL Repository basado en 9vic.3.A (GMQE 0.902; QMEAN.avg_local_score 0.836). Ambos contienen 141 residuos con secuencia exacta. El pLDDT queda NA en ambos casos.
- Se verificaron dos lotes técnicos desde caché con órdenes opuestos: ambos eligieron la fuente prioritaria, generaron un par y cero errores. No se creó run-log.csv ni se envió docking. Usan la misma proteína en ambos papeles sólo para comprobar el software, sin afirmar interacción.
- Se revisaron visualmente el botón de tuerca y el diálogo de fuentes, y se comprobó el cambio de orden con «Bajar»; se canceló la prueba sin alterar las preferencias del usuario. El diálogo se centra explícitamente en pantalla.
- No se incorporaron servicios de pago ni se crearon cuentas/tokens. SWISS-MODEL Repository descarga modelos existentes; el modelado nuevo de Workspace no está implementado. Gemmi 0.7.5 se instaló desde PyPI para lectura mmCIF.
