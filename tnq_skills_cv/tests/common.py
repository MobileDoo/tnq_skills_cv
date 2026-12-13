from datetime import date, timedelta

from odoo.tests import TransactionCase


class OptCvCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.today = date.today()
        cls.ICP = cls.env['ir.config_parameter'].sudo()
        cls.ICP.set_str('tnq_skills_cv.sync_source', 'both')
        cls.ICP.set_int('tnq_skills_cv.gap_days', 60)

        g = lambda x: cls.env.ref(x).id
        mk = lambda login, groups: cls.env['res.users'].create({
            'name': login.title(), 'login': login,
            'group_ids': [(6, 0, [g(x) for x in groups])]})
        cls.u_lead = mk('cv_lead', ['tnq_base.group_leader', 'project.group_project_user'])
        cls.u_mem = mk('cv_mem', ['tnq_base.group_member', 'project.group_project_user'])
        cls.u_other = mk('cv_other', ['tnq_base.group_member'])
        cls.u_exec = mk('cv_exec', ['tnq_base.group_executive', 'project.group_project_user'])

        Employee = cls.env['hr.employee']
        cls.e_lead = Employee.create({'name': 'Lead Person', 'user_id': cls.u_lead.id, 'job_title': 'Tech Lead'})
        cls.e_mem = Employee.create({'name': 'Member Person', 'user_id': cls.u_mem.id, 'parent_id': cls.e_lead.id,
                                     'job_title': 'Senior Developer', 'work_email': 'member.person@example.com'})
        cls.e_other = Employee.create({'name': 'Other Person', 'user_id': cls.u_other.id, 'job_title': 'Tester'})

        SkillType = cls.env['hr.skill.type']
        cls.skill_type = SkillType.create({
            'name': 'Tech',
            'skill_level_ids': [(0, 0, {'name': 'Junior', 'level_progress': 30}),
                                (0, 0, {'name': 'Medior', 'level_progress': 60, 'default_level': True}),
                                (0, 0, {'name': 'Senior', 'level_progress': 90})],
            'skill_ids': [(0, 0, {'name': 'Python'}), (0, 0, {'name': 'React'}), (0, 0, {'name': 'Rust'})],
        })
        cls.python = cls.skill_type.skill_ids.filtered(lambda s: s.name == 'Python')
        cls.react = cls.skill_type.skill_ids.filtered(lambda s: s.name == 'React')
        cls.rust = cls.skill_type.skill_ids.filtered(lambda s: s.name == 'Rust')

        cls.customer = cls.env['res.partner'].create({'name': 'Zyxwv Megacorp Customer'})
        Project = cls.env['project.project']
        cls.p_public = Project.create({
            'name': 'SECRET-INTERNAL-ALPHA', 'partner_id': cls.customer.id,
            'public_name': 'Logistics platform for a retailer',
            'public_description': '<p>Warehouse and delivery optimisation platform.</p>',
            'tnq_skill_ids': [(6, 0, (cls.python | cls.react).ids)],
        })
        cls.p_private = Project.create({
            'name': 'HIDDEN-CODENAME-BETA', 'partner_id': cls.customer.id,
            'tnq_skill_ids': [(6, 0, cls.python.ids)],
        })
        cls.role_dev = cls.env.ref('tnq_project_base.role_developer')
        cls.role_dev.public_label = 'Software Engineer'
        cls.line_type = cls.env.ref('tnq_skills_cv.resume_type_project')

    @classmethod
    def d(cls, days_ago):
        return cls.today - timedelta(days=days_ago)

    def timesheet(self, employee, project, day, hours=8.0):
        return self.env['account.analytic.line'].create({
            'name': 'work', 'employee_id': employee.id, 'project_id': project.id,
            'date': day, 'unit_amount': hours,
        })

    def assign(self, employee, project, start, end=False, role=None):
        return self.env['tnq.project.assignment'].create({
            'employee_id': employee.id, 'project_id': project.id, 'date_start': start, 'date_end': end,
            'role_id': (role or self.role_dev).id,
        })

    def project_lines(self, employee, project=None):
        domain = [('employee_id', '=', employee.id), ('tnq_project_id', '!=', False)]
        if project:
            domain.append(('tnq_project_id', '=', project.id))
        return self.env['hr.resume.line'].search(domain, order='date_start')
