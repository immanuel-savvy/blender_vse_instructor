"""Container for independently managed spline objects."""

from __future__ import annotations

from .spline import Spline, _resolution, _sample_count


class Curve:
    def __init__(self, splines=()):
        self._splines = []
        for spline in splines:
            self.add(spline)

    @property
    def splines(self):
        return tuple(self._splines)

    @property
    def count(self):
        return len(self._splines)

    @property
    def dimension(self):
        return 3

    @property
    def length(self):
        return sum(spline.length for spline in self._splines)

    @property
    def bounds(self):
        ranges = []
        for spline in self._splines:
            spline_bounds = spline.bounds
            if spline_bounds is not None:
                ranges.append(spline_bounds)
        if not ranges:
            return None
        return (
            tuple(min(item[0][axis] for item in ranges) for axis in range(3)),
            tuple(max(item[1][axis] for item in ranges) for axis in range(3)),
        )

    def add(self, spline):
        if not isinstance(spline, Spline):
            raise TypeError("Curve.add expects a Spline instance")
        self._splines.append(spline)
        return self

    def remove(self, index):
        return self._splines.pop(_spline_index(index, len(self._splines)))

    def clear(self):
        self._splines.clear()
        return self

    def evaluate(self, t, spline=0):
        return self._splines[_spline_index(spline, len(self._splines))].evaluate(t)

    def sample(self, count, spline=0):
        count = _sample_count(count)
        if spline is None:
            return tuple(item.sample(count) for item in self._splines)
        return self._splines[_spline_index(spline, len(self._splines))].sample(count)

    def transform(self, matrix):
        for spline in self._splines:
            spline.transform(matrix)
        return self

    def reverse(self, spline=None):
        if spline is None:
            for item in self._splines:
                item.reverse()
        else:
            self._splines[_spline_index(spline, len(self._splines))].reverse()
        return self

    def to_mesh(self, resolution=64, profile=None, caps=False, fill=False):
        from .conversion import curve_to_mesh

        return curve_to_mesh(
            self._splines,
            resolution=_resolution(resolution),
            profile=profile,
            caps=caps,
            fill=fill,
        )

    def __getitem__(self, index):
        return self._splines[index]

    def __len__(self):
        return len(self._splines)

    def __repr__(self):
        return "Curve(splines={}, length={:.6g})".format(
            len(self._splines),
            self.length,
        )


def _spline_index(index, count):
    if isinstance(index, bool) or not isinstance(index, int):
        raise TypeError("Spline index must be an integer")
    if index < 0 or index >= count:
        raise IndexError("Spline index out of range")
    return index
