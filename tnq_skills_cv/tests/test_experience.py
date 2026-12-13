from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import OptCvCommon


@tagged('post_install', '-at_install')
class TestSkillExperience(OptCvCommon):

    def test_experience_years_no_double_count(self):
        # Python on both projects with overlapping periods: 730 days + 365 days overlapping by 365
        self.assign(self.e_mem, self.p_public, self.d(1000), self.d(271))   # 730 days
        self.assign(self.e_mem, self.p_private, self.d(635), self.d(271))   # 365 days, fully overlapping
        self.e_mem._tnq_sync_project_history()
        exp = {e.skill_id: e for e in self.e_mem.tnq_skill_experience_ids}
        self.assertEqual(exp[self.python].days, 730)
        self.assertEqual(exp[self.python].years, 2.0)
        self.assertEqual(exp[self.python].project_ids, self.p_public | self.p_private)
        self.assertEqual(exp[self.react].days, 730)
        self.assertNotIn(self.rust, exp)
        # editing a line by hand updates experience right away
        line = self.project_lines(self.e_mem, self.p_public)
        line.write({'date_start': self.d(635)})
        self.assertEqual(self.e_mem.tnq_skill_experience_ids.filtered(lambda e: e.skill_id == self.python).days, 365)

    def test_suggestions_accept_dismiss(self):
        self.env['hr.employee.skill'].create({
            'employee_id': self.e_mem.id, 'skill_id': self.python.id, 'skill_type_id': self.skill_type.id,
            'skill_level_id': self.skill_type.skill_level_ids[0].id,
        })
        self.assign(self.e_mem, self.p_public, self.d(400), self.d(30))
        self.e_mem._tnq_sync_project_history()
        exp = {e.skill_id: e for e in self.e_mem.tnq_skill_experience_ids}
        self.assertEqual(exp[self.python].suggestion_state, 'owned')
        self.assertEqual(exp[self.react].suggestion_state, 'suggested')
        self.assertEqual(self.e_mem.tnq_skill_suggestion_count, 1)
        self.assertNotIn(self.react, self.e_mem.employee_skill_ids.skill_id, "suggestions are never auto-added")
        # an unrelated member can't accept
        with self.assertRaises(AccessError):
            exp[self.react].with_user(self.u_other).action_accept()
        # the leader accepts for their report: default level of the skill type
        exp[self.react].with_user(self.u_lead).action_accept()
        new_skill = self.e_mem.employee_skill_ids.filtered(lambda s: s.skill_id == self.react)
        self.assertEqual(new_skill.skill_level_id.name, 'Medior')
        self.assertEqual(exp[self.react].suggestion_state, 'owned')
        self.assertAlmostEqual(new_skill.tnq_experience_years, round(371 / 365.25, 1))
        # dismissed suggestions stay dismissed after a new sync
        self.assign(self.e_mem, self.env['project.project'].create(
            {'name': 'Rusty', 'tnq_skill_ids': [(6, 0, self.rust.ids)]}), self.d(20), self.d(10))
        self.e_mem._tnq_sync_project_history()
        rust = self.e_mem.tnq_skill_experience_ids.filtered(lambda e: e.skill_id == self.rust)
        rust.with_user(self.u_mem).action_dismiss()
        self.e_mem._tnq_sync_project_history()
        self.assertEqual(rust.suggestion_state, 'dismissed')

    def test_experience_record_access(self):
        self.assign(self.e_mem, self.p_public, self.d(400), self.d(30))
        self.assign(self.e_other, self.p_public, self.d(400), self.d(30))
        (self.e_mem | self.e_other)._tnq_sync_project_history()
        Experience = self.env['tnq.skill.experience']
        self.assertEqual(Experience.with_user(self.u_mem).search([]).employee_id, self.e_mem)
        self.assertEqual(Experience.with_user(self.u_lead).search([]).employee_id, self.e_mem)
        self.assertEqual(Experience.with_user(self.u_exec).search(
            [('employee_id', 'in', (self.e_mem | self.e_other).ids)]).employee_id, self.e_mem | self.e_other)
