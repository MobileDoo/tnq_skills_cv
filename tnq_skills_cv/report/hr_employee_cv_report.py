from odoo import models


class ReportHrSkillsEmployeeCv(models.AbstractModel):
    """Internal CV (hr_skills): real project names are allowed, but lines flagged
    "Hide in CV" are never printed."""
    _inherit = 'report.hr_skills.report_employee_cv'

    def _get_report_values(self, docids, data=None):
        values = super()._get_report_values(docids, data=data)
        resume_lines = values.get('resume_lines') or {}
        for employee, by_type in resume_lines.items():
            for type_name in list(by_type):
                lines = by_type[type_name].filtered(lambda l: not l.tnq_hide_in_cv)
                if lines:
                    by_type[type_name] = lines
                else:
                    del by_type[type_name]
        return values
