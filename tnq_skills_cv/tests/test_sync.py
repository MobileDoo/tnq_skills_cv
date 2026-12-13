from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import OptCvCommon


@tagged('post_install', '-at_install')
class TestProjectHistorySync(OptCvCommon):

    def snapshot(self, employee):
        return [(l.id, l.name, l.date_start, l.date_end, l.tnq_role_name, l.tnq_hours, l.tnq_project_id.id)
                for l in self.project_lines(employee)]

    def test_timesheet_gap_split_and_hours(self):
        self.ICP.set_str('tnq_skills_cv.sync_source', 'timesheet')
        for days_ago in (300, 290, 280):  # first period
            self.timesheet(self.e_mem, self.p_public, self.d(days_ago), 4)
        for days_ago in (150, 100):  # 130 days later -> second period; 50 days gap -> same period
            self.timesheet(self.e_mem, self.p_public, self.d(days_ago), 2)
        self.e_mem._tnq_sync_project_history()
        lines = self.project_lines(self.e_mem)
        self.assertEqual(len(lines), 2)
        self.assertEqual((lines[0].date_start, lines[0].date_end), (self.d(300), self.d(280)))
        self.assertEqual((lines[1].date_start, lines[1].date_end), (self.d(150), self.d(100)))
        self.assertEqual(lines.mapped('tnq_hours'), [12.0, 4.0])
        self.assertTrue(all(lines.mapped('tnq_auto')))
        self.assertEqual(lines.line_type_id, self.line_type)
        # internal line: real name, public description, link to the project, job title as role fallback
        self.assertEqual(lines[0].name, 'SECRET-INTERNAL-ALPHA')
        self.assertIn('Warehouse and delivery', str(lines[0].description))
        self.assertEqual(lines[0].tnq_role_name, 'Senior Developer')
        # gap setting is honoured
        self.ICP.set_int('tnq_skills_cv.gap_days', 200)
        self.e_mem._tnq_sync_project_history()
        lines = self.project_lines(self.e_mem)
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines.date_start, lines.date_end, lines.tnq_hours), (self.d(300), self.d(100), 16.0))

    def test_idempotent(self):
        self.assign(self.e_mem, self.p_public, self.d(400), self.d(200))
        self.timesheet(self.e_mem, self.p_private, self.d(30))
        self.e_mem._tnq_sync_project_history()
        first = self.snapshot(self.e_mem)
        self.assertEqual(len(first), 2)
        stats = self.e_mem._tnq_sync_project_history()
        self.assertEqual(stats, {'created': 0, 'updated': 0, 'removed': 0})
        self.assertEqual(self.snapshot(self.e_mem), first)

    def test_assignment_role_and_ongoing(self):
        self.ICP.set_str('tnq_skills_cv.sync_source', 'assignment')
        self.assign(self.e_mem, self.p_public, self.d(100))  # still running
        self.assign(self.e_mem, self.p_private, self.d(-30))  # planned (future): ignored
        self.e_mem._tnq_sync_project_history()
        line = self.project_lines(self.e_mem)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.date_start, self.d(100))
        self.assertFalse(line.date_end, "ongoing assignment -> no end date (Present)")
        self.assertEqual(line.tnq_role_id, self.role_dev)
        self.assertEqual(line.tnq_role_name, self.role_dev.name)
        self.assertEqual(line._tnq_public_role_label(), 'Software Engineer')

    def test_both_sources_merge(self):
        # assignment 200..150 days ago, timesheets 120 and 20 days ago: with a 60 day gap,
        # the 120 one extends the assignment period, the 20 one starts a new period
        self.assign(self.e_mem, self.p_public, self.d(200), self.d(150))
        self.timesheet(self.e_mem, self.p_public, self.d(120), 3)
        self.timesheet(self.e_mem, self.p_public, self.d(20), 5)
        self.timesheet(self.e_mem, self.p_public, self.d(175), 1)  # inside the assignment
        self.e_mem._tnq_sync_project_history()
        lines = self.project_lines(self.e_mem)
        self.assertEqual([(l.date_start, l.date_end, l.tnq_hours) for l in lines],
                         [(self.d(200), self.d(120), 4.0), (self.d(20), self.d(20), 5.0)])
        self.assertEqual(lines[0].tnq_role_id, self.role_dev)
        # timesheet only: the assignment is ignored for the period (but still gives the role)
        self.ICP.set_str('tnq_skills_cv.sync_source', 'timesheet')
        self.e_mem._tnq_sync_project_history()
        lines = self.project_lines(self.e_mem)
        self.assertEqual([(l.date_start, l.date_end) for l in lines],
                         [(self.d(175), self.d(120)), (self.d(20), self.d(20))])
        self.assertEqual(lines[0].tnq_role_id, self.role_dev)
        self.assertEqual(lines[1].tnq_role_name, 'Senior Developer')

    def test_locked_and_manual_lines(self):
        self.assign(self.e_mem, self.p_public, self.d(300), self.d(200))
        self.assign(self.e_mem, self.p_private, self.d(100), self.d(50))
        manual = self.env['hr.resume.line'].create({
            'employee_id': self.e_mem.id, 'name': 'My own story', 'date_start': self.d(1000),
            'date_end': self.d(900), 'line_type_id': self.env.ref('hr_skills.resume_type_experience').id,
        })
        self.e_mem._tnq_sync_project_history()
        line_public = self.project_lines(self.e_mem, self.p_public)
        line_private = self.project_lines(self.e_mem, self.p_private)
        # the employee edits an automatic line -> locked
        line_public.with_user(self.u_mem).write({'name': 'Platform work, edited'})
        self.assertTrue(line_public.tnq_locked)
        # re-writing identical values does not lock
        line_private.with_user(self.u_mem).write({'name': line_private.name})
        self.assertFalse(line_private.tnq_locked)
        # hide flag does not lock but is kept
        line_private.with_user(self.u_mem).write({'tnq_hide_in_cv': True})
        self.assertFalse(line_private.tnq_locked)
        # source data changes / disappears
        self.env['tnq.project.assignment'].search([('employee_id', '=', self.e_mem.id)]).write(
            {'date_start': self.d(320)})
        self.e_mem._tnq_sync_project_history()
        self.assertEqual(line_public.name, 'Platform work, edited')
        self.assertEqual(line_public.date_start, self.d(300), "locked line is not updated")
        self.assertEqual(line_private.date_start, self.d(320), "unlocked line is updated")
        self.assertTrue(line_private.tnq_hide_in_cv)
        self.assertEqual(len(self.project_lines(self.e_mem)), 2, "no duplicate for the locked period")
        self.env['tnq.project.assignment'].search([('employee_id', '=', self.e_mem.id)]).unlink()
        self.e_mem._tnq_sync_project_history()
        self.assertTrue(line_public.exists(), "locked lines are never deleted")
        self.assertFalse(line_private.exists(), "auto lines whose source disappeared are removed")
        self.assertTrue(manual.exists(), "manual lines are never deleted")
        # unlocking gives it back to the sync, which removes it (no source anymore)
        line_public.action_tnq_unlock()
        self.e_mem._tnq_sync_project_history()
        self.assertFalse(line_public.exists())

    def test_manual_project_line_blocks_duplicate(self):
        self.assign(self.e_mem, self.p_public, self.d(300), self.d(200))
        manual = self.env['hr.resume.line'].create({
            'employee_id': self.e_mem.id, 'name': 'Typed by hand', 'date_start': self.d(310),
            'date_end': self.d(190), 'tnq_project_id': self.p_public.id, 'line_type_id': self.line_type.id,
        })
        self.e_mem._tnq_sync_project_history()
        self.assertEqual(self.project_lines(self.e_mem), manual)

    def test_sync_access(self):
        self.assign(self.e_mem, self.p_public, self.d(300), self.d(200))
        # self-service and leader of the employee
        self.e_mem.with_user(self.u_mem).action_tnq_sync_projects()
        self.env['hr.employee.public'].with_user(self.u_lead).browse(self.e_mem.id).action_tnq_sync_projects()
        self.assertEqual(len(self.project_lines(self.e_mem)), 1)
        with self.assertRaises(AccessError):
            self.env['hr.employee'].with_user(self.u_other).browse(self.e_mem.id).action_tnq_sync_projects()

    def test_cron(self):
        self.assign(self.e_other, self.p_public, self.d(30))
        self.env['hr.employee']._cron_tnq_sync_project_history()
        self.assertEqual(len(self.project_lines(self.e_other)), 1)
        cron = self.env.ref('tnq_skills_cv.ir_cron_tnq_sync_project_history')
        self.assertEqual((cron.interval_type, cron.nextcall.day), ('months', 1))
