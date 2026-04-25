resource "azurerm_service_plan" "main" {
  name                = module.naming.app_service_plan.name_unique
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags

  os_type  = "Linux"
  sku_name = var.app_service_sku
}

resource "azurerm_linux_web_app" "api" {
  name                = module.naming.app_service.name_unique
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  service_plan_id     = azurerm_service_plan.main.id
  tags                = local.tags

  https_only = true

  identity {
    type = "SystemAssigned"
  }

  app_settings = {
    AZURE_REGION          = azurerm_resource_group.main.location
    FOUNDRY_RESOURCE_NAME = azurerm_cognitive_account.foundry.name

    # Keep this aligned with Terraform `var.environment` (and the naming suffix).
    ENVIRONMENT = var.environment

    # Used to validate browser WebSocket Origins against the deployed site URL.
    PUBLIC_WEB_URL = local.webapp_public_origin

    # Comma-separated list (kept explicit for clarity in App Service configuration).
    ALLOWED_WEBSOCKET_ORIGINS = local.webapp_public_origin

    # Oryx build during zip deploy.
    SCM_DO_BUILD_DURING_DEPLOYMENT = "true"

    # Ensure the App Service container knows which port to route to.
    WEBSITES_PORT = "8000"
    PORT          = "8000"

    # Base endpoint from Voice Live docs (includes api-version; app adds `model`).
    VOICE_LIVE_WS_ENDPOINT = local.voice_live_ws_endpoint

    # Resolved at runtime via the web app managed identity (Key Vault Secrets User).
    FOUNDRY_API_KEY = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.foundry_api_key.versionless_id})"
  }

  site_config {
    websockets_enabled = true

    # App Service pings this path; `eviction_time_in_min` is co-required (range 2-10).
    health_check_path                 = "/health"
    health_check_eviction_time_in_min = 2

    # Oryx often extracts the built app under /tmp/...; cwd is that app dir, not wwwroot (see Live Log Stream).
    # Use relative `src` so `api.*` imports resolve whether the tree lives under wwwroot or the Oryx extract path.
    app_command_line = "gunicorn --chdir src -k uvicorn.workers.UvicornWorker -w 1 -b 0.0.0.0:8000 api.main:app"

    application_stack {
      python_version = var.python_version
    }
  }
}

