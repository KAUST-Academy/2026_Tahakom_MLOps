# Tahakom MLOps course v6.6
# Per-team cloud sandbox: one EKS cluster, two CPU nodes, one NVIDIA L4 node pool.
# Estimated cost while running: about USD 1.6/hour per team (g6.xlarge + 2x m6i.large + EKS).
# Park the GPU pool between lab days (Terraform ignores desired_size after creation):
#   aws eks update-nodegroup-config --cluster-name mlops-<team> --nodegroup-name $(terraform output -raw gpu_node_group) \
#     --scaling-config minSize=0,maxSize=2,desiredSize=0
#
#   cd platform/terraform/sandbox
#   cp team.tfvars.example team.tfvars           # set team, region (committed: no secrets)
#   terraform init && terraform plan -var-file=team.tfvars -out plan.bin && terraform apply plan.bin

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
  region = var.region
  default_tags {
    tags = {
      course      = "mlops"
      team        = var.team
      cost-center = var.cost_center
      managed-by  = "terraform"
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name = "mlops-${var.team}"
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)
}

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.21"

  name               = local.name
  cidr               = "10.42.0.0/16"
  azs                = local.azs
  private_subnets    = ["10.42.0.0/19", "10.42.32.0/19"]
  public_subnets     = ["10.42.128.0/20", "10.42.144.0/20"]
  enable_nat_gateway = true
  single_nat_gateway = true

  private_subnet_tags = { "kubernetes.io/role/internal-elb" = 1 }
  public_subnet_tags  = { "kubernetes.io/role/elb" = 1 }
}

module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.37"

  cluster_name                             = local.name
  cluster_version                          = var.kubernetes_version
  cluster_endpoint_public_access           = true
  cluster_endpoint_public_access_cidrs     = var.admin_cidrs
  enable_cluster_creator_admin_permissions = true
  vpc_id                                   = module.vpc.vpc_id
  subnet_ids                               = module.vpc.private_subnets

  cluster_addons = {
    coredns    = {}
    kube-proxy = {}
    vpc-cni = {
      # NetworkPolicy enforcement for the tenant-boundary step in C01.1
      configuration_values = jsonencode({ enableNetworkPolicy = "true" })
    }
    eks-pod-identity-agent = {}
    aws-ebs-csi-driver     = { most_recent = true }
  }

  eks_managed_node_groups = {
    cpu = {
      ami_type       = "AL2023_x86_64_STANDARD"
      instance_types = [var.cpu_instance_type]
      min_size       = 2
      max_size       = 4
      desired_size   = 2
      labels         = { "course.mlops/pool" = "cpu" }
    }
  }
}

# The GPU pool is the same module participants write in lab C04.2.
module "gpu_pool" {
  source = "../../../labs/C04.2-gpu-infrastructure-delivery/solution/terraform/modules/gpu-node-pool"

  cluster_name    = module.eks.cluster_name
  subnet_ids      = module.vpc.private_subnets
  instance_types  = [var.gpu_instance_type]
  desired_size    = var.gpu_desired
  max_size        = var.gpu_max
  gpu_product     = var.gpu_product
  sharing_mode    = "exclusive"
  node_role_extra = []
}
