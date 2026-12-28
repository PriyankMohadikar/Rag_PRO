"""Finds the tables on a PDF page by the lines drawn around their cells."""

import ctypes
from dataclasses import dataclass, field

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

# Lines this close, in points, are the same line: a cell's shading and its border rarely match exactly.
NEAR = 3.0
# A page with more shapes than this is a drawing or a map. Looking for tables in it would only take time.
MAX_SHAPES = 6000
MAX_CORNERS = 400


@dataclass
class _Rule:
    """A straight line. `at` is where it lies, `start` and `end` how far it runs."""
    at: float
    start: float
    end: float


@dataclass
class Table:
    # Left to right, and top to bottom.
    columns: list[float]
    rows: list[float]
    _uprights: list[_Rule] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        # A cell that spans columns has no line through it, so each row has its own column edges.
        self._edges = []
        for top, bottom in zip(self.rows, self.rows[1:]):
            middle = (top + bottom) / 2
            crossing = [r.at for r in self._uprights if r.start - NEAR <= middle <= r.end + NEAR]
            self._edges.append([i for i, x in enumerate(self.columns) if 0 < i < len(self.columns) - 1
                                and any(abs(x - at) <= NEAR for at in crossing)])

    def cell(self, x: float, y: float) -> tuple[int, int] | None:
        """The row and column a point is in."""
        if not (self.columns[0] <= x <= self.columns[-1] and self.rows[-1] <= y <= self.rows[0]):
            return None
        row = next(i for i, bottom in enumerate(self.rows[1:]) if y >= bottom)
        return row, max((i for i in self._edges[row] if self.columns[i] <= x), default=0)


def find_tables(page: pdfium.PdfPage) -> list[Table]:
    if page.get_rotation():
        return []
    level, upright = _rules(page)
    if len(level) < 2 or not upright:
        return []
    level, upright = _joined(level), _joined(upright)

    # Lines that touch belong to the same table.
    groups: list[tuple[list[_Rule], list[_Rule]]] = []
    for rule in level:
        touching = [u for u in upright
                    if rule.start - NEAR <= u.at <= rule.end + NEAR and u.start - NEAR <= rule.at <= u.end + NEAR]
        if not touching:
            continue
        joined = ([rule], touching)
        rest = []
        for group in groups:
            if any(u in joined[1] for u in group[1]):
                joined = (joined[0] + group[0], joined[1] + [u for u in group[1] if u not in joined[1]])
            else:
                rest.append(group)
        groups = [*rest, joined]

    tables = []
    for across, down in groups:
        # The outer lines may be left out, so the ends of the others count too.
        columns = _distinct([u.at for u in down] + [min(r.start for r in across), max(r.end for r in across)])
        rows = _distinct([r.at for r in across] + [min(u.start for u in down), max(u.end for u in down)])
        if len(columns) >= 3 and len(rows) >= 3:
            tables.append(Table(columns, rows[::-1], down))
    return tables


def _rules(page: pdfium.PdfPage) -> tuple[list[_Rule], list[_Rule]]:
    """Every level and every upright line on the page, the sides of boxes included."""
    level: list[_Rule] = []
    upright: list[_Rule] = []

    def add(a: tuple[float, float], b: tuple[float, float]) -> None:
        if abs(a[1] - b[1]) < 0.5 and abs(a[0] - b[0]) > NEAR:
            level.append(_Rule((a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])))
        elif abs(a[0] - b[0]) < 0.5 and abs(a[1] - b[1]) > NEAR:
            upright.append(_Rule((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))

    matrix = pdfium_c.FS_MATRIX()
    x, y = ctypes.c_float(), ctypes.c_float()
    shapes = 0
    for i in range(pdfium_c.FPDFPage_CountObjects(page)):
        shape = pdfium_c.FPDFPage_GetObject(page, i)
        if pdfium_c.FPDFPageObj_GetType(shape) != pdfium_c.FPDF_PAGEOBJ_PATH:
            continue
        shapes += 1
        corners = pdfium_c.FPDFPath_CountSegments(shape)
        if shapes > MAX_SHAPES:
            return [], []
        if corners > MAX_CORNERS or not pdfium_c.FPDFPageObj_GetMatrix(shape, matrix):
            continue
        first = last = None
        for j in range(corners):
            segment = pdfium_c.FPDFPath_GetPathSegment(shape, j)
            pdfium_c.FPDFPathSegment_GetPoint(segment, x, y)
            point = (matrix.a * x.value + matrix.c * y.value + matrix.e, matrix.b * x.value + matrix.d * y.value + matrix.f)
            kind = pdfium_c.FPDFPathSegment_GetType(segment)
            if kind == pdfium_c.FPDF_SEGMENT_MOVETO:
                first = point
            elif kind == pdfium_c.FPDF_SEGMENT_LINETO and last:
                add(last, point)
            if first and pdfium_c.FPDFPathSegment_GetClose(segment):
                add(point, first)
            last = point
    return level, upright


def _joined(rules: list[_Rule]) -> list[_Rule]:
    """Borders are often drawn cell by cell. This makes each one a single line again."""
    done: list[_Rule] = []
    row: list[_Rule] = []

    def close() -> None:
        run = None
        for rule in sorted(row, key=lambda r: r.start):
            if run and rule.start <= run.end + NEAR:
                run.end = max(run.end, rule.end)
            else:
                run = _Rule(rule.at, rule.start, rule.end)
                done.append(run)
        row.clear()

    for rule in sorted(rules, key=lambda r: r.at):
        if row and rule.at - row[0].at > NEAR:
            close()
        row.append(rule)
    close()
    return done


def _distinct(values: list[float]) -> list[float]:
    kept: list[float] = []
    for value in sorted(values):
        if not kept or value - kept[-1] > NEAR:
            kept.append(value)
    return kept
