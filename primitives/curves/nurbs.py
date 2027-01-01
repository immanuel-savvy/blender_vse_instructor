"""Rational B-spline curves using the Cox-de Boor basis."""

from __future__ import annotations

import math
import sys

from .curve_ops import approximate_length, bounds
from .spline import Spline, _sample_count
from .vector import as_vector3, transform_point, validate_parameter


class Nurbs(Spline):
    def __init__(
        self,
        points,
        degree=3,
        weights=None,
        knots=None,
        *,
        closed=False,
    ):
        points = tuple(as_vector3(point) for point in points)
        if isinstance(degree, bool) or not isinstance(degree, int):
            raise TypeError("NURBS degree must be an integer")
        if degree < 1 or len(points) < degree + 1:
            raise ValueError("NURBS requires at least degree + 1 control points")
        self._degree = degree
        self._points = list(points)
        self._weights = self._validated_weights(weights, len(points))
        self._knots = self._validated_knots(
            knots if knots is not None else _open_uniform_knots(len(points), degree),
            len(points),
            degree,
        )
        super().__init__(closed=closed)
        if self.closed and self._points[0] != self._points[-1]:
            raise ValueError(
                "A closed NURBS requires coincident first and last control points"
            )

    @staticmethod
    def _validated_weights(weights, count):
        if weights is None:
            return [1.0] * count
        values = [float(weight) for weight in weights]
        if len(values) != count:
            raise ValueError("NURBS requires one weight per control point")
        if any(not math.isfinite(weight) or weight <= 0 for weight in values):
            raise ValueError("NURBS weights must be positive finite numbers")
        return values

    @staticmethod
    def _validated_knots(knots, count, degree):
        values = [float(knot) for knot in knots]
        if len(values) != count + degree + 1:
            raise ValueError(
                "NURBS knot vector length must equal control-point count + degree + 1"
            )
        if any(not math.isfinite(knot) for knot in values):
            raise ValueError("NURBS knots must be finite numbers")
        if any(left > right for left, right in zip(values, values[1:])):
            raise ValueError("NURBS knots must be nondecreasing")
        if any(
            sum(1 for candidate in values if candidate == knot) > degree + 1
            for knot in set(values)
        ):
            raise ValueError("NURBS knot multiplicity cannot exceed degree + 1")
        if values[degree] >= values[count]:
            raise ValueError("NURBS knot domain must have positive length")
        return values

    @property
    def points(self):
        return tuple(self._points)

    @property
    def weights(self):
        return tuple(self._weights)

    @weights.setter
    def weights(self, values):
        self._weights = self._validated_weights(values, len(self._points))

    @property
    def degree(self):
        return self._degree

    @property
    def closed(self):
        return self._closed

    @closed.setter
    def closed(self, value):
        value = bool(value)
        if value and self._points[0] != self._points[-1]:
            raise ValueError(
                "A closed NURBS requires coincident first and last control points"
            )
        self._closed = value

    @property
    def knots(self):
        return tuple(self._knots)

    @knots.setter
    def knots(self, values):
        self._knots = self._validated_knots(
            values,
            len(self._points),
            self.degree,
        )

    @property
    def length(self):
        return approximate_length(self.sample(257), closed=self.closed)

    @property
    def bounds(self):
        return bounds(self.sample(257))

    @property
    def _domain(self):
        return self._knots[self.degree], self._knots[len(self._points)]

    def evaluate(self, t):
        t = validate_parameter(t)
        start, end = self._domain
        parameter = start + (end - start) * t
        if t == 1:
            parameter = _previous_float(end, start)
        numerator = [0.0, 0.0, 0.0]
        denominator = 0.0
        for index, (point, weight) in enumerate(zip(self._points, self._weights)):
            basis = _basis(index, self.degree, parameter, self._knots)
            scale = basis * weight
            denominator += scale
            for axis in range(3):
                numerator[axis] += point[axis] * scale
        if abs(denominator) <= 1e-14:
            raise ValueError("NURBS evaluation produced a zero rational denominator")
        return tuple(component / denominator for component in numerator)

    def derivative(self, t):
        t = validate_parameter(t)
        start, end = self._domain
        span = end - start
        parameter = start + span * t
        if t == 1:
            parameter = _previous_float(end, start)

        numerator = [0.0, 0.0, 0.0]
        numerator_derivative = [0.0, 0.0, 0.0]
        denominator = 0.0
        denominator_derivative = 0.0
        for index, (point, weight) in enumerate(zip(self._points, self._weights)):
            basis = _basis(index, self.degree, parameter, self._knots)
            basis_derivative = _basis_derivative(
                index,
                self.degree,
                parameter,
                self._knots,
            )
            weighted_basis = basis * weight
            weighted_derivative = basis_derivative * weight * span
            denominator += weighted_basis
            denominator_derivative += weighted_derivative
            for axis in range(3):
                numerator[axis] += point[axis] * weighted_basis
                numerator_derivative[axis] += point[axis] * weighted_derivative

        if abs(denominator) <= 1e-14:
            raise ValueError("NURBS derivative produced a zero rational denominator")
        point = tuple(component / denominator for component in numerator)
        return tuple(
            (numerator_derivative[axis] - point[axis] * denominator_derivative)
            / denominator
            for axis in range(3)
        )

    def sample(self, count):
        count = _sample_count(count)
        if self.closed:
            return tuple(self.evaluate(index / count) for index in range(count))
        if count == 1:
            return (self.evaluate(0),)
        return tuple(self.evaluate(index / (count - 1)) for index in range(count))

    def insert_knot(self, t):
        t = validate_parameter(t)
        if t in (0, 1):
            raise ValueError("Knot insertion parameter must be strictly inside (0, 1)")
        start, end = self._domain
        parameter = start + (end - start) * t
        self._insert_knot_value(parameter)
        return self

    def _insert_knot_value(self, parameter):
        degree = self.degree
        count = len(self._points)
        span = self._find_span(parameter)
        multiplicity = sum(
            1 for knot in self._knots
            if math.isclose(knot, parameter, rel_tol=0, abs_tol=1e-12)
        )
        if multiplicity >= degree:
            raise ValueError("NURBS knot already has the maximum insertion multiplicity")

        homogeneous = [
            (*[coordinate * weight for coordinate in point], weight)
            for point, weight in zip(self._points, self._weights)
        ]
        inserted = [None] * (count + 1)
        for index in range(0, span - degree + 1):
            inserted[index] = homogeneous[index]
        for index in range(span - multiplicity, count):
            inserted[index + 1] = homogeneous[index]
        for index in range(span - degree + 1, span - multiplicity + 1):
            denominator = self._knots[index + degree] - self._knots[index]
            alpha = (
                0.0
                if denominator == 0
                else (parameter - self._knots[index]) / denominator
            )
            inserted[index] = tuple(
                alpha * current + (1 - alpha) * previous
                for current, previous in zip(
                    homogeneous[index],
                    homogeneous[index - 1],
                )
            )

        knots = list(self._knots)
        knots.insert(span + 1, parameter)
        self._set_homogeneous(inserted)
        self._knots = knots

    def _find_span(self, parameter):
        count = len(self._points)
        if parameter >= self._knots[count]:
            return count - 1
        low = self.degree
        high = count
        middle = (low + high) // 2
        while parameter < self._knots[middle] or parameter >= self._knots[middle + 1]:
            if parameter < self._knots[middle]:
                high = middle
            else:
                low = middle
            middle = (low + high) // 2
        return middle

    def split(self, t):
        t = validate_parameter(t)
        if t in (0, 1):
            raise ValueError("Split parameter must be strictly between zero and one")
        start, end = self._domain
        parameter = start + (end - start) * t
        working = self.copy()
        multiplicity = sum(
            1 for knot in working._knots
            if math.isclose(knot, parameter, rel_tol=0, abs_tol=1e-12)
        )
        if multiplicity > self.degree + 1:
            raise ValueError("NURBS knot multiplicity exceeds degree + 1")
        while multiplicity < self.degree:
            working._insert_knot_value(parameter)
            multiplicity += 1

        first = next(
            index for index, knot in enumerate(working._knots)
            if math.isclose(knot, parameter, rel_tol=0, abs_tol=1e-12)
        )
        right_start = first if multiplicity == self.degree + 1 else first - 1
        left_points = working._points[:first]
        right_points = working._points[right_start:]
        left_weights = working._weights[:first]
        right_weights = working._weights[right_start:]
        left_knots = working._knots[:first] + [parameter] * (self.degree + 1)
        right_knots = [parameter] * (self.degree + 1) + working._knots[first + multiplicity:]

        return (
            Nurbs(
                left_points,
                degree=self.degree,
                weights=left_weights,
                knots=left_knots,
            ),
            Nurbs(
                right_points,
                degree=self.degree,
                weights=right_weights,
                knots=right_knots,
            ),
        )

    def reverse(self):
        start, end = self._domain
        self._points.reverse()
        self._weights.reverse()
        self._knots = [start + end - knot for knot in reversed(self._knots)]
        return self

    def transform(self, matrix):
        self._points = [
            transform_point(point, matrix)
            for point in self._points
        ]
        return self

    def _control_points(self):
        return tuple(self._points)

    def _replace_control_points(self, points):
        values = [as_vector3(point) for point in points]
        if len(values) != len(self._points):
            raise ValueError("A NURBS transform must preserve its control-point count")
        self._points = values

    def copy(self):
        return Nurbs(
            self._points,
            degree=self.degree,
            weights=self._weights,
            knots=self._knots,
            closed=self.closed,
        )

    def _set_homogeneous(self, points):
        self._weights = [point[3] for point in points]
        self._points = [
            tuple(component / point[3] for component in point[:3])
            for point in points
        ]

    def __repr__(self):
        return "Nurbs(degree={}, points={}, closed={})".format(
            self.degree,
            len(self._points),
            self.closed,
        )


