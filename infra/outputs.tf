output "resource_group_name" {
  description = "Name of the main resource group."
  value       = azurerm_resource_group.main.name
}

output "resource_group_id" {
  description = "ID of the main resource group."
  value       = azurerm_resource_group.main.id
}

output "location" {
  description = "Azure region used for the resource group."
  value       = azurerm_resource_group.main.location
}

output "foundry_account_name" {
  description = "Name of the Microsoft Foundry (Azure AI Services) account."
  value       = azurerm_cognitive_account.foundry.name
}

output "foundry_endpoint" {
  description = "Endpoint for the Foundry account."
  value       = azurerm_cognitive_account.foundry.endpoint
}

output "voice_live_ws_endpoint" {
  description = "Voice Live WebSocket endpoint base URL (includes api-version; app adds model)."
  value       = local.voice_live_ws_endpoint
}

output "app_service_plan_name" {
  description = "Name of the App Service plan."
  value       = azurerm_service_plan.main.name
}

output "web_app_name" {
  description = "Name of the Linux Web App (API host)."
  value       = azurerm_linux_web_app.api.name
}

output "web_app_default_hostname" {
  description = "Default hostname for the Web App."
  value       = azurerm_linux_web_app.api.default_hostname
}

output "web_app_url" {
  description = "Base URL for the deployed web app."
  value       = "https://${azurerm_linux_web_app.api.default_hostname}"
}

output "key_vault_name" {
  description = "Name of the Key Vault."
  value       = azurerm_key_vault.main.name
}

output "key_vault_id" {
  description = "Resource ID of the Key Vault."
  value       = azurerm_key_vault.main.id
}

output "key_vault_secret_name_foundry_api_key" {
  description = "Name of the secret holding the Foundry / Cognitive Services API key."
  value       = azurerm_key_vault_secret.foundry_api_key.name
}

output "log_analytics_workspace_name" {
  description = "Name of the Log Analytics workspace receiving diagnostic logs/metrics."
  value       = azurerm_log_analytics_workspace.main.name
}

output "log_analytics_workspace_id" {
  description = "Resource ID of the Log Analytics workspace."
  value       = azurerm_log_analytics_workspace.main.id
}
