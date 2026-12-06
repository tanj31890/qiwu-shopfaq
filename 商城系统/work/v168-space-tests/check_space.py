"""Public development controls for the simulated-store space_fit operation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v168-runtime"))
from space import execute


def document(reference, measurements, *, product="萤石抽屉盒", condition="闭合",
             status="active"):
    names = {"width": "实测横向", "height": "实测竖向", "depth": "实测纵深"}
    return {
        "id": reference,
        "product": product,
        "condition": condition,
        "source": f"模拟尺寸单 {reference}",
        "status": status,
        "dimensions": {axis: names[axis] for axis in measurements},
        "fields": {
            names[axis]: {"value": value, "unit": unit}
            for axis, (value, unit) in measurements.items()
        },
    }


def fit(key="fit", *, width=240, height=90, depth=180,
        condition="闭合", **options):
    return {
        "key": key, "op": "space_fit", "product": "萤石抽屉盒",
        "condition": condition,
        "limits": {"width": width, "height": height, "depth": depth},
        **options,
    }


class SpaceFitTests(unittest.TestCase):
    def setUp(self):
        self.main = document("A", {
            "width": ("24.0", "cm"), "height": ("0.090", "m"),
            "depth": (180, "mm"),
        })

    def assert_outcome(self, result, status, value, *, required=(), allowed=()):
        self.assertEqual(result["status"], status)
        self.assertIs(result["value"], value)
        citations = set(result["citations"])
        self.assertLessEqual(set(required), citations)
        self.assertLessEqual(citations, set(required) | set(allowed))

    def test_mixed_units_equal_boundary_and_fractional_clearance(self):
        jobs = [
            fit("boundary"),
            fit("clearance", width="241.2", height="91.2", depth="181.2",
                clearance="0.6"),
            fit("below", width="241.199999", height="91.2", depth="181.2",
                clearance="0.6"),
            fit("height-below", width="241.2", height="91.199999", depth="181.2",
                clearance="0.6"),
        ]
        results = execute([self.main], jobs)
        self.assertEqual([row["key"] for row in results], [job["key"] for job in jobs])
        for row, value in zip(results, [True, True, False, False]):
            self.assert_outcome(row, "answered", value, required=("A",))

    def test_rotation_swaps_only_width_and_depth(self):
        results = execute([self.main], [
            fit("fixed", width=180, depth=240, rotate=False),
            fit("rotated", width=180, depth=240, rotate=True),
            fit("too-short", width=180, height=89, depth=240, rotate=True),
            fit("no-turn-needed", rotate=True),
        ])
        for row, value in zip(results, [False, True, False, True]):
            self.assert_outcome(row, "answered", value, required=("A",))

    def test_wrong_condition_and_inactive_evidence_never_supply_dimensions(self):
        catalogue = [
            self.main,
            document("B", {"width": (1, "mm"), "height": (1, "mm"),
                           "depth": (1, "mm")}, condition="展开", status="withdrawn"),
            document("C", {"width": (2, "mm"), "height": (2, "mm"),
                           "depth": (2, "mm")}, condition="展开", status="superseded"),
            document("D", {"width": (3, "mm"), "height": (3, "mm"),
                           "depth": (3, "mm")}, product="萤石抽屉盒增高款",
                     condition="展开"),
        ]
        results = execute(catalogue, [fit("valid"), fit("wrong", condition="展开")])
        self.assert_outcome(results[0], "answered", True, required=("A",))
        self.assert_outcome(results[1], "missing", None)

    def test_partial_dimensions_can_prove_impossibility_in_both_orientations(self):
        catalogue = [document("A", {"width": (240, "mm")})]
        results = execute(catalogue, [
            fit("partial"),
            fit("fixed-blocked", width=239, depth=240),
            fit("rotation-viable", width=239, depth=240, rotate=True),
            fit("all-blocked", width=239, depth=239, rotate=True),
        ])
        for row in (results[0], results[2]):
            self.assert_outcome(row, "missing", None, allowed=("A",))
        for row in (results[1], results[3]):
            self.assert_outcome(row, "answered", False, required=("A",))

    def test_agreement_after_unit_normalization_and_active_conflict(self):
        equal = document("B", {"width": ("0.240", "m")})
        disagree = document("C", {"width": ("24.1", "cm")})
        withdrawn = document("D", {"width": (777, "mm")}, status="withdrawn")
        self.assert_outcome(execute([self.main, equal, withdrawn], [fit()])[0],
                            "answered", True, required=("A",), allowed=("B",))
        self.assert_outcome(execute([self.main, disagree, withdrawn], [fit()])[0],
                            "conflict", None, required=("A", "C"))

    def test_distinct_documents_can_supply_different_axes(self):
        catalogue = [
            document("W", {"width": (240, "mm")}),
            document("H", {"height": ("9", "cm")}),
            document("D", {"depth": ("0.18", "m")}),
        ]
        result = execute(catalogue, [fit()])[0]
        self.assert_outcome(result, "answered", True, required=("W", "H", "D"))

    def test_conflicting_axis_does_not_fabricate_a_decisive_measurement(self):
        catalogue = [
            document("W1", {"width": (240, "mm")}),
            document("W2", {"width": (241, "mm")}),
            document("H", {"height": (90, "mm")}),
        ]
        results = execute(catalogue, [
            fit("width-conflict", width=239, depth=239, rotate=True),
            fit("height-blocks", height=89, rotate=True),
        ])
        self.assert_outcome(results[0], "conflict", None,
                            required=("W1", "W2"), allowed=("H",))
        self.assert_outcome(results[1], "answered", False, required=("H",))

    def test_unmapped_fields_cannot_complete_dimension_evidence(self):
        document_without_mapping = dict(self.main)
        del document_without_mapping["dimensions"]
        result = execute([document_without_mapping], [fit()])[0]
        self.assert_outcome(result, "missing", None)

    def test_invalid_space_job_stays_local_in_a_mixed_batch(self):
        read = {
            "key": "old-read", "op": "read",
            "inputs": [[{"product": self.main["product"], "condition": "闭合",
                         "field": "实测横向"}]],
        }
        invalid = [
            fit("negative", clearance="-1"),
            fit("bad-rotate", rotate="false"),
            fit("bad-limit", depth=True),
            fit("bad-extra", overlooked_axis=1),
        ]
        jobs = [read, *invalid, fit("after-invalid")]
        results = execute([self.main], jobs)
        self.assertEqual([row["key"] for row in results], [job["key"] for job in jobs])
        self.assertEqual(results[0]["status"], "answered")
        self.assertEqual(results[0]["value"], 240)
        self.assertEqual(results[0]["citations"], ["A"])
        for row in results[1:-1]:
            self.assert_outcome(row, "invalid", None)
        self.assert_outcome(results[-1], "answered", True, required=("A",))


if __name__ == "__main__":
    unittest.main()
