import os
import re
import json
import math
import threading
import traceback
from decimal import Decimal
from datetime import datetime, date
from functools import wraps
from pathlib import Path
from secrets import token_urlsafe
from dotenv import load_dotenv
load_dotenv()
from flask import Flask, jsonify, make_response, request, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import (
    URLSafeTimedSerializer,
    BadSignature,
    SignatureExpired
)

import demo_data
from sync_service import EnhancedSyncService

app = Flask(__name__)
CORS(app)

FRONTEND_DIR = Path(__file__).resolve().parents[1] / 'frontend'

# ==============================
# Operating mode and security configuration
# ==============================

# True enables the local portfolio demo without databases.
# False connects to the configured databases.
MOCK_MODE = True

# Keep demo sessions separate from both database sessions and previous demo runs.
secret_key = token_urlsafe(32) if MOCK_MODE else os.getenv("FLASK_SECRET_KEY")

# Require an environment-provided key for database mode.
if not secret_key:
    raise RuntimeError("请配置 FLASK_SECRET_KEY 环境变量")

app.config['SECRET_KEY'] = secret_key

token_serializer = URLSafeTimedSerializer(
    app.config['SECRET_KEY'],
    salt='exam-system-demo-auth' if MOCK_MODE else 'exam-system-auth'
)

# Tokens expire after eight hours.
TOKEN_MAX_AGE = 8 * 60 * 60


# ==============================
# Username and password validation
# ==============================

USERNAME_PATTERN = re.compile(r'^[a-zA-Z0-9_.-]{3,32}$')
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128


def validate_username(username):
    """Validate a 3-32 character username made of letters, digits, underscores, dots, or hyphens."""
    if not isinstance(username, str):
        return False, "用户名格式不正确"
    cleaned = username.strip()
    if not cleaned:
        return False, "用户名不能为空"
    if not USERNAME_PATTERN.match(cleaned):
        return False, "用户名须为3-32位字母、数字、下划线、点或短横线"
    return True, cleaned


def validate_password(password):
    """Require 8-128 characters, including at least one letter and one digit."""
    if not isinstance(password, str):
        return False, "密码格式不正确"
    if len(password) < MIN_PASSWORD_LEN:
        return False, f"密码长度至少为 {MIN_PASSWORD_LEN} 位"
    if len(password) > MAX_PASSWORD_LEN:
        return False, f"密码长度不能超过 {MAX_PASSWORD_LEN} 位"
    if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
        return False, "密码须同时包含字母和数字"
    return True, None


def verify_stored_password(stored_password, plain_password):
    """Verify hashed passwords with check_password_hash.
    A matching legacy plaintext password returns (True, True) to request a hash upgrade."""
    if not stored_password or not isinstance(stored_password, str):
        return False, False

    if stored_password.startswith(('scrypt:', 'pbkdf2:')):
        return check_password_hash(stored_password, plain_password), False

    if stored_password == plain_password:
        return True, True

    return False, False


# ==============================
# Authentication decorators
# ==============================

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if MOCK_MODE and request.method == 'OPTIONS':
            return '', 204

        auth_header = request.headers.get('Authorization', '')

        if not auth_header.startswith('Bearer '):
            return jsonify({
                "status": "error",
                "message": "Sign in to continue." if MOCK_MODE else "缺少登录凭证"
            }), 401

        token = auth_header.split(' ', 1)[1]

        try:
            user_data = token_serializer.loads(
                token,
                max_age=TOKEN_MAX_AGE
            )

            if not isinstance(user_data, dict):
                raise BadSignature("Invalid token payload")

            if not all(
                key in user_data
                for key in ('user_id', 'username', 'role')
            ):
                raise BadSignature("Incomplete token payload")

            request.current_user = user_data

        except SignatureExpired:
            return jsonify({
                "status": "error",
                "message": "Your session has expired. Please sign in again." if MOCK_MODE else "登录已过期，请重新登录"
            }), 401

        except BadSignature:
            return jsonify({
                "status": "error",
                "message": "Your session is invalid. Please sign in again." if MOCK_MODE else "登录凭证无效"
            }), 401

        if MOCK_MODE:
            with demo_data.lock:
                current = request.current_user
                user = demo_data.active_user(current['user_id'], current['username'])
                if user is None:
                    return jsonify({"status": "error", "message": "This account is no longer active. Please sign in again."}), 401
                current['role'] = user['RoleName']
                return f(*args, **kwargs)
        return f(*args, **kwargs)

    return decorated


@app.get('/')
@app.get('/index.html')
def serve_frontend():
    page = (FRONTEND_DIR / 'index.html').read_text(encoding='utf-8')
    mode = 'english' if MOCK_MODE else 'database'
    page = page.replace('name="exam-demo-mode" content="auto"', f'name="exam-demo-mode" content="{mode}"', 1)
    if MOCK_MODE:
        page = page.replace('<html lang="zh-CN">', '<html lang="en">', 1)
        page = page.replace('<title>考试数据管理平台</title>', '<title>Exam Data Management Platform</title>', 1)
    response = make_response(page)
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/<any(app.js,style.css):filename>')
def serve_frontend_asset(filename):
    return send_from_directory(FRONTEND_DIR, filename)


@app.get('/api/demo')
def get_demo_mode():
    return jsonify({"enabled": MOCK_MODE})


def demo_reply(operation, *, status=200):
    with demo_data.lock:
        try:
            return jsonify(operation()), status
        except demo_data.DemoError as exc:
            return jsonify({"status": "error", "message": str(exc)}), exc.status


def demo_payload():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise demo_data.DemoError('Expected a JSON object.')
    return payload


def register_demo_student():
    user = demo_data.register(demo_payload())
    token = token_serializer.dumps({
        'user_id': user['UserID'], 'username': user['Username'], 'role': user['RoleName'],
    })
    return {"status": "success", "message": "Account created.", "token": token, "user": user}


@app.route('/api/auth/me', methods=['GET'])
@token_required
def get_current_user():
    return jsonify({
        "status": "success",
        "user": {
            "UserID": request.current_user['user_id'],
            "Username": request.current_user['username'],
            "RoleName": request.current_user['role']
        }
    })


# ==============================
# Database service initialization and shared helpers
# ==============================

service = None

if not MOCK_MODE:
    service = EnhancedSyncService()
    service.start(interval=60)
else:
    print("当前运行模式：无数据库模拟测试模式")

# Serialize database operations across threads with a shared lock.
db_lock = threading.Lock()


def get_val(obj, key):
    """Look up a dictionary key without regard to case."""
    if not obj:
        return None
    for k in [key, key.lower(), key.upper(), key.capitalize()]:
        if k in obj and obj[k] is not None:
            return obj[k]
    return None


def get_safe_mysql_cursor(conn):
    """Ensure the connection is usable and return a cursor that yields dictionaries."""
    try:
        conn.ping(reconnect=True, attempts=3, delay=1)
    except Exception as e:
        print(f"MySQL 重连失败: {e}")
    return conn.cursor(dictionary=True)


class AlchemyEncoder(json.JSONEncoder):
    """JSON encoder for additional data types."""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, (datetime, date)):
            return obj.strftime('%Y-%m-%d %H:%M:%S')
        return super(AlchemyEncoder, self).default(obj)


def add_change_log(cursor, table_name, record_id, op_type, data_dict):
    """Record a data change and queue cross-database synchronization."""
    try:
        json_data = json.dumps(data_dict, cls=AlchemyEncoder, ensure_ascii=False)
        sql = """INSERT INTO DataChangeLog 
                 (TableName, RecordID, OperationType, ChangeData, SourceDB) 
                 VALUES (%s, %s, %s, %s, %s)"""
        cursor.execute(sql, (table_name, record_id, op_type, json_data, 'MySQL'))

        log_id = cursor.lastrowid
        for db_name in ['postgres', 'sqlserver']:
            cursor.execute(
                """INSERT INTO ChangeLogSyncStatus (LogID, TargetDB, IsSynced) 
                   VALUES (%s, %s, 0)""",
                (log_id, db_name)
            )
    except Exception as e:
        print(f"❌ 变更日志写入失败: {e}")
        raise e


# ==============================
# Registration and sign-in endpoints
# ==============================

