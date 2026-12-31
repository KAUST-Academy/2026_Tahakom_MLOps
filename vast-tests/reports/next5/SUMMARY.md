# Test run next5

| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |
|---|---|---|---|---|---|---|
| 2 NVIDIA GeForce RTX 4090 | 580.95.05 | 46 | 98 GB | 609 GB | 28.1.1 | Ubuntu 22.04.5 LTS |

| Lab | Result | Passed | Failed | Skipped | Peak GPU GB | Report |
|---|---|---|---|---|---|---|
| SETUP Vast.ai VM, 2 x RTX 4090 | PASSED | 1 | 0 | 0 | 0.0 | [SETUP.md](SETUP.md) |
| C05.1 Serving platform comparison | FAILED | 5 | 2 | 2 | 0.9 | [C05.1.md](C05.1.md) |
| C05.2 Secure serving | FAILED | 5 | 2 | 0 | 0.9 | [C05.2.md](C05.2.md) |

## Every step that failed

| Lab | Step | What | Result | Expected problem |
|---|---|---|---|---|
| C05.1 | 2 | Triton, CPU | FAIL | **no, new** |
| C05.1 | 3 | KServe | FAIL | **no, new** |
| C05.2 | 1a | Triton Model Analyzer, as in the README | FAIL | the sdk image has no server, ma.yaml asks for local launch mode |
| C05.2 | 1b | Model Analyzer in docker launch mode | FAIL | **no, new** |
