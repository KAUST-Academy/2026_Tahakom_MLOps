// Tahakom MLOps course v6.7
// Minimal CUDA workload for the probe: proves the kernel actually ran on the
// injected device and reports the runtime/driver versions it saw.
#include <cstdio>
#include <cuda_runtime.h>

__global__ void add(const float* a, const float* b, float* c, int n) {
  int i = blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) c[i] = a[i] + b[i];
}

#define CHECK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { \
  printf("{\"ok\": false, \"error\": \"%s\", \"call\": \"%s\"}\n", cudaGetErrorString(e), #x); return 2; } } while (0)

int main() {
  int driver = 0, runtime = 0, dev = 0;
  CHECK(cudaDriverGetVersion(&driver));
  CHECK(cudaRuntimeGetVersion(&runtime));
  if (driver < runtime) {
    // Same condition as "CUDA driver version is insufficient for CUDA runtime version".
    printf("{\"ok\": false, \"error\": \"driver API %d older than runtime %d\"}\n", driver, runtime);
    return 3;
  }
  CHECK(cudaGetDevice(&dev));
  cudaDeviceProp p;
  CHECK(cudaGetDeviceProperties(&p, dev));
  const int n = 1 << 20;
  float *a, *b, *c;
  CHECK(cudaMallocManaged(&a, n * sizeof(float)));
  CHECK(cudaMallocManaged(&b, n * sizeof(float)));
  CHECK(cudaMallocManaged(&c, n * sizeof(float)));
  for (int i = 0; i < n; ++i) { a[i] = 1.0f; b[i] = 2.0f; }
  add<<<(n + 255) / 256, 256>>>(a, b, c, n);
  CHECK(cudaGetLastError());
  CHECK(cudaDeviceSynchronize());
  int bad = 0;
  for (int i = 0; i < n; ++i) bad += (c[i] != 3.0f);
  printf("{\"ok\": %s, \"device\": \"%s\", \"cc\": \"%d.%d\", \"driver_api\": %d, \"runtime\": %d, \"errors\": %d}\n",
         bad ? "false" : "true", p.name, p.major, p.minor, driver, runtime, bad);
  return bad ? 1 : 0;
}
