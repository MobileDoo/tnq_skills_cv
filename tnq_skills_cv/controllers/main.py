import logging

from odoo.http import Controller, request, route
from odoo.http.stream import content_disposition

_logger = logging.getLogger(__name__)

SECURITY_HEADERS = [
    ('X-Robots-Tag', 'noindex, nofollow'),
    ('Referrer-Policy', 'no-referrer'),
    ('Cache-Control', 'no-store, private'),
    ('X-Content-Type-Options', 'nosniff'),
]


class OptCvShareController(Controller):
    """Public access to shared CVs. Runs as sudo but only renders the whitelisted
    dict built by ``tnq.cv.share._tnq_public_cv_data``."""

    def _visitor_lang(self):
        """Best installed language from the browser's Accept-Language header."""
        installed = [code for code, _name in request.env['res.lang'].sudo().get_installed()]
        accept = request.httprequest.accept_languages
        for value, _quality in accept:
            code = value.replace('-', '_')
            for candidate in installed:
                if candidate.lower() == code.lower() or candidate.split('_')[0].lower() == code.split('_')[0].lower():
                    return candidate
        return 'en_US' if 'en_US' in installed else (installed[0] if installed else None)

    def _unavailable(self, status):
        lang = self._visitor_lang()
        if lang:
            request.update_context(lang=lang)
        return request.render('tnq_skills_cv.cv_public_unavailable', {}, status=410 if status == 'gone' else 404,
                              headers=SECURITY_HEADERS)

    def _client_info(self):
        httprequest = request.httprequest
        return httprequest.remote_addr, httprequest.headers.get('User-Agent', '')

    @route('/cv/s/<string:token>', type='http', auth='public', methods=['GET'], sitemap=False, readonly=False)
    def cv_share_page(self, token, **kwargs):
        share, status = request.env['tnq.cv.share']._tnq_get_by_token(token)
        if status != 'ok':
            return self._unavailable(status)
        ip, user_agent = self._client_info()
        share._tnq_log_view(ip, user_agent, 'page')
        request.update_context(lang=share.lang)
        share = share.with_context(lang=share.lang)
        values = {
            'cv': share._tnq_public_cv_data(),
            'pdf_url': '/cv/s/%s/pdf' % token,
        }
        return request.render('tnq_skills_cv.cv_public_page', values, headers=SECURITY_HEADERS)

    @route('/cv/s/<string:token>/pdf', type='http', auth='public', methods=['GET'], sitemap=False, readonly=False)
    def cv_share_pdf(self, token, **kwargs):
        share, status = request.env['tnq.cv.share']._tnq_get_by_token(token)
        if status != 'ok':
            return self._unavailable(status)
        ip, user_agent = self._client_info()
        share._tnq_log_view(ip, user_agent, 'pdf')
        request.update_context(lang=share.lang)
        share = share.with_context(lang=share.lang)
        content, _report_type = request.env['ir.actions.report'].sudo().with_context(lang=share.lang)._render_qweb_pdf(
            'tnq_skills_cv.action_report_cv_public', [share.id])
        title = share._tnq_public_cv_data()['title'] if share.anonymize else share.employee_id.name
        filename = 'CV - %s.pdf' % (title or 'Curriculum vitae')
        headers = SECURITY_HEADERS + [
            ('Content-Type', 'application/pdf' if _report_type == 'pdf' else 'text/html; charset=utf-8'),
            ('Content-Length', len(content)),
            ('Content-Disposition', content_disposition(filename)),
        ]
        return request.make_response(content, headers=headers)
