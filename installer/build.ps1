param(
    [Parameter(Mandatory)][string]$PythonRuntime,
    [Parameter(Mandatory)][string]$Iscc,
    [Parameter(Mandatory)][string]$OutputDir
)
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$output = New-Item -ItemType Directory -Force -Path $OutputDir
$payload = Join-Path $output.FullName ("payload-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $payload | Out-Null
Copy-Item -LiteralPath $PythonRuntime -Destination (Join-Path $payload "python") -Recurse
$files = @(
    "app.py", "setup_local.py", "setup_colab_bridge.py", "result_monitor.py", "requirements.txt",
    "README.md", "README.es.md", "LICENSE", "LICENSE.en.md", "CITATION.cff",
    "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.en.md"
)
foreach ($relative in ($files + @("docs", "examples", "docking_matrix"))) {
    Copy-Item -LiteralPath (Join-Path $project $relative) -Destination $payload -Recurse
}
$python = Join-Path $payload "python\python.exe"
& $python -c "import tkinter, gemmi, pandas, openpyxl, colab_mcp; from win32ctypes.pywin32 import win32cred"
if ($LASTEXITCODE) { throw "El runtime de distribución no contiene las dependencias." }
& $Iscc "/Q" "/DPayloadDir=$payload" "/DOutputDir=$($output.FullName)" (Join-Path $PSScriptRoot "docking-matrix.iss")
if ($LASTEXITCODE) { throw "El compilador no generó el instalador." }
$binary = Join-Path $output.FullName "Docking-Matrix-0.5.1-Windows-x64-Setup.exe"
$hash = (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $(Split-Path -Leaf $binary)" | Set-Content -LiteralPath "$binary.sha256" -Encoding ascii
