# Tahakom MLOps course v6.4
# Remote state with native S3 locking (Terraform >= 1.10). The instructor creates
# the bucket once per cohort with versioning and SSE enabled; each team uses its
# own key. Local state is not allowed: C04.2 depends on locked shared state.
terraform {
  backend "s3" {
    bucket       = "REPLACE-mlops-course-tfstate"
    key          = "sandbox/TEAM/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}
