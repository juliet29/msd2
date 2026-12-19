import os
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Literal

from cyclopts import App
from loguru import logger
from rich.pretty import pretty_repr
from tqdm import tqdm
from utils4plans.io import make_dir, read_json, write_json

from msd2.config import MSDConfig
from msd2.ep2.full_layout import FullLayout
from msd2.ep2.viz import VisualizeFullLayout
from msd2.exec.execution import run_batch
from msd2.exec.pipeline import CATEGORY_ORDER
from msd2.exec.pipeline_quick import read_succeeded_unit_ids
from msd2.paths import MSD_CONFIG_PATH, ProjectPaths
from msd2.readin.access import PartitionedDataFrame
from msd2.run.dataset import DataLoader, Dataset
from msd2.run.dataset_paths import DatasetPaths

totalrun = App("tr")

PATH = ProjectPaths.data.test_msd
BATCH_SIZE = 16
WORKERS = os.cpu_count() or 4

ConfigNames = Literal["east", "south", "test", "test_east"]


def load_config(name: ConfigNames):
    d: dict[ConfigNames, Path] = {
        "east": MSD_CONFIG_PATH / "east.yaml",
        "south": MSD_CONFIG_PATH / "south.yaml",
        "test": MSD_CONFIG_PATH / "test.yaml",
        "test_east": MSD_CONFIG_PATH / "test_east.yaml",
    }
    return MSDConfig(d[name]).config


@totalrun.command()
def preprocess(
    n: int | None = None, cname: ConfigNames = "test", write_units: bool = True
):
    config = load_config(cname)
    loc = config.save_loc

    shutil.rmtree(loc, ignore_errors=True)
    make_dir(loc)
    dataset = Dataset(loc)
    if write_units:
        artifacts_path = None
    else:
        artifacts_path = loc / "unit_ids.csv"

    dataset.downselect(artifacts_path, n=n)

    dataset.pre_process()


@totalrun.command()
def clrp(cname: ConfigNames = "test"):

    config = load_config(cname)
    loc = config.save_loc
    dp = DatasetPaths(loc)
    shutil.rmtree(dp.processed, ignore_errors=True)
    shutil.rmtree(dp.redun_db.parent, ignore_errors=True)
    shutil.rmtree(dp.root / "batch_reports", ignore_errors=True)
    make_dir(dp.processed)


@totalrun.command()
def run(
    workers: int = WORKERS, cname: ConfigNames = "test", batch_size: int = BATCH_SIZE
):
    config = load_config(cname)
    loc = config.save_loc
    loader = DataLoader(Dataset(loc), batch_size)
    n_batches = len(loader)
    divider = "=" * 70
    total_succeeded = 0
    total_run = 0

    for batch_ix in range(n_batches):
        unit_ids = loader.get_batch_by_ix(batch_ix)
        summary = run_batch(unit_ids, loc, config, batch_ix, workers)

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
def merge(
    shards: bool = False,
    pattern: str | None = None,
    out_name: str = "merged.json",
    cname: ConfigNames = "test",
):
    config = load_config(cname)
    loc = config.save_loc
    report_dir = DatasetPaths(loc).root / "batch_reports"
    glob_pattern = pattern or ("shard*_bix*.json" if shards else "bix*.json")
    reports = sorted(report_dir.glob(glob_pattern))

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
        f"{succeeded}/{total} cases succeeded across {len(reports)} batches ({glob_pattern})"
    )


@totalrun.command()
def viz_model(
    case: int = 4969,
    cname: ConfigNames = "test",
):

    import matplotlib

    matplotlib.use("module://matplotlib-backend-kitty")
    import matplotlib.pyplot as plt

    config = load_config(cname)
    loc = config.save_loc

    ds = Dataset(loc)
    df = PartitionedDataFrame().get_unit_df(case)
    assert df is not None

    fl = FullLayout(
        ds.paths.unit(case).process.reconciled,
        ds.paths.unit(case).process.angle,
        case,
        df,
        goal_direction=config.goal_direction,
    )
    viz = VisualizeFullLayout(fl)
    viz.make_plot()
    plt.show()


