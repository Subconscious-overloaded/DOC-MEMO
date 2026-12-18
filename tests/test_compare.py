"""Tests for the deterministic comparison layer."""

from doc_memo.compare import ComparisonKind, compare_values


def L(value, status="ok"):
    return {"source_id": "src_a", "value": value, "status": status}


def R(value, status="ok"):
    return {"source_id": "src_b", "value": value, "status": status}


class TestDeterministicComparison:
    def test_identical_numbers_with_units(self):
        c = compare_values("pressure_rating", L("16 bar"), R("16 bar"), "number")
        assert c.kind is ComparisonKind.IDENTICAL

    def test_french_decimal_comma(self):
        c = compare_values("pressure_rating", L("16,5 bar"), R("16.5 bar"), "number")
        assert c.kind is ComparisonKind.IDENTICAL

    def test_numeric_conflict(self):
        c = compare_values("pressure_rating", L("16 bar"), R("20 bar"), "number")
        assert c.kind is ComparisonKind.CONFLICT
        assert c.detail["left_num"] == 16.0 and c.detail["right_num"] == 20.0

    def test_string_case_and_space_insensitive(self):
        c = compare_values("material_grade", L("AISI 316L"), R("aisi  316l"))
        assert c.kind is ComparisonKind.IDENTICAL

    def test_string_conflict(self):
        c = compare_values("material_grade", L("AISI 316L"), R("P235GH"))
        assert c.kind is ComparisonKind.CONFLICT

    def test_uncertain_side_is_not_a_conflict(self):
        """Uncertain results go to review, they don't fabricate a discrepancy."""
        c = compare_values("pressure_rating", L("16 bar"), R("20 bar", status="uncertain"))
        assert c.kind is ComparisonKind.UNCERTAIN

    def test_missing_value(self):
        c = compare_values("pressure_rating", L(None), R("16 bar"))
        assert c.kind is ComparisonKind.CONFLICT
        assert c.detail["missing"] is True