@app.route('/api/register', methods=['POST'])
def register():
    if MOCK_MODE:
        return demo_reply(register_demo_student, status=201)

    cursor = None
    conn = None

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({
                "status": "error",
                "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
            }), 400

        username = data.get('username') if data.get('username') is not None else get_val(data, 'Username')
        real_name = data.get('real_name') if data.get('real_name') is not None else get_val(data, 'RealName')
        password = data.get('password') if data.get('password') is not None else get_val(data, 'Password')
        email = data.get('email') if data.get('email') is not None else (get_val(data, 'Email') or '')

        ok_user, user_or_err = validate_username(username)
        if not ok_user:
            return jsonify({
                "status": "error",
                "message": user_or_err
            }), 400
        username = user_or_err

        if not real_name or not str(real_name).strip():
            return jsonify({
                "status": "error",
                "message": "真实姓名不能为空"
            }), 400
        real_name = str(real_name).strip()

        ok_pwd, pwd_err = validate_password(password)
        if not ok_pwd:
            return jsonify({
                "status": "error",
                "message": pwd_err
            }), 400

        email = str(email).strip() if email is not None else ''
        role_id = 3
        is_active = 1

        if service is None or service.mysql_conn is None:
            return jsonify({
                "status": "error",
                "message": "当前数据库不可用，无法完成注册"
            }), 503

        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True, attempts=3, delay=1)
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                "SELECT UserID FROM Users WHERE Username = %s",
                (username,)
            )
            if cursor.fetchone():
                return jsonify({
                    "status": "error",
                    "message": f"用户名 '{username}' 已被注册"
                }), 400

            password_hash = generate_password_hash(password)

            sql = """
                INSERT INTO Users
                (
                    Username,
                    RealName,
                    Password,
                    Email,
                    RoleID,
                    IsActive
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql, (
                username,
                real_name,
                password_hash,
                email,
                role_id,
                is_active
            ))
            new_id = cursor.lastrowid

            log_data = {
                'UserID': new_id,
                'Username': username,
                'RealName': real_name,
                'Email': email,
                'RoleID': role_id,
                'IsActive': is_active
            }
            add_change_log(cursor, 'Users', new_id, 'INSERT', log_data)

            conn.commit()

            token = token_serializer.dumps({
                "user_id": new_id,
                "username": username,
                "role": "Student"
            })

            return jsonify({
                "status": "success",
                "message": "注册成功",
                "token": token,
                "user": {
                    "UserID": new_id,
                    "Username": username,
                    "RealName": real_name,
                    "RoleName": "Student",
                    "IsActive": is_active
                }
            }), 201

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception("注册接口发生异常")
        return jsonify({
            "status": "error",
            "message": "注册失败，请稍后重试"
        }), 500

    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


@app.route('/api/login', methods=['POST'])
def login():
    cursor = None

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({
                "status": "error",
                "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
            }), 400

        username = data.get('username')
        password = data.get('password')

        if not isinstance(username, str) or not isinstance(password, str):
            return jsonify({
                "status": "error",
                "message": "Enter a username and password." if MOCK_MODE else "请输入正确的用户名和密码"
            }), 400

        username = username.strip()

        if not username or not password:
            return jsonify({
                "status": "error",
                "message": "请输入用户名和密码"
            }), 400

        if len(password) > MAX_PASSWORD_LEN:
            return jsonify({
                "status": "error",
                "message": "Incorrect username or password." if MOCK_MODE else "用户名或密码错误"
            }), 401

        if MOCK_MODE:
            user = demo_data.login(username, password)

        else:
            if service is None or service.mysql_conn is None:
                return jsonify({
                    "status": "error",
                    "message": "数据库服务暂不可用"
                }), 503

            with db_lock:
                cursor = get_safe_mysql_cursor(service.mysql_conn)

                sql = """
                    SELECT
                        u.UserID,
                        u.Username,
                        u.Password,
                        u.RealName,
                        r.RoleName,
                        u.IsActive
                    FROM Users u
                    JOIN Roles r
                        ON u.RoleID = r.RoleID
                    WHERE u.Username = %s
                """

                cursor.execute(sql, (username,))
                row = cursor.fetchone()

                matched, needs_upgrade = verify_stored_password(
                    row.get('Password') if row else None,
                    password
                )

                user = None
                if row and matched:
                    if needs_upgrade:
                        new_hash = generate_password_hash(password)
                        cursor.execute(
                            "UPDATE Users SET Password = %s WHERE UserID = %s",
                            (new_hash, row['UserID'])
                        )
                        service.mysql_conn.commit()
                    row.pop('Password', None)
                    user = row

        if not user:
            return jsonify({
                "status": "error",
                "message": "Incorrect username or password." if MOCK_MODE else "用户名或密码错误"
            }), 401

        is_active = user.get('IsActive')
        if str(is_active) == '0':
            return jsonify({
                "status": "error",
                "message": "This account is disabled." if MOCK_MODE else "账号已被禁用，请联系管理员"
            }), 403

        user_id = user.get('UserID')
        role_name = user.get('RoleName')

        token_payload = {
            "user_id": user_id,
            "username": user.get('Username'),
            "role": role_name
        }

        token = token_serializer.dumps(token_payload)

        user_info = {
            "UserID": user_id,
            "Username": user.get('Username'),
            "RealName": user.get('RealName'),
            "RoleName": role_name,
            "IsActive": is_active
        }

        return jsonify({
            "status": "success",
            "message": "Signed in." if MOCK_MODE else "登录成功",
            "token": token,
            "user": user_info
        }), 200

    except Exception:
        app.logger.exception("登录接口发生异常")
        return jsonify({
            "status": "error",
            "message": "Sign-in failed. Please try again." if MOCK_MODE else "登录过程中发生错误，请稍后重试"
        }), 500

    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


# ==============================
# Database status endpoints
# ==============================

@app.route('/api/sys/db_status', methods=['GET'])
@token_required
def get_db_status():
    if str(request.current_user.get('role', '')).lower() != 'admin':
        return jsonify({"error": "This role cannot access the synchronization dashboard." if MOCK_MODE else "无权"}), 403

    if MOCK_MODE:
        return jsonify([
            {"name": f"{name} (Demo)", "status": "demo", "type": "success"}
            for name in ("MySQL", "PostgreSQL", "SQL Server")
        ])

    status_report = []
    with db_lock:
        try:
            if service and service.mysql_conn:
                service.mysql_conn.ping(reconnect=True, attempts=3, delay=1)
                status_report.append({"name": "MySQL (主)", "status": "online", "type": "success"})
            else:
                status_report.append({"name": "MySQL (主)", "status": "offline", "type": "danger"})
        except Exception:
            status_report.append({"name": "MySQL (主)", "status": "offline", "type": "danger"})

        try:
            if service and service.postgres_conn:
                with service.postgres_conn.cursor() as cur:
                    cur.execute("SELECT 1")
                status_report.append({"name": "PostgreSQL", "status": "online", "type": "success"})
            else:
                status_report.append({"name": "PostgreSQL", "status": "offline", "type": "danger"})
        except Exception:
            status_report.append({"name": "PostgreSQL", "status": "offline", "type": "danger"})

        try:
            if service and service.sqlserver_conn:
                with service.sqlserver_conn.cursor() as cur:
                    cur.execute("SELECT 1")
                status_report.append({"name": "SQL Server", "status": "online", "type": "success"})
            else:
                status_report.append({"name": "SQL Server", "status": "offline", "type": "danger"})
        except Exception:
            status_report.append({"name": "SQL Server", "status": "offline", "type": "danger"})

    return jsonify(status_report)


# ==============================
# Data query endpoints
# ==============================

@app.route('/api/data/manage/query', methods=['POST'])
@token_required
def data_manage_query(fetch_all=None):
    cursor = None

    params = request.get_json(silent=True)
    if not isinstance(params, dict):
        return jsonify({
            "status": "error",
            "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
        }), 400

    category = params.get('category', 'users')
    keyword_text = str(params.get('keyword') or '').strip()
    keyword = f"%{keyword_text}%"

    current_user = request.current_user
    user_id = current_user['user_id']
    user_role = current_user['role']

    is_admin = str(user_role).lower() == 'admin'
    is_student = str(user_role).lower() == 'student'

    allowed_categories = ['users', 'questions', 'exampapers', 'examrecords']
    if category not in allowed_categories:
        return jsonify({
            "status": "error",
            "message": "Unknown data category." if MOCK_MODE else "未知的数据分类"
        }), 400

    if is_student and category in ['questions', 'exampapers']:
        return jsonify({
            "status": "error",
            "message": "This role does not have access to the requested data." if MOCK_MODE else "权限不足，无法访问该数据"
        }), 403

    if MOCK_MODE:
        return demo_reply(lambda: demo_data.query(category, keyword_text, user_id, is_admin, is_student=is_student))

    if service is None or service.mysql_conn is None:
        return jsonify({
            "status": "error",
            "message": "身份验证成功，但当前数据库不可用"
        }), 503

    with db_lock:
        try:
            cursor = get_safe_mysql_cursor(service.mysql_conn)
            results = []
            cols = []

            if category == 'users':
                if is_admin or fetch_all:
                    sql = """
                        SELECT
                            u.UserID,
                            u.Username,
                            u.RealName,
                            u.Email,
                            u.RoleID,
                            r.RoleName,
                            u.IsActive
                        FROM Users u
                        LEFT JOIN Roles r
                            ON u.RoleID = r.RoleID
                        WHERE
                            u.Username LIKE %s
                            OR u.RealName LIKE %s
                    """
                    cursor.execute(sql, (keyword, keyword))
                else:
                    sql = """
                        SELECT
                            u.UserID,
                            u.Username,
                            u.RealName,
                            u.Email,
                            u.RoleID,
                            r.RoleName,
                            u.IsActive
                        FROM Users u
                        LEFT JOIN Roles r
                            ON u.RoleID = r.RoleID
                        WHERE u.UserID = %s
                    """
                    cursor.execute(sql, (user_id,))

                results = cursor.fetchall()
                cols = [
                    {"prop": "UserID", "label": "ID"},
                    {"prop": "Username", "label": "用户名"},
                    {"prop": "RealName", "label": "姓名"},
                    {"prop": "Email", "label": "邮箱"},
                    {"prop": "RoleID", "label": "角色ID"},
                    {"prop": "RoleName", "label": "权限"}
                ]

            elif category == 'questions':
                sql = """
                    SELECT
                        q.QuestionID,
                        q.QuestionText,
                        q.Subject,
                        q.QuestionType,
                        q.Difficulty,
                        q.OptionA,
                        q.OptionB,
                        q.OptionC,
                        q.OptionD,
                        q.CorrectAnswer,
                        q.CreatedBy,
                        u.RealName AS CreatorName
                    FROM Questions q
                    LEFT JOIN Users u
                        ON q.CreatedBy = u.UserID
                    WHERE
                        q.Subject LIKE %s
                        OR q.QuestionText LIKE %s
                """
                cursor.execute(sql, (keyword, keyword))
                results = cursor.fetchall()
                cols = [
                    {"prop": "QuestionID", "label": "编号"},
                    {"prop": "QuestionText", "label": "题目"},
                    {"prop": "Subject", "label": "科目"},
                    {"prop": "CreatorName", "label": "创建老师"},
                    {"prop": "QuestionType", "label": "题型"},
                    {"prop": "Difficulty", "label": "难度"}
                ]

            elif category == 'exampapers':
                sql = """
                    SELECT
                        p.PaperID,
                        p.PaperName,
                        p.Subject,
                        p.TotalScore,
                        p.Duration,
                        p.IsPublished,
                        p.CreatedBy,
                        u.RealName AS CreatorName
                    FROM ExamPapers p
                    LEFT JOIN Users u
                        ON p.CreatedBy = u.UserID
                    WHERE
                        p.PaperName LIKE %s
                        OR p.Subject LIKE %s
                """
                cursor.execute(sql, (keyword, keyword))
                results = cursor.fetchall()

                for paper in results:
                    pid = paper.get('PaperID') or paper.get('paperid')
                    sql_qs = """
                        SELECT
                            pq.ID AS link_id,
                            q.QuestionID,
                            q.QuestionText,
                            q.QuestionType,
                            pq.QuestionOrder,
                            pq.AssignedScore
                        FROM paperquestions pq
                        JOIN questions q
                            ON pq.QuestionID = q.QuestionID
                        WHERE pq.PaperID = %s
                        ORDER BY pq.QuestionOrder ASC
                    """
                    cursor.execute(sql_qs, (pid,))
                    paper['questions'] = cursor.fetchall()

                cols = [
                    {"prop": "PaperID", "label": "编号"},
                    {"prop": "PaperName", "label": "试卷名称"},
                    {"prop": "Subject", "label": "科目"},
                    {"prop": "CreatorName", "label": "创建老师"},
                    {"prop": "TotalScore", "label": "总分"},
                    {"prop": "Duration", "label": "时长"}
                ]

            elif category == 'examrecords':
                if is_student:
                    sql = """
                        SELECT
                            r.RecordID AS RecordID,
                            r.UserID AS UserID,
                            r.PaperID AS PaperID,
                            u.RealName AS RealName,
                            p.PaperName AS PaperName,
                            r.Score AS Score,
                            r.IsSubmitted AS IsSubmitted
                        FROM ExamRecords r
                        LEFT JOIN Users u
                            ON r.UserID = u.UserID
                        LEFT JOIN ExamPapers p
                            ON r.PaperID = p.PaperID
                        WHERE r.UserID = %s
                    """
                    args = (user_id,)
                else:
                    sql = """
                        SELECT
                            r.RecordID AS RecordID,
                            r.UserID AS UserID,
                            r.PaperID AS PaperID,
                            u.RealName AS RealName,
                            p.PaperName AS PaperName,
                            r.Score AS Score,
                            r.IsSubmitted AS IsSubmitted
                        FROM ExamRecords r
                        LEFT JOIN Users u
                            ON r.UserID = u.UserID
                        LEFT JOIN ExamPapers p
                            ON r.PaperID = p.PaperID
                        WHERE
                            u.RealName LIKE %s
                            OR p.PaperName LIKE %s
                    """
                    args = (keyword, keyword)

                cursor.execute(sql, args)
                results = cursor.fetchall()

                for row in results:
                    score_value = row.get('Score')
                    if score_value is None:
                        score_value = row.get('score')
                    if score_value is not None:
                        row['Score'] = float(score_value)

                cols = [
                    {"prop": "RecordID", "label": "编号"},
                    {"prop": "RealName", "label": "姓名"},
                    {"prop": "PaperName", "label": "试卷名称"},
                    {"prop": "Score", "label": "得分"}
                ]

            for row in results:
                if 'IsActive' in row or 'isactive' in row:
                    raw_val = (
                        row.get('IsActive')
                        if row.get('IsActive') is not None
                        else row.get('isactive')
                    )
                    row['IsActive'] = int(raw_val) if raw_val is not None else 1

            return jsonify({
                "status": "success",
                "list": results,
                "columns": cols
            }), 200

        except Exception:
            app.logger.exception("数据查询接口发生异常")
            return jsonify({
                "status": "error",
                "message": "数据查询失败，请稍后重试"
            }), 500

        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass


# ==============================
# Data creation endpoints
# ==============================

@app.route('/api/data/manage/add', methods=['POST'])
@token_required
def data_manage_add():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.write_record(request.current_user, demo_payload()), status=201)

    cursor = None
    conn = None

    try:
        req = request.get_json(silent=True)
        if not isinstance(req, dict):
            return jsonify({
                "status": "error",
                "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
            }), 400

        category = req.get('category')
        data = req.get('data')

        if not isinstance(data, dict):
            return jsonify({
                "status": "error",
                "message": "Invalid data for a new record." if MOCK_MODE else "新增数据格式错误"
            }), 400

        current_user = request.current_user
        user_id = current_user['user_id']
        user_role = current_user['role']

        is_admin = str(user_role).lower() == 'admin'
        is_teacher = str(user_role).lower() == 'teacher'

        if not (is_admin or is_teacher):
            return jsonify({
                "status": "error",
                "message": "This role cannot add questions." if MOCK_MODE else "当前角色没有新增数据的权限"
            }), 403

        if service is None or service.mysql_conn is None:
            return jsonify({
                "status": "error",
                "message": "身份验证成功，但当前数据库不可用"
            }), 503

        def safe_int(value, default=None):
            try:
                if value is None or str(value).strip() == '':
                    return default
                return int(value)
            except (TypeError, ValueError):
                return default

        def safe_float(value, default=None):
            try:
                if value is None or str(value).strip() == '':
                    return default
                result = float(value)
                if not math.isfinite(result):
                    return default
                return result
            except (TypeError, ValueError):
                return default

        def resolve_creator_id(item_data):
            if is_teacher:
                return user_id

            creator_id = get_val(item_data, 'CreatedBy')
            if creator_id is None:
                creator_id = get_val(item_data, 'createdby')
            if creator_id is None:
                creator_id = user_id

            return safe_int(creator_id)

        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True, attempts=3, delay=1)
            cursor = conn.cursor(dictionary=True)

            new_id = None

            if category == 'users':
                if not is_admin:
                    return jsonify({"error": "只有管理员可以创建用户"}), 403

                username = get_val(data, 'Username')
                real_name = get_val(data, 'RealName')
                password = get_val(data, 'Password')
                email = get_val(data, 'Email') or ''

                role_id = safe_int(get_val(data, 'RoleID'), 3)
                raw_status = get_val(data, 'IsActive')
                is_active = safe_int(
                    raw_status if raw_status is not None else 1,
                    1
                )

                ok_user, user_or_err = validate_username(username)
                if not ok_user:
                    return jsonify({"error": user_or_err}), 400
                username = user_or_err

                if not real_name or not str(real_name).strip():
                    return jsonify({"error": "真实姓名不能为空"}), 400
                real_name = str(real_name).strip()

                ok_pwd, pwd_err = validate_password(password)
                if not ok_pwd:
                    return jsonify({"error": pwd_err}), 400

                if role_id not in [1, 2, 3]:
                    return jsonify({"error": "无效的角色类型"}), 400

                if is_active not in [0, 1]:
                    return jsonify({"error": "无效的账号状态"}), 400

                cursor.execute(
                    "SELECT UserID FROM Users WHERE Username = %s",
                    (username,)
                )
                if cursor.fetchone():
                    return jsonify({"error": f"用户 '{username}' 已存在"}), 400

                password_hash = generate_password_hash(password)

                sql = """
                    INSERT INTO Users
                    (
                        Username,
                        RealName,
                        Password,
                        Email,
                        RoleID,
                        IsActive
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (
                    username,
                    real_name,
                    password_hash,
                    email,
                    role_id,
                    is_active
                ))
                new_id = cursor.lastrowid

                log_data = {
                    'UserID': new_id,
                    'Username': username,
                    'RealName': real_name,
                    'Email': email,
                    'RoleID': role_id,
                    'IsActive': is_active
                }
                add_change_log(cursor, 'Users', new_id, 'INSERT', log_data)

            elif category == 'questions':
                question_text = get_val(data, 'QuestionText')
                subject = get_val(data, 'Subject')
                question_type = safe_int(get_val(data, 'QuestionType'))
                difficulty = safe_int(get_val(data, 'Difficulty'), 3)
                correct_answer = get_val(data, 'CorrectAnswer')

                if not question_text or not str(question_text).strip():
                    return jsonify({"error": "题目内容不能为空"}), 400
                if not subject or not str(subject).strip():
                    return jsonify({"error": "科目不能为空"}), 400
                if question_type not in [1, 2, 3]:
                    return jsonify({"error": "无效的题目类型"}), 400
                if difficulty not in [1, 2, 3, 4, 5]:
                    return jsonify({"error": "难度必须在1到5之间"}), 400
                if not correct_answer:
                    return jsonify({"error": "正确答案不能为空"}), 400

                final_creator_id = resolve_creator_id(data)
                if final_creator_id is None:
                    return jsonify({"error": "无法确定试题创建人"}), 400

                option_a = get_val(data, 'OptionA') or ''
                option_b = get_val(data, 'OptionB') or ''
                option_c = get_val(data, 'OptionC') or ''
                option_d = get_val(data, 'OptionD') or ''

                sql = """
                    INSERT INTO Questions
                    (
                        QuestionText,
                        Subject,
                        Difficulty,
                        QuestionType,
                        CorrectAnswer,
                        OptionA,
                        OptionB,
                        OptionC,
                        OptionD,
                        CreatedBy
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (
                    question_text,
                    subject,
                    difficulty,
                    question_type,
                    correct_answer,
                    option_a,
                    option_b,
                    option_c,
                    option_d,
                    final_creator_id
                ))
                new_id = cursor.lastrowid

                log_data = {
                    'QuestionID': new_id,
                    'QuestionText': question_text,
                    'Subject': subject,
                    'Difficulty': difficulty,
                    'QuestionType': question_type,
                    'CorrectAnswer': correct_answer,
                    'OptionA': option_a,
                    'OptionB': option_b,
                    'OptionC': option_c,
                    'OptionD': option_d,
                    'CreatedBy': final_creator_id
                }
                add_change_log(cursor, 'Questions', new_id, 'INSERT', log_data)

            elif category == 'exampapers':
                paper_name = get_val(data, 'PaperName')
                subject = get_val(data, 'Subject')
                total_score = safe_int(get_val(data, 'TotalScore'), 100)
                duration = safe_int(get_val(data, 'Duration'), 90)
                is_published = safe_int(get_val(data, 'IsPublished'), 0)
                if is_published not in [0, 1]:
                    is_published = 0

                if not paper_name or not str(paper_name).strip():
                    return jsonify({"error": "试卷名称不能为空"}), 400
                if not subject or not str(subject).strip():
                    return jsonify({"error": "考试科目不能为空"}), 400
                if total_score is None or total_score <= 0:
                    return jsonify({"error": "试卷总分必须大于0"}), 400
                if duration is None or duration <= 0:
                    return jsonify({"error": "考试时长必须大于0"}), 400

                final_creator_id = resolve_creator_id(data)
                if final_creator_id is None:
                    return jsonify({"error": "无法确定试卷创建人"}), 400

                sql = """
                    INSERT INTO ExamPapers
                    (
                        PaperName,
                        Subject,
                        TotalScore,
                        Duration,
                        IsPublished,
                        CreatedBy
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (
                    paper_name,
                    subject,
                    total_score,
                    duration,
                    is_published,
                    final_creator_id
                ))
                new_id = cursor.lastrowid

                log_data = {
                    'PaperID': new_id,
                    'PaperName': paper_name,
                    'Subject': subject,
                    'TotalScore': total_score,
                    'Duration': duration,
                    'IsPublished': is_published,
                    'CreatedBy': final_creator_id
                }
                add_change_log(cursor, 'ExamPapers', new_id, 'INSERT', log_data)

            elif category == 'examrecords':
                user_id_value = safe_int(get_val(data, 'UserID'))
                paper_id = safe_int(get_val(data, 'PaperID'))
                score = safe_float(get_val(data, 'Score'), 0.0)

                if not user_id_value:
                    return jsonify({"error": "请选择有效的学生"}), 400
                if not paper_id:
                    return jsonify({"error": "请选择有效的试卷"}), 400

                cursor.execute(
                    """
                    SELECT UserID
                    FROM Users
                    WHERE UserID = %s
                    AND RoleID = 3
                    AND IsActive = 1
                    """,
                    (user_id_value,)
                )
                if not cursor.fetchone():
                    return jsonify({"error": "学生不存在或账号已禁用"}), 400

                cursor.execute(
                    """
                    SELECT PaperID, TotalScore
                    FROM ExamPapers
                    WHERE PaperID = %s
                    """,
                    (paper_id,)
                )
                paper = cursor.fetchone()
                if not paper:
                    return jsonify({"error": "试卷不存在"}), 400

                if score is None or score < 0 or score > float(paper['TotalScore']):
                    return jsonify({
                        "error": f"考试得分必须在0到{paper['TotalScore']}之间"
                    }), 400

                start_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                sql = """
                    INSERT INTO ExamRecords
                    (
                        UserID,
                        PaperID,
                        Score,
                        IsSubmitted,
                        StartTime
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (
                    user_id_value,
                    paper_id,
                    score,
                    1,
                    start_time
                ))
                new_id = cursor.lastrowid

                log_data = {
                    'RecordID': new_id,
                    'UserID': user_id_value,
                    'PaperID': paper_id,
                    'Score': score,
                    'IsSubmitted': 1,
                    'StartTime': start_time
                }
                add_change_log(cursor, 'ExamRecords', new_id, 'INSERT', log_data)

            else:
                return jsonify({"error": "未知的数据分类"}), 400

            conn.commit()
            return jsonify({
                "status": "success",
                "message": "新增成功",
                "id": new_id
            }), 201

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception("新增数据接口发生异常")
        return jsonify({
            "status": "error",
            "message": "新增数据失败，请检查数据内容或稍后重试"
        }), 500

    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


# ==============================
# Data update endpoints
# ==============================

@app.route('/api/data/manage/update', methods=['POST'])
@token_required
def data_manage_update():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.write_record(request.current_user, demo_payload(), editing=True))

    cursor = None
    conn = None

    try:
        req = request.get_json(silent=True)
        if not isinstance(req, dict):
            return jsonify({
                "status": "error",
                "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
            }), 400

        category = req.get('category')
        data = req.get('data')

        if not isinstance(data, dict):
            return jsonify({
                "status": "error",
                "message": "更新数据格式错误"
            }), 400

        current_user = request.current_user
        user_id = current_user['user_id']
        user_role = current_user['role']

        is_admin = str(user_role).lower() == 'admin'
        is_teacher = str(user_role).lower() == 'teacher'

        if not (is_admin or is_teacher or str(user_role).lower() == 'student'):
            return jsonify({"error": "当前角色没有修改数据的权限"}), 403

        if service is None or service.mysql_conn is None:
            return jsonify({
                "status": "error",
                "message": "身份验证成功，但当前数据库不可用"
            }), 503

        def safe_int(value, default=None):
            try:
                if value is None or str(value).strip() == '':
                    return default
                return int(value)
            except (TypeError, ValueError):
                return default

        def safe_float(value, default=None):
            try:
                if value is None or str(value).strip() == '':
                    return default
                result = float(value)
                return result if math.isfinite(result) else default
            except (TypeError, ValueError):
                return default

        def value_or_old(key, old):
            value = get_val(data, key)
            return old if value is None else value

        def resolve_creator_id(old_creator_id):
            if is_teacher:
                return old_creator_id

            new_creator_id = get_val(data, 'CreatedBy')
            if new_creator_id is None:
                return old_creator_id

            creator_id = safe_int(new_creator_id)
            if creator_id is None:
                raise ValueError("无效的创建人 ID")

            cursor.execute(
                "SELECT UserID FROM Users WHERE UserID = %s",
                (creator_id,)
            )
            if not cursor.fetchone():
                raise ValueError("指定的创建人不存在")

            return creator_id

        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True, attempts=3, delay=1)
            cursor = conn.cursor(dictionary=True)

            if category == 'users':
                uid = safe_int(
                    get_val(data, 'UserID')
                    or get_val(data, 'id')
                    or get_val(data, 'userid')
                )

                if not uid:
                    return jsonify({"error": "缺少有效的用户 ID"}), 400

                cursor.execute("""
                    SELECT
                        UserID,
                        Username,
                        RealName,
                        Email,
                        RoleID,
                        IsActive
                    FROM Users
                    WHERE UserID = %s
                """, (uid,))
                old = cursor.fetchone()

                if not old:
                    return jsonify({"error": "未找到用户"}), 404

                if not is_admin and str(uid) != str(user_id):
                    return jsonify({"error": "无权修改其他用户的资料"}), 403

                input_password = get_val(data, 'Password')
                if input_password and str(input_password).strip():
                    return jsonify({
                        "error": "密码不能通过普通资料更新接口修改，请使用独立的密码修改功能"
                    }), 400

                raw_username = value_or_old('Username', old['Username'])
                real_name = value_or_old('RealName', old['RealName'])
                email = value_or_old('Email', old['Email'])

                ok_user, user_or_err = validate_username(raw_username)
                if not ok_user:
                    return jsonify({"error": user_or_err}), 400
                username = user_or_err

                if not str(real_name).strip():
                    return jsonify({"error": "真实姓名不能为空"}), 400
                real_name = str(real_name).strip()

                if is_admin:
                    role_id = safe_int(value_or_old('RoleID', old['RoleID']))
                    is_active = safe_int(value_or_old('IsActive', old['IsActive']))
                else:
                    role_id = old['RoleID']
                    is_active = old['IsActive']

                if role_id not in [1, 2, 3]:
                    return jsonify({"error": "无效的角色类型"}), 400
                if is_active not in [0, 1]:
                    return jsonify({"error": "无效的账号状态"}), 400

                cursor.execute("""
                    SELECT UserID
                    FROM Users
                    WHERE Username = %s
                    AND UserID != %s
                """, (username, uid))
                if cursor.fetchone():
                    return jsonify({"error": "该用户名已经被其他用户使用"}), 400

                sql = """
                    UPDATE Users
                    SET
                        Username = %s,
                        RealName = %s,
                        Email = %s,
                        RoleID = %s,
                        IsActive = %s
                    WHERE UserID = %s
                """
                cursor.execute(sql, (
                    username,
                    real_name,
                    email,
                    role_id,
                    is_active,
                    uid
                ))

                log_data = {
                    "UserID": uid,
                    "Username": username,
                    "RealName": real_name,
                    "Email": email,
                    "RoleID": role_id,
                    "IsActive": is_active
                }
                add_change_log(cursor, 'Users', uid, 'UPDATE', log_data)

            elif category == 'questions':
                if not (is_admin or is_teacher):
                    return jsonify({"error": "只有管理员和教师可以修改试题"}), 403

                qid = safe_int(
                    get_val(data, 'QuestionID')
                    or get_val(data, 'id')
                )
                if not qid:
                    return jsonify({"error": "缺少有效的试题 ID"}), 400

                cursor.execute(
                    "SELECT * FROM Questions WHERE QuestionID = %s",
                    (qid,)
                )
                old = cursor.fetchone()
                if not old:
                    return jsonify({"error": "试题不存在"}), 404

                if is_teacher and str(old['CreatedBy']) != str(user_id):
                    return jsonify({"error": "无权修改其他教师创建的试题"}), 403

                question_text = value_or_old('QuestionText', old['QuestionText'])
                subject = value_or_old('Subject', old['Subject'])
                question_type = safe_int(value_or_old('QuestionType', old['QuestionType']))
                difficulty = safe_int(value_or_old('Difficulty', old['Difficulty']))
                correct_answer = value_or_old('CorrectAnswer', old['CorrectAnswer'])
                option_a = value_or_old('OptionA', old['OptionA'])
                option_b = value_or_old('OptionB', old['OptionB'])
                option_c = value_or_old('OptionC', old['OptionC'])
                option_d = value_or_old('OptionD', old['OptionD'])

                if not question_text or not str(question_text).strip():
                    return jsonify({"error": "题目内容不能为空"}), 400
                if not subject or not str(subject).strip():
                    return jsonify({"error": "科目不能为空"}), 400
                if question_type not in [1, 2, 3]:
                    return jsonify({"error": "无效的题目类型"}), 400
                if difficulty not in [1, 2, 3, 4, 5]:
                    return jsonify({"error": "难度必须在1到5之间"}), 400
                if not correct_answer:
                    return jsonify({"error": "正确答案不能为空"}), 400

                new_creator_id = resolve_creator_id(old['CreatedBy'])

                sql = """
                    UPDATE Questions
                    SET
                        QuestionText = %s,
                        Subject = %s,
                        QuestionType = %s,
                        Difficulty = %s,
                        CorrectAnswer = %s,
                        OptionA = %s,
                        OptionB = %s,
                        OptionC = %s,
                        OptionD = %s,
                        CreatedBy = %s
                    WHERE QuestionID = %s
                """
                cursor.execute(sql, (
                    question_text,
                    subject,
                    question_type,
                    difficulty,
                    correct_answer,
                    option_a,
                    option_b,
                    option_c,
                    option_d,
                    new_creator_id,
                    qid
                ))

                log_data = {
                    "QuestionID": qid,
                    "QuestionText": question_text,
                    "Subject": subject,
                    "QuestionType": question_type,
                    "Difficulty": difficulty,
                    "CorrectAnswer": correct_answer,
                    "OptionA": option_a,
                    "OptionB": option_b,
                    "OptionC": option_c,
                    "OptionD": option_d,
                    "CreatedBy": new_creator_id
                }
                add_change_log(cursor, 'Questions', qid, 'UPDATE', log_data)

            elif category == 'exampapers':
                if not (is_admin or is_teacher):
                    return jsonify({"error": "只有管理员和教师可以修改试卷"}), 403

                pid = safe_int(
                    get_val(data, 'PaperID')
                    or get_val(data, 'id')
                )
                if not pid:
                    return jsonify({"error": "缺少有效的试卷 ID"}), 400

                cursor.execute(
                    "SELECT * FROM ExamPapers WHERE PaperID = %s",
                    (pid,)
                )
                old = cursor.fetchone()
                if not old:
                    return jsonify({"error": "试卷不存在"}), 404

                if is_teacher and str(old['CreatedBy']) != str(user_id):
                    return jsonify({"error": "无权修改其他教师创建的试卷"}), 403

                paper_name = value_or_old('PaperName', old['PaperName'])
                subject = value_or_old('Subject', old['Subject'])
                total_score = safe_int(value_or_old('TotalScore', old['TotalScore']))
                duration = safe_int(value_or_old('Duration', old['Duration']))
                is_published = safe_int(value_or_old('IsPublished', old.get('IsPublished', 0)), 0)
                if is_published not in [0, 1]:
                    is_published = int(old.get('IsPublished') or 0)

                if not paper_name or not str(paper_name).strip():
                    return jsonify({"error": "试卷名称不能为空"}), 400
                if not subject or not str(subject).strip():
                    return jsonify({"error": "考试科目不能为空"}), 400
                if total_score is None or total_score <= 0:
                    return jsonify({"error": "试卷总分必须大于0"}), 400
                if duration is None or duration <= 0:
                    return jsonify({"error": "考试时长必须大于0"}), 400

                new_creator_id = resolve_creator_id(old['CreatedBy'])

                sql = """
                    UPDATE ExamPapers
                    SET
                        PaperName = %s,
                        Subject = %s,
                        TotalScore = %s,
                        Duration = %s,
                        IsPublished = %s,
                        CreatedBy = %s
                    WHERE PaperID = %s
                """
                cursor.execute(sql, (
                    paper_name,
                    subject,
                    total_score,
                    duration,
                    is_published,
                    new_creator_id,
                    pid
                ))

                log_data = {
                    "PaperID": pid,
                    "PaperName": paper_name,
                    "Subject": subject,
                    "TotalScore": total_score,
                    "Duration": duration,
                    "IsPublished": is_published,
                    "CreatedBy": new_creator_id
                }
                add_change_log(cursor, 'ExamPapers', pid, 'UPDATE', log_data)

            elif category == 'examrecords':
                if not (is_admin or is_teacher):
                    return jsonify({"error": "只有管理员和教师可以修改考试记录"}), 403

                rid = safe_int(
                    get_val(data, 'RecordID')
                    or get_val(data, 'id')
                )
                if not rid:
                    return jsonify({"error": "缺少有效的考试记录 ID"}), 400

                cursor.execute(
                    "SELECT * FROM ExamRecords WHERE RecordID = %s",
                    (rid,)
                )
                old = cursor.fetchone()
                if not old:
                    return jsonify({"error": "考试记录不存在"}), 404

                new_user_id = safe_int(value_or_old('UserID', old['UserID']))
                new_paper_id = safe_int(value_or_old('PaperID', old['PaperID']))
                new_score = safe_float(value_or_old('Score', old['Score']))
                new_is_submitted = safe_int(value_or_old('IsSubmitted', old['IsSubmitted']))

                if not new_user_id or not new_paper_id:
                    return jsonify({"error": "学生或试卷信息无效"}), 400
                if new_score is None or new_score < 0:
                    return jsonify({"error": "成绩不能小于0"}), 400
                if new_is_submitted not in [0, 1]:
                    return jsonify({"error": "考试提交状态无效"}), 400

                cursor.execute("""
                    SELECT UserID
                    FROM Users
                    WHERE UserID = %s
                    AND RoleID = 3
                    AND IsActive = 1
                """, (new_user_id,))
                if not cursor.fetchone():
                    return jsonify({"error": "学生不存在或账号已禁用"}), 400

                cursor.execute("""
                    SELECT PaperID, TotalScore
                    FROM ExamPapers
                    WHERE PaperID = %s
                """, (new_paper_id,))
                paper = cursor.fetchone()
                if not paper:
                    return jsonify({"error": "试卷不存在"}), 400

                if new_score > float(paper['TotalScore']):
                    return jsonify({
                        "error": f"成绩不能超过试卷总分 {paper['TotalScore']}"
                    }), 400

                sql = """
                    UPDATE ExamRecords
                    SET
                        UserID = %s,
                        PaperID = %s,
                        Score = %s,
                        IsSubmitted = %s
                    WHERE RecordID = %s
                """
                cursor.execute(sql, (
                    new_user_id,
                    new_paper_id,
                    new_score,
                    new_is_submitted,
                    rid
                ))

                log_data = {
                    "RecordID": rid,
                    "UserID": new_user_id,
                    "PaperID": new_paper_id,
                    "Score": new_score,
                    "IsSubmitted": new_is_submitted
                }
                add_change_log(cursor, 'ExamRecords', rid, 'UPDATE', log_data)

            else:
                return jsonify({"error": "未知的数据分类"}), 400

            conn.commit()
            return jsonify({
                "status": "success",
                "message": "更新成功"
            }), 200

    except ValueError as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 400

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception("更新数据接口发生异常")
        return jsonify({
            "status": "error",
            "message": "更新数据失败，请检查数据内容或稍后重试"
        }), 500

    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


# ==============================
# Data deletion endpoints
# ==============================

@app.route('/api/data/manage/delete', methods=['POST'])
@token_required
def data_manage_delete():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.delete_record(request.current_user, demo_payload()))

    cursor = None
    conn = None

    try:
        req = request.get_json(silent=True)
        if not isinstance(req, dict):
            return jsonify({
                "status": "error",
                "message": "Expected a JSON object." if MOCK_MODE else "请求数据格式错误"
            }), 400

        category = req.get('category')
        item_id = req.get('id')

        current_user = request.current_user
        user_id = current_user['user_id']
        user_role = current_user['role']

        is_admin = str(user_role).lower() == 'admin'
        is_teacher = str(user_role).lower() == 'teacher'

        config = {
            'users': ('Users', 'UserID'),
            'questions': ('Questions', 'QuestionID'),
            'exampapers': ('ExamPapers', 'PaperID'),
            'examrecords': ('ExamRecords', 'RecordID')
        }

        if category not in config:
            return jsonify({"error": "无效的数据分类"}), 400

        if not (is_admin or is_teacher):
            return jsonify({"error": "当前角色没有删除数据的权限"}), 403

        if category == 'users' and not is_admin:
            return jsonify({"error": "只有管理员可以删除用户账号"}), 403

        if item_id is None or isinstance(item_id, bool):
            return jsonify({"error": "缺少有效的记录 ID"}), 400

        item_id_str = str(item_id).strip()
        if not item_id_str.isdigit() or int(item_id_str) <= 0:
            return jsonify({"error": "记录 ID 必须为正整数"}), 400

        item_id = int(item_id_str)

        if service is None or service.mysql_conn is None:
            return jsonify({
                "status": "error",
                "message": "身份验证成功，但当前数据库不可用"
            }), 503

        table, pk = config[category]

        with db_lock:
            conn = service.mysql_conn
            try:
                conn.ping(reconnect=True, attempts=3, delay=1)
                cursor = conn.cursor(dictionary=True)

                if category == 'users':
                    sql = """
                        SELECT
                            UserID,
                            Username,
                            RealName,
                            Email,
                            RoleID,
                            IsActive
                        FROM Users
                        WHERE UserID = %s
                    """
                else:
                    sql = f"SELECT * FROM {table} WHERE {pk} = %s"

                cursor.execute(sql, (item_id,))
                record = cursor.fetchone()

                if not record:
                    return jsonify({"error": "记录不存在"}), 404

                if is_teacher and category in ['questions', 'exampapers']:
                    creator_id = record.get('CreatedBy')
                    if str(creator_id) != str(user_id):
                        return jsonify({"error": "无权删除其他教师创建的数据"}), 403

                if category == 'questions':
                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM PaperQuestions
                        WHERE QuestionID = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({
                            "error": "删除失败：该题目已被试卷引用，请先移除试卷关联"
                        }), 400

                elif category == 'exampapers':
                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM ExamRecords
                        WHERE PaperID = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({"error": "删除失败：该试卷已有考试记录"}), 400

                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM PaperQuestions
                        WHERE PaperID = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({
                            "error": "删除失败：该试卷仍然包含题目，请先移除题目关联"
                        }), 400

                elif category == 'users':
                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM ExamRecords
                        WHERE UserID = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({"error": "删除失败：该用户拥有考试记录"}), 400

                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM Questions
                        WHERE CreatedBy = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({"error": "删除失败：该用户仍然是试题创建人"}), 400

                    cursor.execute("""
                        SELECT COUNT(*) AS total
                        FROM ExamPapers
                        WHERE CreatedBy = %s
                    """, (item_id,))
                    if cursor.fetchone()['total'] > 0:
                        return jsonify({"error": "删除失败：该用户仍然是试卷创建人"}), 400

                log_data = dict(record)
                log_data.pop('Password', None)
                log_data.pop('password', None)

                add_change_log(cursor, table, item_id, 'DELETE', log_data)

                cursor.execute(f"DELETE FROM {table} WHERE {pk} = %s", (item_id,))
                if cursor.rowcount != 1:
                    raise RuntimeError("删除记录失败或记录状态已发生变化")

                conn.commit()
                return jsonify({
                    "status": "success",
                    "message": "删除成功",
                    "category": category,
                    "id": item_id
                }), 200

            except Exception:
                conn.rollback()
                raise

            finally:
                if cursor is not None:
                    cursor.close()
                    cursor = None

    except Exception:
        app.logger.exception("删除数据接口发生异常")
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return jsonify({
            "status": "error",
            "message": "删除失败，请检查数据关联或稍后重试"
        }), 500

# ==============================
# Endpoints for adding questions to exam papers
# ==============================

@app.route('/api/data/manage/link_questions', methods=['POST'])
@token_required
def link_questions():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.change_links(request.current_user, demo_payload(), 'link'))

    current_user = request.current_user
    user_id = current_user.get('user_id')
    user_role = str(current_user.get('role', '')).strip().lower()

    is_admin = user_role == 'admin'
    is_teacher = user_role == 'teacher'

    if not (is_admin or is_teacher):
        return jsonify({
            'status': 'error',
            'message': '当前用户没有关联题目的权限'
        }), 403

    req = request.get_json(silent=True)
    if not isinstance(req, dict):
        return jsonify({
            'status': 'error',
            'message': '请求数据格式不正确'
        }), 400

    def parse_positive_int(value):
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            result = value
        elif isinstance(value, str):
            value = value.strip()
            if not value.isdigit():
                return None
            result = int(value)
        else:
            return None
        return result if result > 0 else None

    paper_id = parse_positive_int(req.get('paper_id'))
    question_ids = req.get('question_ids')

    if paper_id is None:
        return jsonify({'status': 'error', 'message': '试卷编号无效'}), 400

    if not isinstance(question_ids, list) or len(question_ids) == 0:
        return jsonify({'status': 'error', 'message': '请选择需要关联的题目'}), 400

    parsed_question_ids = []
    for qid in question_ids:
        parsed_id = parse_positive_int(qid)
        if parsed_id is None:
            return jsonify({'status': 'error', 'message': '题目编号包含无效数据'}), 400
        parsed_question_ids.append(parsed_id)

    if len(parsed_question_ids) != len(set(parsed_question_ids)):
        return jsonify({'status': 'error', 'message': '提交的题目列表中存在重复题目'}), 400

    if service is None or service.mysql_conn is None:
        return jsonify({
            'status': 'error',
            'message': '身份验证成功，但当前数据库不可用'
        }), 503

    conn = None
    cursor = None

    try:
        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True)
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    PaperID,
                    PaperName,
                    Subject,
                    TotalScore,
                    CreatedBy
                FROM ExamPapers
                WHERE PaperID = %s
                FOR UPDATE
            """, (paper_id,))
            paper = cursor.fetchone()

            if not paper:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '指定的试卷不存在'}), 404

            if is_teacher and str(paper.get('CreatedBy')) != str(user_id):
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': '教师只能向自己创建的试卷添加题目'
                }), 403

            paper_subject = str(paper.get('Subject') or '').strip()

            try:
                paper_total_score = float(paper.get('TotalScore') or 0)
            except (TypeError, ValueError):
                conn.rollback()
                return jsonify({'status': 'error', 'message': '试卷总分数据异常'}), 400

            if paper_total_score <= 0:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '试卷总分设置不正确'}), 400

            placeholders = ','.join(['%s'] * len(parsed_question_ids))
            cursor.execute(f"""
                SELECT
                    QuestionID,
                    Subject
                FROM Questions
                WHERE QuestionID IN ({placeholders})
            """, tuple(parsed_question_ids))
            questions = cursor.fetchall()

            existing_question_ids = {int(row['QuestionID']) for row in questions}
            missing_question_ids = [
                qid for qid in parsed_question_ids if qid not in existing_question_ids
            ]
            if missing_question_ids:
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': '部分题目不存在',
                    'missing_question_ids': missing_question_ids
                }), 404

            for question in questions:
                question_subject = str(question.get('Subject') or '').strip()
                if question_subject.casefold() != paper_subject.casefold():
                    conn.rollback()
                    return jsonify({
                        'status': 'error',
                        'message': f"题目 {question['QuestionID']} 的科目与试卷科目不一致"
                    }), 400

            cursor.execute(f"""
                SELECT QuestionID
                FROM PaperQuestions
                WHERE PaperID = %s
                  AND QuestionID IN ({placeholders})
            """, (paper_id, *parsed_question_ids))
            already_linked_ids = [int(row['QuestionID']) for row in cursor.fetchall()]

            if already_linked_ids:
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': '部分题目已经关联到该试卷',
                    'already_linked_ids': already_linked_ids
                }), 400

            cursor.execute("""
                SELECT
                    COALESCE(MAX(QuestionOrder), 0) AS max_order,
                    COALESCE(SUM(AssignedScore), 0) AS total_assigned
                FROM PaperQuestions
                WHERE PaperID = %s
            """, (paper_id,))
            order_info = cursor.fetchone() or {}

            current_max_order = int(order_info.get('max_order') or 0)
            current_total_score = float(order_info.get('total_assigned') or 0)

            default_score = 2.0
            new_total_score = current_total_score + len(parsed_question_ids) * default_score

            if new_total_score > paper_total_score:
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': '添加题目后，题目总分将超过试卷总分',
                    'paper_total_score': paper_total_score,
                    'current_assigned_score': current_total_score,
                    'new_assigned_score': new_total_score
                }), 400

            success_count = 0
            for qid in parsed_question_ids:
                current_max_order += 1
                cursor.execute("""
                    INSERT INTO PaperQuestions (
                        PaperID,
                        QuestionID,
                        QuestionOrder,
                        AssignedScore
                    )
                    VALUES (%s, %s, %s, %s)
                """, (paper_id, qid, current_max_order, default_score))

                new_row_id = cursor.lastrowid
                log_data = {
                    'ID': new_row_id,
                    'PaperID': paper_id,
                    'QuestionID': qid,
                    'QuestionOrder': current_max_order,
                    'AssignedScore': default_score
                }
                add_change_log(cursor, 'paperquestions', new_row_id, 'INSERT', log_data)
                success_count += 1

            conn.commit()
            return jsonify({
                'status': 'success',
                'message': f'成功关联 {success_count} 道题目',
                'success_count': success_count,
                'paper_id': paper_id,
                'question_ids': parsed_question_ids,
                'total_assigned_score': new_total_score
            }), 200

    except Exception:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception('关联试卷题目失败')
        return jsonify({
            'status': 'error',
            'message': '关联题目失败，请检查数据库连接及相关数据'
        }), 500

    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass

