<#
.SYNOPSIS
    Print the Foundry / Cognitive Services API key from Key Vault for local .env setup.
.DESCRIPTION
    Reads the Key Vault name from Terraform outputs under infra/, then runs az keyvault secret show
    for the foundry-api-key secret and echoes FOUNDRY_API_KEY=... (paste into .env).
.NOTES
    Prerequisites: terraform apply in infra/, Azure CLI (az login) with permission to read the secret.
.EXAMPLE
    .\scripts\get-foundry-key.ps1
#>

$ErrorActionPreference = "Stop"

Push-Location (Join-Path $PSScriptRoot "..\infra")
try {
  $rg = terraform output -raw resource_group_name
  $kv = terraform output -raw key_vault_name
  if (-not $rg -or -not $kv) {
    throw "Terraform outputs missing. Run 'terraform apply' in infra/ first."
  }

  Write-Host "Reading secret 'foundry-api-key' from Key Vault '$kv'..."
  $key = az keyvault secret show --vault-name $kv --name "foundry-api-key" --query value -o tsv
  if (-not $key) {
    throw "Secret not found or empty."
  }

  Pop-Location
  Write-Host ""
  Write-Host "Set this in your .env:"
  Write-Host ("FOUNDRY_API_KEY=" + $key)
} finally {
  Pop-Location -ErrorAction SilentlyContinue
}

