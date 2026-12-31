# Tahakom MLOps course v6.4
output "node_group_name" {
  value = aws_eks_node_group.gpu.node_group_name
}

output "node_role_arn" {
  value = aws_iam_role.node.arn
}
