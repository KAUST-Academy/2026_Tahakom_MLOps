# Lab runners for the Vast.ai VM

One script per lab runs every step a script can run and writes a report. For our tests only: the cleaning commit removes this folder
and `VAST_NOTES.md` when all labs are clean.

```bash
git clone -b online-labs-tested https://github.com/KAUST-Academy/2026_Tahakom_MLOps.git
cd 2026_Tahakom_MLOps/vast-tests
tmux                                   # the run survives a lost SSH connection
bash run_all.sh                        # prepare the VM, then all 23 labs
bash run_all.sh C03.1 C03.2            # only these labs
bash run_all.sh --from C05.1           # from this lab to the end
STEPS="1c 3" bash labs/C03.1.sh        # only these steps of one lab
QUICK=1 bash labs/C05.1.sh             # short load tests
```

After a fix: `git pull`, then run that lab again.

- The labs run in a copy, `~/lab-work/Code`; the clone stays clean.
- A failed step never stops the run. Steps and labs that need its result are marked `SKIP` or `BLOCKED`, with the reason.
- Steps run as the README writes them. Where we expect a problem, a second step (`1b`, `1c`) runs the corrected version.
- The running step shows its last lines; they disappear when it ends. The full log is in `reports/RUN/logs/`. Ctrl+C stops the run.
- `net_watch.sh` runs beside every script: Docker and the kind nodes hang on a stalled download, this restarts it.
- Every step records its peak GPU memory; each lab says whether it fits a 24 GB card.
- `MANUAL`: reading, GitHub or a decision; a script cannot do it.

Reports to the PC (PowerShell, main repo folder):

```powershell
scp -r -P PORT root@ADDRESS:2026_Tahakom_MLOps/vast-tests/reports vast-tests\
```

| File | What |
|---|---|
| `reports/RUN/SUMMARY.md` | every lab, every failed step, expected or new. Read this first |
| `reports/RUN/C03.1.md` | one lab: commands, failing line, errors, end of the log, state of the GPUs and the cluster |
| `reports/RUN/logs/` | full logs |
