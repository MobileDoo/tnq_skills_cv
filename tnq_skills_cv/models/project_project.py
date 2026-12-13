from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    tnq_skill_ids = fields.Many2many(
        'hr.skill', 'tnq_project_skill_rel', 'project_id', 'skill_id', string='Tech stack',
        help="Technologies and skills used on the project. They feed the skill suggestions and the "
             "experience years of the people who worked on it.")

    # ------------------------------------------------------------------
    # Dashboard provider (category People)
    # ------------------------------------------------------------------
    def _tnq_dash_missing_public_name(self, params):
        """% of the viewer's active projects without a public name (they can't appear on shared CVs)."""
        projects = self.env.user._tnq_scope_projects().filtered('active')
        if params.get('company_ids'):
            projects = projects.filtered(lambda p: not p.company_id or p.company_id.id in params['company_ids'])
        if params.get('department_id'):
            projects = projects.filtered(lambda p: p.department_id.id == int(params['department_id']))
        if params.get('project_id'):
            projects = projects.filtered(lambda p: p.id == int(params['project_id']))
        projects = projects.filtered(lambda p: not p.is_template)
        total = len(projects)
        missing = projects.filtered(lambda p: not p.public_name)
        value = round(100.0 * len(missing) / total, 1) if total else 0.0
        return {
            'type': 'number',
            'value': value,
            'format': 'percent',
            'unit': '%',
            'target': 0,
            'help': self.env._("%(missing)s of %(total)s active projects have no public name.",
                               missing=len(missing), total=total),
            'action': {
                'type': 'ir.actions.act_window',
                'name': self.env._("Projects without public name"),
                'res_model': 'project.project',
                'views': [[False, 'list'], [False, 'form']],
                'domain': [('id', 'in', missing.ids)],
            },
        }
