from odoo import api, fields, models


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    tnq_skill_experience_ids = fields.One2many('tnq.skill.experience', 'employee_id', string='Skill experience')
    tnq_skill_suggestion_count = fields.Integer(compute='_compute_tnq_cv_counts', string='Skill suggestions')
    tnq_cv_share_count = fields.Integer(compute='_compute_tnq_cv_counts', string='CV links')
    tnq_cv_can_manage = fields.Boolean(compute='_compute_tnq_cv_counts')

    @api.depends_context('uid')
    def _compute_tnq_cv_counts(self):
        Experience = self.env['tnq.skill.experience'].sudo()
        shares = dict(self.env['tnq.cv.share']._read_group(
            [('employee_id', 'in', self.ids)], ['employee_id'], ['__count']))
        for public in self:
            employee = public.employee_id
            public.tnq_skill_suggestion_count = Experience.search_count(
                [('employee_id', '=', public.id), ('suggestion_state', '=', 'suggested')])
            public.tnq_cv_share_count = shares.get(employee, 0)
            public.tnq_cv_can_manage = bool(public.id) and self.env.user._tnq_cv_can_manage(employee)

    def _tnq_employee(self):
        return self.env['hr.employee'].browse(self.ids)

    def action_tnq_sync_projects(self):
        return self._tnq_employee().action_tnq_sync_projects()

    def action_tnq_share_cv(self):
        return self._tnq_employee().action_tnq_share_cv()

    def action_tnq_open_cv_shares(self):
        return self._tnq_employee().action_tnq_open_cv_shares()

    def action_tnq_open_skill_experience(self):
        return self._tnq_employee().action_tnq_open_skill_experience()
