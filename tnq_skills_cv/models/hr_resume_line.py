from odoo import api, fields, models

# Editing one of these fields by hand on an automatic line "locks" it: the sync
# will never modify nor delete it afterwards.
OPT_LOCKING_FIELDS = {
    'name', 'description', 'date_start', 'date_end', 'line_type_id',
    'tnq_project_id', 'tnq_role_id', 'tnq_role_name', 'tnq_hours', 'employee_id',
}


class HrResumeLine(models.Model):
    _inherit = 'hr.resume.line'

    tnq_project_id = fields.Many2one(
        'project.project', string='Project', index='btree_not_null', ondelete='set null',
        help="Project this line describes. Its public name/description is used on externally shared CVs.")
    tnq_auto = fields.Boolean(
        string='Synced automatically', readonly=True, copy=False,
        help="Created by the project history sync (timesheets / assignments).")
    tnq_locked = fields.Boolean(
        string='Locked', copy=False,
        help="Set when an automatic line is edited by hand: the sync no longer touches it.")
    tnq_hide_in_cv = fields.Boolean(
        string='Hide in CV', help="Keep the line in the history but never print or share it.")
    tnq_role_id = fields.Many2one('tnq.project.role', string='Project role')
    tnq_role_name = fields.Char(
        string='Role', help="Role shown on the CV: the project role, or the job title when there is no assignment.")
    tnq_hours = fields.Float(string='Hours logged', help="Timesheet hours logged on the project during this period.")
    tnq_public_name = fields.Char(related='tnq_project_id.public_name', string='Public project name')
    tnq_skill_ids = fields.Many2many(related='tnq_project_id.tnq_skill_ids', string='Tech stack')

    def _tnq_public_role_label(self):
        """Role label safe for external CVs."""
        self.ensure_one()
        if self.tnq_role_id:
            return self.tnq_role_id.public_label or self.tnq_role_id.name
        return self.tnq_role_name or ''

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self.env.context.get('tnq_sync') and lines.filtered('tnq_project_id'):
            lines.employee_id._tnq_refresh_skill_experience()
        return lines

    def write(self, vals):
        if not self.env.context.get('tnq_sync') and OPT_LOCKING_FIELDS & set(vals) and 'tnq_locked' not in vals:
            to_lock = self.filtered(lambda l: l.tnq_auto and not l.tnq_locked)
            if to_lock:
                # lock only lines whose value really changes (the web client may resend values)
                changed = to_lock.filtered(lambda l: l._tnq_values_differ(vals))
                if changed:
                    super(HrResumeLine, changed).write({'tnq_locked': True})
        employees = self.employee_id
        res = super().write(vals)
        if not self.env.context.get('tnq_sync') and {'date_start', 'date_end', 'tnq_project_id', 'employee_id'} & set(vals):
            (employees | self.employee_id)._tnq_refresh_skill_experience()
        return res

    def unlink(self):
        employees = self.filtered('tnq_project_id').employee_id
        res = super().unlink()
        if employees and not self.env.context.get('tnq_sync'):
            employees.exists()._tnq_refresh_skill_experience()
        return res

    def _tnq_values_differ(self, vals):
        self.ensure_one()
        for fname in OPT_LOCKING_FIELDS & set(vals):
            field = self._fields[fname]
            new = vals[fname]
            old = self[fname]
            if field.type == 'many2one':
                old = old.id
                new = new or False
            elif field.type == 'html':
                old, new = str(old or ''), str(new or '')
            elif field.type == 'date':
                new = fields.Date.to_date(new) if new else False
            elif field.type == 'float':
                if abs((old or 0.0) - (new or 0.0)) < 0.005:
                    continue
                return True
            if (old or False) != (new or False):
                return True
        return False

    def action_tnq_unlock(self):
        """Give the line back to the sync (it will be refreshed at the next sync)."""
        self.check_access('write')
        self.filtered('tnq_auto').with_context(tnq_sync=True).write({'tnq_locked': False})
        return True
