# Crea el instalador de Windows en la carpeta "salida".
# Uso, desde esta carpeta:  powershell -ExecutionPolicy Bypass -File construir_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Paso($nombre, [scriptblock]$accion) { Write-Host "== $nombre" -ForegroundColor Cyan; & $accion; if ($LASTEXITCODE) { throw "Ha fallado: $nombre" } }

$py = $null
$ErrorActionPreference = "Continue"  # buscar Python puede dar avisos que no son fallos
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.12 -c "1" 2>$null; if ($LASTEXITCODE -eq 0) { $py = @("py", "-3.12") } }
if (-not $py) {
  $v = & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
  if ($v -eq "3.12") { $py = @("python") } else { throw "Falta Python 3.12. Instalalo con:  winget install Python.Python.3.12  y abre otra ventana." }
}
$ErrorActionPreference = "Stop"
$exe = $py[0]; $extra = @($py | Select-Object -Skip 1)
if (-not (Test-Path .venv)) { Paso "Preparar entorno" { & $exe @extra -m venv .venv } }
$p = ".\.venv\Scripts\python.exe"
Paso "Instalar librerias" { & $p -m pip install --disable-pip-version-check -q -r requisitos-dev.txt }
Paso "Pruebas" { & $p -m pytest -q pruebas }
Paso "Crear programa" { & $p -m PyInstaller --noconfirm --log-level WARN empaquetado\anonimizador.spec }
Write-Host "== Comprobar programa" -ForegroundColor Cyan
$r = Start-Process ".\dist\preservatIAs\preservatIAs.exe" -ArgumentList "--autoprueba" -Wait -PassThru
if ($r.ExitCode) { throw "El programa creado no pasa la comprobacion." }

$version = & $p -c "import anonimizador; print(anonimizador.VERSION)"
$rutas = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe")
$iscc = $rutas | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Falta Inno Setup. Instalalo con:  winget install JRSoftware.InnoSetup  y vuelve a ejecutar esto." }
Paso "Crear instalador" { & $iscc /Qp "/DVersion=$version" empaquetado\instalador.iss }
Write-Host "Listo: salida\preservatIAs-$version-windows.exe" -ForegroundColor Green
