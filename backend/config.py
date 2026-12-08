import os
import mysql.connector
import psycopg2
import pymssql

from dotenv import load_dotenv

# Load environment settings from .env.
load_dotenv()


def get_config(key):
    """Read a required environment variable and raise if it is missing."""
    value = os.getenv(key)

    if value is None:
        raise RuntimeError(f"缺少环境变量配置：{key}")

    return value


def get_optional_config(key, default=""):
    """Return the default if an optional environment variable is missing or blank."""
    value = os.getenv(key)
    if value is None:
        return default
    cleaned = value.strip()
    return cleaned if cleaned else default


def get_email_config():
    """Read email notification settings."""
    port_raw = get_optional_config("SMTP_PORT", "465")
    try:
        smtp_port = int(port_raw)
    except ValueError as exc:
        raise RuntimeError(f"SMTP_PORT 配置无效：{port_raw}") from exc

    return {
        "smtp_server": get_optional_config("SMTP_SERVER", "smtp.qq.com"),
        "smtp_port": smtp_port,
        "sender_email": get_optional_config("SENDER_EMAIL", ""),
        "sender_password": get_optional_config("SENDER_PASSWORD", ""),
        "receiver_email": get_optional_config("RECEIVER_EMAIL", ""),
    }


def create_sqlserver_connection():
    """Open a SQL Server connection."""
    return pymssql.connect(
        server=get_config("SQLSERVER_SERVER"),
        user=get_config("SQLSERVER_USER"),
        password=get_config("SQLSERVER_PASSWORD"),
        database=get_config("SQLSERVER_DATABASE"),
        charset="utf8"
    )


def create_mysql_connection():
    """Open a MySQL connection."""
    return mysql.connector.connect(
        host=get_config("MYSQL_HOST"),
        user=get_config("MYSQL_USER"),
        password=get_config("MYSQL_PASSWORD"),
        database=get_config("MYSQL_DATABASE"),
        charset="utf8"
    )


def create_postgres_connection():
    """Open a PostgreSQL connection."""
    conn = psycopg2.connect(
        host=get_config("POSTGRES_HOST"),
        database=get_config("POSTGRES_DATABASE"),
        user=get_config("POSTGRES_USER"),
        password=get_config("POSTGRES_PASSWORD")
    )

    conn.autocommit = False
    return conn