@app.route('/api/data/manage/update_question_score', methods=['POST', 'OPTIONS'])
@token_required
def update_question_score():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.change_links(request.current_user, demo_payload(), 'score'))

    if request.method == 'OPTIONS':
        return '', 200

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'status': 'error', 'message': '请求数据格式不正确'}), 400

    current_user = request.current_user
    user_id = current_user.get('user_id')
    user_role = str(current_user.get('role', '')).strip().lower()
    is_admin = user_role == 'admin'
    is_teacher = user_role == 'teacher'

    if not (is_admin or is_teacher):
        return jsonify({'status': 'error', 'message': '当前角色没有修改题目分值的权限'}), 403

    def parse_positive_int(val):
        if isinstance(val, bool):
            return None
        if isinstance(val, int):
            return val if val > 0 else None
        if isinstance(val, str) and val.strip().isdigit():
            parsed = int(val.strip())
            return parsed if parsed > 0 else None
        return None

    paper_id = parse_positive_int(payload.get('paper_id'))
    question_id = parse_positive_int(payload.get('question_id'))
    assigned_score = payload.get('assigned_score')

    if not paper_id or not question_id or assigned_score is None or str(assigned_score).strip() == '':
        return jsonify({'status': 'error', 'message': '缺少必要参数'}), 400

    try:
        score_val = float(assigned_score)
        if not math.isfinite(score_val) or score_val <= 0:
            return jsonify({'status': 'error', 'message': '分值必须大于 0'}), 400
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': '分值格式无效'}), 400

    if MOCK_MODE or service is None or service.mysql_conn is None:
        return jsonify({'status': 'error', 'message': '当前数据库不可用'}), 503

    conn = None
    cursor = None
    try:
        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True, attempts=3, delay=1)
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                "SELECT PaperID, TotalScore, CreatedBy FROM ExamPapers WHERE PaperID = %s FOR UPDATE",
                (paper_id,)
            )
            paper = cursor.fetchone()
            if not paper:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '指定的试卷不存在'}), 404

            if is_teacher and str(paper.get('CreatedBy')) != str(user_id):
                conn.rollback()
                return jsonify({'status': 'error', 'message': '教师只能修改自己创建的试卷分值'}), 403

            cursor.execute(
                """
                SELECT ID, PaperID, QuestionID, QuestionOrder, AssignedScore
                FROM PaperQuestions
                WHERE PaperID = %s AND QuestionID = %s
                """,
                (paper_id, question_id)
            )
            link_row = cursor.fetchone()
            if not link_row:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '该题目未关联到指定试卷'}), 404

            cursor.execute(
                """
                SELECT COALESCE(SUM(AssignedScore), 0) AS other_score
                FROM PaperQuestions
                WHERE PaperID = %s AND QuestionID != %s
                """,
                (paper_id, question_id)
            )
            other_score = float((cursor.fetchone() or {}).get('other_score') or 0)
            paper_total = float(paper.get('TotalScore') or 0)
            if paper_total > 0 and (other_score + score_val) > paper_total:
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': f'修改后题目总分（{other_score + score_val}）将超过试卷总分（{paper_total}）'
                }), 400

            link_id = link_row['ID']
            cursor.execute(
                "UPDATE PaperQuestions SET AssignedScore = %s WHERE PaperID = %s AND QuestionID = %s",
                (score_val, paper_id, question_id)
            )

            log_data = {
                'ID': link_id,
                'PaperID': paper_id,
                'QuestionID': question_id,
                'QuestionOrder': link_row.get('QuestionOrder'),
                'AssignedScore': score_val
            }
            add_change_log(cursor, 'paperquestions', link_id, 'UPDATE', log_data)

            conn.commit()
            return jsonify({
                'status': 'success',
                'message': '题目分值已更新',
                'paper_id': paper_id,
                'question_id': question_id,
                'assigned_score': score_val
            }), 200

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception('更新题目分值失败')
        return jsonify({'status': 'error', 'message': '更新题目分值失败，请稍后重试'}), 500
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
# ==============================
# Endpoints for removing questions from exam papers
# ==============================

