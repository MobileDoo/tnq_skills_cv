import secrets
import string
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html2plaintext, is_html_empty

DEFAULT_VALIDITY_DAYS = 30


class OptCvShare(models.Model):
    """External, revocable and optionally anonymised link to an employee CV.

    The public page (``/cv/s/<token>``) is rendered from :meth:`_tnq_public_cv_data`,
    a plain dict built from whitelisted values only: projects appear only when they
    have a public name and are shown with their public name/description and the
    public role label. The real project name and the customer are never put in it.
    """
    _name = 'tnq.cv.share'
    _description = 'CV share link'
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    employee_id = fields.Many2one('hr.employee', required=True, index=True, ondelete='cascade', tracking=True)
    employee_user_id = fields.Many2one(related='employee_id.user_id', string='Employee user')
    company_id = fields.Many2one(related='employee_id.company_id', store=True)
    token = fields.Char(required=True, readonly=True, copy=False, index=True,
                        default=lambda self: self._tnq_new_token(), groups='base.group_user')
    url = fields.Char(string='Link', compute='_compute_url')
    date_expiry = fields.Date(
        string='Expires on', required=True, tracking=True,
        default=lambda self: fields.Date.context_today(self) + timedelta(days=self._tnq_default_validity()))
    revoked = fields.Boolean(readonly=True, copy=False, tracking=True)
    revoked_date = fields.Datetime(readonly=True, copy=False)
    state = fields.Selection([('active', 'Active'), ('expired', 'Expired'), ('revoked', 'Revoked')],
                             compute='_compute_state', search='_search_state')
    note = fields.Char(string='Internal note', help="e.g. who the link was sent to. Never shown on the CV.")

    anonymize = fields.Boolean(help="Hide the employee's name, contact details and photo; use the alias instead.")
    alias = fields.Char(string='Display name (alias)', compute='_compute_alias', store=True, readonly=False,
                        help='Name shown when anonymized, e.g. "Senior Developer A".')
    headline = fields.Char(compute='_compute_headline', store=True, readonly=False,
                           help="Title shown under the name (job title by default).")
    summary = fields.Text(string='Summary text', compute='_compute_summary', store=True, readonly=False)

    lang = fields.Selection('_tnq_lang_selection', string='CV language', required=True,
                            default=lambda self: self.env.lang or 'en_US',
                            help="Language of the public page and PDF (labels, public project names and descriptions).")

    show_summary = fields.Boolean(string='Summary', default=True)
    show_skills = fields.Boolean(string='Skills', default=True)
    show_projects = fields.Boolean(string='Projects', default=True)
    show_education = fields.Boolean(string='Education', default=True)
    show_certifications = fields.Boolean(string='Certifications', default=True)
    show_languages = fields.Boolean(string='Languages', default=True)
    hide_contact = fields.Boolean(string='Hide contact details', default=True)
    hide_photo = fields.Boolean(string='Hide photo', default=True)

    view_ids = fields.One2many('tnq.cv.share.view', 'share_id', string='Views', readonly=True)
    view_count = fields.Integer(compute='_compute_view_stats')
    last_view_date = fields.Datetime(compute='_compute_view_stats', string='Last viewed')

    _token_uniq = models.Constraint('UNIQUE(token)', 'The share token must be unique.')

    # ------------------------------------------------------------------
    # Defaults / computes
    # ------------------------------------------------------------------
    @api.model
    def _tnq_lang_selection(self):
        return self.env['res.lang'].get_installed()

    @api.model
    def _tnq_new_token(self):
        return secrets.token_urlsafe(32)

    @api.model
    def _tnq_default_validity(self):
        days = self.env['ir.config_parameter'].sudo().get_int('tnq_skills_cv.share_validity_days', DEFAULT_VALIDITY_DAYS)
        return days if days > 0 else DEFAULT_VALIDITY_DAYS

    @api.depends('employee_id', 'anonymize', 'alias')
    def _compute_name(self):
        for share in self:
            who = share.alias if share.anonymize and share.alias else share.employee_id.sudo().name
            share.name = self.env._("CV of %s", who or '?')

    def _compute_url(self):
        for share in self:
            share.url = share.sudo().token and f"{share.get_base_url()}/cv/s/{share.sudo().token}" or False

    @api.depends('employee_id', 'anonymize')
    def _compute_alias(self):
        for share in self:
            if share.alias or not share.anonymize:
                share.alias = share.alias
                continue
            employee = share.employee_id.sudo()
            title = employee.job_title or employee.job_id.name or self.env._("Consultant")
            letter = string.ascii_uppercase[(employee.id or 0) % 26]
            share.alias = f"{title} {letter}"

    @api.depends('employee_id')
    def _compute_headline(self):
        for share in self:
            employee = share.employee_id.sudo()
            share.headline = employee.job_title or employee.job_id.name or False

    @api.depends('employee_id')
    def _compute_summary(self):
        for share in self:
            share.summary = share.employee_id.sudo().tnq_cv_summary or False

    @api.depends('revoked', 'date_expiry')
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for share in self:
            if share.revoked:
                share.state = 'revoked'
            elif share.date_expiry and share.date_expiry < today:
                share.state = 'expired'
            else:
                share.state = 'active'

    def _search_state(self, operator, value):
        if operator not in ('=', 'in'):
            return NotImplemented
        today = fields.Date.context_today(self)
        values = [value] if isinstance(value, str) else list(value)
        domains = {
            'revoked': [('revoked', '=', True)],
            'expired': [('revoked', '=', False), ('date_expiry', '<', today)],
            'active': [('revoked', '=', False), ('date_expiry', '>=', today)],
        }
        result = []
        selected = [domains[v] for v in values if v in domains]
        for i, dom in enumerate(selected):
            if i:
                result = ['|'] + result
            result += dom
        return result or [('id', '=', False)]

    def _compute_view_stats(self):
        data = {
            share: (count, last)
            for share, count, last in self.env['tnq.cv.share.view'].sudo()._read_group(
                [('share_id', 'in', self.ids)], ['share_id'], ['__count', 'create_date:max'])
        }
        for share in self:
            share.view_count, share.last_view_date = data.get(share._origin, (0, False))

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------
    # Note: constraints run as sudo, so the creator's scope is checked in create/write.
    def _tnq_check_employee_scope(self, employee_ids):
        if self.env.su:
            return
        employees = self.env['hr.employee'].browse(employee_ids)
        if not self.env.user._tnq_cv_can_manage(employees):
            raise ValidationError(self.env._("You can only share the CV of people in your scope."))

    @api.model_create_multi
    def create(self, vals_list):
        user = self.env.user
        if not self.env.su and not (user.has_group('tnq_base.group_leader') or user.has_group('hr.group_hr_user')):
            raise AccessError(self.env._("Only leaders and HR officers can create CV share links."))
        for vals in vals_list:
            vals.pop('token', None)  # always generated server-side
            vals.pop('revoked', None)
        self._tnq_check_employee_scope([vals['employee_id'] for vals in vals_list if vals.get('employee_id')])
        return super().create(vals_list)

    def write(self, vals):
        vals.pop('token', None)  # see action_regenerate_token
        if 'revoked' in vals and not self.env.su:
            vals.pop('revoked')  # use action_revoke
        if vals.get('employee_id'):
            self._tnq_check_employee_scope([vals['employee_id']])
        return super().write(vals)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_revoke(self):
        self.check_access('write')
        self.sudo().write({'revoked': True, 'revoked_date': fields.Datetime.now()})
        return True

    def action_open_public(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.url, 'target': 'new'}

    def action_regenerate_token(self):
        """Invalidate the current link and issue a new one."""
        self.check_access('write')
        for share in self.sudo():
            super(OptCvShare, share).write({'token': self._tnq_new_token()})
        return True

    # ------------------------------------------------------------------
    # Public access
    # ------------------------------------------------------------------
    @api.model
    def _tnq_get_by_token(self, token):
        """Return ``(share, status)`` for a token: status is ``'ok'``, ``'gone'`` (expired or
        revoked: HTTP 410) or ``'unknown'`` (HTTP 404). ``share`` is sudo-ed."""
        if not token or len(token) < 20 or len(token) > 100 or not all(
                c.isalnum() or c in '-_' for c in token):
            return self.browse(), 'unknown'
        share = self.sudo().search([('token', '=', token)], limit=1)
        if not share or not secrets.compare_digest(share.token, token):
            return self.browse(), 'unknown'
        if share.state != 'active' or not share.employee_id.active:
            return share, 'gone'
        return share, 'ok'

    def _tnq_log_view(self, ip=None, user_agent=None, kind='page'):
        self.ensure_one()
        self.env['tnq.cv.share.view'].sudo().create({
            'share_id': self.id,
            'ip_address': (ip or '')[:64],
            'user_agent': (user_agent or '')[:512],
            'kind': kind,
        })

    @staticmethod
    def _tnq_period_label(date_start, date_end, present_label):
        def fmt(d):
            return d.strftime('%m/%Y') if d else ''
        return f"{fmt(date_start)} – {fmt(date_end) if date_end else present_label}"

    def _tnq_public_cv_data(self):
        """Whitelisted, plain data for the external CV. Never contains record objects."""
        self.ensure_one()
        share = self.sudo()
        employee = share.employee_id
        today = fields.Date.context_today(self)
        present = self.env._("Present")
        lang_type = self.env.ref('hr_skills.hr_skill_type_lang', raise_if_not_found=False)
        education_type = self.env.ref('hr_skills.resume_type_education', raise_if_not_found=False)
        anonymous = share.anonymize

        data = {
            'title': share.alias if anonymous else employee.name,
            'name': (share.alias or self.env._("Candidate")) if anonymous else employee.name,
            'headline': share.headline or '',
            'company': '' if anonymous else (employee.company_id.name or ''),
            'photo': False,
            'contact': [],
            'summary': (share.summary or '') if share.show_summary else '',
            'skills': [],
            'projects': [],
            'education': [],
            'certifications': [],
            'languages': [],
        }
        if not anonymous and not share.hide_photo and employee.image_128:
            data['photo'] = 'data:image/png;base64,%s' % employee.image_128.to_base64()
        if not anonymous and not share.hide_contact:
            data['contact'] = [v for v in (employee.work_email, employee.work_phone, employee.mobile_phone) if v]

        current_skills = employee.employee_skill_ids.filtered(
            lambda s: s.skill_type_id.active and (not s.valid_to or s.valid_to >= today))
        experience = {rec.skill_id.id: rec.years for rec in employee.tnq_skill_experience_ids}
        if share.show_skills:
            for skill in current_skills.filtered(
                    lambda s: not s.is_certification and s.skill_type_id != lang_type).sorted(
                    lambda s: (s.skill_type_id.sequence, -s.level_progress, s.skill_id.name)):
                data['skills'].append({
                    'type': skill.skill_type_id.name,
                    'name': skill.skill_id.name,
                    'level': skill.skill_level_id.name,
                    'progress': skill.level_progress or 0,
                    'years': experience.get(skill.skill_id.id, 0.0),
                })
        if share.show_languages and lang_type:
            for skill in current_skills.filtered(lambda s: s.skill_type_id == lang_type):
                data['languages'].append({'name': skill.skill_id.name, 'level': skill.skill_level_id.name})
        if share.show_certifications:
            for cert in employee.employee_skill_ids.filtered(
                    lambda s: s.is_certification and s.skill_type_id.active).sorted('valid_from', reverse=True):
                data['certifications'].append({
                    'name': cert.skill_id.name,
                    'level': cert.skill_level_id.name,
                    'period': self._tnq_period_label(cert.valid_from, cert.valid_to, '') if cert.valid_to
                    else (cert.valid_from.strftime('%m/%Y') if cert.valid_from else ''),
                })
        lines = employee.resume_line_ids.filtered(lambda l: not l.tnq_hide_in_cv)
        if share.show_projects:
            project_lines = lines.filtered(lambda l: l.tnq_project_id and l.tnq_project_id.public_name)
            for line in project_lines.sorted(lambda l: (l.date_end or today, l.date_start), reverse=True):
                project = line.tnq_project_id
                description = project.public_description
                data['projects'].append({
                    'name': project.public_name,
                    'description': Markup(description) if not is_html_empty(description) else '',
                    'role': line._tnq_public_role_label(),
                    'period': self._tnq_period_label(line.date_start, line.date_end, present),
                    'skills': project.tnq_skill_ids.mapped('name'),
                })
        if share.show_education and education_type:
            for line in lines.filtered(lambda l: l.line_type_id == education_type).sorted('date_start', reverse=True):
                data['education'].append({
                    'name': line.name,
                    'period': self._tnq_period_label(line.date_start, line.date_end, present),
                    'description': html2plaintext(line.description) if not is_html_empty(line.description) else '',
                })
        return data


class OptCvShareView(models.Model):
    _name = 'tnq.cv.share.view'
    _description = 'CV share link view'
    _order = 'create_date desc, id desc'
    _rec_name = 'create_date'

    share_id = fields.Many2one('tnq.cv.share', required=True, index=True, ondelete='cascade', readonly=True)
    employee_id = fields.Many2one(related='share_id.employee_id', string='Employee')
    ip_address = fields.Char(string='IP address', readonly=True)
    user_agent = fields.Char(readonly=True)
    kind = fields.Selection([('page', 'Web page'), ('pdf', 'PDF download')], default='page', readonly=True)
