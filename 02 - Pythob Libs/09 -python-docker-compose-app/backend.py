"""Database layer for the Streamlit + MySQL Student Management app."""
import os
import time
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error, pooling

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "appuser"),
    "password": os.getenv("DB_PASSWORD", "apppassword"),
    "database": os.getenv("DB_NAME", "student_db"),
}

_pool = None


def get_pool():
    """Create the connection pool once, retrying while MySQL starts."""
    global _pool
    if _pool is None:
        last_error = None
        for attempt in range(30):
            try:
                _pool = pooling.MySQLConnectionPool(
                    pool_name="student_pool",
                    pool_size=5,
                    pool_reset_session=True,
                    **DB_CONFIG,
                )
                break
            except Error as exc:
                last_error = exc
                time.sleep(2)
        else:
            raise RuntimeError(f"Could not connect to MySQL: {last_error}")
    return _pool


@contextmanager
def db_connection():
    conn = get_pool().get_connection()
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                email VARCHAR(160) NOT NULL UNIQUE,
                course VARCHAR(120) NOT NULL,
                phone VARCHAR(25),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        cursor.close()


def add_student(name, email, course, phone=""):
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO students (name, email, course, phone) VALUES (%s, %s, %s, %s)",
            (name.strip(), email.strip().lower(), course.strip(), phone.strip()),
        )
        conn.commit()
        student_id = cursor.lastrowid
        cursor.close()
        return student_id


def list_students(search=""):
    with db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        term = f"%{search.strip()}%"
        cursor.execute("""
            SELECT id, name, email, course, phone, created_at
            FROM students
            WHERE name LIKE %s OR email LIKE %s OR course LIKE %s
            ORDER BY id DESC
        """, (term, term, term))
        rows = cursor.fetchall()
        cursor.close()
        return rows


def update_student(student_id, name, email, course, phone=""):
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE students
            SET name=%s, email=%s, course=%s, phone=%s
            WHERE id=%s
        """, (name.strip(), email.strip().lower(), course.strip(), phone.strip(), student_id))
        conn.commit()
        changed = cursor.rowcount
        cursor.close()
        return changed


def delete_student(student_id):
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM students WHERE id=%s", (student_id,))
        conn.commit()
        deleted = cursor.rowcount
        cursor.close()
        return deleted
