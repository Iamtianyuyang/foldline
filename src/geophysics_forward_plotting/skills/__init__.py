"""技能子包：所有可执行绘图技能和注册表。"""

from geophysics_forward_plotting.skills.analysis import (
    DataInspectorSkill,
    ErrorMapSkill,
    MultiMethodCompareSkill,
    PerformanceSkill,
)
from geophysics_forward_plotting.skills.base import BaseSkill
from geophysics_forward_plotting.skills.presentation import ExportSkill, StyleSkill
from geophysics_forward_plotting.skills.registry import SkillRegistry
from geophysics_forward_plotting.skills.review import FigureReviewSkill
from geophysics_forward_plotting.skills.seismic import (
    ShotRecordSkill,
    VelocityModelSkill,
    WavefieldSnapshotSkill,
    WiggleSkill,
)
from geophysics_forward_plotting.skills.volume import SliceViewerSkill, Volume3DSkill

__all__ = [
    "BaseSkill",
    "DataInspectorSkill",
    "ErrorMapSkill",
    "ExportSkill",
    "FigureReviewSkill",
    "MultiMethodCompareSkill",
    "PerformanceSkill",
    "SkillRegistry",
    "ShotRecordSkill",
    "SliceViewerSkill",
    "StyleSkill",
    "VelocityModelSkill",
    "Volume3DSkill",
    "WavefieldSnapshotSkill",
    "WiggleSkill",
]

