#!/bin/bash
set -euo pipefail

IMAGE=/home/users/jnwagwu/images/nvim_cuda.sif
REPO=/home/groups/risheej/jnwagwu/fpopt/msd2
BINDS=/scratch,/home/groups/risheej,/home/users/jnwagwu
N_SHARDS=50
CONCURRENT=20
QUICK_SHARDS=40
QUICK_CONCURRENT=40
LOGS=/scratch/users/jnwagwu/msd2/slurm_logs

# ml system apptainer
run_in_image() { apptainer exec --bind "$BINDS" "$IMAGE" bash -c "cd $REPO && $1"; }

case "${1:-launch}" in
launch)
  # assumes `ms tr preprocess` has already been run; skip it here.
  # reset previous run: processed dirs, all shard redun dbs, and batch reports.
  mkdir -p "$LOGS"
  run_in_image "uv run ms tr clrp"

  last=$((N_SHARDS - 1))
  array_id=$(sbatch --parsable \
    --array=0-${last}%${CONCURRENT} \
    --export=ALL,N_SHARDS=$N_SHARDS \
    "$REPO/slurm/run.sbatch")

  # SLURM opens --output (slurm_logs/<array_id>/s<task>.out) before the job runs
  # and won't create the dir, so make it now that we know the array id.
  mkdir -p "$LOGS/$array_id"

  echo "submitted array $array_id ($N_SHARDS shards, <=$CONCURRENT concurrent)."
  echo "  logs: $LOGS/$array_id/s<shard>.out"
  echo "when it finishes, merge separately with:  bash slurm/launch.sh merge"
  ;;
merge)
  run_in_image "uv run ms tr merge"
  ;;
quick)
  # re-run E+ (summer period, no images) on the previously-succeeded units.
  # NO clrp: the reconciled geometry + success list from the main run must survive.
  mkdir -p "$LOGS"
  last=$((QUICK_SHARDS - 1))
  array_id=$(sbatch --parsable \
    --array=0-${last}%${QUICK_CONCURRENT} \
    --export=ALL,N_SHARDS=$QUICK_SHARDS \
    "$REPO/slurm/quick.sbatch")
  mkdir -p "$LOGS/$array_id"
  echo "submitted quick array $array_id ($QUICK_SHARDS shards, <=$QUICK_CONCURRENT concurrent) over succeeded units."
  echo "  logs: $LOGS/$array_id/s<shard>.out"
  ;;
export)
  # copy each succeeded unit's model dir into a dated complete_msd folder at /scratch root.
  run_in_image "uv run ms tr export-models"
  echo "exported succeeded models to /scratch/users/jnwagwu/msd2/complete_msd_$(date +%y%m%d)"
  ;;
*)
  echo "usage: $0 [launch|merge|quick|export]" >&2
  exit 1
  ;;
esac
