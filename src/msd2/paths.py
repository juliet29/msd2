from pathlib import Path

import pyprojroot

BASE_PATH = pyprojroot.find_root(pyprojroot.has_dir(".git"))

MSD_CONFIG_PATH = BASE_PATH / "msdconfig/test.yaml"

TEMP_PATH = "/scratch/users/jnwagwu/msd2"


class TempPaths:
    base = Path(TEMP_PATH)
    test_msd = base / "test_msd"
    test_msd_100 = base / "test_msd_100"
    completed_0820 = base / "complete_msd_260820"


class ProjectPaths:
    data = TempPaths
