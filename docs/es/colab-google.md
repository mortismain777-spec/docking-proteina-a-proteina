# ColabFold en Google Colab

Esta modalidad calcula con AlphaFold 2 en los equipos de Google. No necesita GPU
NVIDIA en tu PC, no instala ColabFold localmente y no contrata un plan de pago.
La disponibilidad de GPU gratuita y la duración de las sesiones dependen de Google.
Puedes elegir **Google Colab automático** o conservar el intercambio manual.

## Modo automático mediante el puente oficial

1. Una sola vez instala el conector con `.venv\Scripts\python setup_colab_bridge.py`.
   Descarga un Python 3.13 aislado y el [puente oficial de Google](https://github.com/googlecolab/colab-mcp),
   fijado a una revisión. No cambia tu Python predeterminado ni descarga pesos al PC.
2. En **⚙ Configuración**, elige **Google Colab automático** y pulsa
   **Conectar Google Colab…**. Con una URL privada de Drive puedes pulsar
   **Abrir cuaderno de Drive**. Para conectar un cuaderno ya abierto, pulsa
   **Cuaderno temporal u otra pestaña** y usa **Conectar pestañas independientes**
   en el aviso del puente. Inicia sesión con la cuenta elegida si Google lo pide y
   autoriza **Connect** en el cuaderno dedicado. Permite añadir y ejecutar celdas
   en ese cuaderno; no monta Drive ni guarda tu contraseña.
3. En Colab elige **Entorno de ejecución → Cambiar tipo de entorno de ejecución →
   GPU T4 → Guardar**. Si no hay GPU gratuita, espera o utiliza otro proveedor.
   La app no compra recursos ni intenta eludir las cuotas.
4. Vuelve y pulsa **Comprobar conexión**. Mantén abiertos la app y el cuaderno.
   Activa **ColabFold / AlphaFold 2** en la lista de proveedores, ordénalo y guarda.
   Puedes aplicarlo a las estructuras pendientes de un lote abierto; conserva las ya preparadas.
5. Usa **Preparar estructuras** o el proveedor `colabfold` en **Obtener estructuras**.
   La app envía la secuencia o dominio, instala ColabFold 1.6.3 en Google, ejecuta
   AlphaFold 2 y recibe el ZIP automáticamente.

Se calculan cinco modelos `alphafold2_ptm`, sin plantillas ni relajación, con MSA
MMseqs2 remoto. Semilla y reciclados se guardan por lote. Se selecciona `rank_001`,
se verifica SHA-256 del ZIP y secuencia exacta del PDB y se restaura la numeración
del dominio. Se registra **ColabFold**, modo automático, versión, GPU, parámetros
y pLDDT. La carpeta de solicitud conserva el ZIP con modelos y artefactos disponibles.
Límites predeterminados: 1000 residuos y 80 MiB por ZIP recibido.

La conexión inicial y los avisos de Google requieren intervención; el resto del
intercambio se automatiza sin agentes ni llamadas a modelos de lenguaje. Una sesión
nueva puede requerir reconexión y descargar otra vez los pesos **en Google**.
No es un servicio desatendido permanente. No suspendas el PC durante el intercambio.
Si detienes la tarea o pierdes la conexión, el cálculo puede continuar en Colab:
comprueba el cuaderno antes de reintentar. No se vuelve a enviar automáticamente.
Puedes recuperar el ZIP con el flujo manual de abajo. **Desconectar puente** cierra
el acceso local; detener la GPU se gestiona en Colab. Los tokens de conexión son
temporales y no se guardan en lotes ni preferencias.

## Flujo manual opcional

## Configuración

En **⚙ Configuración**, elige **Google Colab manual** como modalidad preferida de ColabFold.
La URL puede ser la del [cuaderno oficial](https://colab.research.google.com/github/sokrypton/ColabFold/blob/main/AlphaFold2.ipynb)
o la de una copia privada en tu Drive. Guarda la configuración. No actives el
proveedor **ColabFold local** en la lista de la cascada automática para esta modalidad.
Los demás proveedores mantienen su orden y pueden seguir funcionando automáticamente.

## Usar una proteína

1. Abre **Obtener estructuras · FASTA / NCBI** y lee la secuencia o identificador.
2. Selecciona la proteína. Si sólo vas a predecir un dominio, aplica el intervalo
   antes de continuar. Las posiciones son inclusivas desde 1 en la referencia completa.
3. Pulsa **ColabFold en Google Colab**. Se guardan `input.fasta`, `secuencia.txt`,
   `colab_request.json` e instrucciones bajo la carpeta de la sesión.
4. Pulsa **Copiar secuencia** y **Abrir mi cuaderno**. Pega en `query_sequence`
   únicamente la secuencia, sin encabezado FASTA. Copia también el nombre a `jobname`.
5. En el notebook: GPU T4 si está disponible; `num_relax=0`, `template_mode=none`,
   `model_type=alphafold2_ptm`, tres reciclados y una semilla para una primera prueba.
   No uses `:` entre secuencias: este flujo prepara una proteína individual para docking.
6. Pulsa **Ejecutar todas** y espera a que finalice. Puede descargar varios GB de
   pesos **en la máquina de Google**, no en tu equipo. El MSA puede usar MMseqs2 remoto.
   No necesitas montar Drive para ejecutar y descargar el resultado.
7. Descarga el ZIP de resultados. Si la descarga automática falla, utiliza el panel
   **Archivos**, el menú del archivo `.result.zip` y **Descargar**. Si el navegador
   integrado no entrega el archivo, abre el mismo cuaderno en Chrome/Edge con tu cuenta.
8. Vuelve al diálogo de la app y pulsa **Importar resultado Colab (ZIP/PDB)**. Se
   selecciona `rank_001` del ZIP, prefiriendo relajado si existe, y se exige secuencia
   exacta. Conserva original, metadatos y JSON/PAE, A3M/log disponibles. Los scripts
   del ZIP no se ejecutan y sus rutas/tamaños se validan.
9. La app restaura la numeración del dominio, calcula el pLDDT y muestra **ColabFold**
   como fuente. Elige ligando/receptor y categoría, y añade la proteína a la matriz.

Para continuar otro día, pulsa **Abrir solicitud Colab** y selecciona el
`colab_request.json` guardado; el selector recuerda la última carpeta. No necesitas
reconstruir la relación entre secuencia original, dominio y modelo descargado.

La procedencia de un archivo importado es declarada por el usuario, vinculada a la
URL del cuaderno y verificada contra la secuencia; no es una certificación del servidor.
pLDDT alto no demuestra interacción ni afinidad. Descarga los resultados antes de
que termine la sesión de Colab; conservar el notebook no conserva su disco temporal.

Consulta las [cuotas y condiciones de Colab](https://research.google.com/colaboratory/faq.html)
y las [instrucciones de ColabFold](https://github.com/sokrypton/ColabFold).
