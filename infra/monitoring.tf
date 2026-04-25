resource "azurerm_log_analytics_workspace" "main" {
  name                = module.naming.log_analytics_workspace.name_unique
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags

  sku               = "PerGB2018"
  retention_in_days = 30
}

# Diagnostic categories vary slightly by resource kind; query them at plan time so
# Terraform stays valid if Azure adds/removes a category.
data "azurerm_monitor_diagnostic_categories" "web_app" {
  resource_id = azurerm_linux_web_app.api.id
}

data "azurerm_monitor_diagnostic_categories" "foundry" {
  resource_id = azurerm_cognitive_account.foundry.id
}

resource "azurerm_monitor_diagnostic_setting" "web_app" {
  name                       = "diag-to-law"
  target_resource_id         = azurerm_linux_web_app.api.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  dynamic "enabled_log" {
    for_each = data.azurerm_monitor_diagnostic_categories.web_app.log_category_types
    content {
      category = enabled_log.value
    }
  }

  enabled_metric {
    category = "AllMetrics"
  }
}

resource "azurerm_monitor_diagnostic_setting" "foundry" {
  name                       = "diag-to-law"
  target_resource_id         = azurerm_cognitive_account.foundry.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  dynamic "enabled_log" {
    for_each = data.azurerm_monitor_diagnostic_categories.foundry.log_category_types
    content {
      category = enabled_log.value
    }
  }

  enabled_metric {
    category = "AllMetrics"
  }
}
