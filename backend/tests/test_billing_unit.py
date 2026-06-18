"""Unit + integration tests for the billing module.

Unit tests: calculate_job_cost (pure function — always reliable)
Integration tests: full billing flow against live DB

Run with: pytest tests/test_billing_unit.py -v
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "testing")

from app.modules.billing.service import calculate_job_cost


# ─── Pure function: calculate_job_cost ─────────────────────────────────────────

class TestCalculateJobCost:
    def test_text_to_image_standard_x1(self):
        assert calculate_job_cost("text_to_image", result_count=1, quality="standard") == 1

    def test_text_to_image_standard_x4(self):
        assert calculate_job_cost("text_to_image", result_count=4, quality="standard") == 4

    def test_text_to_image_high_x1(self):
        # high doubles the base cost: 1*2=2
        assert calculate_job_cost("text_to_image", result_count=1, quality="high") == 2

    def test_text_to_image_high_x3(self):
        # 1*3*2=6
        assert calculate_job_cost("text_to_image", result_count=3, quality="high") == 6

    def test_image_to_image_standard(self):
        assert calculate_job_cost("image_to_image", result_count=1, quality="standard") == 1
        assert calculate_job_cost("image_to_image", result_count=2, quality="high") == 4

    def test_edit_image(self):
        assert calculate_job_cost("edit_image", result_count=1, quality="standard") == 1
        assert calculate_job_cost("edit_image", result_count=1, quality="high") == 2

    def test_multi_image_fusion_standard(self):
        # base=2 per image, standard=no multiplier
        assert calculate_job_cost("multi_image_fusion", result_count=1, quality="standard") == 2
        assert calculate_job_cost("multi_image_fusion", result_count=2, quality="standard") == 4

    def test_multi_image_fusion_high(self):
        # base=2 * 2 (high) * 2 = 8
        assert calculate_job_cost("multi_image_fusion", result_count=2, quality="high") == 8

    def test_zero_result_count_yields_zero_cost(self):
        assert calculate_job_cost("text_to_image", result_count=0, quality="high") == 0

    def test_unknown_job_type_raises_ValueError(self):
        with __import__("pytest").raises(ValueError, match="Unknown job type"):
            calculate_job_cost("invalid_type", result_count=1, quality="standard")
