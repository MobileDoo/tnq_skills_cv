from odoo import api, models


class ReportOptCvPublic(models.AbstractModel):
    """PDF of an external CV share. Only the whitelisted dict produced by
    ``tnq.cv.share._tnq_public_cv_data`` reaches the template."""
    _name = 'report.tnq_skills_cv.report_cv_public'
    _description = 'Shared CV (external)'

    @api.model
    def _get_report_values(self, docids, data=None):
        shares = self.env['tnq.cv.share'].browse(docids)
        shares.check_access('read')
        cvs = [(share.id, share._tnq_public_cv_data()) for share in shares]
        return {
            'doc_ids': docids,
            'doc_model': 'tnq.cv.share',
            'cvs': cvs,
            'title': cvs[0][1]['title'] if len(cvs) == 1 else self.env._("Curriculum vitae"),
        }