@app.route('/api/data/manage/remove_link', methods=['POST'])
@token_required
def remove_link():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.change_links(request.current_user, demo_payload(), 'remove'))

    current_user = request.current_user
    user_id = current_user.get('user_id')
    user_role = str(current_user.get('role', '')).strip().lower()

    is_admin = user_role == 'admin'
    is_teacher = user_role == 'teacher'

    if not (is_admin or is_teacher):
        return jsonify({
            'status': 'error',
            'message': '当前用户没有取消题目关联的权限'
        }), 403

    req = request.get_json(silent=True)
    if not isinstance(req, dict):
        return jsonify({
            'status': 'error',
            'message': '请求数据格式不正确'
        }), 400

    def parse_positive_int(value):
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            result = value
        elif isinstance(value, str):
            value = value.strip()
            if not value.isdigit():
                return None
            result = int(value)
        else:
            return None
        return result if result > 0 else None

    paper_id = parse_positive_int(req.get('paper_id'))
    question_id = parse_positive_int(req.get('question_id'))

    if paper_id is None or question_id is None:
        return jsonify({
            'status': 'error',
            'message': '试卷编号或题目编号无效'
        }), 400

    if service is None or service.mysql_conn is None:
        return jsonify({
            'status': 'error',
            'message': '身份验证成功，但当前数据库不可用'
        }), 503

    conn = None
    cursor = None

    try:
        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True)
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    PaperID,
                    PaperName,
                    CreatedBy
                FROM ExamPapers
                WHERE PaperID = %s
                FOR UPDATE
            """, (paper_id,))
            paper = cursor.fetchone()

            if not paper:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '指定的试卷不存在'}), 404

            if is_teacher and str(paper.get('CreatedBy')) != str(user_id):
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': '教师只能修改自己创建的试卷'
                }), 403

            cursor.execute("""
                SELECT QuestionID
                FROM Questions
                WHERE QuestionID = %s
            """, (question_id,))
            if not cursor.fetchone():
                conn.rollback()
                return jsonify({'status': 'error', 'message': '指定的题目不存在'}), 404

            cursor.execute("""
                SELECT
                    ID,
                    PaperID,
                    QuestionID,
                    QuestionOrder,
                    AssignedScore
                FROM PaperQuestions
                WHERE PaperID = %s
                  AND QuestionID = %s
            """, (paper_id, question_id))
            link_record = cursor.fetchone()

            if not link_record:
                conn.rollback()
                return jsonify({'status': 'error', 'message': '该题目尚未关联到指定试卷'}), 404

            link_id = link_record['ID']

            log_data = {
                'ID': link_record['ID'],
                'PaperID': link_record['PaperID'],
                'QuestionID': link_record['QuestionID'],
                'QuestionOrder': link_record['QuestionOrder'],
                'AssignedScore': link_record['AssignedScore']
            }
            add_change_log(cursor, 'paperquestions', link_id, 'DELETE', log_data)

            cursor.execute("DELETE FROM PaperQuestions WHERE ID = %s", (link_id,))
            if cursor.rowcount != 1:
                raise RuntimeError('删除关联记录失败')

            cursor.execute("""
                SELECT ID,
                       PaperID,
                       QuestionID,
                       QuestionOrder,
                       AssignedScore
                FROM PaperQuestions
                WHERE PaperID = %s
                ORDER BY QuestionOrder ASC, ID ASC
            """, (paper_id,))
            remaining_links = cursor.fetchall()

            for index, row in enumerate(remaining_links, start=1):
                old_order = int(row['QuestionOrder'])
                if old_order != index:
                    cursor.execute("""
                        UPDATE PaperQuestions
                        SET QuestionOrder = %s
                        WHERE ID = %s
                    """, (index, row['ID']))

                    update_log_data = {
                        'ID': row['ID'],
                        'PaperID': row['PaperID'],
                        'QuestionID': row['QuestionID'],
                        'QuestionOrder': index,
                        'AssignedScore': row['AssignedScore']
                    }
                    add_change_log(
                        cursor,
                        'paperquestions',
                        row['ID'],
                        'UPDATE',
                        update_log_data
                    )

            conn.commit()
            return jsonify({
                'status': 'success',
                'message': '题目关联已取消',
                'paper_id': paper_id,
                'question_id': question_id,
                'remaining_count': len(remaining_links)
            }), 200

    except Exception:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception('取消题目关联失败')
        return jsonify({
            'status': 'error',
            'message': '取消题目关联失败，请检查数据库连接及相关数据'
        }), 500

    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass


# ==============================
# Reporting and conflict endpoints
# ==============================

@app.route('/api/sync/conflicts', methods=['GET'])
@token_required
def get_sync_conflicts():
    if str(request.current_user.get('role', '')).lower() != 'admin':
        return jsonify({"error": "This role cannot access the synchronization dashboard." if MOCK_MODE else "无权"}), 403

    if MOCK_MODE:
        return demo_reply(demo_data.open_conflicts)

    if service is None or service.mysql_conn is None:
        return jsonify({"status": "error", "message": "当前数据库不可用"}), 503

    with db_lock:
        cursor = get_safe_mysql_cursor(service.mysql_conn)
        try:
            sql = """SELECT s.LogID, l.TableName, l.RecordID, l.OperationType, 
                            s.TargetDB, l.SourceDB, l.ChangeTime, l.ChangeData, s.ErrorMessage, s.IsSynced
                     FROM ChangeLogSyncStatus s JOIN DataChangeLog l ON s.LogID = l.LogID 
                     WHERE s.IsSynced = 2 ORDER BY l.ChangeTime DESC"""
            cursor.execute(sql)
            results = cursor.fetchall()
            return jsonify({"status": "success", "list": results})
        finally:
            cursor.close()


@app.route('/api/report/stats', methods=['GET'])
@token_required
def get_report_stats():
    if str(request.current_user.get('role', '')).lower() != 'admin':
        return jsonify({"error": "This role cannot access the synchronization dashboard." if MOCK_MODE else "无权"}), 403

    if MOCK_MODE:
        return demo_reply(demo_data.sync_stats)

    if service is None or service.mysql_conn is None:
        return jsonify({"error": "当前数据库不可用"}), 503

    with db_lock:
        cursor = get_safe_mysql_cursor(service.mysql_conn)
        try:
            today = datetime.now().strftime('%Y-%m-%d')
            base_sql = """SELECT COUNT(*) as total FROM ChangeLogSyncStatus s
                          JOIN DataChangeLog l ON s.LogID = l.LogID WHERE s.IsSynced = %s AND DATE(l.ChangeTime) = %s"""

            def get_count(status_code):
                cursor.execute(base_sql, (status_code, today))
                res = cursor.fetchone()
                return res['total'] if res and 'total' in res else 0

            s, c, processed, p = get_count(1), get_count(2), get_count(3), get_count(0)
            total_interaction = s + c + processed

            return jsonify({
                "date": today,
                "total_synced": s,
                "total_conflicts": c,
                "total_processed": processed,
                "total_pending": p,
                "sync_success_rate": 100 if total_interaction == 0 else round(s / total_interaction * 100, 2),
                "chart_data": [
                    {"value": s, "name": "今日同步"},
                    {"value": c, "name": "今日冲突"},
                    {"value": processed, "name": "今日处理"}
                ]
            })
        except Exception:
            app.logger.exception("统计数据加载失败")
            return jsonify({"error": "统计数据加载失败"}), 500
        finally:
            cursor.close()

@token_required
def resolve_demo_conflict():
    return demo_reply(lambda: demo_data.resolve_conflict(request.current_user, demo_payload()))


@app.route('/api/conflicts/resolve', methods=['POST'])
def resolve_conflict():
    if MOCK_MODE:
        return resolve_demo_conflict()

    data = request.get_json(silent=True) or {}
    log_id = data.get('log_id')
    target_db = (data.get('target_db') or '').strip().lower()
    source_db = (data.get('source_db') or '').strip().lower()
    action = (data.get('action') or 'force_sync').strip().lower()

    if not log_id or not target_db:
        return jsonify({"status": "error", "error": "缺少必要參數 log_id 或 target_db"}), 400

    if action not in ('force_sync', 'ignore'):
        return jsonify({"status": "error", "error": f"不支援的處理動作：{action}"}), 400

    if service is None:
        return jsonify({"status": "error", "error": "同步服務未初始化"}), 500

    try:
        if action == 'force_sync':
            if not hasattr(service, 'force_sync_single_change'):
                return jsonify({"status": "error", "error": "同步服務不支援單筆強制同步"}), 500

            ok, msg = service.force_sync_single_change(
                log_id,
                target_db,
                source_db=source_db or None
            )
            if ok:
                final_msg = msg or "已修復並寫入目標庫"
                print(
                    f"[{datetime.now()}] [衝突修復成功] LogID={log_id}, TargetDB={target_db}: {final_msg}",
                    flush=True
                )
                return jsonify({"status": "success", "message": final_msg}), 200

            err_msg = msg or "修復失敗"
            print(
                f"[{datetime.now()}] [衝突修復失敗] LogID={log_id}, TargetDB={target_db}: {err_msg}",
                flush=True
            )
            return jsonify({"status": "error", "error": err_msg, "message": err_msg}), 400

        # action == 'ignore'
        if hasattr(service, 'ignore_single_conflict'):
            ok, msg = service.ignore_single_conflict(log_id, target_db)
            if not ok:
                err_msg = msg or "忽略失敗"
                return jsonify({"status": "error", "error": err_msg, "message": err_msg}), 400
            ignore_msg = msg or f"已忽略 LogID={log_id}（目標庫：{target_db}）"
            print(f"[{datetime.now()}] [衝突已忽略] {ignore_msg}", flush=True)
            return jsonify({"status": "success", "message": ignore_msg}), 200

        conn_map = getattr(service, 'CONN_MAP', {}) or {}
        log_conn = conn_map.get(source_db) if source_db else None
        if log_conn is None:
            log_conn = getattr(service, 'mysql_conn', None)

        if log_conn is None:
            return jsonify({"status": "error", "error": "找不到可用的日誌資料庫連線"}), 500

        with db_lock:
            cursor = log_conn.cursor()
            try:
                is_pg = (log_conn == conn_map.get('postgres'))
                if is_pg:
                    cursor.execute(
                        """
                        UPDATE "ChangeLogSyncStatus"
                        SET "IsSynced" = %s, "SyncTime" = %s, "ErrorMessage" = %s
                        WHERE "LogID" = %s AND LOWER("TargetDB") = LOWER(%s)
                        """,
                        (3, datetime.now(), '管理员已忽略', log_id, target_db)
                    )
                    cursor.execute(
                        """
                        UPDATE "SyncConflicts"
                        SET "Status" = 1
                        WHERE "LogID" = %s AND LOWER("TargetDB") = LOWER(%s)
                        """,
                        (log_id, target_db)
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE ChangeLogSyncStatus
                        SET IsSynced = %s, SyncTime = %s, ErrorMessage = %s
                        WHERE LogID = %s AND LOWER(TargetDB) = LOWER(%s)
                        """,
                        (3, datetime.now(), '管理员已忽略', log_id, target_db)
                    )
                    cursor.execute(
                        """
                        UPDATE SyncConflicts
                        SET Status = 1
                        WHERE LogID = %s AND LOWER(TargetDB) = LOWER(%s)
                        """,
                        (log_id, target_db)
                    )
                log_conn.commit()
            except Exception:
                try:
                    log_conn.rollback()
                except Exception:
                    pass
                raise
            finally:
                cursor.close()

        ignore_msg = f"已忽略 LogID={log_id}（目標庫：{target_db}）"
        print(f"[{datetime.now()}] [衝突已忽略] {ignore_msg}", flush=True)
        return jsonify({"status": "success", "message": ignore_msg}), 200

    except Exception as exc:
        err_msg = str(exc) or "處理衝突時發生未預期例外"
        print(
            f"[{datetime.now()}] [衝突處理例外] LogID={log_id}, TargetDB={target_db}, action={action}: {err_msg}",
            flush=True
        )
        return jsonify({"status": "error", "error": err_msg, "message": err_msg}), 500