def _open_uniform_knots(count, degree):
    interior_count = count - degree - 1
    knots = [0.0] * (degree + 1)
    if interior_count:
        knots.extend(index / (interior_count + 1) for index in range(1, interior_count + 1))
    knots.extend([1.0] * (degree + 1))
    return knots


def _basis(index, degree, parameter, knots):
    if degree == 0:
        if knots[index] <= parameter < knots[index + 1]:
            return 1.0
        return 0.0
    left_denominator = knots[index + degree] - knots[index]
    right_denominator = knots[index + degree + 1] - knots[index + 1]
    left = 0.0
    right = 0.0
    if left_denominator:
        left = (
            (parameter - knots[index])
            / left_denominator
            * _basis(index, degree - 1, parameter, knots)
        )
    if right_denominator:
        right = (
            (knots[index + degree + 1] - parameter)
            / right_denominator
            * _basis(index + 1, degree - 1, parameter, knots)
        )
    return left + right


def _basis_derivative(index, degree, parameter, knots):
    if degree == 0:
        return 0.0
    left_denominator = knots[index + degree] - knots[index]
    right_denominator = knots[index + degree + 1] - knots[index + 1]
    left = (
        degree / left_denominator * _basis(index, degree - 1, parameter, knots)
        if left_denominator
        else 0.0
    )
    right = (
        degree / right_denominator * _basis(index + 1, degree - 1, parameter, knots)
        if right_denominator
        else 0.0
    )
    return left - right


def _previous_float(value, lower_bound):
    if hasattr(math, "nextafter"):
        return math.nextafter(value, lower_bound)
    return value - max(
        abs(value - lower_bound) * 1e-15,
        sys.float_info.epsilon * max(1.0, abs(value)),
    )
