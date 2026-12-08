import time
import json
from datetime import datetime
import threading
import smtplib
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from werkzeug.security import generate_password_hash

from config import (
    create_sqlserver_connection,
    create_mysql_connection,
    create_postgres_connection,
    get_email_config,
    get_optional_config
)


class EnhancedSyncService:
    """Multi-primary synchronization for MySQL, PostgreSQL, and SQL Server.
    Replay pending DataChangeLog entries on target databases and use session markers to prevent recursive triggers."""

    def __init__(self, email_config=None):
        # Initialize connections to all three databases.
        self.sqlserver_conn = create_sqlserver_connection()
        self.mysql_conn = create_mysql_connection()
        self.postgres_conn = create_postgres_connection()

        # Load mail settings from .env unless an override was supplied.
        self.email_config = email_config if email_config is not None else get_email_config()

        # Map database names to connections.
        self.CONN_MAP = {
            'sqlserver': self.sqlserver_conn,
            'mysql': self.mysql_conn,
            'postgres': self.postgres_conn
        }

        self.SYNC_STATUS = {
            'UNSYNCED': 0,          # Pending synchronization
            'SYNCED': 1,            # Synchronized
            'CONFLICT_RESOLVED': 2  # Conflict
        }

        # Database identifiers used by the triggers
        self.DB_IDENTIFIERS = {
            'sqlserver': 'SQLServer',
            'mysql': 'mysql',
            'postgres': 'postgres'
        }

        self.TARGET_MARKERS = {
            'sqlserver': 'SQLServer',
            'mysql': 'mysql',
            'postgres': 'postgres'
        }

        # Synchronization statistics
        self.sync_stats = {
            'total_synced': 0,
            'total_conflicts': 0,
            'total_errors': 0,
            'last_sync': None,
            'running': False
        }
        self.sync_thread = None

        self.SYNCHRONIZED_TABLES = [
            'Roles', 'Users', 'Questions', 'ExamPapers', 'PaperQuestions', 'ExamRecords'
        ]

        # Primary keys defined by each schema
        self.PK_MAP = {
            'Roles': 'RoleID',
            'Users': 'UserID',
            'Questions': 'QuestionID',
            'ExamPapers': 'PaperID',
            'PaperQuestions': 'ID',
            'ExamRecords': 'RecordID'
        }

        print(f"[{datetime.now()}] 三数据库同步服务初始化完成")

    # Change log queries and status updates

    def get_unsynced_changes(self, log_source_db: str, target_db_marker: str):
        log_conn = self.CONN_MAP[log_source_db]
        delay_seconds = 5
        unsynced_status = self.SYNC_STATUS['UNSYNCED']
        changes = []
        cursor = None

        try:
            if log_source_db == 'mysql':
                cursor = log_conn.cursor(dictionary=True)
                sql = """
                SELECT dcl.LogID, dcl.TableName, dcl.RecordID, dcl.OperationType,
                       dcl.ChangeData, dcl.SourceDB
                FROM DataChangeLog dcl
                JOIN ChangeLogSyncStatus clss ON dcl.LogID = clss.LogID
                WHERE clss.IsSynced = %s AND clss.TargetDB = %s
                AND dcl.ChangeTime < DATE_SUB(NOW(), INTERVAL %s SECOND)
                ORDER BY dcl.LogID LIMIT 50
                """
                params = (unsynced_status, target_db_marker, delay_seconds)
                cursor.execute(sql, params)
                changes = cursor.fetchall()

            elif log_source_db == 'postgres':
                cursor = log_conn.cursor()
                delay_str = f"{delay_seconds} seconds"
                sql = f"""
                SELECT
                    "dcl"."LogID", "dcl"."TableName", "dcl"."RecordID", "dcl"."OperationType",
                    "dcl"."ChangeData", "dcl"."SourceDB"
                FROM "DataChangeLog" dcl
                JOIN "ChangeLogSyncStatus" clss ON dcl."LogID" = clss."LogID"
                WHERE clss."IsSynced" = %s AND clss."TargetDB" = %s
                AND "dcl"."ChangeTime" < NOW() - INTERVAL '{delay_str}'
                ORDER BY "dcl"."LogID" LIMIT 50
                """
                params = (unsynced_status, target_db_marker)
                cursor.execute(sql, params)
                columns = [desc[0] for desc in cursor.description]
                changes = [dict(zip(columns, row)) for row in cursor.fetchall()]

            elif log_source_db == 'sqlserver':
                cursor = log_conn.cursor()
                sql = """
                SELECT TOP 50
                    dcl.LogID, dcl.TableName, dcl.RecordID, dcl.OperationType,
                    dcl.ChangeData, dcl.SourceDB
                FROM DataChangeLog dcl
                JOIN ChangeLogSyncStatus clss ON dcl.LogID = clss.LogID
                WHERE clss.IsSynced = %s AND clss.TargetDB = %s
                AND dcl.ChangeTime < DATEADD(second, -%s, GETDATE())
                ORDER BY dcl.LogID
                """
                params = (unsynced_status, target_db_marker, delay_seconds)
                cursor.execute(sql, params)
                columns = [desc[0] for desc in cursor.description]
                changes = [dict(zip(columns, row)) for row in cursor.fetchall()]

            else:
                raise ValueError(f"不支持的日志源数据库: {log_source_db}")

            for change in changes:
                if 'ChangeData' in change and isinstance(change['ChangeData'], (str, bytes)):
                    try:
                        data_to_load = (
                            change['ChangeData'].decode('utf-8')
                            if isinstance(change['ChangeData'], bytes)
                            else change['ChangeData']
                        )
                        parsed = json.loads(data_to_load)
                        change['ChangeData'] = parsed if isinstance(parsed, dict) else {}
                    except json.JSONDecodeError:
                        print(f"[{datetime.now()}] 警告: LogID {change.get('LogID')} 的 ChangeData 无法解析为 JSON。")
                        change['ChangeData'] = {}
                elif not isinstance(change.get('ChangeData'), dict):
                    change['ChangeData'] = {}

            return changes

        except Exception as e:
            print(f"[{datetime.now()}] {log_source_db} 日志查询出错: {e}")
            if log_source_db == 'postgres':
                log_conn.rollback()
            return []
        finally:
            if cursor:
                cursor.close()

    def _mark_sync_status(self, log_source_db: str, log_id, target_db_marker, status, error_msg=None):
        log_conn = self.CONN_MAP[log_source_db]
        cursor = log_conn.cursor()
        error_to_log = str(error_msg)[:255] if error_msg else None

        if log_source_db == 'postgres':
            sql = (
                'UPDATE "ChangeLogSyncStatus" '
                'SET "IsSynced" = %s, "SyncTime" = %s, "ErrorMessage" = %s '
                'WHERE "LogID" = %s AND "TargetDB" = %s'
            )
        else:
            sql = (
                "UPDATE ChangeLogSyncStatus "
                "SET IsSynced = %s, SyncTime = %s, ErrorMessage = %s "
                "WHERE LogID = %s AND TargetDB = %s"
            )

        params = (status, datetime.now(), error_to_log, log_id, target_db_marker)
        cursor.execute(sql, params)
        log_conn.commit()
        cursor.close()

    def mark_synced(self, log_source_db: str, log_id, target_db_marker):
        self._mark_sync_status(log_source_db, log_id, target_db_marker, self.SYNC_STATUS['SYNCED'])

    def handle_conflict(
        self,
        log_source_db,
        table,
        record_id,
        operation,
        conflict_type,
        log_id,
        source_db_marker,
        target_db_marker,
        source_data=None
    ):
        safe_conflict_msg = f"{str(conflict_type)[:200]}：操作={operation}, 表={table}, ID={record_id}"

        target_db_id = next(k for k, v in self.TARGET_MARKERS.items() if v == target_db_marker)
        target_conn = self.CONN_MAP[target_db_id]
        target_data = {}

        try:
            if hasattr(target_conn, 'ping'):
                target_conn.ping(reconnect=True)
            t_cursor = target_conn.cursor()
            pk = self.get_primary_key(table)
            t_cursor.execute(
                f"SELECT * FROM {self._quote_identifier(table, target_db_id)} "
                f"WHERE {self._quote_identifier(pk, target_db_id)} = %s",
                (record_id,)
            )
            row = t_cursor.fetchone()
            if row:
                cols = [desc[0] for desc in t_cursor.description]
                target_data = dict(zip(cols, row))
            t_cursor.close()

            log_conn = self.CONN_MAP[log_source_db]
            if hasattr(log_conn, 'ping'):
                log_conn.ping(reconnect=True)
            log_cursor = log_conn.cursor()

            if log_source_db == 'postgres':
                table_name = '"SyncConflicts"'
                fields = (
                    '"LogID", "TableName", "RecordID", "SourceDB", "TargetDB", '
                    '"SourceData", "TargetData", "ConflictType", "Status", "CreateTime"'
                )
                time_func = "CURRENT_TIMESTAMP"
            else:
                table_name = "SyncConflicts"
                fields = (
                    "LogID, TableName, RecordID, SourceDB, TargetDB, "
                    "SourceData, TargetData, ConflictType, Status, CreateTime"
                )
                time_func = "NOW()"

            insert_sql = (
                f"INSERT INTO {table_name} ({fields}) "
                f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, {time_func})"
            )

            params = (
                log_id,
                table,
                str(record_id),
                source_db_marker,
                target_db_marker,
                json.dumps(source_data, ensure_ascii=False),
                json.dumps(target_data, default=str, ensure_ascii=False),
                safe_conflict_msg
            )

            log_cursor.execute(insert_sql, params)
            log_conn.commit()
            log_cursor.close()

            self._mark_sync_status(
                log_source_db,
                log_id,
                target_db_marker,
                self.SYNC_STATUS['CONFLICT_RESOLVED'],
                safe_conflict_msg
            )

            self.send_conflict_email({
                'table': table,
                'record_id': record_id,
                'operation': operation,
                'conflict_type': conflict_type,
                'log_id': log_id,
                'time': datetime.now(),
                'source_db': source_db_marker,
                'target_db': target_db_marker
            })

        except Exception as e:
            print(f"[{datetime.now()}] 处理冲突记录失败: {e}")

    def resolve_conflict_manually(self, log_source_db: str, conflict_id: int, resolution_choice: str):
        log_conn = self.CONN_MAP[log_source_db]
        cursor = log_conn.cursor()

        try:
            if log_source_db == 'postgres':
                cursor.execute('SELECT * FROM "SyncConflicts" WHERE "ConflictID" = %s', (conflict_id,))
            else:
                cursor.execute('SELECT * FROM SyncConflicts WHERE ConflictID = %s', (conflict_id,))

            row = cursor.fetchone()
            if not row:
                print(f"未找到冲突记录 ID: {conflict_id}")
                return False

            columns = [desc[0] for desc in cursor.description]
            conflict_record = dict(zip(columns, row))

            if resolution_choice == 'OVERWRITE':
                table = conflict_record['TableName']
                target_db_marker = conflict_record['TargetDB']
                target_db_identifier = next(k for k, v in self.TARGET_MARKERS.items() if v == target_db_marker)
                target_conn = self.CONN_MAP[target_db_identifier]

                source_data = json.loads(conflict_record['SourceData']) if conflict_record.get('SourceData') else {}
                op_type = "UPDATE" if "INSERT" in str(conflict_record.get('ConflictType', '')) else "DELETE"

                fake_change = {
                    'LogID': conflict_record['LogID'],
                    'TableName': table,
                    'RecordID': conflict_record['RecordID'],
                    'OperationType': op_type,
                    'ChangeData': source_data
                }

                print(f"正在手动修复冲突: 强制 {op_type} 到 {target_db_identifier}...")
                self.apply_change(fake_change, target_conn, target_db_identifier)

            if log_source_db == 'postgres':
                status_sql = 'UPDATE "SyncConflicts" SET "Status" = 1 WHERE "ConflictID" = %s'
            else:
                status_sql = 'UPDATE SyncConflicts SET Status = 1 WHERE ConflictID = %s'

            cursor.execute(status_sql, (conflict_id,))
            log_conn.commit()
            print(f"冲突 ID {conflict_id} 已标记为解决。")
            return True

        except Exception as e:
            log_conn.rollback()
            print(f"手动修复执行失败: {e}")
            return False
        finally:
            cursor.close()

    def _normalize_db_key(self, db_value: str):
        if not db_value:
            return None
        val = str(db_value).strip().lower()
        mapping = {
            'mysql': 'mysql',
            'postgres': 'postgres',
            'postgresql': 'postgres',
            'sqlserver': 'sqlserver',
            'mssql': 'sqlserver'
        }
        return mapping.get(val)

    def force_sync_single_change(self, log_id: int, target_db_marker: str, source_db: str = None):
        """Replay one change log entry against the specified target database.
        Return (success: bool, message: str)."""
        source_key = self._normalize_db_key(source_db)
        target_key = self._normalize_db_key(target_db_marker)

        if not target_key or target_key not in self.CONN_MAP:
            return False, f"不支持的目标数据库: {target_db_marker}"

        # Look up the change in the MySQL log by default when no source is specified.
        candidate_sources = [source_key] if source_key else ['mysql', 'postgres', 'sqlserver']
        log_source_key = None
        change_row = None

        for src_key in candidate_sources:
            log_conn = self.CONN_MAP.get(src_key)
            if not log_conn:
                continue
            cursor = None
            try:
                if src_key == 'mysql':
                    cursor = log_conn.cursor(dictionary=True)
                    sql = """
                        SELECT dcl.LogID, dcl.TableName, dcl.RecordID, dcl.OperationType,
                               dcl.ChangeData, dcl.SourceDB, clss.TargetDB
                        FROM DataChangeLog dcl
                        JOIN ChangeLogSyncStatus clss ON dcl.LogID = clss.LogID
                        WHERE dcl.LogID = %s AND LOWER(clss.TargetDB) = LOWER(%s)
                        LIMIT 1
                    """
                    cursor.execute(sql, (log_id, target_db_marker))
                    row = cursor.fetchone()
                elif src_key == 'postgres':
                    cursor = log_conn.cursor()
                    sql = """
                        SELECT dcl."LogID", dcl."TableName", dcl."RecordID", dcl."OperationType",
                               dcl."ChangeData", dcl."SourceDB", clss."TargetDB"
                        FROM "DataChangeLog" dcl
                        JOIN "ChangeLogSyncStatus" clss ON dcl."LogID" = clss."LogID"
                        WHERE dcl."LogID" = %s AND LOWER(clss."TargetDB") = LOWER(%s)
                        LIMIT 1
                    """
                    cursor.execute(sql, (log_id, target_db_marker))
                    raw = cursor.fetchone()
                    if raw:
                        cols = [d[0] for d in cursor.description]
                        row = dict(zip(cols, raw))
                    else:
                        row = None
                else:
                    cursor = log_conn.cursor()
                    sql = """
                        SELECT TOP 1 dcl.LogID, dcl.TableName, dcl.RecordID, dcl.OperationType,
                               dcl.ChangeData, dcl.SourceDB, clss.TargetDB
                        FROM DataChangeLog dcl
                        JOIN ChangeLogSyncStatus clss ON dcl.LogID = clss.LogID
                        WHERE dcl.LogID = %s AND LOWER(clss.TargetDB) = LOWER(%s)
                    """
                    cursor.execute(sql, (log_id, target_db_marker))
                    raw = cursor.fetchone()
                    if raw:
                        cols = [d[0] for d in cursor.description]
                        row = dict(zip(cols, raw))
                    else:
                        row = None

                if row:
                    log_source_key = src_key
                    change_row = row
                    break
            except Exception as e:
                if src_key == 'postgres':
                    try:
                        log_conn.rollback()
                    except Exception:
                        pass
                print(f"[{datetime.now()}] 查询单条变更日志失败 ({src_key}): {e}")
            finally:
                if cursor:
                    cursor.close()

        if not change_row or not log_source_key:
            return False, f"未找到 LogID={log_id} 且目标库={target_db_marker} 的变更记录"

        target_conn = self.CONN_MAP.get(target_key)
        if not target_conn:
            return False, f"目标数据库连接不可用: {target_key}"

        table = change_row['TableName']
        record_id = change_row['RecordID']
        operation = str(change_row['OperationType'] or '').upper()
        actual_target_marker = change_row.get('TargetDB') or self.TARGET_MARKERS[target_key]
        pk_field = self.get_primary_key(table)

        if not pk_field:
            return False, f"未配置数据表 {table} 的主键映射"

        raw_data = change_row.get('ChangeData')
        if isinstance(raw_data, (str, bytes)):
            try:
                text = raw_data.decode('utf-8') if isinstance(raw_data, bytes) else raw_data
                parsed = json.loads(text)
                change_data = parsed if isinstance(parsed, dict) else {}
            except Exception:
                change_data = {}
        elif isinstance(raw_data, dict):
            change_data = dict(raw_data)
        else:
            change_data = {}

        target_cursor = target_conn.cursor()
        try:
            self._set_sync_marker(target_conn, target_key)

            quoted_table = self._quote_identifier(table, target_key)
            quoted_pk = self._quote_identifier(pk_field, target_key)

            check_sql = f"SELECT COUNT(*) FROM {quoted_table} WHERE {quoted_pk} = %s"
            target_cursor.execute(check_sql, (record_id,))
            exists = target_cursor.fetchone()[0] > 0

            if operation == 'INSERT':
                payload = dict(change_data)
                if not any(k.lower() == pk_field.lower() for k in payload.keys()):
                    payload[pk_field] = record_id

                if table.lower() == 'users':
                    pwd_key = next((k for k in payload.keys() if k.lower() == 'password'), None)
                    if not pwd_key or not payload.get(pwd_key):
                        fallback_pwd = get_optional_config('SYNC_DEFAULT_USER_PASSWORD', 'SyncedDefault123!')
                        payload[pwd_key or 'Password'] = generate_password_hash(fallback_pwd)

                if exists:
                    # Update the existing target row by primary key.
                    set_clauses = []
                    values = []
                    for col, val in payload.items():
                        if col.lower() != pk_field.lower():
                            set_clauses.append(f"{self._quote_identifier(col, target_key)} = %s")
                            values.append(val)
                    if set_clauses:
                        values.append(record_id)
                        sql = f"UPDATE {quoted_table} SET {', '.join(set_clauses)} WHERE {quoted_pk} = %s"
                        target_cursor.execute(sql, tuple(values))
                else:
                    if target_key == 'sqlserver':
                        self.handle_identity_insert(table, True, target_cursor)
                    cols = list(payload.keys())
                    vals = [payload[c] for c in cols]
                    cols_str = ', '.join(self._quote_identifier(c, target_key) for c in cols)
                    placeholders = ', '.join(['%s'] * len(cols))
                    sql = f"INSERT INTO {quoted_table} ({cols_str}) VALUES ({placeholders})"
                    target_cursor.execute(sql, tuple(vals))
                    if target_key == 'sqlserver':
                        self.handle_identity_insert(table, False, target_cursor)

            elif operation == 'UPDATE':
                payload = dict(change_data)
                if exists:
                    set_clauses = []
                    values = []
                    for col, val in payload.items():
                        if col.lower() != pk_field.lower():
                            set_clauses.append(f"{self._quote_identifier(col, target_key)} = %s")
                            values.append(val)
                    if set_clauses:
                        values.append(record_id)
                        sql = f"UPDATE {quoted_table} SET {', '.join(set_clauses)} WHERE {quoted_pk} = %s"
                        target_cursor.execute(sql, tuple(values))
                else:
                    # Try inserting the missing target row using the recorded changes.
                    if not any(k.lower() == pk_field.lower() for k in payload.keys()):
                        payload[pk_field] = record_id
                    if target_key == 'sqlserver':
                        self.handle_identity_insert(table, True, target_cursor)
                    cols = list(payload.keys())
                    vals = [payload[c] for c in cols]
                    cols_str = ', '.join(self._quote_identifier(c, target_key) for c in cols)
                    placeholders = ', '.join(['%s'] * len(cols))
                    sql = f"INSERT INTO {quoted_table} ({cols_str}) VALUES ({placeholders})"
                    target_cursor.execute(sql, tuple(vals))
                    if target_key == 'sqlserver':
                        self.handle_identity_insert(table, False, target_cursor)

            elif operation == 'DELETE':
                if exists:
                    sql = f"DELETE FROM {quoted_table} WHERE {quoted_pk} = %s"
                    target_cursor.execute(sql, (record_id,))

            else:
                return False, f"不支持的操作类型: {operation}"

            target_conn.commit()

            # Set the sync status to synchronized (1) and clear the error.
            self._mark_sync_status(
                log_source_key,
                log_id,
                actual_target_marker,
                self.SYNC_STATUS['SYNCED'],
                None
            )

            # Update the corresponding conflict record if one exists.
            log_conn = self.CONN_MAP[log_source_key]
            c_cursor = log_conn.cursor()
            try:
                if log_source_key == 'postgres':
                    c_cursor.execute(
                        'UPDATE "SyncConflicts" SET "Status" = 1 WHERE "LogID" = %s AND LOWER("TargetDB") = LOWER(%s)',
                        (log_id, actual_target_marker)
                    )
                else:
                    c_cursor.execute(
                        'UPDATE SyncConflicts SET Status = 1 WHERE LogID = %s AND LOWER(TargetDB) = LOWER(%s)',
                        (log_id, actual_target_marker)
                    )
                log_conn.commit()
            finally:
                c_cursor.close()

            return True, f"已成功将 {table} (ID={record_id}) 的 {operation} 写入 {target_key}"

        except Exception as e:
            try:
                target_conn.rollback()
            except Exception:
                pass
            err_msg = f"手动修复写入失败: {str(e)[:200]}"
            try:
                self._mark_sync_status(
                    log_source_key,
                    log_id,
                    actual_target_marker,
                    self.SYNC_STATUS['CONFLICT_RESOLVED'],
                    err_msg
                )
            except Exception:
                pass
            return False, err_msg
        finally:
            try:
                self._clear_sync_marker(target_conn, target_key)
            except Exception:
                pass
            target_cursor.close()
    # Synchronization from a source database

    def _sync_from_source(self, log_source: str, target: str):
        if not self.sync_stats['running']:
            return
        source_db_marker = self.DB_IDENTIFIERS[log_source]
        target_db_identifier = target
        target_db_marker = self.TARGET_MARKERS[target_db_identifier]
        target_conn = self.CONN_MAP[target_db_identifier]

        if log_source == target:
            return

        try:
            changes = self.get_unsynced_changes(log_source, target_db_marker)
            if not changes:
                return

            print(f"[{datetime.now()}] 正在处理 {len(changes)} 条变更: {log_source} -> {target}")

            synced_count = 0
            conflict_count = 0

            for change in changes:
                log_id, table, record_id = change['LogID'], change['TableName'], change['RecordID']
                operation = change['OperationType']
                if table.lower() not in [t.lower() for t in self.SYNCHRONIZED_TABLES]:
                    continue

                pk_field = self.get_primary_key(table)

                try:
                    if hasattr(target_conn, 'ping'):
                        target_conn.ping(reconnect=True)
                    cursor = target_conn.cursor()

                    check_sql = (
                        f"SELECT COUNT(*) FROM {self._quote_identifier(table, target_db_identifier)} "
                        f"WHERE {self._quote_identifier(pk_field, target_db_identifier)} = %s"
                    )
                    cursor.execute(check_sql, (record_id,))
                    exists = cursor.fetchone()[0] > 0
                    cursor.close()

                    conflict_msg = None

                    if operation == 'INSERT' and exists:
                        conflict_msg = "主键冲突: 尝试插入已存在的记录"
                    elif operation == 'UPDATE' and not exists:
                        conflict_msg = "数据缺失: 尝试更新不存在的记录"
                    elif operation == 'DELETE' and not exists:
                        conflict_msg = "数据缺失: 尝试删除不存在的记录"

                    if conflict_msg:
                        print(f"  [!] 发现冲突: LogID {log_id} | 类型: {conflict_msg}")
                        self.handle_conflict(
                            log_source, table, record_id, operation, conflict_msg,
                            log_id, source_db_marker, target_db_marker, change['ChangeData']
                        )
                        conflict_count += 1
                        continue

                    self.apply_change(change, target_conn, target_db_identifier)
                    self.mark_synced(log_source, log_id, target_db_marker)
                    synced_count += 1
                    print(
                        f" [√] 同步成功: {log_source} -> {target} | "
                        f"表: {table} | ID: {record_id} | 操作: {operation}"
                    )

                except Exception as e:
                    print(f"  [×] 执行异常: LogID {log_id} | 错误: {str(e)}")
                    target_conn.rollback()
                    self.handle_conflict(
                        log_source, table, record_id, operation,
                        f"SQL执行失败: {str(e)[:100]}",
                        log_id, source_db_marker, target_db_marker, change['ChangeData']
                    )
                    conflict_count += 1

            self.sync_stats['total_synced'] += synced_count
            self.sync_stats['total_conflicts'] += conflict_count

        except Exception as e:
            print(f"[{datetime.now()}] 同步致命错误: {e}")

    def apply_change(self, change, target_conn, target_db_type):
        try:
            self._set_sync_marker(target_conn, target_db_type)
            self._execute_dml_operation(change, target_conn, target_db_type)
        finally:
            self._clear_sync_marker(target_conn, target_db_type)

    def _execute_dml_operation(self, change, target_conn, target_db_type):
        target_cursor = target_conn.cursor()
        table = change['TableName']
        operation = change['OperationType']
        record_id = change['RecordID']
        pk_field = self.get_primary_key(table)
        change_data = dict(change.get('ChangeData') or {})

        try:
            if operation == 'INSERT':
                pk_exists = any(k.lower() == pk_field.lower() for k in change_data.keys())
                if not pk_exists:
                    change_data[pk_field] = record_id

                if table.lower() == 'users':
                    pwd_key = next((k for k in change_data.keys() if k.lower() == 'password'), None)
                    pwd_val = change_data.get(pwd_key) if pwd_key else None
                    if not pwd_val:
                        target_pwd_key = pwd_key or 'Password'
                        fallback_pwd = get_optional_config('SYNC_DEFAULT_USER_PASSWORD', 'SyncedDefault123!')
                        change_data[target_pwd_key] = generate_password_hash(fallback_pwd)

                if target_db_type == 'sqlserver':
                    self.handle_identity_insert(table, True, target_cursor)

                columns = list(change_data.keys())
                row = [change_data[col] for col in columns]
                columns_str = ', '.join([self._quote_identifier(c, target_db_type) for c in columns])
                placeholders = ', '.join(['%s'] * len(columns))

                sql = (
                    f"INSERT INTO {self._quote_identifier(table, target_db_type)} "
                    f"({columns_str}) VALUES ({placeholders})"
                )
                target_cursor.execute(sql, tuple(row))

                if target_db_type == 'sqlserver':
                    self.handle_identity_insert(table, False, target_cursor)

            elif operation == 'UPDATE':
                update_columns = []
                update_values = []
                for col, value in change_data.items():
                    if col.lower() != pk_field.lower():
                        update_columns.append(f"{self._quote_identifier(col, target_db_type)} = %s")
                        update_values.append(value)

                if update_columns:
                    update_values.append(record_id)
                    sql = (
                        f"UPDATE {self._quote_identifier(table, target_db_type)} "
                        f"SET {', '.join(update_columns)} "
                        f"WHERE {self._quote_identifier(pk_field, target_db_type)} = %s"
                    )
                    target_cursor.execute(sql, tuple(update_values))

            elif operation == 'DELETE':
                sql = (
                    f"DELETE FROM {self._quote_identifier(table, target_db_type)} "
                    f"WHERE {self._quote_identifier(pk_field, target_db_type)} = %s"
                )
                target_cursor.execute(sql, (record_id,))

            target_conn.commit()

        except Exception as e:
            target_conn.rollback()
            raise e
        finally:
            target_cursor.close()

    def handle_identity_insert(self, table_name, enable, cursor):
        state = 'ON' if enable else 'OFF'
        try:
            cursor.execute(f"SELECT OBJECTPROPERTY(OBJECT_ID('{table_name}'), 'TableHasIdentity')")
            if (res := cursor.fetchone()) and res[0]:
                cursor.execute(f"SET IDENTITY_INSERT {self._quote_identifier(table_name, 'sqlserver')} {state}")
        except Exception as e:
            print(f"IDENTITY_INSERT {state} 失败: {e}")

    # Session markers for preventing trigger recursion

    def _set_sync_marker(self, conn, db_type):
        cursor = conn.cursor()

        if db_type == 'mysql':
            cursor.execute("SET @sync_from_service = 1")
        elif db_type == 'sqlserver':
            cursor.execute("EXEC sp_set_session_context 'SyncContext', 'SyncService'")
        elif db_type == 'postgres':
            cursor.execute("SET sync.is_synchronizing TO 'true'")
        conn.commit()
        cursor.close()

    def _clear_sync_marker(self, conn, db_type):
        cursor = None

        try:
            cursor = conn.cursor()

            if db_type == 'mysql':
                cursor.execute("SET @sync_from_service = 0")
            elif db_type == 'sqlserver':
                cursor.execute("EXEC sp_set_session_context 'SyncContext', NULL")
            elif db_type == 'postgres':
                cursor.execute("SET sync.is_synchronizing TO 'false'")

            conn.commit()

        except Exception:
            conn.rollback()
            raise

        finally:
            if cursor:
                cursor.close()

    # Helper methods

    def get_primary_key(self, table):
        if not table:
            return None

        pk = self.PK_MAP.get(table)
        if pk:
            return pk

        search_table = table.lower()
        for map_table, map_pk in self.PK_MAP.items():
            if map_table.lower() == search_table:
                return map_pk

        return None

    def _quote_identifier(self, identifier, db_type):
        if db_type == 'sqlserver':
            return f'[{identifier}]'
        elif db_type == 'postgres':
            correct_case_name = identifier
            for original_name in self.PK_MAP.keys():
                if original_name.lower() == identifier.lower():
                    correct_case_name = original_name
                    break
            return f'"{correct_case_name}"'
        else:
            return identifier

    def _check_all_connections(self):
        try:
            self.mysql_conn.ping(reconnect=True, attempts=3, delay=1)
        except Exception as e:
            print(f"[{datetime.now()}] MySQL 连接异常，尝试重新连接：{e}")
            try:
                self.mysql_conn.close()
            except Exception:
                pass
            try:
                self.mysql_conn = create_mysql_connection()
                self.CONN_MAP['mysql'] = self.mysql_conn
                print(f"[{datetime.now()}] MySQL 重新连接成功")
            except Exception as reconnect_error:
                print(f"[{datetime.now()}] MySQL 重新连接失败：{reconnect_error}")

        try:
            if self.postgres_conn.closed:
                raise ConnectionError("PostgreSQL 连接已关闭")

            cursor = self.postgres_conn.cursor()
            try:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            finally:
                cursor.close()

            self.postgres_conn.rollback()
        except Exception as e:
            print(f"[{datetime.now()}] PostgreSQL 连接异常，尝试重新连接：{e}")
            try:
                self.postgres_conn.close()
            except Exception:
                pass
            try:
                self.postgres_conn = create_postgres_connection()
                self.CONN_MAP['postgres'] = self.postgres_conn
                print(f"[{datetime.now()}] PostgreSQL 重新连接成功")
            except Exception as reconnect_error:
                print(f"[{datetime.now()}] PostgreSQL 重新连接失败：{reconnect_error}")

        try:
            cursor = self.sqlserver_conn.cursor()
            try:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            finally:
                cursor.close()
        except Exception as e:
            print(f"[{datetime.now()}] SQL Server 连接异常，尝试重新连接：{e}")
            try:
                self.sqlserver_conn.close()
            except Exception:
                pass
            try:
                self.sqlserver_conn = create_sqlserver_connection()
                self.CONN_MAP['sqlserver'] = self.sqlserver_conn
                print(f"[{datetime.now()}] SQL Server 重新连接成功")
            except Exception as reconnect_error:
                print(f"[{datetime.now()}] SQL Server 重新连接失败：{reconnect_error}")

    def scheduled_sync(self, interval):
        while self.sync_stats['running']:
            try:
                self._check_all_connections()
                print(f"\n--- [{datetime.now()}] 数据库连接检查完成 ---")
                print(f"\n--- [{datetime.now()}] 开始同步周期 ---")

                self._sync_from_source('mysql', 'postgres')
                self._sync_from_source('mysql', 'sqlserver')

                self._sync_from_source('postgres', 'mysql')
                self._sync_from_source('postgres', 'sqlserver')

                self._sync_from_source('sqlserver', 'mysql')
                self._sync_from_source('sqlserver', 'postgres')

                print(f"--- [{datetime.now()}] 同步周期结束 ---")
                print(
                    f"执行情况：成功同步={self.sync_stats['total_synced']}, "
                    f"冲突={self.sync_stats['total_conflicts']}"
                )

            except Exception as e:
                print(f"!!! 严重同步循环错误: {e}")

            finally:
                if self.sync_stats['running']:
                    time.sleep(interval)

    def send_conflict_email(self, conflict_info):
        try:
            config = self.email_config or {}
            sender = config.get('sender_email', '')
            password = config.get('sender_password', '')
            receiver = config.get('receiver_email', '')

            if not sender or not password or not receiver:
                print(f"[{datetime.now()}] 邮件通知未配置完整（SENDER_EMAIL/SENDER_PASSWORD/RECEIVER_EMAIL），已跳过发信")
                return

            msg_content = f"""
            检测到同步冲突！
            同步方向: {conflict_info['source_db']} -> {conflict_info['target_db']}
            时间: {conflict_info['time']}
            表名: {conflict_info['table']}
            记录ID: {conflict_info['record_id']}
            操作类型: {conflict_info['operation']}
            冲突类型: {conflict_info['conflict_type']}
            日志ID: {conflict_info['log_id']}
            请检查源库 ({conflict_info['source_db']}) 的 DataChangeLog 和目标库 ({conflict_info['target_db']}) 的数据完整性。
            """
            msg = MIMEText(msg_content, 'plain', 'utf-8')
            msg['From'] = formataddr(("同步服务", sender))
            msg['To'] = receiver

            subject = (
                f"【同步警报】冲突 {conflict_info['source_db']}→{conflict_info['target_db']} "
                f"- {conflict_info['table']}.{conflict_info['record_id']}"
            )
            msg['Subject'] = Header(subject, 'utf-8')

            smtp = smtplib.SMTP_SSL(
                config.get('smtp_server', 'smtp.qq.com'),
                int(config.get('smtp_port', 465)),
                timeout=10
            )
            smtp.login(sender, password)
            smtp.sendmail(sender, [receiver], msg.as_string())
            smtp.quit()
            print(
                f"【同步警报】冲突 {conflict_info['source_db']}→{conflict_info['target_db']} "
                f"- {conflict_info['table']}.{conflict_info['record_id']}"
            )
            print(f"*** 邮件发送成功至 {receiver} ***")

        except Exception as e:
            print(f"*** 邮件发送失败: {e} ***")

    def get_status(self):
        return self.sync_stats.copy()

    def start(self, mode='scheduled', interval=60):
        if self.sync_stats['running']:
            print("服务已在运行中。")
            return

        self.sync_stats['running'] = True
        self.sync_thread = threading.Thread(
            target=self.scheduled_sync, args=(interval,), daemon=True
        )
        self.sync_thread.start()
        print(f"[{datetime.now()}] 同步服务已启动，在后台运行。")

    def stop(self):
        self.sync_stats['running'] = False
        if self.sync_thread and self.sync_thread.is_alive():
            for conn in self.CONN_MAP.values():
                try:
                    conn.close()
                except Exception:
                    pass
            print("同步服务已停止。")


if __name__ == "__main__":
    service = EnhancedSyncService()
    try:
        print(f"\n{'=' * 60}")
        print("三数据库多主同步服务 (MySQL, Postgres, SQL Server) - 运行中")
        print(f"{'=' * 60}\n")

        service.start(mode='scheduled', interval=60)

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        service.stop()