# ==============================
# Dropdown option endpoints
# ==============================

@app.route('/api/data/options', methods=['GET'])
@token_required
def get_options():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.options(request.current_user))

    user_role = str(request.current_user.get('role', '')).strip().lower()
    if user_role not in ['admin', 'teacher']:
        return jsonify({"error": "权限不足"}), 403

    if service is None or service.mysql_conn is None:
        return jsonify({"error": "当前数据库不可用"}), 503

    with db_lock:
        cursor = get_safe_mysql_cursor(service.mysql_conn)
        try:
            cursor.execute("""
                SELECT UserID AS UserID, RealName AS RealName
                FROM Users
                WHERE RoleID = 3 AND IsActive = 1
            """)
            raw_students = cursor.fetchall()

            students = []
            for s in raw_students:
                uid = s.get('UserID') if s.get('UserID') is not None else s.get('userid')
                name = s.get('RealName') if s.get('RealName') is not None else s.get('realname')
                if uid and name:
                    students.append({
                        "UserID": uid,
                        "userid": uid,
                        "RealName": str(name).strip(),
                        "realname": str(name).strip()
                    })

            cursor.execute("SELECT PaperID AS PaperID, PaperName AS PaperName FROM ExamPapers")
            raw_papers = cursor.fetchall()

            papers = []
            for p in raw_papers:
                pid = p.get('PaperID') if p.get('PaperID') is not None else p.get('paperid')
                pname = p.get('PaperName') if p.get('PaperName') is not None else p.get('papername')
                if pid and pname:
                    papers.append({
                        "PaperID": pid,
                        "paperid": pid,
                        "PaperName": pname,
                        "papername": pname
                    })

            return jsonify({
                "students": students,
                "papers": papers
            })
        except Exception as e:
            print(f"❌ 加载下拉选项失败: {e}")
            return jsonify({"error": f"加载失败: {str(e)}"}), 500
        finally:
            cursor.close()


