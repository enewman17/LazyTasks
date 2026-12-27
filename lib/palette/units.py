"""Length display and parsing for palette boxes.

Values are stored in millimetres. ``LengthFormat`` turns them into the text a
box shows (document units or the General Settings override, decimals,
inch fractions, feet-inches, architectural marks) and parses what the user
types back into millimetres.

Parsing accepts: ``25``, ``25 mm``, ``2.5cm``, ``1 m``, ``3.5"``, ``3 1/2 in``,
``3-1/2"``, ``7/16``, ``5'``, ``5' - 3 1/2"``, ``5 ft 3 in``. A bare number
uses the box unit; in a feet-inches box a bare number is inches. Anything
else is tried as a Fusion expression (``10 + 5``, user parameters) when a
design is active.

The formatting / parsing core has no ``adsk`` dependency so it can be unit
tested outside Fusion.
"""
import math
import re
from typing import Optional

MM_PER = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'in': 25.4, 'ft': 304.8}
METRIC = ('mm', 'cm', 'm')
IMPERIAL = ('in', 'ft')

_UNIT_ALIASES = {
    'mm': 'mm', 'millimeter': 'mm', 'millimeters': 'mm',
    'cm': 'cm', 'centimeter': 'cm', 'centimeters': 'cm',
    'm': 'm', 'meter': 'm', 'meters': 'm',
    'in': 'in', 'inch': 'in', 'inches': 'in', '"': 'in',
    'ft': 'ft', 'foot': 'ft', 'feet': 'ft', "'": 'ft',
}

_SEGMENT = re.compile(r'''
    \s*
    (?:
        (?P<whole>\d+)(?:\s+|-)(?P<n1>\d+)\s*/\s*(?P<d1>\d+)   # mixed: 3 1/2, 3-1/2
      | (?P<n2>\d+)\s*/\s*(?P<d2>\d+)                          # fraction: 7/16
      | (?P<dec>\d+(?:\.\d*)?|\.\d+)                           # decimal: 3, 3.5, .5
    )
    \s*
    (?P<unit>millimeters?|centimeters?|meters?|mm|cm|inches|inch|in|feet|foot|ft|m|"|')?
    (?![A-Za-z])
''', re.X | re.I)

_SEPARATOR = re.compile(r'\s*-\s*(?=[\d.])')


def _normalize(text: str) -> str:
    s = (text or '').strip()
    for a, b in (('\u201d', '"'), ('\u201c', '"'), ('\u2033', '"'), ("''", '"'),
                 ('\u2019', "'"), ('\u2018', "'"), ('\u2032', "'"), (',', '.')):
        s = s.replace(a, b)
    return s


def _trim(value: float, decimals: int) -> str:
    s = f'{value:.{max(0, int(decimals))}f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    if s in ('-0', ''):
        s = '0'
    return s


def _fraction(value: float, denominator: int) -> Optional[str]:
    """``3.5`` -> ``3 1/2``; None if value is not on the 1/denominator grid."""
    n = round(abs(value) * denominator)
    if abs(n / denominator - abs(value)) > 1e-6:
        return None
    whole, rem = divmod(int(n), denominator)
    sign = '-' if value < 0 and n else ''
    if rem == 0:
        return f'{sign}{whole}'
    g = math.gcd(rem, denominator)
    frac = f'{rem // g}/{denominator // g}'
    return f'{sign}{frac}' if whole == 0 else f'{sign}{whole} {frac}'


