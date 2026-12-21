param([ValidateSet('ui','doctor','mcp','cli')][string]$Mode='ui',[Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments)
$ErrorActionPreference='Stop'
$Root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$DataDir=if($env:SUPERAI_DATA_DIR){$env:SUPERAI_DATA_DIR}else{Join-Path $Root 'data'}
$Database=if($env:SUPERAI_DATABASE){$env:SUPERAI_DATABASE}else{Join-Path $DataDir 'personal.db'}
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
$App=Join-Path $PSScriptRoot 'SuperAI.exe'
if(Test-Path -LiteralPath $App){
  if($Mode -eq 'ui'){& $App --mode ui --database $Database --host 127.0.0.1 --port $(if($env:SUPERAI_PORT){$env:SUPERAI_PORT}else{'8765'}) --open-browser}
  elseif($Mode -eq 'mcp'){& $App --mode mcp --database $Database}
  elseif($Mode -eq 'doctor'){& $App --mode cli --database $Database doctor}
  else{& $App --mode cli --database $Database @Arguments}
  exit $LASTEXITCODE
}
$Python=if($env:SUPERAI_PYTHON){$env:SUPERAI_PYTHON}else{(Get-Command python -ErrorAction SilentlyContinue).Source}
if(!$Python){throw '找不到 Python 3.11+。U 盘资料仍可保留，先安装 Python 或设置 SUPERAI_PYTHON。'}
if($Mode -eq 'ui'){& $Python (Join-Path $Root 'superai_ui.py') --database $Database --host 127.0.0.1 --port $(if($env:SUPERAI_PORT){$env:SUPERAI_PORT}else{'8765'})}
elseif($Mode -eq 'doctor'){& $Python (Join-Path $Root 'superai.py') --database $Database doctor}
elseif($Mode -eq 'mcp'){& $Python (Join-Path $Root 'mcp_server.py') $Database}
else{& $Python (Join-Path $Root 'superai.py') --database $Database @Arguments}
