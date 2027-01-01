# Tahakom MLOps course v6.5
# CPU / offline route, Step 2: plan the module you wrote without an AWS account.
# The provider gets fake keys and skips every call to AWS, so `terraform plan` shows what
# the module WOULD create (6 resources with the solution module). Nothing is applied.
#
#   cd starter/terraform/plan-offline
#   terraform init -backend=false
#   terraform plan -no-color | tee ../../../plan.txt
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.95"
    }
  }
}

provider "aws" {
  region                      = "eu-west-1"
  access_key                  = "offline"
  secret_key                  = "offline"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

module "gpu_pool" {
  source       = "../modules/gpu-node-pool"
  cluster_name = "course-offline"
  subnet_ids   = ["subnet-00000000", "subnet-11111111"]
}
