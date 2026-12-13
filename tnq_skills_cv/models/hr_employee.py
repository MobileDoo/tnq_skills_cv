import logging
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..tools import covered_days, days_to_years, merge_intervals, overlap_days

_logger = logging.getLogger(__name__)

SYNC_SOURCES = [
    ('timesheet', 'Timesheets'),
    ('assignment', 'Project assignments'),
    ('both', 'Timesheets and assignments (merged)'),
]
DEFAULT_SYNC_SOURCE = 'both'
DEFAULT_GAP_DAYS = 60


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    tnq_cv_summary = fields.Text(
        string='CV summary', translate=True,
        help="Short professional summary used as default on shared CVs.")
    tnq_skill_experience_ids = fields.One2many('tnq.skill.experience', 'employee_id', string='Skill experience')
    tnq_skill_suggestion_count = fields.Integer(compute='_compute_tnq_skill_suggestion_count',
                                                string='Skill suggestions')
    tnq_cv_share_ids = fields.One2many('tnq.cv.share', 'employee_id', string='CV share links')
    tnq_cv_share_count = fields.Integer(compute='_compute_tnq_cv_share_count', string='CV links')

    @api.depends('tnq_skill_experience_ids.suggestion_state')
    def _compute_tnq_skill_suggestion_count(self):
        data = dict(self.env['tnq.skill.experience'].sudo()._read_group(
            [('employee_id', 'in', self.ids), ('suggestion_state', '=', 'suggested')],
            ['employee_id'], ['__count']))
        for employee in self:
            employee.tnq_skill_suggestion_count = data.get(employee._origin, 0)

    def _compute_tnq_cv_share_count(self):
        # count only the links the current user can see
        data = dict(self.env['tnq.cv.share']._read_group(
            [('employee_id', 'in', self.ids)], ['employee_id'], ['__count']))
        for employee in self:
            employee.tnq_cv_share_count = data.get(employee._origin, 0)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    @api.model
    def _tnq_sync_settings(self):
        ICP = self.env['ir.config_parameter'].sudo()
        source = ICP.get_str('tnq_skills_cv.sync_source', DEFAULT_SYNC_SOURCE) or DEFAULT_SYNC_SOURCE
        if source not in dict(SYNC_SOURCES):
            source = DEFAULT_SYNC_SOURCE
        gap = ICP.get_int('tnq_skills_cv.gap_days', DEFAULT_GAP_DAYS)
        return source, max(gap, 0)

    # ------------------------------------------------------------------
    # Project periods
    # ------------------------------------------------------------------
    def _tnq_compute_project_periods(self):
        """Compute the project periods of the employees in ``self``.

        :return: ``{employee_id: {project: [period, ...]}}`` where a period is a dict
            with ``date_start``, ``date_end`` (False while ongoing), ``hours``,
            ``role_id`` and ``role_name``.
        """
        source, gap = self._tnq_sync_settings()
        today = fields.Date.context_today(self)
        employees = self.sudo()
        result = {emp.id: {} for emp in employees}
        if not employees:
            return result

        # timesheet days and hours, per employee / project
        ts_days = defaultdict(lambda: defaultdict(dict))  # emp_id -> project -> {date: hours}
        groups = self.env['account.analytic.line'].sudo().with_context(active_test=False)._read_group(
            [('employee_id', 'in', employees.ids), ('project_id', '!=', False), ('date', '<=', today)],
            ['employee_id', 'project_id', 'date:day'], ['unit_amount:sum'])
        for employee, project, day, hours in groups:
            if day:
                day = fields.Date.to_date(day)
                ts_days[employee.id][project][day] = ts_days[employee.id][project].get(day, 0.0) + (hours or 0.0)

        # assignments (also used for the role, whatever the source)
        assignments = self.env['tnq.project.assignment'].sudo().with_context(active_test=False).search(
            [('employee_id', 'in', employees.ids), ('date_start', '<=', today)], order='date_start, id')
        assignments_by_key = defaultdict(lambda: self.env['tnq.project.assignment'])
        for assignment in assignments:
            assignments_by_key[(assignment.employee_id.id, assignment.project_id)] |= assignment

        for employee in employees:
            intervals = defaultdict(list)  # project -> [(start, end, ongoing)]
            if source in ('timesheet', 'both'):
                for project, days in ts_days[employee.id].items():
                    intervals[project] += [(day, day, False) for day in days]
            if source in ('assignment', 'both'):
                for (emp_id, project), project_assignments in assignments_by_key.items():
                    if emp_id != employee.id:
                        continue
                    for assignment in project_assignments:
                        ongoing = not assignment.date_end or assignment.date_end >= today
                        end = min(assignment.date_end or today, today)
                        intervals[project].append((assignment.date_start, end, ongoing))
            fallback_role = employee.job_title or employee.job_id.name or False
            for project, project_intervals in intervals.items():
                periods = []
                project_assignments = assignments_by_key.get((employee.id, project), self.env['tnq.project.assignment'])
                for start, end, ongoing in merge_intervals(project_intervals, gap):
                    hours = sum(h for day, h in ts_days[employee.id].get(project, {}).items() if start <= day <= end)
                    best, best_overlap = None, 0
                    for assignment in project_assignments:
                        overlap = overlap_days(assignment.date_start, min(assignment.date_end or today, today), start, end)
                        if overlap and overlap >= best_overlap:
                            best, best_overlap = assignment, overlap
                    role = best.role_id if best else self.env['tnq.project.role']
                    periods.append({
                        'date_start': start,
                        'date_end': False if ongoing else end,
                        'hours': round(hours, 2),
                        'role_id': role.id or False,
                        'role_name': role.name or fallback_role,
                    })
                result[employee.id][project] = periods
        return result

    # ------------------------------------------------------------------
    # Sync
    # ------------------------------------------------------------------
    def _tnq_sync_project_history(self):
        """Create / update / remove the automatic "Project" resume lines of ``self``.

        Idempotent. Only ``tnq_auto`` lines that are not ``tnq_locked`` are written or
        removed; manual lines and locked lines are never touched, and a computed period
        overlapping one of them is considered already covered.
        """
        line_type = self.env.ref('tnq_skills_cv.resume_type_project')
        Line = self.env['hr.resume.line'].sudo().with_context(tnq_sync=True)
        today = fields.Date.context_today(self)
        all_periods = self._tnq_compute_project_periods()
        stats = {'created': 0, 'updated': 0, 'removed': 0}
        for employee in self.sudo():
            periods_by_project = all_periods.get(employee.id, {})
            lines = Line.search([('employee_id', '=', employee.id),
                                 '|', ('tnq_auto', '=', True), ('tnq_project_id', '!=', False)])
            auto_free = lines.filtered(lambda l: l.tnq_auto and not l.tnq_locked)
            blockers = lines - auto_free  # manual project lines + locked automatic lines
            used = Line.browse()

            def overlaps(line, start, end):
                return line.date_start <= end and (line.date_end or today) >= start

            for project, periods in periods_by_project.items():
                candidates = auto_free.filtered(lambda l: l.tnq_project_id == project).sorted('date_start')
                project_blockers = blockers.filtered(lambda l: l.tnq_project_id == project)
                for period in periods:
                    start, end = period['date_start'], period['date_end'] or today
                    if any(overlaps(b, start, end) for b in project_blockers):
                        continue
                    vals = {
                        'name': project.name,
                        'description': project.public_description or False,
                        'date_start': period['date_start'],
                        'date_end': period['date_end'],
                        'line_type_id': line_type.id,
                        'tnq_project_id': project.id,
                        'tnq_role_id': period['role_id'],
                        'tnq_role_name': period['role_name'],
                        'tnq_hours': period['hours'],
                    }
                    match = next((c for c in candidates if c not in used and overlaps(c, start, end)), None)
                    if match:
                        used |= match
                        if match._tnq_values_differ(vals):
                            match.write(vals)
                            stats['updated'] += 1
                    else:
                        used |= Line.create(dict(vals, employee_id=employee.id, tnq_auto=True))
                        stats['created'] += 1
            obsolete = auto_free - used
            if obsolete:
                stats['removed'] += len(obsolete)
                obsolete.unlink()
        self._tnq_refresh_skill_experience()
        return stats

    def _tnq_check_cv_manage(self):
        if not self.env.user._tnq_cv_can_manage(self):
            raise AccessError(self.env._("You can only manage the CV of yourself or of people in your scope."))

    def action_tnq_sync_projects(self):
        self._tnq_check_cv_manage()
        stats = self._tnq_sync_project_history()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("Project history synchronized"),
                'message': self.env._("%(created)s line(s) created, %(updated)s updated, %(removed)s removed.", **stats),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model
    def _tnq_sync_all_employees(self):
        employees = self.sudo().search([])
        stats = {'created': 0, 'updated': 0, 'removed': 0}
        for start in range(0, len(employees), 200):
            batch_stats = employees[start:start + 200]._tnq_sync_project_history()
            for key in stats:
                stats[key] += batch_stats[key]
        _logger.info("Project history sync: %s employees, %s", len(employees), stats)
        return stats

    @api.model
    def _cron_tnq_sync_project_history(self):
        return self._tnq_sync_all_employees()

    def action_tnq_sync_selected_or_all(self):
        """Server action: sync the selected employees, or everybody when none is selected."""
        if not (self.env.user.has_group('hr.group_hr_user') or self.env.user.has_group('tnq_base.group_manager')):
            raise AccessError(self.env._("Only HR officers and managers can synchronize several employees at once."))
        if self:
            self._tnq_check_cv_manage()
            stats = self._tnq_sync_project_history()
        else:
            if not (self.env.user.has_group('hr.group_hr_user') or self.env.user.has_group('tnq_base.group_executive')):
                raise AccessError(self.env._("Only HR officers and executives can synchronize all employees."))
            stats = self._tnq_sync_all_employees()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("Project history synchronized"),
                'message': self.env._("%(created)s line(s) created, %(updated)s updated, %(removed)s removed.", **stats),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    # ------------------------------------------------------------------
    # Skill experience & suggestions
    # ------------------------------------------------------------------
    def _tnq_skill_experience_data(self):
        """``{skill: {'days', 'years', 'projects', 'date_first', 'date_last'}}`` for one employee,
        from the resume lines linked to a project (overlapping periods counted once)."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        intervals = defaultdict(list)
        projects = defaultdict(lambda: self.env['project.project'].sudo())
        lines = self.env['hr.resume.line'].sudo().search(
            [('employee_id', '=', self.id), ('tnq_project_id', '!=', False)])
        for line in lines:
            start = line.date_start
            end = min(line.date_end or today, today)
            if not start or start > today:
                continue
            for skill in line.tnq_project_id.tnq_skill_ids:
                intervals[skill].append((start, end))
                projects[skill] |= line.tnq_project_id
        result = {}
        for skill, skill_intervals in intervals.items():
            days = covered_days(skill_intervals)
            result[skill] = {
                'days': days,
                'years': days_to_years(days),
                'projects': projects[skill],
                'date_first': min(i[0] for i in skill_intervals),
                'date_last': max(i[1] for i in skill_intervals),
            }
        return result

    def _tnq_refresh_skill_experience(self):
        Experience = self.env['tnq.skill.experience'].sudo()
        today = fields.Date.context_today(self)
        for employee in self.sudo():
            data = employee._tnq_skill_experience_data()
            existing = {rec.skill_id: rec for rec in Experience.search([('employee_id', '=', employee.id)])}
            current_skills = employee.employee_skill_ids.filtered(
                lambda s: not s.valid_to or s.valid_to >= today).skill_id
            for skill, info in data.items():
                vals = {
                    'days': info['days'],
                    'years': info['years'],
                    'project_ids': [(6, 0, info['projects'].ids)],
                    'date_first': info['date_first'],
                    'date_last': info['date_last'],
                }
                rec = existing.pop(skill, None)
                if skill in current_skills:
                    vals['suggestion_state'] = 'owned'
                elif not rec or rec.suggestion_state == 'owned':
                    vals['suggestion_state'] = 'suggested'
                if rec:
                    rec.write(vals)
                else:
                    Experience.create(dict(vals, employee_id=employee.id, skill_id=skill.id))
            if existing:
                Experience.browse([rec.id for rec in existing.values()]).unlink()

    def action_tnq_refresh_skill_experience(self):
        self._tnq_check_cv_manage()
        self._tnq_refresh_skill_experience()
        return True

    def action_tnq_open_skill_experience(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('tnq_skills_cv.tnq_skill_experience_action')
        action['domain'] = [('employee_id', '=', self.id)]
        action['context'] = {'search_default_suggested': 1}
        return action

    # ------------------------------------------------------------------
    # CV sharing
    # ------------------------------------------------------------------
    def action_tnq_share_cv(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Share CV"),
            'res_model': 'tnq.cv.share',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'current',
            'context': {'default_employee_id': self.id},
        }

    def action_tnq_open_cv_shares(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('tnq_skills_cv.tnq_cv_share_action')
        action['domain'] = [('employee_id', '=', self.id)]
        action['context'] = {'default_employee_id': self.id}
        return action
