# ESMFold2 con Biohub

ESMFold2 es una fuente opcional de predicción para cadenas individuales. La app
envía la secuencia o el intervalo elegido a la API de Biohub con el modelo
`esmfold2.1-fast`. Verifica la secuencia del PDB devuelto y registra pLDDT, fuente,
modelo y numeración de referencia.

1. Inicia sesión en [Biohub API Access](https://biohub.ai/api-access) y revisa
   **Rate Limits** y los créditos de tu cuenta para ese modelo.
2. Crea una clave propia en [API Keys](https://biohub.ai/api-access/api-keys).
3. En **Configuración**, marca **Recordar esta clave en este equipo** si quieres
   conservarla entre reinicios en Windows. Pulsa **Introducir clave de Biohub…**
   y pégala en el campo oculto. Con la casilla desmarcada, la clave nueva se usa
   solo en esa sesión. **Quitar clave** borra la copia guardada y la de la sesión.
   En consola puedes proporcionar la variable de entorno `BIOHUB_API_KEY`.
4. En **Obtener estructuras**, elige la proteína, selecciona la fuente
   **esmfold2** y pulsa **Obtener estructuras**. Comprueba que la fila muestre
   **ESMFold2** y pLDDT. Para incluirla en **Preferencias**, actívala en la
   lista de proveedores y pulsa **Guardar configuración**. Para que esa ventana
   vuelva a abrir con una fuente concreta, pulsa **Recordar esta fuente**. Puedes
   volver a seleccionar y recordar **Preferencias** para usar el orden guardado.

La clave se envía únicamente a la [API oficial de Biohub](https://docs.biohub.ai/api/protein/models/fold).
Evita compartirla en capturas, CSV, cuadernos o GitHub.

## Cuotas y créditos

- **`429`** significa que la API limitó la solicitud. Docking Matrix pausa
  Biohub durante al menos un minuto y respeta una espera mayor indicada en
  `Retry-After`. Consulta el límite de tu cuenta antes de reintentar.
- **`402`** pausa Biohub para esa sesión. Revisa la cuenta antes de introducir
  de nuevo la clave. Docking Matrix carece de funciones de compra, recarga
  y cambio de plan.
- Los créditos, condiciones y posibles cargos los administra Biohub. Confirma
  tu plan en **API Access** antes de ejecutar un lote. Que la web de Fold sea
  gratuita no determina las condiciones de la API para tu cuenta.

La [web de Fold](https://biohub.ai/tools/fold) permite predecir manualmente.
Se verificó también una solicitud autenticada desde Docking Matrix. Biohub
devolvió los 76 residuos exactos de la ubiquitina humana K6R y un pLDDT medio
de 90,10. El PDB se pudo usar para preparar una fila de prueba en la matriz y
exportarla a CSV y Excel, sin enviar el par a docking.
