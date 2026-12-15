from dataclasses import dataclass
from pathlib import Path

from omegaconf import OmegaConf
from plan2eplus.ops.run_settings.user_interfaces import AnalysisPeriod
from polyfix.geometry.vectors import CardinalDirections

# resolve msd conf to inform runs..
# TODO: think about, should this be part of snakemake? or we will that just be for handling folders?


# TODO: could clean this up with pydantic settings


@dataclass
class MSDConfigSchema:
    room_height: int  # meters
    weather_file: Path
    analysis_period: AnalysisPeriod
    save_loc: Path  # TODO: seems like this gets overriden bey something..
    drn: str  # DirectionNames

    @property
    def goal_direction(self):
        cd = CardinalDirections
        d = {
            "north": cd.NORTH,
            "south": cd.SOUTH,
            "east": cd.EAST,
            "west": cd.WEST,
        }
        return d[self.drn.lower()]


@dataclass
class MSDConfig:
    path_to_config: Path

    def __post_init__(self):
        schema = OmegaConf.structured(MSDConfigSchema)
        input_config = OmegaConf.load(self.path_to_config)
        config = OmegaConf.merge(schema, input_config)
        self.config: MSDConfigSchema = OmegaConf.to_object(config)  # pyright: ignore[reportAttributeAccessIssue]
