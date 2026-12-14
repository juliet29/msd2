import os
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from cyclopts import App
from loguru import logger
from rich.pretty import pretty_repr
from tqdm import tqdm
from utils4plans.io import make_dir, read_json, write_json

from msd2.config import MSDConfig
from msd2.exec.execution import run_batch
from msd2.exec.pipeline import CATEGORY_ORDER
from msd2.exec.pipeline_quick import process_batch_quick, read_succeeded_unit_ids
from msd2.paths import MSD_CONFIG_PATH, ProjectPaths
from msd2.run.dataset import DataLoader, Dataset
from msd2.run.dataset_paths import DatasetPaths

totalrun = App("tr")

PATH = ProjectPaths.data.test_msd
SUMMER_CONFIG_PATH = MSD_CONFIG_PATH.parent / "summer.yaml"
BATCH_SIZE = 10
WORKERS = os.cpu_count() or 4


@totalrun.command()
def preprocess(n: int | None = None):
    shutil.rmtree(PATH, ignore_errors=True)
    make_dir(PATH)
    dataset = Dataset(PATH)

    artifacts_path = ProjectPaths.data.base / "unit_ids.csv"
    dataset.downselect(artifacts_path, n=n)

    dataset.pre_process()


@totalrun.command()
def clrp():
    dp = DatasetPaths(PATH)
    shutil.rmtree(dp.processed, ignore_errors=True)
    shutil.rmtree(dp.redun_db.parent, ignore_errors=True)
    shutil.rmtree(dp.root / "batch_reports", ignore_errors=True)
    make_dir(dp.processed)


@totalrun.command()
def run(workers: int = WORKERS):
    loader = DataLoader(Dataset(PATH), BATCH_SIZE)
    n_batches = len(loader)
    config = MSDConfig(MSD_CONFIG_PATH).config
    divider = "=" * 70
    total_succeeded = 0
    total_run = 0

    for batch_ix in range(n_batches):
        unit_ids = loader.get_batch_by_ix(batch_ix)
        summary = run_batch(unit_ids, PATH, config, batch_ix, workers)

        logger.info(pretty_repr(summary["cases_by_category"]))
        logger.info(pretty_repr(summary["failure_summary"]))

        total_succeeded += len(summary["succeeded"])
        total_run += summary["n_cases"]
        completed = batch_ix + 1
        logger.success(divider)
        logger.success(
            f"  {completed}/{n_batches} batches completed ({completed / n_batches:.1%})"
        )
        logger.success(f"  {total_succeeded}/{total_run} cases succeeded")
        logger.success(divider)


@totalrun.command()
def run_shard(shard: int, n_shards: int, workers: int = WORKERS, BATCH_SIZE: int = 50):
    shard_ids = Dataset(PATH).true_ids[shard::n_shards]
    config = MSDConfig(MSD_CONFIG_PATH).config
    shard_db = DatasetPaths(PATH).redun_db.parent / f"shard{shard}.db"
    batches = [
        shard_ids[i : i + BATCH_SIZE] for i in range(0, len(shard_ids), BATCH_SIZE)
    ]

    total_succeeded = 0
    total_run = 0

    def run_and_log(batch_ix: int, batch: list[int]) -> None:
        nonlocal total_succeeded, total_run
        try:
            summary = run_batch(
                batch,
                PATH,
                config,
                batch_ix,
                workers,
                redun_db=shard_db,
                report_label=f"shard{shard}_bix{batch_ix}",
            )
        except Exception as error:
            logger.error(f"[shard {shard}] batch {batch_ix} failed: {error!r}; continuing")
            return
        total_succeeded += len(summary["succeeded"])
        total_run += summary["n_cases"]
        logger.success(
            f"[shard {shard}] {batch_ix + 1}/{len(batches)} batches | "
            f"{total_succeeded}/{total_run} cases succeeded"
        )

    for batch_ix, batch in enumerate(batches):
        run_and_log(batch_ix, batch)


