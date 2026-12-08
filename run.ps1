$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$fallback = 'C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe'

if (Get-Command python -ErrorAction SilentlyContinue) {
    & python main.py
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 main.py
} elseif (Test-Path $fallback) {
    & $fallback main.py
} else {
    Write-Error 'Python interpreter not found.'
}
