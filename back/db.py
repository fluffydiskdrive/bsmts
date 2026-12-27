import atexit
import os
import psycopg
from psycopg.errors import NoDataFound
from psycopg.rows import dict_row
from psycopg.sql import Identifier, SQL
from psycopg_pool import ConnectionPool
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv()
pool = ConnectionPool(conninfo=os.environ.get("DATABASE_URL"), kwargs={"row_factory": dict_row}, min_size=1, max_size=5, open=True, check=ConnectionPool.check_connection,)
atexit.register(pool.close)

def direct_write_user_UNSAFE(new_user: bool, name: str, login: str, email: str, pwd_hash: str, role: str):
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                if not new_user:
                    cur.execute("UPDATE users SET name = %s, login =%s, email = %s, password_hash = %s, role = %s WHERE login = %s", (name, login, email, pwd_hash, role, login),)
                else:
                    cur.execute("INSERT INTO users (name, login, email, role, password_hash) VALUES (%s, %s, %s, %s, %s)", (name, login, email, role, pwd_hash),)
    except Exception:
        raise

def get_user_data_by_id(uid: int) -> dict | None:
    try:
        with pool.connection() as conn:
            user_data = None
            with conn.cursor() as cur:
                user_data = cur.execute("SELECT employee_id, name, login, email, password_hash, role, session_version FROM users WHERE employee_id = %s", (str(uid),),).fetchone();
                if user_data is not None:
                    user_data["id"] = user_data.pop("employee_id")
    except Exception:
        raise
        
    if user_data is None:
        print("DB: FAILED TO FIND USER")
        # conn.close()
    return user_data



def get_user_data_by_name(username: str) -> dict | None:
    try:
        with pool.connection() as conn:
            user_data = None
            with conn.cursor() as cur:
                user_data = cur.execute("SELECT employee_id, name, login, email, password_hash, role, session_version FROM users WHERE login = %s OR email = %s", (username, username),).fetchone();
                if user_data is not None:
                    user_data["id"] = user_data.pop("employee_id")
    except Exception:
        raise
        
    if user_data is None:
        print("DB: FAILED TO FIND USER")
        # conn.close()
    return user_data

def modify_user_data(username: str, fields_values: dict):
    try:
        with pool.connection() as conn:
             with conn.cursor() as cur:
                 for field, value in fields_values.items():
                    cur.execute(SQL("UPDATE users SET {} = %s WHERE name = %s").format(Identifier(field)), (value, username))
    except Exception:
        raise

def get_employee_data_by_id(uid: int):
    try:
        with pool.connection() as conn:
            employee_data = None;
            with conn.cursor() as cur:
                employee_data = cur.execute("SELECT * FROM employees WHERE id = %s", (uid,),).fetchone();
                if employee_data is None:
                    print("DB: FAILED TO FIND EMPLOYEE RECORD")
                    return None
                user_data = cur.execute("SELECT id, login, password_hash, role FROM users WHERE employee_id = %s", (uid,),).fetchone()
                if user_data is not None:
                    employee_data["is_user"] = True;
                    employee_data["login"] = user_data["login"]
                    employee_data["role"] = user_data["role"]
                    employee_data["password_hash"] = user_data["password_hash"]
                else:
                    employee_data["is_user"] = False;
                    employee_data["login"] = None;
                    employee_data["role"] = None;
                    employee_data["password_hash"] = None;
    except Exception:
        raise
    return employee_data

def get_id_name(table: str):
    try:
        with pool.connection() as conn:
            kv = list()
            with conn.cursor() as cur:
                kv_dict = cur.execute(SQL("SELECT id, name FROM {}").format(Identifier(table)),).fetchall()
                for i in kv_dict:
                    kv.append([i["id"], i["name"]])
                return kv
    except Exception:
        raise

def increment_session_version(uid: int):
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE users SET session_version = session_version + 1 WHERE employee_id = %s", (uid,),)
    except Exception:
        raise

def get_all_employees() -> list | None:
    try:
        with pool.connection() as conn:
            rows = None
            with conn.cursor() as cur:
               rows = cur.execute("SELECT id, name, position, branch_id, email, phone_number FROM employees").fetchall()
    except Exception:
        raise
    return rows

def update_employee_data_by_id(uid: int, data: dict):
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:

                became_user = not (cur.execute("SELECT is_user FROM employees WHERE id = %s", (uid,),).fetchone()["is_user"]) and data["is_user"]
                ceased_user = (cur.execute("SELECT is_user FROM employees WHERE id = %s", (uid,),).fetchone()["is_user"]) and not data["is_user"]
 

                fields = SQL(", ").join(SQL("{} = %s").format(Identifier(field)) for field in data.keys() if field not in ["login", "role", "password_hash"])
                values = list(data[i] for i in data.keys() if i not in ["role", "login", "password_hash"]) + [uid]
                cur.execute(SQL("UPDATE employees SET {} WHERE id = %s").format(fields), values)
                
                if became_user:
                    cur.execute("INSERT INTO users (name, email, password_hash, session_version, login, role, employee_id) VALUES (%s, %s, %s, 0, %s, %s, %s)", (data["name"], data["email"], data["password_hash"], data["login"], data["role"], uid,),)
                elif ceased_user:
                    cur.execute("DELETE FROM users WHERE employee_id = %s", (uid,),)
                elif data["is_user"]:
                    cur.execute("UPDATE users SET login = %s, role = %s WHERE employee_id = %s", (data["login"], data["role"], uid,),)
                    if "password_hash" in data.keys():
                        cur.execute("UPDATE users SET password_hash = %s WHERE employee_id = %s", (data["password_hash"], uid,),)
    except Exception:
        raise

def insert_employee(data: dict) -> int:
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                new_id = cur.execute("INSERT INTO employees (name, position, is_active, branch_id, hired_date, salary, fired_date, email, phone_number, is_user) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id", (data["name"], data["position"], data["is_active"], data["branch_id"], data["hired_date"], data["salary"], data["fired_date"], data["email"], data["phone_number"], data["is_user"],),).fetchone()["id"]
                if data["is_user"]:
                    cur.execute("INSERT INTO users (name, email, password_hash, session_version, login, role, employee_id) VALUES (%s, %s, %s, 0, %s, %s, %s)", (data["name"], data["email"], data["password_hash"], data["login"], data["role"], new_id,),)
    except Exception:
        raise
    return new_id

def get_product(product_id: str) -> dict:
    try:
        with pool.connection() as conn:
            row = None
            with conn.cursor() as cur:
                row = cur.execute("SELECT human_id, name, quantity, purchase_price FROM products WHERE human_id = %s", (product_id,),).fetchone();
    except Exception:
        raise
    if row is None:
        print("DB: FAILED TO FIND PRODUCT")
        return {}
    return row

def get_all_products() -> list:
    try:
        with pool.connection() as conn:
            rows = None
            with conn.cursor() as cur:
                rows = cur.execute("SELECT human_id, name, quantity, purchase_price FROM products",).fetchall();
    except Exception:
        raise
    if rows is None:
        return []
    return rows
