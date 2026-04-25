<#
.SYNOPSIS
    Zip-deploy the FastAPI app to the Azure Linux Web App.
.DESCRIPTION
    Reads resource group and web app name from Terraform outputs under infra/, builds a zip of
    src + pyproject.toml + a generated requirements.txt (for Oryx), then runs az webapp deploy.
.NOTES
    Prerequisites: terraform apply in infra/, Azure CLI (az login), Python 3.11+ on PATH for the
    requirements.txt generator.
.EXAMPLE
    .\scripts\deploy-azure-webapp.ps1
#>

$ErrorActionPreference = "Stop"

function New-TempZipPath {
  $name = "speech-to-speech-" + [Guid]::NewGuid().ToString("N") + ".zip"
  return (Join-Path $env:TEMP $name)
}

function New-RequirementsTxtFromPyProject {
  param(
    [Parameter(Mandatory = $true)][string] $PyProjectPath,
    [Parameter(Mandatory = $true)][string] $OutPath
  )

  $py = @'
import pathlib
import sys

try:
    import tomllib  # py3.11+
except Exception:  # pragma: no cover
    print("Python 3.11+ is required to generate requirements.txt for deployment.", file=sys.stderr)
    raise

pyproject = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
data = tomllib.loads(pyproject)
project = data.get("project") or {}
deps = project.get("dependencies") or []
if not deps:
    print("No [project].dependencies found in pyproject.toml.", file=sys.stderr)
    sys.exit(2)

pathlib.Path(sys.argv[2]).write_text("\n".join(deps) + "\n", encoding="utf-8")
'@

  python -c $py $PyProjectPath $OutPath
}

Push-Location (Join-Path $PSScriptRoot "..\infra")
try {
  $rg = terraform output -raw resource_group_name
  $app = terraform output -raw web_app_name
  if (-not $rg -or -not $app) {
    throw "Terraform outputs missing. Run 'terraform apply' in infra/ first."
  }
} finally {
  Pop-Location
}

$zipPath = New-TempZipPath
try {
  Push-Location (Join-Path $PSScriptRoot "..")

  if (Test-Path $zipPath) { Remove-Item -Force $zipPath }

  foreach ($p in @("src", "pyproject.toml")) {
    if (-not (Test-Path $p)) { throw "Missing required path: $p" }
  }

  # Oryx often treats `pyproject.toml` as Poetry unless a `requirements.txt` is present.
  # Generate requirements from `[project].dependencies` at deploy time to avoid committing
  # a second dependency manifest.
  $reqFinal = Join-Path (Get-Location) "requirements.txt"
  if (Test-Path $reqFinal) { Remove-Item -Force $reqFinal }
  New-RequirementsTxtFromPyProject -PyProjectPath "pyproject.toml" -OutPath $reqFinal

  $paths = @("src", "pyproject.toml", "requirements.txt")

  Compress-Archive -Path $paths -DestinationPath $zipPath -Force
  Pop-Location

  Write-Host "Deploying to Web App '$app' in RG '$rg'..."
  $deployOut = az webapp deploy --resource-group $rg --name $app --src-path $zipPath --type zip 2>&1
  $deployText = ($deployOut | Out-String)
  if ($LASTEXITCODE -ne 0) {
    # Zip deploy can return a transient 504 while the deployment continues asynchronously in Kudu.
    # In that case, treat it as "started" and point to the latest deployment details.
    if ($deployText -match "504" -or $deployText -match "GatewayTimeout") {
      Write-Warning "az webapp deploy returned 504 GatewayTimeout, but the deployment may still complete successfully."
      Write-Host "Check the latest deployment status here:"
      Write-Host ("https://{0}.scm.azurewebsites.net/api/deployments/latest" -f $app)
    } else {
      Write-Host $deployText
      throw "az webapp deploy failed (exit code $LASTEXITCODE)."
    }
  }

  Write-Host "Done."
} finally {
  if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
  # Clean up generated requirements file from repo root (if still present)
  $maybeReq = Join-Path (Join-Path $PSScriptRoot "..") "requirements.txt"
  if (Test-Path $maybeReq) { Remove-Item -Force $maybeReq }
}

