"""Standard hex nut dimensions for Metric (M2-M10) and Imperial (#2-56 to 1/4"-20).

All dimensions are stored in Fusion canonical model units (centimeters, cm)
alongside their native mm/in values for clean display.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

CM_PER_MM = 0.1
CM_PER_INCH = 2.54


@dataclass(frozen=True)
class NutSpec:
    """Hex nut specification."""
    id: str
    label: str
    system: str                 # 'metric' | 'imperial'
    across_flats_cm: float      # Nominal wrench size (flat-to-flat)
    thickness_cm: float         # Nominal nut height / depth
    clearance_hole_cm: float    # Nominal bolt clearance hole diameter
    standard: str               # Reference standard

    @property
    def across_flats_mm(self) -> float:
        return self.across_flats_cm / CM_PER_MM

    @property
    def thickness_mm(self) -> float:
        return self.thickness_cm / CM_PER_MM

    @property
    def across_flats_in(self) -> float:
        return self.across_flats_cm / CM_PER_INCH

    @property
    def thickness_in(self) -> float:
        return self.thickness_cm / CM_PER_INCH


def _m(size_id: str, af_mm: float, h_mm: float, hole_mm: float, std: str = 'ISO 4032') -> NutSpec:
    return NutSpec(
        id=size_id,
        label=size_id,
        system='metric',
        across_flats_cm=af_mm * CM_PER_MM,
        thickness_cm=h_mm * CM_PER_MM,
        clearance_hole_cm=hole_mm * CM_PER_MM,
        standard=std,
    )


def _imp(size_id: str, label: str, af_in: float, h_in: float, hole_in: float, std: str = 'ASME B18.2.2') -> NutSpec:
    return NutSpec(
        id=size_id,
        label=label,
        system='imperial',
        across_flats_cm=af_in * CM_PER_INCH,
        thickness_cm=h_in * CM_PER_INCH,
        clearance_hole_cm=hole_in * CM_PER_INCH,
        standard=std,
    )


NUT_SPECS: List[NutSpec] = [
    # Metric M2 - M10
    _m('M2',    4.0,  1.6,  2.4,  'ISO 4032 / DIN 934'),
    _m('M2.5',  5.0,  2.0,  2.9,  'ISO 4032 / DIN 934'),
    _m('M3',    5.5,  2.4,  3.4,  'ISO 4032 / DIN 934'),
    _m('M4',    7.0,  3.2,  4.5,  'ISO 4032 / DIN 934'),
    _m('M5',    8.0,  4.7,  5.5,  'ISO 4032'),
    _m('M6',   10.0,  5.2,  6.6,  'ISO 4032'),
    _m('M8',   13.0,  6.8,  9.0,  'ISO 4032'),
    _m('M10',  16.0,  8.4, 11.0,  'ISO 4032'),

    # Imperial up to 1/4"
    _imp('#2-56',  '#2-56',   0.1875, 0.0625,   0.0960),   # 3/16" AF, 1/16" H
    _imp('#4-40',  '#4-40',   0.2500, 0.09375,  0.1285),   # 1/4" AF, 3/32" H
    _imp('#6-32',  '#6-32',   0.3125, 0.109375, 0.1495),   # 5/16" AF, 7/64" H
    _imp('#8-32',  '#8-32',   0.34375, 0.1250,  0.1770),   # 11/32" AF, 1/8" H
    _imp('#10-24', '#10-24/32', 0.3750, 0.1250, 0.2010),   # 3/8" AF, 1/8" H
    _imp('1/4-20', '1/4"-20', 0.4375, 0.21875,  0.2660),   # 7/16" AF, 7/32" H
]

_SPEC_BY_ID: Dict[str, NutSpec] = {s.id: s for s in NUT_SPECS}


def get_nut_spec(size_id: str) -> Optional[NutSpec]:
    """Return NutSpec by ID, or None if not found."""
    return _SPEC_BY_ID.get(size_id)


def list_nut_specs(system: Optional[str] = None) -> List[NutSpec]:
    """Return NutSpecs optionally filtered by 'metric' or 'imperial'."""
    if system in ('metric', 'imperial'):
        return [s for s in NUT_SPECS if s.system == system]
    return list(NUT_SPECS)
