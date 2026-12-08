# Architecture

```mermaid
flowchart LR
    Browser["Vue exam and admin interface"] --> API["Flask API"]
    API --> DB["MySQL, PostgreSQL, and SQL Server"]
    DB --> Log["Change logs and per-target sync status"]
    Log --> Worker["Scheduled Python sync service"]
    Worker --> DB
    Worker --> Conflicts["Conflict records"]
    Conflicts --> API
```

## Synchronization flow

1. A local write updates a row and records a change through the database's trigger or an explicit application log entry.
2. The Python worker reads pending changes and attempts to apply each change to its target.
3. Engine-specific session markers or database-user checks suppress duplicate logging during replay.
4. The worker updates the per-target status. Conflicts are available in the administrative interface, with optional SMTP notifications.

## Database setup

Use a test database for each engine. Create the business tables and synchronization tables before installing triggers, and seed the application roles before testing registration or administration.

### MySQL

Create and select `ExamSystemDB` before running the scripts. If you use a different database name, update the `USE` statement in `sync_tables.sql` and match `MYSQL_DATABASE` in your environment.

1. Run [`scheme.sql`](../SQL/mysql/scheme.sql) to create the application tables.
2. Run [`sync_tables.sql`](../SQL/mysql/sync_tables.sql) to create `DataChangeLog` and `ChangeLogSyncStatus`. The composite key `(LogID, TargetDB)` gives each change one status row per target.
3. Run [`triggers.sql`](../SQL/mysql/triggers.sql) to install change capture.

The MySQL triggers check for the database user `sync_service_user` when deciding whether to skip replay logging.

### PostgreSQL

Connect to the database configured in `POSTGRES_DATABASE`. Run [`scheme.sql`](../SQL/postgresql/scheme.sql), [`sync_tables.sql`](../SQL/postgresql/sync_tables.sql), and [`triggers.sql`](../SQL/postgresql/triggers.sql) in that order. Keep the quoted identifiers in the scripts so their casing matches the backend queries.

### SQL Server

Create `ExamSystemDB` and run the scripts with a client that supports the `GO` batch separator. Remove the duplicate comma on the `AssignedScore` declaration in [`scheme.sql`](../SQL/sqlserver/scheme.sql) before importing it. Then run [`sync_tables.sql`](../SQL/sqlserver/sync_tables.sql) and [`triggers.sql`](../SQL/sqlserver/triggers.sql).

### Verify synchronization

After provisioning, verify that a test write reaches each target and updates its own synchronization status. Demo mode stores accounts, questions, papers, links, and scores in memory. It uses the same role-based interface and exam scoring as the database-backed mode. Resolving or ignoring a demo conflict updates the dashboard without connecting to the three databases.
