# Tahakom MLOps course v6.5
variable "cluster_name" {
  type = string
}

variable "subnet_ids" {
  description = "Private subnets for the GPU nodes"
  type        = list(string)
}

variable "instance_types" {
  type    = list(string)
  default = ["g6.xlarge"]
  validation {
    condition     = alltrue([for t in var.instance_types : can(regex("^(g4dn|g5|g6|g6e|p4d|p5)\\.", t))])
    error_message = "instance_types must be NVIDIA GPU families (g4dn, g5, g6, g6e, p4d, p5)"
  }
}

variable "capacity_type" {
  type    = string
  default = "ON_DEMAND"
  validation {
    condition     = contains(["ON_DEMAND", "SPOT"], var.capacity_type)
    error_message = "capacity_type must be ON_DEMAND or SPOT"
  }
}

variable "desired_size" {
  type    = number
  default = 1
}

variable "max_size" {
  description = "Cost guardrail: a reviewed change is needed to go above 4"
  type        = number
  default     = 2
  validation {
    condition     = var.max_size >= 1 && var.max_size <= 4
    error_message = "max_size must be between 1 and 4 in the course sandbox"
  }
}

variable "disk_gb" {
  description = "Root volume; container images with CUDA are large"
  type        = number
  default     = 100
}

variable "gpu_product" {
  description = "Expected nvidia.com/gpu.product, recorded as a label for verification"
  type        = string
  default     = "NVIDIA-L4"
}

variable "sharing_mode" {
  description = "Device plugin profile from the GPU Operator config (C01.1 step 4)"
  type        = string
  default     = "exclusive"
  validation {
    condition     = contains(["exclusive", "time-sliced-4"], var.sharing_mode)
    error_message = "sharing_mode must be exclusive or time-sliced-4"
  }
}

variable "node_role_extra" {
  description = "Extra IAM policy ARNs for the node role"
  type        = list(string)
  default     = []
}
