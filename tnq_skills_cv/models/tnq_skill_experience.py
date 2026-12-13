from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class OptSkillExperience(models.Model):
    """Real experience per employee and skill, derived from the project periods of the
    employee's resume (projects carrying the skill in their tech stack).

    Also acts as the *suggestion list*: a skill the employee used on projects but does
    not have on their profile is ``suggested`` until accepted (creates the employee
    skill) or dismissed. Nothing is ever added automatically.
    """
    _name = 'tnq.skill.experience'
    _description = 'Skill experience from projects'
    _order = 'employee_id, years desc, skill_id'
    _rec_name = 'skill_id'

    employee_id = fields.Many2one('hr.employee', required=True, index=True, ondelete='cascade', readonly=True)
    user_id = fields.Many2one(related='employee_id.user_id', string='User')
    company_id = fields.Many2one(related='employee_id.company_id', store=True)
    department_id = fields.Many2one(related='employee_id.department_id', string='Department')
    skill_id = fields.Many2one('hr.skill', required=True, index=True, ondelete='cascade', readonly=True)
    skill_type_id = fields.Many2one(related='skill_id.skill_type_id', store=True)
    days = fields.Integer(readonly=True, help="Distinct days covered by project periods using this skill.")
    years = fields.Float(string='Experience (years)', digits=(16, 1), readonly=True)
    project_ids = fields.Many2many('project.project', string='Projects', readonly=True)
    project_count = fields.Integer(compute='_compute_project_count')
    date_first = fields.Date(string='First used', readonly=True)
    date_last = fields.Date(string='Last used', readonly=True)
    suggestion_state = fields.Selection([
        ('suggested', 'Suggested'),
        ('owned', 'On profile'),
        ('dismissed', 'Dismissed'),
    ], default='suggested', required=True, readonly=True)

    _employee_skill_uniq = models.Constraint('UNIQUE(employee_id, skill_id)',
                                             'One experience line per employee and skill.')

    @api.depends('project_ids')
    def _compute_project_count(self):
        for rec in self:
            rec.project_count = len(rec.project_ids)

    def _tnq_check_can_manage(self):
        if not self.env.user._tnq_cv_can_manage(self.employee_id):
            raise AccessError(self.env._("You can only manage the skills of yourself or of people in your scope."))

    def action_accept(self):
        """Add the suggested skills to the employee profile (default level of the skill type)."""
        self._tnq_check_can_manage()
        EmployeeSkill = self.env['hr.employee.skill'].sudo()
        for rec in self.sudo().filtered(lambda r: r.suggestion_state != 'owned'):
            levels = rec.skill_id.skill_type_id.skill_level_ids
            level = levels.filtered('default_level')[:1] or levels.sorted('level_progress')[:1]
            if not level:
                raise UserError(self.env._("The skill type %s has no level.", rec.skill_type_id.name))
            if not rec.employee_id.employee_skill_ids.filtered(
                    lambda s: s.skill_id == rec.skill_id and (not s.valid_to or s.valid_to >= fields.Date.today())):
                EmployeeSkill.create({
                    'employee_id': rec.employee_id.id,
                    'skill_id': rec.skill_id.id,
                    'skill_type_id': rec.skill_type_id.id,
                    'skill_level_id': level.id,
                })
            rec.suggestion_state = 'owned'
        return True

    def action_dismiss(self):
        self._tnq_check_can_manage()
        self.sudo().filtered(lambda r: r.suggestion_state == 'suggested').suggestion_state = 'dismissed'
        return True

    def action_restore(self):
        self._tnq_check_can_manage()
        self.sudo().filtered(lambda r: r.suggestion_state == 'dismissed').suggestion_state = 'suggested'
        return True