@totalrun.command()
def merge(pattern: str = "shard*_bix*.json", out_name: str = "merged.json"):
    report_dir = DatasetPaths(PATH).root / "batch_reports"
    reports = sorted(report_dir.glob(pattern))

    units_by_category: dict[str, list[int]] = defaultdict(list)
    for report_path in reports:
        for category, unit_ids in read_json(report_path)["cases_by_category"].items():
            units_by_category[category].extend(unit_ids)

    cases_by_category = {
        category: sorted(units_by_category[category])
        for category in CATEGORY_ORDER
        if category in units_by_category
    }
    summary = {cat: len(ids) for cat, ids in cases_by_category.items()}
    total = sum(summary.values())
    succeeded = len(cases_by_category.get("SUCCEEDED", []))

    write_json(
        {"n_cases": total, "summary": summary, "cases_by_category": cases_by_category},
        report_dir / out_name,
    )
    logger.info(pretty_repr(summary))
    logger.success(
        f"{succeeded}/{total} cases succeeded across {len(reports)} batches ({pattern})"
    )


@totalrun.command()
def quick(
    config_path: Path = SUMMER_CONFIG_PATH, workers: int = WORKERS, batch_size: int = 50
):
    paths = DatasetPaths(PATH)
    succeeded = read_succeeded_unit_ids(paths)
    config = MSDConfig(config_path).config
    quick_db = paths.redun_db.parent / "quick.db"
    batches = [
        succeeded[i : i + batch_size] for i in range(0, len(succeeded), batch_size)
    ]

    logger.info(
        f"quick re-run: {len(succeeded)} succeeded units, config={config_path}, "
        f"{len(batches)} batches"
    )
    for batch_ix, batch in enumerate(batches):
        run_batch(
            batch,
            PATH,
            config,
            batch_ix,
            workers,
            redun_db=quick_db,
            report_label=f"quick_bix{batch_ix}",
            batch_task=process_batch_quick,
        )


@totalrun.command()
def quick_shard(
    shard: int,
    n_shards: int,
    config_path: Path = SUMMER_CONFIG_PATH,
    workers: int = WORKERS,
    batch_size: int = 50,
):
    paths = DatasetPaths(PATH)
    shard_ids = read_succeeded_unit_ids(paths)[shard::n_shards]
    config = MSDConfig(config_path).config
    quick_db = paths.redun_db.parent / f"quick_shard{shard}.db"
    batches = [
        shard_ids[i : i + batch_size] for i in range(0, len(shard_ids), batch_size)
    ]

    for batch_ix, batch in enumerate(batches):
        run_batch(
            batch,
            PATH,
            config,
            batch_ix,
            workers,
            redun_db=quick_db,
            report_label=f"quick_s{shard}_bix{batch_ix}",
            batch_task=process_batch_quick,
        )


@totalrun.command()
def export_models(dest: Path | None = None, workers: int = 16):
    if dest is None:
        dest = ProjectPaths.data.base / f"complete_msd_{date.today():%y%m%d}"
    paths = DatasetPaths(PATH)
    succeeded = read_succeeded_unit_ids(paths)
    make_dir(dest)

    def copy_unit(unit_id: int) -> int | None:
        source = paths.eplus_model / str(unit_id)
        if not source.is_dir():
            return unit_id
        shutil.copytree(source, dest / str(unit_id), dirs_exist_ok=True)
        return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(
            tqdm(
                pool.map(copy_unit, succeeded),
                total=len(succeeded),
                desc="exporting models",
            )
        )

    missing = [unit_id for unit_id in results if unit_id is not None]
    logger.success(
        f"copied {len(succeeded) - len(missing)}/{len(succeeded)} model dirs to {dest}"
    )
    if missing:
        logger.warning(f"{len(missing)} succeeded units had no model dir: {missing}")
