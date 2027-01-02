# Tahakom MLOps course v6.7
output "cluster_name" {
  value = module.eks.cluster_name
}

output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}

output "gpu_node_group" {
  value = module.gpu_pool.node_group_name
}
