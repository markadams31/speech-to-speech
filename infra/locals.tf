locals {
  # Keep tagging consistent across resources (helpful for cost allocation + portfolio demos).
  tags = {
    project     = var.project_name
    environment = var.environment
    repo        = "speech-to-speech"
  }

  # Single source of truth for the Voice Live base URL used by the app + outputs.
  voice_live_ws_endpoint = "wss://${azurerm_cognitive_account.foundry.custom_subdomain_name}.services.ai.azure.com/voice-live/realtime?api-version=2025-10-01"

  # Default App Service public origin (matches `default_hostname` for the default azurewebsites.net domain).
  webapp_public_origin = "https://${module.naming.app_service.name_unique}.azurewebsites.net"
}
