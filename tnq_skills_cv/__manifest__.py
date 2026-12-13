{
    'name': 'Skills and Shareable CV',
    'version': '20.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Project tech stacks, automatic project history on resumes, skill experience and secure CV share links',
    'description': """
Skills & CV for the Optimize apps
==================================
* Tech stack (skills) on projects.
* Automatic "Project" resume lines built from timesheets and/or project assignments
  (monthly cron, per-employee and global sync, user edits are never overwritten).
* Skill suggestions and real experience years per skill from project periods.
* Internal CV (extends the standard Skills CV report) and anonymisable external
  share links (/cv/s/<token>) that only expose public project names.
* Dashboard data sources (category People).
""",
    'author': 'TNQ',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['tnq_project_base', 'hr_skills'],
    'data': [
        'security/ir.access.csv',
        'data/hr_resume_type_data.xml',
        'data/ir_cron_data.xml',
        'data/ir_actions_server_data.xml',
        'data/tnq_dashboard_source_data.xml',
        'report/hr_employee_cv_templates.xml',
        'report/tnq_cv_public_templates.xml',
        'views/project_project_views.xml',
        'views/hr_resume_line_views.xml',
        'views/tnq_skill_experience_views.xml',
        'views/tnq_cv_share_views.xml',
        'views/hr_employee_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/tnq_skills_cv_demo.xml',
    ],
    'installable': True,
    'application': False,
}