class LengthFormat:
    """Formats and parses lengths for one box.

    unit -- 'mm', 'cm', 'm', 'in' or 'ft' ('ft' = feet-inches)
    decimals -- decimal places shown for decimal values
    fractions -- show inch values on the fraction grid as fractions
    denominator -- fraction grid (16 = 1/16 in)
    architectural -- marks " and ' instead of the words in / ft
    """

    def __init__(self, unit: str = 'mm', decimals: int = 3, fractions: bool = True,
                 denominator: int = 16, architectural: bool = True):
        self.unit = unit if unit in MM_PER else 'mm'
        self.decimals = decimals
        self.fractions = fractions
        self.denominator = max(1, int(denominator))
        self.architectural = architectural

    # -- properties -------------------------------------------------------
    @property
    def is_imperial(self) -> bool:
        return self.unit in IMPERIAL

    @property
    def bare_unit(self) -> str:
        """Unit of a number typed without a unit."""
        return 'in' if self.unit == 'ft' else self.unit

    def _inch_mark(self) -> str:
        return '"' if self.architectural else ' in'

    def _foot_mark(self) -> str:
        return "'" if self.architectural else ' ft'

    def _inches(self, inches: float) -> str:
        text = _fraction(inches, self.denominator) if self.fractions else None
        return (text if text is not None else _trim(inches, self.decimals)) + self._inch_mark()

    # -- formatting -------------------------------------------------------
    def format(self, mm: Optional[float]) -> str:
        if mm is None:
            return ''
        if self.unit in METRIC:
            return f'{_trim(mm / MM_PER[self.unit], self.decimals)} {self.unit}'
        inches = mm / 25.4
        if self.unit == 'in':
            return self._inches(inches)
        # feet-inches
        sign = '-' if inches < 0 else ''
        total = abs(inches)
        if self.fractions and _fraction(total, self.denominator) is not None:
            total = round(total * self.denominator) / self.denominator
        else:
            total = round(total, max(0, int(self.decimals)))
        feet = int(total // 12)
        rest = total - feet * 12
        if abs(rest - 12) < 1e-9:
            feet, rest = feet + 1, 0.0
        if feet == 0:
            return sign + self._inches(rest)
        sep = ' - ' if self.architectural else ' '
        return f'{sign}{feet}{self._foot_mark()}{sep}{self._inches(rest)}'

    def format_value(self, mm: Optional[float]) -> str:
        """Number only in the box unit (inches for feet-inches), no unit text."""
        if mm is None:
            return ''
        return _trim(mm / MM_PER[self.bare_unit], self.decimals)

    # -- parsing ----------------------------------------------------------
    def parse(self, text: str, evaluate=None) -> float:
        """Text -> millimetres. Raises ValueError with a user-facing message.

        evaluate -- optional fallback ``(text, unit) -> mm`` (Fusion expression).
        """
        s = _normalize(text)
        if not s:
            raise ValueError('Enter a length')
        try:
            return self._parse_simple(s)
        except ValueError:
            if evaluate is not None:
                try:
                    value = evaluate(s, self.bare_unit)
                except Exception:
                    value = None
                if value is not None:
                    return float(value)
            raise ValueError(f'"{text}" is not a valid length')

    def _parse_simple(self, s: str) -> float:
        sign = 1.0
        if s[0] in '+-':
            sign = -1.0 if s[0] == '-' else 1.0
            s = s[1:].lstrip()
        pos, total, segments, last_had_unit = 0, 0.0, 0, False
        while pos < len(s):
            if segments:
                if not last_had_unit:
                    raise ValueError('two numbers without a unit')
                sep = _SEPARATOR.match(s, pos)
                if sep:
                    pos = sep.end()
            m = _SEGMENT.match(s, pos)
            if not m or m.end() == pos:
                raise ValueError('not a length')
            if m.group('whole') is not None:
                d = int(m.group('d1'))
                if d == 0:
                    raise ValueError('division by zero')
                value = int(m.group('whole')) + int(m.group('n1')) / d
            elif m.group('n2') is not None:
                d = int(m.group('d2'))
                if d == 0:
                    raise ValueError('division by zero')
                value = int(m.group('n2')) / d
            else:
                value = float(m.group('dec'))
            unit_text = m.group('unit')
            unit = _UNIT_ALIASES[unit_text.lower()] if unit_text else self.bare_unit
            total += value * MM_PER[unit]
            last_had_unit = unit_text is not None
            segments += 1
            pos = m.end()
            while pos < len(s) and s[pos].isspace():
                pos += 1
        if not segments:
            raise ValueError('not a length')
        return sign * total


def parse_number(text: str, integer: bool = False) -> float:
    s = _normalize(text)
    if not s:
        raise ValueError('Enter a number')
    try:
        m = re.fullmatch(r'\s*([+-]?)\s*(\d+)\s*/\s*(\d+)\s*', s)
        if m:
            value = int(m.group(2)) / int(m.group(3)) * (-1 if m.group(1) == '-' else 1)
        else:
            value = float(s)
    except (ValueError, ZeroDivisionError):
        raise ValueError(f'"{text}" is not a number')
    if integer:
        if abs(value - round(value)) > 1e-9:
            raise ValueError('Enter a whole number')
        return int(round(value))
    return value


def format_number(value, integer: bool = False, decimals: int = 4) -> str:
    if value is None:
        return ''
    if integer:
        return str(int(round(value)))
    return _trim(float(value), decimals)


# ---------------------------------------------------------------------------
# Fusion-aware helpers
# ---------------------------------------------------------------------------
def document_unit() -> str:
    """Default length unit of the active design ('mm' when there is none)."""
    try:
        import adsk.core
        import adsk.fusion
        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
        unit = design.unitsManager.defaultLengthUnits if design else 'mm'
        return unit if unit in MM_PER else 'mm'
    except Exception:
        return 'mm'


def evaluate_expression(text: str, unit: str) -> Optional[float]:
    """Evaluate a Fusion expression; returns millimetres or None."""
    import adsk.core
    import adsk.fusion
    design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    if not design:
        return None
    um = design.unitsManager
    if not um.isValidExpression(text, unit):
        return None
    return um.evaluateExpression(text, unit) * 10.0  # database length unit is cm


def current_format(unit: Optional[str] = None) -> LengthFormat:
    """LengthFormat from General Settings (and the document units)."""
    from . import general
    if unit is None:
        chosen = general.get('length_units')
        unit = document_unit() if chosen in (None, 'document') else chosen
    try:
        denominator = int(general.get('fraction_precision') or 16)
    except (TypeError, ValueError):
        denominator = 16
    return LengthFormat(
        unit=unit,
        decimals=int(general.get('decimals') if general.get('decimals') is not None else 3),
        fractions=bool(general.get('fractions')),
        denominator=denominator,
        architectural=bool(general.get('architectural')),
    )