# ==============================
# Online exam and submission scoring endpoints
# ==============================

@app.route('/api/student/papers', methods=['GET'])
@token_required
def get_student_papers():
    cursor = None
    try:
        if MOCK_MODE:
            return demo_reply(lambda: demo_data.student_papers(request.current_user))

        if service is None or service.mysql_conn is None:
            return jsonify({"status": "error", "message": "数据库服务暂不可用"}), 503

        with db_lock:
            cursor = get_safe_mysql_cursor(service.mysql_conn)
            cursor.execute(
                """
                SELECT PaperID, PaperName, Subject, TotalScore, Duration, IsPublished
                FROM ExamPapers
                WHERE IsPublished = 1 AND IsActive = 1
                ORDER BY PaperID DESC
                """
            )
            papers = cursor.fetchall()
            for p in papers:
                p['PaperID'] = int(p['PaperID'])
                p['TotalScore'] = float(p.get('TotalScore') or 0)
                p['Duration'] = int(p.get('Duration') or 0)
                p['IsPublished'] = int(p.get('IsPublished') or 0)

            return jsonify({
                "status": "success",
                "papers": papers
            }), 200
    except Exception:
        app.logger.exception("获取可作答试卷列表失败")
        return jsonify({"status": "error", "message": "获取试卷列表失败"}), 500
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


