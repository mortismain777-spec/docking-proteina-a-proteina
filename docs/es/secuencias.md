# Obtener estructuras desde secuencias

Versión de desarrollo: `0.5.0.dev0`.

Admite proteínas sin UniProt, sin garantizar un modelo adecuado para cualquier
secuencia. Conserva los CSV/lotes anteriores y no cambia los motores de docking.

## Uso

1. Abre **Obtener estructuras · FASTA / NCBI** en la pestaña Proteínas.
2. Pega FASTA o identificadores, uno por línea, o carga FASTA/GenBank. Organismo y
   TaxID son opcionales por proteína; la búsqueda de nombres usa el TaxID principal.
3. **Leer entrada** recupera secuencias y anotaciones. Un genoma no se predice
   automáticamente. Filtra por producto, nombre, gen, locus_tag o protein_id y
   selecciona las proteínas deseadas. El registro explica las CDS excluidas.
4. Opcionalmente aplica un intervalo inclusivo desde 1. Las mutaciones usan la
   secuencia completa antes del recorte. Cambiar intervalo deselecciona el modelo
   activo, conservando los anteriores en disco.
5. **Buscar modelos** muestra candidatos de AlphaFold/PDB. **Obtener estructuras**
   sigue preferencias o la fuente elegida. **Asignar PDB** valida un modelo propio.
   Estas consultas remotas transmiten la secuencia: revisa la autorización necesaria
   antes de utilizar secuencias confidenciales. ColabFold también puede usar MSA remoto.
6. Revisa procedencia, cobertura y confianza. Puedes elegir otro candidato exacto,
   abrir el PDB en PyMOL/ChimeraX y comparar archivos conservados por separado.
7. Elige grupo y categoría, selecciona filas y pulsa **Añadir seleccionadas a la
   matriz**. Repite para el otro grupo y prepara un lote nuevo normalmente.

Las sesiones se conservan en `runs/estructuras_*`. No borres sus PDB hasta preparar
el lote, que guarda copias propias. Esta ventana no envía docking.

## Entradas

**Cargar Excel** lee la primera hoja del `.xlsx`. La primera fila debe incluir
`identificador` o `secuencia`. Usa una entrada por fila. Los encabezados
opcionales son `nombre_comun`, `tipo`, `categoria`, `organismo`, `taxid`,
`residuo_inicio` y `residuo_fin`. Los errores indican el número de fila.
Si faltan grupo o categoría, asigna las filas con **Aplicar grupo/categoría**
antes de incorporarlas. **Buscar en todas las bases** consulta las fuentes de
modelos existentes y conserva los candidatos aunque otra consulta falle.

- UniProt: `P04637` o nombre/gen no ambiguo; se conserva la vía histórica.
- NCBI Protein: `NP_000537.3` o `NCBI:NP_000537.3`, conservando la versión resuelta.
- Genoma: `NCBI_GENOME:NC_012920.1#ALL_CDS` lista CDS sin generar estructuras.
- CDS: `NCBI_GENOME:accesion#CDS:gene=valor`, `#CDS:locus_tag=valor` o
  `#CDS:protein_id=valor`. Son campos distintos; exige coincidencia exacta y única.
- FASTA: uno o varios encabezados `>nombre`, con aminoácidos estándar. Rechaza
  secuencias vacías, X/B/Z/U/O y asteriscos sin sustituciones silenciosas.
- CSV con secuencia propia: usa `SEQ:nombre` y la columna `secuencia`. También
  admite `organismo`, `taxid`, `residuo_inicio`, `residuo_fin` y `pdb_local`.
- Variantes: `P04637@R175H`. Para varias sustituciones, cita el campo CSV:
  `"P04637@R175H,R248Q"`. Se valida cada residuo original y conserva el hash parental.
- PDB: el botón habitual **Asignar PDB propio** se conserva. En la ventana nueva,
  exige una cadena que cubra exactamente la secuencia o intervalo seleccionado.
  **Importar PDB** también puede crear entradas desde las cadenas observadas,
  advirtiendo que no necesariamente representan la secuencia completa. Si conoces
  su origen, decláralo en el selector de importación: se registra como declaración
  del usuario, no como procedencia verificada automáticamente. Local es el valor
  predeterminado y no interpreta B-factors como pLDDT.

GenBank prioriza `/translation`; si falta, sólo traduce CDS completas sin
excepciones, respetando `/codon_start`, `/transl_table`, orientación y segmentos.
Pseudogenes y traducciones inválidas se excluyen con motivo. Las traducciones
anotadas de CDS parciales llevan advertencia. Biopython es una dependencia nueva:
instálala con `pip install -r requirements.txt`.

## Recuperación exacta y límites

