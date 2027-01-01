import math
import unittest

from blender_remote.primitives.curves import Bezier, Curve, Nurbs, Polyline
from blender_remote.primitives.curves.curve_ops import (
    polygon_area,
    triangulate_polygon,
)


def assert_points_close(test_case, actual, expected, tolerance=1e-8):
    test_case.assertEqual(len(actual), len(expected))
    for actual_point, expected_point in zip(actual, expected):
        for actual_value, expected_value in zip(actual_point, expected_point):
            test_case.assertAlmostEqual(
                actual_value,
                expected_value,
                delta=tolerance,
            )


class CurveMathTests(unittest.TestCase):
    def test_polyline_evaluation_split_and_closed_sampling(self):
        line = Polyline([(0, 0, 0), (2, 0, 0), (2, 2, 0)])
        self.assertEqual(line.evaluate(0.25), (1.0, 0.0, 0.0))
        self.assertEqual(line.length, 4.0)
        self.assertEqual(line.bounds, ((0.0, 0.0, 0.0), (2.0, 2.0, 0.0)))
        self.assertEqual(line.evaluate_by_distance(0), line.evaluate(0))
        self.assertEqual(line.evaluate_by_distance(line.length), line.evaluate(1))

        left, right = line.split(0.25)
        self.assertEqual(left.points[-1], right.points[0])
        self.assertEqual(left.points[-1], line.evaluate(0.25))
        frame = line.frame(0.25)
        self.assertAlmostEqual(sum(value * value for value in frame.tangent), 1.0)
        self.assertAlmostEqual(sum(value * value for value in frame.normal), 1.0)

        loop = Polyline(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)],
            closed=True,
        )
        samples = loop.sample(4)
        self.assertEqual(len(samples), 4)
        self.assertNotEqual(samples[-1], samples[0])
        self.assertEqual(loop.evaluate(1), samples[0])
        self.assertEqual(loop.length, 4.0)

    def test_bezier_split_preserves_multisegment_curve(self):
        curve = Bezier(
            [
                (0, 0, 0),
                (1, 2, 0),
                (2, 2, 0),
                (3, 0, 0),
                (4, -2, 0),
                (5, -2, 0),
                (6, 0, 0),
            ],
        )
        split_parameter = 0.37
        left, right = curve.split(split_parameter)

        for index in range(41):
            local_parameter = index / 40
            source_parameter = split_parameter * local_parameter
            assert_points_close(
                self,
                (left.evaluate(local_parameter),),
                (curve.evaluate(source_parameter),),
            )

            if local_parameter <= 0.5:
                source_parameter = (
                    split_parameter
                    + (0.5 - split_parameter) * 2 * local_parameter
                )
            else:
                source_parameter = local_parameter
            assert_points_close(
                self,
                (right.evaluate(local_parameter),),
                (curve.evaluate(source_parameter),),
            )

        left, right = curve.split(0.5)
        self.assertEqual(left.segment_count, 1)
        self.assertEqual(right.segment_count, 1)
        self.assertEqual(left.end, right.start)

        reversed_curve = Bezier(curve.points, degree=curve.degree)
        reversed_curve.reverse()
        assert_points_close(
            self,
            reversed_curve.sample(31),
            tuple(reversed(curve.sample(31))),
        )

    def test_nurbs_knot_insertion_split_and_rational_derivative(self):
        curve = Nurbs(
            [(0, 0, 0), (1, 2, 0), (2, -1, 0), (3, 0, 0), (4, 1, 0)],
            degree=2,
            weights=[1, 0.7, 1.4, 0.8, 1],
        )
        original = curve.sample(51)
        curve.insert_knot(0.43)
        assert_points_close(self, curve.sample(51), original)

        split_parameter = 0.31
        left, right = curve.split(split_parameter)
        for index in range(41):
            parameter = index / 40
            if parameter <= split_parameter:
                subcurve = left
                local_parameter = parameter / split_parameter
            else:
                subcurve = right
                local_parameter = (
                    (parameter - split_parameter) / (1 - split_parameter)
                )
            assert_points_close(
                self,
                (subcurve.evaluate(local_parameter),),
                (curve.evaluate(parameter),),
                tolerance=1e-7,
            )

        parameter = 0.52
        delta = 1e-6
        estimated = tuple(
            (after - before) / (2 * delta)
            for before, after in zip(
                curve.evaluate(parameter - delta),
                curve.evaluate(parameter + delta),
            )
        )
        assert_points_close(
            self,
            (curve.derivative(parameter),),
            (estimated,),
            tolerance=1e-5,
        )

        reversed_curve = curve.copy().reverse()
        assert_points_close(
            self,
            reversed_curve.sample(31),
            tuple(reversed(curve.sample(31))),
            tolerance=1e-7,
        )

    def test_closure_changes_preserve_spline_invariants(self):
        bezier = Bezier([(0, 0, 0), (1, 1, 0), (2, 1, 0), (3, 0, 0)])
        with self.assertRaises(ValueError):
            bezier.closed = True

        nurbs = Nurbs([(0, 0, 0), (1, 1, 0), (2, 0, 0)], degree=2)
        with self.assertRaises(ValueError):
            nurbs.closed = True

        closed_nurbs = Nurbs(
            [(0, 0, 0), (1, 1, 0), (2, 0, 0), (0, 0, 0)],
            degree=2,
        )
        closed_nurbs.closed = True
        self.assertTrue(closed_nurbs.closed)

    def test_polygon_triangulation_rejects_self_intersection(self):
        polygon = [(0, 0), (4, 4), (0, 4), (4, 0), (5, 2)]
        with self.assertRaisesRegex(ValueError, "self-intersect"):
            triangulate_polygon(polygon)

        concave = [(0, 0), (2, 0), (2, 2), (1, 1), (0, 2)]
        triangles = triangulate_polygon(concave)
        triangle_area = sum(
            abs(polygon_area([concave[index] for index in triangle]))
            for triangle in triangles
        )
        self.assertAlmostEqual(triangle_area, polygon_area(concave))

    def test_curve_keeps_spline_instances_and_transforms_them(self):
        first = Polyline([(0, 0, 0), (1, 0, 0)])
        second = Bezier([(0, 1, 0), (1, 2, 0), (2, 1, 0)])
        curve = Curve([first, second])

        self.assertIs(curve.splines[0], first)
        self.assertIs(curve.splines[1], second)
        self.assertEqual(curve.count, 2)
        self.assertEqual(curve.evaluate(0.5, spline=0), (0.5, 0.0, 0.0))

        curve.transform(
            (
                (1, 0, 0, 3),
                (0, 1, 0, 4),
                (0, 0, 1, 5),
                (0, 0, 0, 1),
            )
        )
        self.assertEqual(first.points[0], (3.0, 4.0, 5.0))
        self.assertEqual(second.evaluate(0), (3.0, 5.0, 5.0))
        self.assertTrue(math.isfinite(curve.length))


if __name__ == "__main__":
    unittest.main()
