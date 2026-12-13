from odoo import fields, models

from .hr_employee import DEFAULT_GAP_DAYS, DEFAULT_SYNC_SOURCE, SYNC_SOURCES
from .tnq_cv_share import DEFAULT_VALIDITY_DAYS


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tnq_cv_sync_source = fields.Selection(
        SYNC_SOURCES, string='Project history source', default=DEFAULT_SYNC_SOURCE,
        config_parameter='tnq_skills_cv.sync_source',
        help="Where the project periods of the resumes come from.")
    tnq_cv_gap_days = fields.Integer(
        string='Split periods after (days)', default=DEFAULT_GAP_DAYS,
        config_parameter='tnq_skills_cv.gap_days',
        help="A new period starts on a project when there is no activity for more than this number of days.")
    tnq_cv_share_validity_days = fields.Integer(
        string='Default share link validity (days)', default=DEFAULT_VALIDITY_DAYS,
        config_parameter='tnq_skills_cv.share_validity_days')

    def action_tnq_sync_all_employees(self):
        return self.env['hr.employee'].action_tnq_sync_selected_or_all()
