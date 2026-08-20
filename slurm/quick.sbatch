#!/bin/bash
#SBATCH --job-name=msd-quick
#SBATCH --array=0-39%40
#SBATCH --partition=serc,owners
#SBATCH --requeue
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=04:00:00
#SBATCH --output=/scratch/users/jnwagwu/msd2/slurm_logs/%A/s%a.out
#SBATCH --open-mode=append

set -euo pipefail

N_SHARDS=${N_SHARDS:-40}
BATCH_SIZE=${BATCH_SIZE:-50}
IMAGE=/home/users/jnwagwu/images/nvim_cuda.sif
REPO=/home/groups/risheej/jnwagwu/fpopt/msd2

apptainer exec \
  --bind /scratch,/home/groups/risheej,/home/users/jnwagwu \
  "$IMAGE" \
  bash -c "cd $REPO && uv run ms tr quick-shard \
    --shard $SLURM_ARRAY_TASK_ID \
    --n-shards $N_SHARDS \
    --workers $SLURM_CPUS_PER_TASK \
    --batch-size $BATCH_SIZE"
