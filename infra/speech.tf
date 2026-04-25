resource "azurerm_cognitive_account" "foundry" {
  name                = module.naming.cognitive_account.name_unique
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags

  # Microsoft Foundry resource (Azure AI Services). Voice Live is optimized for this.
  kind     = "AIServices"
  sku_name = "S0"

  identity {
    type = "SystemAssigned"
  }

  # Enables Foundry projects/agent integration capabilities.
  project_management_enabled = true

  # Produces the `*.services.ai.azure.com` style endpoints used for Foundry auth flows.
  # Must be globally unique within the Cognitive Services DNS namespace.
  custom_subdomain_name = module.naming.cognitive_account.name_unique
}