@app.route('/api/student/exam/<int:paper_id>', methods=['GET'])
@token_required
def get_student_exam_paper(paper_id):
    cursor = None
    try:
        if MOCK_MODE:
            return demo_reply(lambda: demo_data.student_exam(request.current_user, paper_id))

        if service is None or service.mysql_conn is None:
            return jsonify({"status": "error", "message": "数据库服务暂不可用"}), 503

        with db_lock:
            cursor = get_safe_mysql_cursor(service.mysql_conn)

            cursor.execute(
                """
                SELECT PaperID, PaperName, Subject, TotalScore, Duration, IsPublished, IsActive
                FROM ExamPapers
                WHERE PaperID = %s
                """,
                (paper_id,)
            )
            paper = cursor.fetchone()
            if not paper:
                return jsonify({"status": "error", "message": "试卷不存在"}), 404

            if int(paper.get('IsPublished') or 0) != 1 or int(paper.get('IsActive') or 0) != 1:
                return jsonify({"status": "error", "message": "该试卷尚未发布或暂不可作答"}), 403

            paper['PaperID'] = int(paper['PaperID'])
            paper['TotalScore'] = float(paper.get('TotalScore') or 0)
            paper['Duration'] = int(paper.get('Duration') or 0)

            # Exclude CorrectAnswer from the student-facing response.
            cursor.execute(
                """
                SELECT
                    q.QuestionID,
                    q.QuestionText,
                    q.QuestionType,
                    q.OptionA,
                    q.OptionB,
                    q.OptionC,
                    q.OptionD,
                    pq.QuestionOrder,
                    pq.AssignedScore
                FROM PaperQuestions pq
                JOIN Questions q
                    ON pq.QuestionID = q.QuestionID
                WHERE pq.PaperID = %s
                ORDER BY pq.QuestionOrder ASC, pq.ID ASC
                """,
                (paper_id,)
            )
            questions = cursor.fetchall()
            for q in questions:
                q['QuestionID'] = int(q['QuestionID'])
                q['QuestionType'] = int(q.get('QuestionType') or 1)
                q['QuestionOrder'] = int(q.get('QuestionOrder') or 0)
                q['AssignedScore'] = float(q.get('AssignedScore') or 0)

            return jsonify({
                "status": "success",
                "paper": paper,
                "questions": questions
            }), 200
    except Exception:
        app.logger.exception("加载学生试卷失败")
        return jsonify({"status": "error", "message": "加载试卷失败"}), 500
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


