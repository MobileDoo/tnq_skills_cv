from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Non-stored helper used by ir.access domains (``user.tnq_scope_employee_ids.ids``):
    # access domains can't call private methods, so the tnq_project_base scope helper is
    # exposed through this computed field (same rules as ``_tnq_scope_employees``).
    tnq_scope_employee_ids = fields.Many2many(
        'hr.employee', compute='_compute_tnq_scope_employee_ids', compute_sudo=True,
        string='Employees in my Optimize scope')

    def _compute_tnq_scope_employee_ids(self):
        for user in self:
            user.tnq_scope_employee_ids = user._tnq_scope_employees() if user.id else False

    def _tnq_cv_can_manage(self, employees):
        """True if this user may sync / share / accept suggestions for all ``employees``:
        the employee themselves, HR officers, or leaders+ having them in their scope."""
        self.ensure_one()
        if self._is_superuser() or self.has_group('hr.group_hr_user'):
            return True
        employees = employees.sudo()
        if all(e.user_id == self for e in employees):
            return True
        if self._tnq_access_level() in ('leader', 'manager', 'executive'):
            return not (employees - self._tnq_scope_employees())
        return False
