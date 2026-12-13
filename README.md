# Skills and Shareable CV

![Odoo 20.0](https://img.shields.io/badge/Odoo-20.0-714B67) ![License LGPL-3](https://img.shields.io/badge/license-LGPL--3-blue) ![Version 20.0.1.0.0](https://img.shields.io/badge/version-20.0.1.0.0-informational)

> Project tech stacks, automatic project history on resumes, skill experience and secure CV share links

Odoo 20.0 Community addon (`tnq_skills_cv`), free under LGPL-3.

![Cover](tnq_skills_cv/static/description/banner.png)

## Overview

Keep employee resumes current from real project work, and send a clean CV to a prospect with a link that expires, without exposing customer names.

## Features

- **Project history on resumes**: A monthly job, or the Sync button, turns project assignments and timesheets into resume lines with role, period and tech stack.
- **Public project profile**: Each project has a public name and description. CVs use these, never the customer name or internal project name.
- **Skill experience**: Years of experience per skill are computed from the projects where the skill was used. Skill suggestions come from the project tech stack.
- **Internal CV**: A printable CV for internal staffing, with real project names.
- **Shareable CV links**: Create a link per prospect: choose sections, language, an alias to anonymize the person, hide photo and contact details, set an expiry date.
- **Tracking and revocation**: See how many times a link was opened and when; revoke it at any time. Expired and revoked links stop working immediately.

## Screenshots

Resume lines and skills built from project assignments.

![Resume lines and skills built from project assignments.](tnq_skills_cv/static/description/cv_1_resume_screenshot.png)

The public CV behind a share link: anonymized, with public project descriptions only.

![The public CV behind a share link: anonymized, with public project descriptions only.](tnq_skills_cv/static/description/cv_4_public_link.png)

Share links with expiry, views and state.

![Share links with expiry, views and state.](tnq_skills_cv/static/description/cv_2_share_links.png)

Projects with their public profile and tech stack.

![Projects with their public profile and tech stack.](tnq_skills_cv/static/description/cv_3_projects.png)

## Getting started

1. Install Skills and Shareable CV (it brings Employees, Skills, Project and Timesheets).
2. Fill in the public name, description and tech stack of your projects, and the team assignments.
3. Click Sync projects on an employee, or let the monthly job do it; then use Share CV to create a link.

## Requirements

Odoo 20 Community: hr, hr_skills, project, hr_timesheet, with the free Optimize Base and Optimize Project Base modules.

Depends on: `tnq_project_base`, `hr_skills`.

## Installation

Clone this repository (branch `20.0`) and every repository of the modules it depends on into a folder of your `addons_path`, restart Odoo, update the apps list and install **Skills and Shareable CV**. Modules of the suite are also available on the Odoo Apps store.

## The Optimize apps

- **Dashboard Builder** ([`tnq_dashboard`](https://github.com/MobileDoo/tnq_dashboard)): Configurable dashboards with templates for each role.
- **Skills and Shareable CV** ([`tnq_skills_cv`](https://github.com/MobileDoo/tnq_skills_cv)): Project history on resumes and secure CV links.
- **Role-based KPI** ([`tnq_kpi`](https://github.com/MobileDoo/tnq_kpi)): Monthly KPI for members, leaders, managers and CTO.
- **Management P&L** ([`tnq_finance`](https://github.com/MobileDoo/tnq_finance)): Department P&L for managed and autonomous units.

## License

LGPL-3. See [LICENSE](LICENSE).
