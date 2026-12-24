param(
    [string]$ModelDir = $env:GL_MODEL_DIR,
    [string]$Cvec = $env:GL_CVEC,
    [string]$Gguf = $env:GL_GGUF,
    [string]$Draft = $env:GL_DRAFT
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($ModelDir)) {
    Write-Error 'GL_MODEL_DIR is empty; run START-HERE.bat to choose a model.'
    exit 1
}
$root = Split-Path -Parent $PSScriptRoot
$bat = Join-Path $root 'Start-Glimmer.bat'
if (-not (Test-Path -LiteralPath $bat)) {
    Write-Error "Start-Glimmer.bat not found next to tools\"
    exit 1
}
$text = [IO.File]::ReadAllText($bat)
function Set-Line([string]$source, [string]$name, [string]$value) {
    $pattern = '(?m)^set "' + [regex]::Escape($name) + '=[^\r\n]*'
    if (-not [regex]::IsMatch($source, $pattern)) {
        throw "Start-Glimmer.bat has no set `"$name=`" line"
    }
    $safe = $value.Replace('$', '$$')
    return [regex]::Replace($source, $pattern, 'set "' + $name + '=' + $safe + '"')
}
$text = Set-Line $text 'MODEL_DIR' $ModelDir
$text = Set-Line $text 'CVEC' $Cvec
$text = Set-Line $text 'GGUF' $Gguf
$text = Set-Line $text 'DRAFT_GGUF' $Draft
[IO.File]::WriteAllText($bat, $text, (New-Object System.Text.UTF8Encoding($false)))
Write-Output "Updated Start-Glimmer.bat"
Write-Output "  MODEL_DIR=$ModelDir"
Write-Output "  CVEC=$Cvec"
Write-Output "  GGUF=$Gguf"
Write-Output "  DRAFT_GGUF=$Draft"