# @totalrun.command()
# def quick(cname: ConfigNames = "test", workers: int = WORKERS, batch_size: int = 50):
#     paths = DatasetPaths(PATH)
#     succeeded = read_succeeded_unit_ids(paths)
#     config = MSDConfig(cname).config
#     quick_db = paths.redun_db.parent / "quick.db"
#     batches = [
#         succeeded[i : i + batch_size] for i in range(0, len(succeeded), batch_size)
#     ]
#
#     logger.info(
#         f"quick re-run: {len(succeeded)} succeeded units, config={cname}, "
#         f"{len(batches)} batches"
#     )
#     for batch_ix, batch in enumerate(batches):
#         run_batch(
#             batch,
#             PATH,
#             config,
#             batch_ix,
#             workers,
#             redun_db=quick_db,
#             report_label=f"quick_bix{batch_ix}",
#             batch_task=process_batch_quick,
#         )


# @totalrun.command()
# def quick_shard(
#     shard: int,
#     n_shards: int,
#     cname: Path = SUMMER_CONFIG_PATH,
#     workers: int = WORKERS,
#     batch_size: int = 50,
# ):
#     paths = DatasetPaths(PATH)
#     shard_ids = read_succeeded_unit_ids(paths)[shard::n_shards]
#     config = MSDConfig(cname).config
#     quick_db = paths.redun_db.parent / f"quick_shard{shard}.db"
#     batches = [
#         shard_ids[i : i + batch_size] for i in range(0, len(shard_ids), batch_size)
#     ]
#
#     for batch_ix, batch in enumerate(batches):
#         run_batch(
#             batch,
#             PATH,
#             config,
#             batch_ix,
#             workers,
#             redun_db=quick_db,
#             report_label=f"quick_s{shard}_bix{batch_ix}",
#             batch_task=process_batch_quick,
#         )


@totalrun.command()
def export_models(
    dest: Path | None = None,
    workers: int = 16,
    shards: bool = False,
    cname: ConfigNames = "test",
):
    config = load_config(cname)
    loc = config.save_loc
    if dest is None:
        dest = ProjectPaths.data.base / f"{loc.name}_complete_msd_{date.today():%y%m%d}"
    paths = DatasetPaths(loc)
    succeeded = read_succeeded_unit_ids(paths, shards=shards)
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


@totalrun.command()
def run_shard(
    shard: int,
    n_shards: int,
    cname: ConfigNames = "test",
    workers: int = WORKERS,
    batch_size: int = 50,
):
    config = load_config(cname)
    loc = config.save_loc
    shard_ids = Dataset(loc).true_ids[shard::n_shards]
    shard_db = DatasetPaths(loc).redun_db.parent / f"shard{shard}.db"
    batches = [
        shard_ids[i : i + batch_size] for i in range(0, len(shard_ids), batch_size)
    ]

    total_succeeded = 0
    total_run = 0

    def run_and_log(batch_ix: int, batch: list[int]) -> None:
        nonlocal total_succeeded, total_run
        try:
            summary = run_batch(
                batch,
                loc,
                config,
                batch_ix,
                workers,
                redun_db=shard_db,
                report_label=f"shard{shard}_bix{batch_ix}",
            )
        except Exception as error:
            logger.error(
                f"[shard {shard}] batch {batch_ix} failed: {error!r}; continuing"
            )
            return
        total_succeeded += len(summary["succeeded"])
        total_run += summary["n_cases"]
        logger.success(
            f"[shard {shard}] {batch_ix + 1}/{len(batches)} batches | "
            f"{total_succeeded}/{total_run} cases succeeded"
        )

    logger.info(
        f"[shard {shard}/{n_shards}] {len(shard_ids)} units, {len(batches)} batches, "
        f"config={cname}, db={shard_db.name}"
    )
    for batch_ix, batch in enumerate(batches):
        run_and_log(batch_ix, batch)
