from datetime import date

from odoo.tests import BaseCase, tagged

from odoo.addons.tnq_skills_cv.tools import covered_days, merge_intervals


@tagged('post_install', '-at_install')
class TestIntervals(BaseCase):

    def test_merge_overlapping(self):
        res = merge_intervals([(date(2024, 1, 1), date(2024, 3, 31)), (date(2024, 2, 1), date(2024, 5, 31))], 0)
        self.assertEqual(res, [(date(2024, 1, 1), date(2024, 5, 31), False)])

    def test_gap_split(self):
        days = [(date(2024, 1, 1), date(2024, 1, 1)), (date(2024, 3, 1), date(2024, 3, 1)),  # 60 days gap -> merged
                (date(2024, 5, 1), date(2024, 5, 1))]  # 61 days gap -> split
        res = merge_intervals(days, 60)
        self.assertEqual([(s, e) for s, e, _f in res],
                         [(date(2024, 1, 1), date(2024, 3, 1)), (date(2024, 5, 1), date(2024, 5, 1))])

    def test_flag_and_unsorted(self):
        res = merge_intervals([(date(2024, 6, 1), date(2024, 6, 30), True),
                               (date(2024, 1, 1), date(2024, 1, 31), False),
                               (date(2024, 2, 10), date(2024, 2, 20))], 15)
        self.assertEqual(res, [(date(2024, 1, 1), date(2024, 2, 20), False),
                               (date(2024, 6, 1), date(2024, 6, 30), True)])

    def test_covered_days_not_double_counted(self):
        intervals = [(date(2024, 1, 1), date(2024, 1, 10)), (date(2024, 1, 5), date(2024, 1, 15)),
                     (date(2024, 2, 1), date(2024, 2, 1))]
        self.assertEqual(covered_days(intervals), 15 + 1)
