# Cloud sandbox (one per team)

One EKS cluster per team: two `m6i.large` CPU nodes and one `g6.xlarge`
(NVIDIA L4, 24 GB) GPU node group built from the C04.2 `gpu-node-pool` module.
Estimated cost while running: about USD 1.6 per hour per team. Check current
prices for your region before the cohort.

## Create (instructor, once per cohort)

```bash
# once: state bucket with versioning + SSE; set its name in backend.tf
cd platform/terraform/sandbox
cp -n team.tfvars.example team.tfvars        # team, region, classroom CIDR; no secrets
$EDITOR team.tfvars  # match TEAM, AWS_REGION and the classroom CIDRs
terraform init -backend-config="key=sandbox/$TEAM/terraform.tfstate"
terraform plan -var-file=team.tfvars -out plan.bin && terraform apply plan.bin
aws eks update-kubeconfig --name mlops-$TEAM --region "$AWS_REGION"
../../bootstrap.sh && ../../verify-platform.sh
```

## Park between lab days

Terraform ignores `desired_size` after creation, so parking does not create drift:

```bash
aws eks update-nodegroup-config --cluster-name mlops-$TEAM \
  --nodegroup-name "$(terraform output -raw gpu_node_group)" \
  --scaling-config minSize=0,maxSize=2,desiredSize=0
# next morning: desiredSize=1, then platform/verify-platform.sh
```

## Destroy (end of cohort)

```bash
terraform destroy -var-file=team.tfvars
```

Access: map each learner's IAM role to a namespace-scoped Role (an EKS access
entry with `AmazonEKSEditPolicy` scoped to the team namespaces) so only the
instructor holds cluster-admin. C01.1 shows why: quota and admission are
meaningless if every learner is cluster-admin.
Air-gapped or on-prem sites: see `../../AIRGAP.md`.

## Day 7 instructor profiles

Keep the Day 1 defaults for the earlier labs. Use a separate sandbox or review
node replacement, volume zones, instance availability and cost before switching.
For one L4 use `terraform plan -var-file=team.tfvars -var-file=day7-single.tfvars`.
For TP2 and DP2 use `terraform plan -var-file=team.tfvars -var-file=day7-multi.tfvars`.
Use the same variable files for the approved apply. Set gpu_desired to 1.
The multi profile has four L4s. Reserve two on one node for the exercise.
Check remaining requests and quota with the C07.1 preflight. Park the pool after use.
