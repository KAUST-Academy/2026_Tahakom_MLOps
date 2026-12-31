# Tahakom MLOps course v6.4
# GPU node pool for an existing EKS cluster: tainted, labelled, scale-to-zero capable.
# Written by participants in C04.2 (starter/ has the TODO version); the cloud
# sandbox in platform/terraform/sandbox consumes this solution.

data "aws_partition" "current" {}

resource "aws_iam_role" "node" {
  name_prefix = "${var.cluster_name}-gpu-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

locals {
  base_policies = [
    "AmazonEKSWorkerNodePolicy",
    "AmazonEKS_CNI_Policy",
    "AmazonEC2ContainerRegistryReadOnly",
    "AmazonSSMManagedInstanceCore", # node shell for the C01.2 Xid drill without SSH keys
  ]
  policy_arns = concat(
    [for p in local.base_policies : "arn:${data.aws_partition.current.partition}:iam::aws:policy/${p}"],
    var.node_role_extra,
  )
}

resource "aws_iam_role_policy_attachment" "node" {
  for_each   = toset(local.policy_arns)
  role       = aws_iam_role.node.name
  policy_arn = each.value
}

resource "aws_eks_node_group" "gpu" {
  cluster_name           = var.cluster_name
  node_group_name_prefix = "gpu-"
  node_role_arn          = aws_iam_role.node.arn
  subnet_ids             = var.subnet_ids
  ami_type               = "AL2023_x86_64_NVIDIA" # driver + container toolkit preinstalled
  instance_types         = var.instance_types
  capacity_type          = var.capacity_type
  disk_size              = var.disk_gb

  scaling_config {
    desired_size = var.desired_size
    min_size     = 0
    max_size     = var.max_size
  }

  update_config {
    max_unavailable = 1
  }

  labels = {
    "course.mlops/pool"               = "gpu"
    "course.mlops/expected-gpu"       = var.gpu_product
    "nvidia.com/device-plugin.config" = var.sharing_mode
  }

  # Nothing lands on a GPU node unless it asks for one (C01.1 D2).
  taint {
    key    = "nvidia.com/gpu"
    value  = "present"
    effect = "NO_SCHEDULE"
  }

  tags = {
    "course.mlops/pool" = "gpu"
  }

  lifecycle {
    create_before_destroy = true
    # The autoscaler (or `kubectl scale`) owns desired_size after creation.
    ignore_changes = [scaling_config[0].desired_size]
  }

  depends_on = [aws_iam_role_policy_attachment.node]
}
