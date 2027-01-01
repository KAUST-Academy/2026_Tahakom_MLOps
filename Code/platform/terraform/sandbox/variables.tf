# Tahakom MLOps course v6.6
variable "team" {
  description = "Short team id, used in names and cost tags (e.g. t01)"
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9-]{2,12}$", var.team))
    error_message = "team must be 2-12 lowercase letters, digits or dashes"
  }
}

variable "region" {
  description = "Cloud region; pick the closest region with L4 (g6) capacity"
  type        = string
  default     = "eu-central-1"
}

variable "cost_center" {
  type    = string
  default = "mlops-course"
}

variable "kubernetes_version" {
  type    = string
  default = "1.34"
}

variable "admin_cidrs" {
  description = "CIDRs allowed to reach the API server (classroom egress IPs)"
  type        = list(string)
}

variable "cpu_instance_type" {
  type    = string
  default = "m6i.large"
}

variable "gpu_instance_type" {
  description = "g6.xlarge = 1x NVIDIA L4 24 GB. Use g5.xlarge (A10G) if L4 is unavailable"
  type        = string
  default     = "g6.xlarge"
}

variable "gpu_product" {
  description = "Value of the nvidia.com/gpu.product label expected on the pool"
  type        = string
  default     = "NVIDIA-L4"
}

variable "gpu_desired" {
  type    = number
  default = 1
}

variable "gpu_max" {
  type    = number
  default = 2
}
