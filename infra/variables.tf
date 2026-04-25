variable "subscription_id" {
  type        = string
  description = "Azure subscription ID for the azurerm provider."
}

variable "location" {
  type        = string
  description = "Azure region for resources."
  default     = "australiaeast"
}

variable "project_name" {
  type        = string
  description = "Short name used in resource naming (lowercase; Azure/naming suffix rules)."
  default     = "speech2speech"

  validation {
    condition     = var.project_name == lower(var.project_name) && can(regex("^[a-z0-9-]+$", var.project_name))
    error_message = "project_name must be lowercase letters, digits, or hyphens only."
  }
}

variable "environment" {
  type        = string
  description = "Environment suffix (e.g. dev, prod). Lowercase only."
  default     = "dev"

  validation {
    condition     = var.environment == lower(var.environment) && can(regex("^[a-z0-9-]+$", var.environment))
    error_message = "environment must be lowercase letters, digits, or hyphens only."
  }
}

variable "app_service_sku" {
  type        = string
  description = "App Service plan SKU (Linux)."
  default     = "B1"
}

variable "python_version" {
  type        = string
  description = "Python version for the Linux Web App runtime."
  default     = "3.12"
}
