# syntax=docker/dockerfile:1.7
# Tahakom MLOps course v6.5
# Course GPU probe image: multi-stage so participants can compare the devel and
# runtime layers (step 1). Pin base images by digest before delivery:
#   docker buildx imagetools inspect nvidia/cuda:12.8.1-cudnn-devel-ubuntu24.04
ARG CUDA_VERSION=12.8.1
ARG UBUNTU=ubuntu24.04

# ---- build stage: full toolkit, nvcc, headers (~8 GB) -------------------------
FROM nvidia/cuda:${CUDA_VERSION}-cudnn-devel-${UBUNTU} AS build
WORKDIR /src
COPY vector_add.cu .
# sm_75 (T4), sm_80 (A100), sm_86 (A10G), sm_89 (L4/L40S), sm_90 (H100) + PTX for newer GPUs
RUN nvcc -O2 -o vector_add vector_add.cu \
      -gencode arch=compute_75,code=sm_75 -gencode arch=compute_80,code=sm_80 \
      -gencode arch=compute_86,code=sm_86 -gencode arch=compute_89,code=sm_89 \
      -gencode arch=compute_90,code=[sm_90,compute_90]

# ---- runtime stage: only the CUDA runtime libraries (~1.5-3 GB) -----------------
FROM nvidia/cuda:${CUDA_VERSION}-cudnn-runtime-${UBUNTU} AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home probe
COPY --from=build /src/vector_add /usr/local/bin/vector_add
COPY gpu_probe.py /usr/local/bin/gpu_probe.py
USER 10001
# The probe needs the GPU via the NVIDIA runtime / CDI; it never bundles a driver.
ENV NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility
ENTRYPOINT ["python3", "/usr/local/bin/gpu_probe.py"]
