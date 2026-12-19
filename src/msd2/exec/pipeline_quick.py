from dataclasses import replace
from pathlib import Path

import polars as pl
from redun import File, catch, task
from utils4plans.io import read_json

from msd2.config import MSDConfigSchema
from msd2.ep2.full_layout import FullLayout
from msd2.ep2.model import layout_to_idf
from msd2.exec.logs import log_to_file
from msd2.exec.pipeline import CaseOutcome, record_failure, summarize_batch
from msd2.readin.interfaces import MSDSchema
from msd2.run.dataset_paths import DatasetPaths, UnitPaths

redun_namespace = "msd2"


def read_succeeded_unit_ids(paths: DatasetPaths, shards: bool = False) -> list[int]:
    report_dir = paths.root / "batch_reports"
    pattern = "shard*_bix*.json" if shards else "bix*.json"
    succeeded: list[int] = []
    for report_path in sorted(report_dir.glob(pattern)):
        succeeded.extend(read_json(report_path)["succeeded"])
    return sorted(succeeded)


@task()
def build_and_run_quick(
    reconciled: File, unit_df: File, up: UnitPaths, config: MSDConfigSchema
) -> CaseOutcome:
    with log_to_file(up.eplus.log):
        layout = FullLayout(
            Path(reconciled.path),
            up.process.angle,
            int(up.unit_id),
            MSDSchema.cast(pl.read_parquet(unit_df.path)),
        )
        run_config = replace(config, save_loc=up.eplus.case)
        case = layout_to_idf(layout, run_config)
        case.save_and_run(save=True, run=True, verbose="s")
    return CaseOutcome(int(up.unit_id), "succeeded", "", str(up.eplus.case))


def process_case(up: UnitPaths, config: MSDConfigSchema):
    reconciled = File(str(up.process.reconciled))
    unit_df = File(str(up.pre_process.unit_df))
    outcome = build_and_run_quick(reconciled, unit_df, up, config)
    return catch(outcome, Exception, record_failure.partial(unit_id=int(up.unit_id)))


@task(cache=False)
def process_batch_quick(
    unit_ids: list[int],
    paths: DatasetPaths,
    config: MSDConfigSchema,
    batch_ix: int,
    report_label: str,
) -> dict:
    outcomes = [process_case(paths.unit(unit_id), config) for unit_id in unit_ids]
    return summarize_batch(outcomes, paths, batch_ix, report_label)
