# ESMFold2 with Biohub

ESMFold2 is an optional predictor for individual protein chains. Docking Matrix
sends the selected sequence or interval to Biohub using `esmfold2.1-fast`.
It checks the returned PDB sequence and records the source, model, pLDDT,
and original residue numbering.

1. Sign in at [Biohub API Access](https://biohub.ai/api-access). Review your
   **Rate Limits** and available credits for the model.
2. Create your own key under [API Keys](https://biohub.ai/api-access/api-keys).
3. In **Configuración**, check **Recordar esta clave en este equipo** to keep
   the key across restarts on Windows. Click **Introducir clave de Biohub…**
   and paste it in the masked field. Leave the box unchecked to use the new
   key for this session. **Quitar clave** clears the saved and session copies.
   For command-line use, supply the `BIOHUB_API_KEY` environment variable.
4. In **Obtener estructuras**, select a protein, choose **esmfold2**, and
   click **Obtener estructuras**. To include the provider in **Preferencias**,
   enable it in the provider list and click **Guardar configuración**. To reopen
   the structure window with the current source selected, click **Recordar esta
   fuente**. Save **Preferencias** here to use the configured provider order.

The key is sent only to the [official Biohub API](https://docs.biohub.ai/api/protein/models/fold).
Keep it out of screenshots, CSVs, notebooks, and GitHub.

## Limits and credits

- **`429`** pauses Biohub for at least one minute, or longer if the service
  specifies a larger `Retry-After` value. Check your account limit before retrying.
- **`402`** pauses Biohub within the session. Check your account before entering
  the key again. Docking Matrix has no purchasing, top-up, or plan management features.
- Biohub controls credits, terms, and any charges. Check your account before a
  batch. The free Fold website and the authenticated API have separate terms.

The [Fold website](https://biohub.ai/tools/fold) provides a manual workflow.
An authenticated request from Docking Matrix returned all 76 residues of human
ubiquitin K6R in the exact input sequence, with mean pLDDT of 90.10. The PDB was
used to prepare a test row in the matrix and export it to CSV and Excel without
submitting the pair for docking.
