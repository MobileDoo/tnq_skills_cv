from datetime import timedelta
from urllib.parse import unquote

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged

from .common import OptCvCommon

FORBIDDEN = ('SECRET-INTERNAL-ALPHA', 'HIDDEN-CODENAME-BETA', 'Zyxwv', 'Megacorp')


@tagged('post_install', '-at_install')
class TestCvShare(OptCvCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.assign(cls, cls.e_mem, cls.p_public, cls.d(500), cls.d(100))
        cls.assign(cls, cls.e_mem, cls.p_private, cls.d(90))
        cls.e_mem._tnq_sync_project_history()
        cls.env['hr.employee.skill'].create({
            'employee_id': cls.e_mem.id, 'skill_id': cls.python.id, 'skill_type_id': cls.skill_type.id,
            'skill_level_id': cls.skill_type.skill_level_ids[-1].id,
        })
        cls.share = cls.env['tnq.cv.share'].with_user(cls.u_lead).create({
            'employee_id': cls.e_mem.id, 'hide_contact': False, 'hide_photo': False,
        }).sudo()

    def get(self, url):
        return self.url_open(url, allow_redirects=False)

    def assert_clean(self, text):
        for needle in FORBIDDEN:
            self.assertNotIn(needle, text)

    def test_public_page_content(self):
        self.assertEqual(len(self.share.token), 43)
        res = self.get('/cv/s/%s' % self.share.token)
        self.assertEqual(res.status_code, 200)
        text = res.text
        self.assertIn('Logistics platform for a retailer', text)
        self.assertIn('Warehouse and delivery optimisation platform', text)
        self.assertIn('Software Engineer', text, "public role label")
        self.assertIn('Member Person', text)
        self.assertIn('member.person@example.com', text)
        self.assertIn('Python', text)
        self.assert_clean(text)
        self.assertEqual(res.headers.get('X-Robots-Tag'), 'noindex, nofollow')
        self.assertEqual(self.share.view_count, 1)
        self.assertEqual(self.share.view_ids.kind, 'page')
        self.assertTrue(self.share.view_ids.ip_address)

    def test_hidden_line_and_sections(self):
        self.project_lines(self.e_mem, self.p_public).tnq_hide_in_cv = True
        text = self.get('/cv/s/%s' % self.share.token).text
        self.assertNotIn('Logistics platform for a retailer', text)
        self.project_lines(self.e_mem, self.p_public).tnq_hide_in_cv = False
        self.share.write({'show_projects': False, 'show_skills': False})
        text = self.get('/cv/s/%s' % self.share.token).text
        self.assertNotIn('Logistics platform for a retailer', text)
        self.assertNotIn('Python', text)

    def test_anonymized(self):
        self.share.write({'anonymize': True, 'alias': 'Senior Developer A'})
        text = self.get('/cv/s/%s' % self.share.token).text
        self.assertIn('Senior Developer A', text)
        self.assertNotIn('Member Person', text)
        self.assertNotIn('member.person@example.com', text)
        self.assertNotIn('data:image', text)
        self.assert_clean(text)

    def test_pdf(self):
        self.share.write({'anonymize': True, 'alias': 'Senior Developer A'})
        res = self.get('/cv/s/%s/pdf' % self.share.token)
        self.assertEqual(res.status_code, 200)
        self.assertIn('Senior Developer A', unquote(res.headers['Content-Disposition']))
        # in test mode reports are rendered as HTML: check the rendered document
        text = res.content.decode()
        self.assertIn('Logistics platform for a retailer', text)
        self.assertNotIn('Member Person', text)
        self.assert_clean(text)
        self.assert_clean(unquote(res.headers['Content-Disposition']))
        self.assertEqual(self.share.view_ids.kind, 'pdf')

    def test_unavailable_links(self):
        res = self.get('/cv/s/%s' % ('x' * 43))
        self.assertEqual(res.status_code, 404)
        self.assertIn('not available', res.text)
        self.assertEqual(self.get('/cv/s/short').status_code, 404)
        self.share.date_expiry = self.today - timedelta(days=1)
        self.assertEqual(self.share.state, 'expired')
        res = self.get('/cv/s/%s' % self.share.token)
        self.assertEqual(res.status_code, 410)
        self.assertNotIn('Member Person', res.text)
        self.assertEqual(self.get('/cv/s/%s/pdf' % self.share.token).status_code, 410)
        self.share.date_expiry = self.today
        self.assertEqual(self.get('/cv/s/%s' % self.share.token).status_code, 200)
        self.share.with_user(self.u_mem).action_revoke()  # the employee can revoke links to their CV
        self.assertEqual(self.share.state, 'revoked')
        self.assertEqual(self.get('/cv/s/%s' % self.share.token).status_code, 410)
        self.assertEqual(self.share.view_count, 1, "only successful views are logged")

    def test_regenerate_token(self):
        old = self.share.token
        self.share.with_user(self.u_lead).action_regenerate_token()
        self.assertNotEqual(self.share.token, old)
        self.assertEqual(self.get('/cv/s/%s' % old).status_code, 404)
        self.assertEqual(self.get('/cv/s/%s' % self.share.token).status_code, 200)
        # token can't be forced by a user
        self.share.with_user(self.u_lead).write({'token': 'a' * 43})
        self.assertNotEqual(self.share.token, 'a' * 43)

    def test_share_access(self):
        Share = self.env['tnq.cv.share']
        with self.assertRaises(AccessError):
            Share.with_user(self.u_mem).create({'employee_id': self.e_mem.id})
        with self.assertRaises(ValidationError):
            Share.with_user(self.u_lead).create({'employee_id': self.e_other.id})
        self.assertEqual(Share.with_user(self.u_mem).search([]), self.share)
        self.assertEqual(Share.with_user(self.u_lead).search([]), self.share)
        self.assertFalse(Share.with_user(self.u_other).search([]))
        self.assertIn(self.share, Share.with_user(self.u_exec).search([]))
        with self.assertRaises(AccessError):
            self.share.with_user(self.u_other).read(['token'])
        with self.assertRaises(AccessError):
            self.share.with_user(self.u_other).action_revoke()
        hr_officer = self.env['res.users'].create({
            'name': 'HR', 'login': 'cv_hr', 'group_ids': [(6, 0, [self.env.ref('hr.group_hr_user').id])]})
        other_share = Share.with_user(hr_officer).create({'employee_id': self.e_other.id})
        self.assertTrue(other_share.url.endswith('/cv/s/%s' % other_share.sudo().token))

    def test_internal_cv_report(self):
        line = self.project_lines(self.e_mem, self.p_private)
        line.tnq_hide_in_cv = True
        html = self.env['ir.actions.report']._render_qweb_html(
            'hr_skills.action_report_employee_cv', self.e_mem.ids,
            data={'color_primary': '#000', 'color_secondary': '#000', 'show_skills': True})[0].decode()
        self.assertIn('SECRET-INTERNAL-ALPHA', html, "internal CV keeps the real project name")
        self.assertNotIn('HIDDEN-CODENAME-BETA', html, "hidden lines are not printed")
        self.assertIn(self.role_dev.name, html)
