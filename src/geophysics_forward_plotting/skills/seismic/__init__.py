"""地震观测与波场类执行技能。"""

from .shot_record_skill import ShotRecordSkill
from .velocity_model_skill import VelocityModelSkill
from .wavefield_snapshot_skill import WavefieldSnapshotSkill
from .wiggle_skill import WiggleSkill

__all__ = [
    "ShotRecordSkill",
    "VelocityModelSkill",
    "WavefieldSnapshotSkill",
    "WiggleSkill",
]
