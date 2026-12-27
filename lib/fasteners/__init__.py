"""Fastener specifications and 3D cutout builders for LazyTasks."""

from .nut_specs import NUT_SPECS, NutSpec, get_nut_spec, list_nut_specs
from .cutout_builder import (
    CutoutPreview,
    SnapTarget,
    TargetPlacement,
    collect_snap_targets,
    create_nut_cutout,
    extract_center_on_plane,
    find_cutout_from_entities,
    resolve_target_info,
    snap_point_on_face,
    update_nut_cutout,
)

__all__ = [
    'NUT_SPECS',
    'NutSpec',
    'get_nut_spec',
    'list_nut_specs',
    'CutoutPreview',
    'SnapTarget',
    'TargetPlacement',
    'collect_snap_targets',
    'create_nut_cutout',
    'extract_center_on_plane',
    'find_cutout_from_entities',
    'resolve_target_info',
    'snap_point_on_face',
    'update_nut_cutout',
]
