#!/bin/bash
#SBATCH --job-name=msd-run
#SBATCH --partition=serc,owners
#SBATCH --requeue
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=3:00:00
#SBATCH --output=/scratch/users/jnwagwu/msd2/slurm_logs/%A/s%a.out
#SBATCH --open-mode=append

set -euo pipefail

CNAME=${1:-test}

IMAGE=/home/users/jnwagwu/images/nvim_cuda.sif
REPO=/home/groups/risheej/jnwagwu/fpopt/msd2

apptainer exec \
  --bind /scratch,/home/groups/risheej,/home/users/jnwagwu \
  "$IMAGE" \
  bash -c "cd $REPO && uv run ms tr run \
    --workers $SLURM_CPUS_PER_TASK \
    --cname $CNAME"
