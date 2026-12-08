# Exam Data Management Platform

A web application for managing question banks, assembling and publishing exams, and recording student results across MySQL, PostgreSQL, and SQL Server. An administrative dashboard displays synchronization status and conflicts.

## Project highlights

- Assemble exam papers from a question bank, assign scores, and publish papers for students.
- Let students take published exams online and receive a score after submission.
- Capture database changes with engine-specific triggers, replay changes on peer databases, and surface conflicts for review.

## Technology and repository layout

| Path | Contents |
| --- | --- |
| [`backend/`](backend/) | Flask API, database configuration, and scheduled synchronization |
| [`frontend/`](frontend/) | Vue 3, Element Plus, Axios, and ECharts interface |
| [`SQL/`](SQL/) | Database schemas, synchronization tables, and engine-specific triggers |
| [`docs/architecture.md`](docs/architecture.md) | Data flow and database setup requirements |

## Run the portfolio demo

The portfolio demo uses English throughout the interface and runs without a database. It supports demo account registration, role-based editing, exam assembly and publishing, student submissions, score reports, and simulated synchronization conflicts. Changes and scores are stored in memory and reset when the server restarts. The Flask server serves both the frontend and API.

1. From the repository root, create a Python 3.11 environment and install dependencies. On Windows PowerShell:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. In [`backend/app.py`](backend/app.py), set `MOCK_MODE = True`. Start the API:

   ```powershell
   .\.venv\Scripts\python.exe backend/app.py
   ```

3. Open [the English demo](http://127.0.0.1:5000/). Enter the username and password for one of the demo accounts below.

| Role | Username | Password | What to try |
| --- | --- | --- | --- |
| Administrator | `admin` | `Admin123` | Manage accounts, edit exam data, and resolve or ignore simulated conflicts individually or in batches. |
| Teacher | `teacher` | `Teacher123` | Add or edit questions, assemble a draft, set question points, publish an exam, and review scores. |
| Student | `student` | `Student123` | Take a published exam, see the result, and open the score report. |

If you switched modes while the API was running, restart Flask and reload the page.

## Run with databases

Set `MOCK_MODE = False`, copy [`.env.example`](.env.example) to `.env`, and supply a fresh Flask secret and local database credentials. For MySQL, create and select `ExamSystemDB`, then run [`scheme.sql`](SQL/mysql/scheme.sql), [`sync_tables.sql`](SQL/mysql/sync_tables.sql), and [`triggers.sql`](SQL/mysql/triggers.sql) in that order.

Use the same script order for [PostgreSQL](SQL/postgresql/) and [SQL Server](SQL/sqlserver/). See [Database setup](docs/architecture.md#database-setup) for engine-specific requirements and role seed data.

The database-backed mode uses the original Chinese interface.
