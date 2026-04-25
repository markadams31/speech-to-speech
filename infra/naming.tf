# Registry module (not a separate provider): consistent Azure name lengths and slugs.
# https://registry.terraform.io/modules/Azure/naming/azurerm/latest
module "naming" {
  source  = "Azure/naming/azurerm"
  version = "~> 0.4"

  suffix = [var.project_name, var.environment]
}
