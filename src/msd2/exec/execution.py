import queue
import sys
import time
from pathlib import Path

from redun import Scheduler
from redun.config import Config
from redun.scheduler import Promise, is_debugger_active
from utils4plans.io import make_dir

from msd2.config import MSDConfigSchema
from msd2.exec.logs import redun_console_logger
from msd2.exec.pipeline import process_batch
from msd2.run.dataset_paths import DatasetPaths


class PeriodicStatusScheduler(Scheduler):
    def _process_events(self, workflow_promise: Promise) -> None:
        assert self._current_execution
        self.workflow_promise = workflow_promise
        self.backend.record_updated_time(self._current_execution.id)
        last_status_at = time.time()

        while self.workflow_promise.is_pending:
            if self._dryrun and self.events_queue.empty():
                break
            try:
                event_func = self.events_queue.get(timeout=self.job_status_interval)
                event_func()
            except KeyboardInterrupt:
                self.log("Shutting down... Ctrl+C again to force shutdown.")
                sys.exit(1)
            except queue.Empty:
                self.backend.record_updated_time(self._current_execution.id)

            if (
                not is_debugger_active()
                and time.time() - last_status_at >= self.job_status_interval
            ):
                self.log_job_statuses()
                last_status_at = time.time()

        self.log_job_statuses()


def run_batch(
    unit_ids: list[int],
    dataset_root: Path,
    config: MSDConfigSchema,
    batch_ix: int,
    max_workers: int,
    retry_failed: bool = False,
    redun_db: Path | None = None,
    report_label: str | None = None,
    batch_task=process_batch,
) -> dict:
    paths = DatasetPaths(dataset_root)
    db = redun_db or paths.redun_db
    label = report_label or f"bix{batch_ix}"
    make_dir(db)
    scheduler = PeriodicStatusScheduler(
        logger=redun_console_logger(),
        config=Config(
            {
                "backend": {"db_uri": f"sqlite:///{db}"},
                "executors.default": {
                    "type": "local",
                    "mode": "process",
                    "max_workers": str(max_workers),
                    "start_method": "forkserver",
                },
            }
        ),
    )
    scheduler.load()
    batch = batch_task(unit_ids, paths, config, batch_ix, label)
    return scheduler.run(batch, cache=not retry_failed)