def score_exam(paper, paper_questions, answers):
    total_score = 0.0
    for q in paper_questions:
        qid = str(q['QuestionID'])
        qtype = int(q.get('QuestionType') or 1)
        std_ans = str(q.get('CorrectAnswer') or '').strip().upper()
        score_val = float(q.get('AssignedScore') or 0)
        user_ans = answers.get(qid)

        if qtype == 2:
            if isinstance(user_ans, list):
                norm_user = "".join(sorted(str(x).strip().upper() for x in user_ans if str(x).strip()))
            else:
                norm_user = "".join(sorted(ch for ch in str(user_ans or '').upper() if ch.isalpha()))
            norm_std = "".join(sorted(ch for ch in std_ans if ch.isalpha()))
            if norm_user and norm_user == norm_std:
                total_score += score_val
        else:
            norm_user = str(user_ans or '').strip().upper()
            if norm_user and norm_user == std_ans:
                total_score += score_val

    max_score = float(paper.get('TotalScore') or total_score)
    return round(min(max(total_score, 0.0), max_score), 2)


@app.route('/api/student/exam/submit', methods=['POST'])
@token_required
def submit_student_exam():
    if MOCK_MODE:
        return demo_reply(lambda: demo_data.submit_exam(request.current_user, demo_payload(), score_exam), status=201)

    cursor = None
    conn = None
    try:
        req = request.get_json(silent=True) or {}
        paper_id = req.get('paper_id')
        answers = req.get('answers') or {}

        if not paper_id:
            return jsonify({"status": "error", "message": "An exam ID is required." if MOCK_MODE else "缺少试卷编号"}), 400

        current_user = request.current_user
        user_id = int(current_user['user_id'])

        if service is None or service.mysql_conn is None:
            return jsonify({"status": "error", "message": "数据库服务暂不可用"}), 503

        with db_lock:
            conn = service.mysql_conn
            conn.ping(reconnect=True, attempts=3, delay=1)
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT PaperID, TotalScore, IsPublished, IsActive
                FROM ExamPapers
                WHERE PaperID = %s
                """,
                (int(paper_id),)
            )
            paper = cursor.fetchone()
            if not paper:
                return jsonify({"status": "error", "message": "试卷不存在"}), 404

            if int(paper.get('IsPublished') or 0) != 1 or int(paper.get('IsActive') or 0) != 1:
                return jsonify({"status": "error", "message": "该试卷尚未发布或暂不可作答"}), 403

            cursor.execute(
                """
                SELECT
                    q.QuestionID,
                    q.QuestionType,
                    q.CorrectAnswer,
                    pq.AssignedScore
                FROM PaperQuestions pq
                JOIN Questions q
                    ON pq.QuestionID = q.QuestionID
                WHERE pq.PaperID = %s
                """,
                (int(paper_id),)
            )
            paper_questions = cursor.fetchall()

            final_score = score_exam(paper, paper_questions, answers)
            now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            cursor.execute(
                "SELECT RecordID FROM ExamRecords WHERE PaperID = %s AND UserID = %s",
                (int(paper_id), user_id)
            )
            existing = cursor.fetchone()

            if existing:
                record_id = int(existing['RecordID'])
                cursor.execute(
                    """
                    UPDATE ExamRecords
                    SET Score = %s, IsSubmitted = 1, SubmittedAt = %s, EndTime = %s
                    WHERE RecordID = %s
                    """,
                    (final_score, now_str, now_str, record_id)
                )
                log_data = {
                    'RecordID': record_id,
                    'PaperID': int(paper_id),
                    'UserID': user_id,
                    'Score': final_score,
                    'IsSubmitted': 1,
                    'SubmittedAt': now_str,
                    'EndTime': now_str
                }
                add_change_log(cursor, 'ExamRecords', record_id, 'UPDATE', log_data)
            else:
                cursor.execute(
                    """
                    INSERT INTO ExamRecords
                        (PaperID, UserID, StartTime, EndTime, Score, IsSubmitted, SubmittedAt)
                    VALUES (%s, %s, %s, %s, %s, 1, %s)
                    """,
                    (int(paper_id), user_id, now_str, now_str, final_score, now_str)
                )
                record_id = cursor.lastrowid
                log_data = {
                    'RecordID': record_id,
                    'PaperID': int(paper_id),
                    'UserID': user_id,
                    'StartTime': now_str,
                    'EndTime': now_str,
                    'Score': final_score,
                    'IsSubmitted': 1,
                    'SubmittedAt': now_str
                }
                add_change_log(cursor, 'ExamRecords', record_id, 'INSERT', log_data)

            conn.commit()

            return jsonify({
                "status": "success",
                "message": "交卷成功",
                "record_id": record_id,
                "score": final_score
            }), 201

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        app.logger.exception("学生交卷失败")
        return jsonify({"status": "error", "message": "交卷失败，请稍后重试"}), 500
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


if __name__ == '__main__':
    app.run(host='127.0.0.1' if MOCK_MODE else '0.0.0.0', port=5000)