# Tahakom MLOps course v6.7
# C04.2 Step 1: complete this module. Read ../../../solution only after the review.
# The node role and its policies are given; the node group is yours.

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

resource "aws_iam_role_policy_attachment" "node" {
  for_each = toset([
    "AmazonEKSWorkerNodePolicy", "AmazonEKS_CNI_Policy",
    "AmazonEC2ContainerRegistryReadOnly", "AmazonSSMManagedInstanceCore",
  ])
  role       = aws_iam_role.node.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/${each.value}"
}

resource "aws_eks_node_group" "gpu" {
  cluster_name           = var.cluster_name
  node_group_name_prefix = "gpu-"
  node_role_arn          = aws_iam_role.node.arn
  subnet_ids             = var.subnet_ids
  instance_types         = var.instance_types

  # TODO 1: choose the AMI type that ships the NVIDIA driver and container toolkit (AL2023).
  # TODO 2: scaling_config with min_size = 0 so the pool can be parked between lab days.
  # TODO 3: labels: course.mlops/pool=gpu and nvidia.com/device-plugin.config=var.sharing_mode
  # TODO 4: a NO_SCHEDULE taint nvidia.com/gpu=present so only GPU workloads land here.
  # TODO 5: lifecycle: ignore changes to desired_size (who owns it after creation, and why?)

  depends_on = [aws_iam_role_policy_attachment.node]
}