Se usa el endpoint documentado `/api/sequence/summary`, con `type=sequence`, de
la [API oficial de AlphaFold DB](https://alphafold.ebi.ac.uk/api-docs). Recupera
coincidencias exactas, incluidas entradas sin UniProt cuando el servicio las
devuelve. No automatiza el BLAST de homólogos del sitio web ni garantiza indexar
todos los conjuntos colaboradores. Registra el proveedor original y modelo.
En la vía universal de UniProt se intenta primero por accesión y verifica secuencia.

La [API de RCSB](https://search.rcsb.org/) permite buscar entidades experimentales
por secuencia (mínimo 25 residuos). Cada descarga se verifica contra los residuos
atómicos. No acepta un homólogo, fragmento o cadena con Cα ausentes como la proteína
completa. Se aísla una cadena y renumera al intervalo original sin mover coordenadas.
Revisa ensamblaje biológico, glicanos y cofactores: no se reconstruyen.

La selección automática queda registrada. Para comparar otro modelo selecciona
su ID en la tabla; todos los archivos previos permanecen disponibles. Los modelos
de distintas fuentes no se consideran científicamente equivalentes.

## ColabFold opcional

Para PC sin GPU NVIDIA, utiliza [Google Colab automático o manual](colab-google.md).
El modo automático usa el puente oficial después de conectar el cuaderno y devuelve
los modelos verificados a la app. El manual permite importar ZIP/PDB conservando
procedencia y numeración. La modalidad preferida se guarda en Configuración.

### Instalación local alternativa

Instala [ColabFold](https://github.com/sokrypton/ColabFold) o
[LocalColabFold](https://github.com/YoshitakaMo/localcolabfold) en un entorno
separado; en Windows se recomienda WSL2. No instales JAX en el entorno de Tkinter.
Docking Matrix no instala automáticamente ColabFold, pesos ni bases de datos.

En **⚙ Configuración**, define una lista JSON de comando, por ejemplo
`["/home/usuario/colabfold/bin/colabfold_batch"]`, usando una ruta real. Indica
la distribución WSL o deja vacío para ejecución nativa. Activa y ordena el proveedor
explícitamente, o selecciónalo sólo en la ventana de secuencias.

Se ejecuta `alphafold2_ptm` para monómeros, sin shell. Configura reciclados y semilla;
el JSON también admite `max_length` (1000) y `timeout_seconds` (14400). Son límites
de la app, no garantías de capacidad. Comprueba `--help` y `nvidia-smi`, sin certificar
compatibilidad JAX/CUDA. CPU requiere activación explícita y usa `JAX_PLATFORMS=cpu`;
puede ser muy lento. Se conserva FASTA, comando, parámetros, estado, tiempo, log,
modelos y PAE/JSON si se generan. Se elige `rank_001`, prefiriendo relajado, y verifica
su secuencia. La cancelación del lanzador WSL es de mejor esfuerzo: comprueba
Ubuntu si permanecen procesos externos activos.

Local no siempre significa sin conexión: ColabFold suele consultar un MSA remoto y
puede descargar pesos al ejecutarse. Respeta los límites del servidor compartido.
Indica una revisión real de instalación/pesos y actualízala al cambiar versiones:
sin ella, los modelos se archivan pero no se reutilizan automáticamente desde caché.
Conserva MSA, versiones y registros originales para reproducibilidad.

Sin instalación local puedes conectar el puente automático o exportar FASTA y usar
el notebook manualmente. No hay backend AlphaFold Server. La opción gratuita de
Colab depende de cuotas/disponibilidad y no garantiza GPU.

## Archivos y consola

La caché `pdb_cache/sequence_models/` incluye secuencia modelada, inicio, cadenas,
proveedor, selección y protocolo; ColabFold añade parámetros y revisión. Usa SHA-256
y versiones independientes sin sobrescribir las anteriores. La caché antigua se conserva.
Cambiar secuencia o intervalo exige un lote nuevo.

`pipeline_config.json` conserva procedencia y huellas. `structure_report.csv` añade
fuente/hash de secuencia, organismo, TaxID, longitud, identidad, cobertura y modelo.
`needs_manual_modeling.txt` registra fallos; `RETRY_PENDING` distingue errores
temporales y `REQUIRES_SELECTION` pide seleccionar una CDS. Los resultados de docking
conservan sus columnas y la fuente/pLDDT de ambos participantes.

CLI: `python app.py --prepare-csv entrada.csv --output lote --providers alphafold,pdb,esmfold`.
Para ColabFold añade `--colabfold-config configuracion.json` y `colabfold` al orden.
`--no-fallback` sólo intenta AlphaFold, respetando PDB explícitos.
`python app.py --list-cds NC_012920.1 --output cds` guarda `cds.json` y
`cds_omitidas.json`, sin predicción ni docking.

Ejemplos: [CSV](../../examples/entrada_universal.csv) y
[FASTA](../../examples/proteinas.fasta). Ilustran formato, no evidencia de interacción
ni controles negativos. pLDDT alto no demuestra afinidad, estabilidad ni cambios por
mutaciones. B-factors experimentales/manuales no se interpretan como pLDDT; los
avisos de baja confianza no bloquean docking.
