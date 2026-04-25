data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "main" {
  name                       = module.naming.key_vault.name_unique
  location                   = azurerm_resource_group.main.location
  resource_group_name        = azurerm_resource_group.main.name
  tags                       = local.tags
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  soft_delete_retention_days = 7
  purge_protection_enabled   = false

  rbac_authorization_enabled = true
}

# Lets whoever runs `terraform apply` manage secrets in this vault (your user or deploy SP).
resource "azurerm_role_assignment" "key_vault_admin_deployers" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Administrator"
  principal_id         = data.azurerm_client_config.current.object_id
}

resource "azurerm_key_vault_secret" "foundry_api_key" {
  name         = "foundry-api-key"
  value        = azurerm_cognitive_account.foundry.primary_access_key
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_role_assignment.key_vault_admin_deployers]
}

resource "azurerm_role_assignment" "web_app_key_vault_secrets_user" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_linux_web_app.api.identity[0].principal_id

  depends_on = [
    azurerm_linux_web_app.api,
    azurerm_key_vault.main,
  ]
}
