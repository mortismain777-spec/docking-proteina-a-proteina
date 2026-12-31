# ColabFold on Google Colab

## Automatic mode using Google's official bridge

1. Install the isolated connector once: `.venv\Scripts\python setup_colab_bridge.py`.
   It installs a separate Python 3.13 and a pinned revision of the
   [official Google bridge](https://github.com/googlecolab/colab-mcp). No model weights
   are installed on your PC and the default Python installation is unchanged.
2. In **⚙ Configuración**, select **Google Colab automático**, then
   **Conectar Google Colab…**. Use **Abrir cuaderno de Drive** with a saved Drive
   URL. For an already open notebook, choose **Cuaderno temporal u otra pestaña**
   and follow **Connect separate tabs** in the bridge dialog. Sign in to the
   desired Google account if requested and approve
   **Connect** in the dedicated notebook. This permits adding and executing cells
   in that notebook; it does not mount Drive or save your password.
3. In Colab choose **Runtime → Change runtime type → T4 GPU → Save**.
   If free GPU is unavailable, wait or use another provider. No paid resources or quota bypasses.
4. Return and click **Comprobar conexión**. Keep the app and notebook open.
   Enable and order ColabFold in the provider list, then save. Existing prepared
   structures remain unchanged; you can apply the policy to pending structures.
5. Prepare structures normally or select `colabfold` in the structure workspace.
   The app sends the selected sequence/domain, installs ColabFold 1.6.3 on Google,
   runs the prediction, and receives the ZIP without manual copying or importing.

The protocol uses five `alphafold2_ptm` models, remote MMseqs2 MSA, no templates or
relaxation, and recorded seed/recycle settings. The app verifies the ZIP SHA-256,
selects rank 001, verifies exact PDB sequence, restores domain numbering and records
ColabFold source, automatic mode, version, GPU, parameters and pLDDT. The request
folder retains the ZIP with available models and artifacts. Defaults: 1000 residues,
80 MiB transfer limit. High pLDDT does not establish binding or affinity.

Initial connection and Google prompts require interaction. Subsequent exchanges
use deterministic code, without language-model agents or API usage. Free GPU
availability/session duration are controlled by Google. New sessions may require
reconnection and re-download weights **on Google**. This is not a permanent unattended
service. Keep the PC awake. Stopping or losing the bridge may leave computation
running: check the notebook before retrying; the app does not automatically resubmit.
Manual ZIP recovery remains available. **Desconectar puente** closes local access;
manage GPU sessions in Colab. Connection tokens remain temporary and are not saved
in batch configuration or preferences.

## Optional manual workflow

Choose **Google Colab manual** in **⚙ Configuración**, and configure the official ColabFold
notebook URL or your private Drive copy. This mode needs manual notebook execution;
it does not install ColabFold locally or automatically submit jobs to Google. Do
not enable the local ColabFold provider in the automatic cascade for this mode.
Other automatic providers retain their existing order.

1. Open **Obtener estructuras · FASTA / NCBI**, load a protein and select it.
2. Apply any reference-sequence residue interval before folding.
3. Click **ColabFold en Google Colab**. The app saves the full reference, modeled
   sequence, interval, hashes, job name and notebook URL in a reusable request.
4. Copy the sequence into the notebook's `query_sequence` (without FASTA header),
   copy the job name into `jobname`, and use **Ejecutar todas** / Run all.
5. For a first monomer test use T4 GPU if available, `num_relax=0`, `template_mode=none`,
   `model_type=alphafold2_ptm`, three recycles and one seed. No colon-separated complexes.
6. Download the result ZIP. If needed, use the notebook Files panel's Download
   action, or open the notebook in Chrome/Edge if the embedded browser does not
   deliver the download. Download before the temporary Colab session expires.
7. In the app, **Importar resultado Colab (ZIP/PDB)** selects rank 001, verifies its
   exact sequence, restores reference residue numbers and records ColabFold/pLDDT.
   Original results and available JSON/PAE, MSA and logs remain archived. ZIP paths
   and sizes are checked; scripts are never executed.
8. Choose ligand/receptor and category and add the protein to the matrix.

Use **Abrir solicitud Colab** to reopen a saved `colab_request.json` later. Saving
a notebook does not preserve its temporary runtime disk. Imported provenance is
user-declared and linked to the notebook URL, not server-certified. Confidence is
not binding evidence. GPU access and runtime on the free tier are not guaranteed.
Weights are downloaded on Google's machine; Drive mounting is not required.

[Full Spanish guide](../es/colab-google.md) ·
[Official ColabFold notebook](https://colab.research.google.com/github/sokrypton/ColabFold/blob/main/AlphaFold2.ipynb) ·
[Google Colab FAQ](https://research.google.com/colaboratory/faq.html)
