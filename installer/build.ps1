param(
    [Parameter(Mandatory)][string]$PythonRuntime,
    [Parameter(Mandatory)][string]$Iscc,
    [Parameter(Mandatory)][string]$OutputDir,
    [Parameter(Mandatory)][string]$SupplementalNotices
)
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$output = New-Item -ItemType Directory -Force -Path $OutputDir
$payload = Join-Path $output.FullName ("payload-" + [guid]::NewGuid().ToString("N").Substring(0,12))
New-Item -ItemType Directory -Path $payload | Out-Null
Copy-Item -LiteralPath $PythonRuntime -Destination (Join-Path $payload "python") -Recurse
$files = @(
    "app.py", "setup_local.py", "setup_colab_bridge.py", "setup_dockq.py", "result_monitor.py", "requirements.txt", "requirements-md.txt",
    "README.md", "README.es.md", "LICENSE", "LICENSE.en.md", "CITATION.cff",
    "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.en.md"
)
foreach ($relative in ($files + @("docs", "examples", "docking_matrix"))) {
    Copy-Item -LiteralPath (Join-Path $project $relative) -Destination $payload -Recurse
}
$python = Join-Path $payload "python\python.exe"
& $python -B -c "import tkinter, gemmi, pandas, openpyxl, colab_mcp; from win32ctypes.pywin32 import win32cred"
if ($LASTEXITCODE) { throw "El runtime de distribución no contiene las dependencias." }
Push-Location -LiteralPath $payload
try {
    $version = & $python -B -c "from docking_matrix.structures.structure_cache import APP_VERSION; print(APP_VERSION)"
    if ($LASTEXITCODE -or $version -notmatch '^\d+\.\d+\.\d+$') { throw "No se pudo leer la versión de la aplicación." }
} finally { Pop-Location }

$notices = Join-Path $payload 'third-party-licenses'
Copy-Item -LiteralPath $SupplementalNotices -Destination $notices -Recurse
if (!(Test-Path -LiteralPath (Join-Path $notices 'RUNTIME.md') -PathType Leaf)) { throw "Falta el índice de licencias nativas." }
Copy-Item -LiteralPath (Join-Path (Split-Path -Parent $Iscc) 'license.txt') -Destination (Join-Path $notices 'runtime\Inno-Setup-LICENSE.txt')
Copy-Item -LiteralPath (Join-Path $payload 'python\LICENSE.txt') -Destination (Join-Path $notices 'runtime\CPython-LICENSE.txt')
& $python -IB (Join-Path $PSScriptRoot 'collect_notices.py') $notices
if ($LASTEXITCODE) { throw "El inventario de avisos está incompleto." }

& $Iscc "/Q" "/DAppVersion=$version" "/DPayloadDir=$payload" "/DOutputDir=$($output.FullName)" (Join-Path $PSScriptRoot "docking-matrix.iss")
if ($LASTEXITCODE) { throw "El compilador no generó el instalador." }
$binary = Join-Path $output.FullName "Docking-Matrix-$version-Windows-x64-Setup.exe"
$hash = (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $(Split-Path -Leaf $binary)" | Set-Content -LiteralPath "$binary.sha256" -Encoding ascii
$archive = Join-Path $output.FullName "Docking-Matrix-$version-Windows-x64-Third-Party-Notices.zip"
Compress-Archive -LiteralPath $notices -DestinationPath $archive -Force
