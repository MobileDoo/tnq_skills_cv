from collections import Counter, defaultdict

from odoo import api, fields, models


class HrEmployeeSkill(models.Model):
    _inherit = 'hr.employee.skill'

    tnq_experience_years = fields.Float(
        string='Project experience (years)', digits=(16, 1), compute='_compute_tnq_experience_years',
        help="Real experience computed from the project periods using this skill.")

    @api.depends('employee_id', 'skill_id')
    def _compute_tnq_experience_years(self):
        data = {
            (rec.employee_id.id, rec.skill_id.id): rec.years
            for rec in self.env['tnq.skill.experience'].sudo().search(
                [('employee_id', 'in', self.employee_id.ids), ('skill_id', 'in', self.skill_id.ids)])
        }
        for rec in self:
            rec.tnq_experience_years = data.get((rec.employee_id.id, rec.skill_id.id), 0.0)

    # ------------------------------------------------------------------
    # Dashboard providers (category People). Called with the viewer's env;
    # data read with sudo() is always restricted to the viewer's scope.
    # ------------------------------------------------------------------
    @api.model
    def _tnq_dash_scope_skills(self, params):
        employees = self.env.user._tnq_scope_employees().filtered('active')
        if params.get('company_ids'):
            employees = employees.filtered(lambda e: e.company_id.id in params['company_ids'])
        if params.get('department_id'):
            dept = self.env['hr.department'].sudo().browse(int(params['department_id']))
            employees = employees.filtered(lambda e: e.department_id and e.department_id.id in
                                           self.env['hr.department'].sudo().search([('id', 'child_of', dept.id)]).ids)
        if params.get('employee_id'):
            employees = employees.filtered(lambda e: e.id == int(params['employee_id']))
        today = fields.Date.context_today(self)
        domain = [('employee_id', 'in', employees.ids), ('skill_type_id.active', '=', True),
                  ('skill_type_id.is_certification', '=', False),
                  '|', ('valid_to', '=', False), ('valid_to', '>=', today)]
        if params.get('skill_type_id'):
            domain.append(('skill_type_id', '=', int(params['skill_type_id'])))
        return self.sudo().search(domain)

    @api.model
    def _tnq_dash_skill_distribution(self, params):
        """Number of people per skill type."""
        skills = self._tnq_dash_scope_skills(params)
        people = defaultdict(set)
        for rec in skills:
            people[rec.skill_type_id.name].add(rec.employee_id.id)
        items = sorted(people.items(), key=lambda kv: -len(kv[1]))
        return {
            'type': 'chart',
            'chart': params.get('chart') or 'doughnut',
            'labels': [k for k, _v in items],
            'datasets': [{'label': self.env._("People"), 'data': [len(v) for _k, v in items]}],
            'format': 'integer',
        }

    @api.model
    def _tnq_dash_top_skills(self, params):
        """Skills owned by the most people."""
        skills = self._tnq_dash_scope_skills(params)
        counter = Counter()
        for rec in skills:
            counter[rec.skill_id.name] += 1
        top = counter.most_common(int(params.get('limit') or 10))
        return {
            'type': 'chart',
            'chart': params.get('chart') or 'hbar',
            'labels': [k for k, _v in top],
            'datasets': [{'label': self.env._("People"), 'data': [v for _k, v in top]}],
            'format': 'integer',
        }

    @api.model
    def _tnq_dash_headcount_by_level(self, params):
        """Headcount per skill level (one dataset per skill type, levels ordered by progress)."""
        skills = self._tnq_dash_scope_skills(params)
        if params.get('skill_id'):
            skills = skills.filtered(lambda s: s.skill_id.id == int(params['skill_id']))
        levels = skills.skill_level_id.sorted(lambda l: (l.level_progress, l.name))
        labels = []
        for level in levels:
            if level.name not in labels:
                labels.append(level.name)
        datasets = []
        for skill_type in skills.skill_type_id.sorted('sequence'):
            type_skills = skills.filtered(lambda s: s.skill_type_id == skill_type)
            people = defaultdict(set)
            for rec in type_skills:
                people[rec.skill_level_id.name].add(rec.employee_id.id)
            datasets.append({'label': skill_type.name, 'data': [len(people.get(label, ())) for label in labels]})
        return {
            'type': 'chart',
            'chart': params.get('chart') or 'stacked_bar',
            'labels': labels,
            'datasets': datasets,
            'format': 'integer',
        }
