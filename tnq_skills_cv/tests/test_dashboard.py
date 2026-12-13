from odoo.tests import tagged

from .common import OptCvCommon


@tagged('post_install', '-at_install')
class TestDashboardSources(OptCvCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        levels = cls.skill_type.skill_level_ids.sorted('level_progress')
        EmployeeSkill = cls.env['hr.employee.skill']
        for employee, skill, level in ((cls.e_mem, cls.python, levels[2]), (cls.e_mem, cls.react, levels[0]),
                                       (cls.e_lead, cls.python, levels[1]), (cls.e_other, cls.rust, levels[0])):
            EmployeeSkill.create({'employee_id': employee.id, 'skill_id': skill.id,
                                  'skill_type_id': cls.skill_type.id, 'skill_level_id': level.id})

    def data(self, code, user, params=None):
        return self.env['tnq.dashboard.source'].with_user(user).get_data_by_code(code, params or {})

    def test_top_skills_scoped(self):
        payload = self.data('people.top_skills', self.u_lead)
        self.assertEqual(payload['type'], 'chart')
        values = dict(zip(payload['labels'], payload['datasets'][0]['data']))
        self.assertEqual(values, {'Python': 2, 'React': 1}, "e_other is out of the leader's scope")
        payload = self.data('people.top_skills', self.u_exec, {'limit': 1})
        self.assertEqual(payload['labels'], ['Python'])

    def test_distribution_and_levels(self):
        payload = self.data('people.skill_distribution', self.u_lead)
        self.assertEqual(dict(zip(payload['labels'], payload['datasets'][0]['data'])).get('Tech'), 2)
        payload = self.data('people.headcount_by_level', self.u_lead, {'skill_type_id': self.skill_type.id})
        self.assertEqual(payload['labels'], ['Junior', 'Medior', 'Senior'])
        self.assertEqual(payload['datasets'][0]['data'], [1, 1, 1])

    def test_missing_public_name(self):
        self.assign(self.e_lead, self.p_public, self.d(10))
        self.assign(self.e_lead, self.p_private, self.d(10))
        payload = self.data('people.projects_missing_public_name', self.u_lead)
        self.assertEqual(payload['type'], 'number')
        self.assertEqual(payload['value'], 50.0)
        self.assertEqual(payload['format'], 'percent')
