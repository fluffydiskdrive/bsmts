from datetime import timedelta
import os
import re
from flask import Flask, redirect, render_template, url_for, session, request, abort 
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from psycopg.errors import IntegrityError, DataError
from functools import wraps
import db
import time
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv()

class User(UserMixin):
    id: str
    name: str
    login: str
    email: str
    role: str
    session_version: int

    def __init__(self, user_data: dict) -> None:
         self.id = user_data["id"]
         self.name = user_data["name"]
         self.login = user_data["login"]
         self.email = user_data["email"]
         self.role = user_data["role"]
         self.session_version = user_data["session_version"]

    def get_id(self):
        return str(self.id)


if not os.environ.get("APP_SECRET_KEY"):
    raise RuntimeError("APP_SECRET_KEY is not set")

app = Flask(__name__, template_folder="../front")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

app.config.update(
    SECRET_KEY=os.environ.get("APP_SECRET_KEY"),
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_REFRESH_EACH_REQUEST=False)

csrf = CSRFProtect(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.session_protection = "strong"

TIMEOUT_FOR_IDLE = 15 * 60 # in seconds
TIMEOUT_MAX = 8 * 60 * 60
NOT_ACTIVITY = {"static",}



# user management



@login_manager.user_loader
def load_user(uid: str):
    user_data = db.get_user_data_by_id(int(uid))

    if (user_data is None):
        return None

    cur_user = User(user_data)

    if (session.get("session_version") != cur_user.session_version):
        session.clear()
        return None
    return cur_user

@app.before_request
def check_timeout():
    if not current_user.is_authenticated:
        return None
    now = time.time()
    time_created = session.get("session_created")
    last_activity_time = session.get("last_activity_time")

    if time_created is None or now - time_created >= TIMEOUT_MAX or last_activity_time is None or now - last_activity_time >= TIMEOUT_FOR_IDLE:
        print("SERV: TIMEOUT for " + current_user.name)
        logout_user()
        session.clear()
        abort(401)

    if request.endpoint not in NOT_ACTIVITY:
        session["last_activity_time"] = now

    return None

def access_required(roles):
    def decorator(func):
        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles and current_user.role != "admin" and "any" not in roles:
                print("SERV: 403 FORBIDDEN")
                abort(403)
            return func(*args, **kwargs)
        return wrapper
    return decorator

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('hub'))

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user_data = db.get_user_data_by_name(username)
        if user_data is None:
            print("SERV: INVALID USERNAME")
            return render_template("/login/index.html", err=True)
        if not user_data["password_hash"] or not check_password_hash(user_data["password_hash"], password):
            print("SERV: INVALID PASSWORD")
            return render_template("/login/index.html", err=True)
        cur_user = User(user_data)
        session.clear()
        if not login_user(cur_user, remember=False, fresh=True):
            return render_template("/login/index.html", err=True)

        now = time.time()
        session.permanent = True

        session["session_version"] = cur_user.session_version
        session["last_activity_time"] = now
        session["session_created"] = now


        print("SUCCESSFULLY LOGGED IN AS " + cur_user.login + ", " + cur_user.role)
        return redirect(url_for('hub'))
    else:
        return render_template("/login/index.html", err=False)

@app.route("/logout", methods=["GET", "POST"])
@access_required(["any"])
def logout():
    if request.method == "POST":
        logout_user()
        session.clear()
        abort(401)
    else:
        return render_template("/logout/index.html")


# section routes



@app.route("/")
@access_required(["any"])
def hub():
    #print ("hub, youre " + current_user.role )
    if current_user.role == "admin":
        return redirect(url_for('home'))
    elif current_user.role == "warehouse_manager":
        return redirect(url_for('products'))
    elif current_user.role == "sales_manager":
        return redirect(url_for('pos'))
    elif current_user.role == "hr":
        return redirect(url_for('hr'))
    else:
        abort(403)

@app.route("/home")
@access_required(["admin"])
def home():
    return render_template("index.html", user=[current_user.name, current_user.role, current_user.id])

@app.route("/products")
@access_required(["warehouse_manager"])
def products():
    rows = db.get_all_products() 
    return render_template("/products/index.html", user=[current_user.name, current_user.role, current_user.id], rows=rows)

@app.route("/add_product")
@access_required(["warehouse_manager"])
def add_product():  
#    return render_template("products/index.html")
    abort(404)

@app.route("/products/<string:product_id>")
@access_required(["warehouse_manager", "sales_manager"])
def product(product_id: str):
    row = db.get_product(product_id)
    if row:
        return render_template("/products/product/index.html", row=row,  user=[current_user.name, current_user.role, current_user.id])
    else:
        abort(404)
  
@app.route("/pos")
@access_required(["sales_manager"])
def pos():
    return(render_template("/pos/index.html", user=[current_user.name, current_user.role, current_user.id]))

@app.route("/employees")
@access_required(["hr"])
def hr():
    rows = db.get_all_employees()
    branches = db.get_id_name("branches")
    user = [current_user.name, current_user.role, current_user.id]
    return render_template("/employees/index.html", user=user, branches=branches, rows=rows)

class Field():
    def __init__(self, name: str, kind: str, permitted_writers: set[str], required: bool = False) -> None:
        self.name = name
        self.kind = kind
        self.permitted_writers = permitted_writers
        self.required = required

    def can_be_written_by(self, writer: set[str]) -> bool:
        return bool(writer.intersection(self.permitted_writers))

FIELDS = [
    Field("name", "text", {"admin", "hr"}, True),
    Field("position", "text", {"admin", "hr"}, True),
    Field("is_active", "checkbox", {"admin", "hr"}),
    Field("branch_id", "text", {"admin", "hr"}, True),
    Field("hired_date", "text", {"admin", "hr"}, True),
    Field("fired_date", "text", {"admin", "hr"}),
    Field("salary", "text", {"admin", "hr"}, True),
    Field("is_user", "checkbox", {"admin"}),
    Field("email", "text", {"admin", "hr", "self"}),
    Field("phone_number", "text", {"admin", "hr", "self"}, True),
    Field("login", "text", {"admin", "self"}),
    Field("role", "text", {"admin"}),
]

def blank_employee() -> dict:
    return {"id": 0, "name": "", "position": "", "is_active": True, "branch_id": None,
            "hired_date": None, "salary": "", "fired_date": None, "email": "", "phone_number": "",
            "is_user": False, "login": None, "role": None, "password_hash": None}

def hr_vs_admin(employee_data: dict) -> bool:
    return current_user.role == "hr" and employee_data["role"] == "admin"

@app.route("/employees/<int:uid>", methods=["GET", "POST"])
@access_required(["any"])
def employee(uid: int, edit=False):
    if current_user.role not in ["admin", "hr"] and uid != current_user.id:
        abort(403)
    edit = request.args.get("edit", str(edit)).lower() == "true"
    if request.method == "GET":
        if uid == 0:
            employee_data = blank_employee()
            edit = True                             
        else:
            employee_data = db.get_employee_data_by_id(uid)
            if employee_data is None:
                abort(404)
        employee_data.pop("password_hash", None)
        rights = []
        rights.append(current_user.role if current_user.role in ["admin", "hr"] else "view_only")
        if uid == current_user.id:
            rights.append("self")
        if hr_vs_admin(employee_data):
            rights = ["view_only"]
            edit = False
        return render_template("/employees/employee/index.html", employee=employee_data, user=[current_user.name, current_user.role, current_user.id], rights=rights, edit=edit, branches=db.get_id_name("branches"), roles=db.get_id_name("roles"))
    elif request.method == "POST":
        permissions: set[str] = {current_user.role}
        if current_user.id == uid:
            permissions.add("self")
        if uid == 0:
            employee_data = blank_employee()
        else:
            employee_data = db.get_employee_data_by_id(uid)
            if employee_data is None:
                abort(404)
            if hr_vs_admin(employee_data):
                abort(403)
        employee_data.pop("id")
        old_data = dict(employee_data)

        for field in FIELDS:
            if not field.can_be_written_by(permissions):
                continue
            if field.kind == "checkbox":
                employee_data[field.name] = field.name in request.form
            elif field.name in request.form:
                value = request.form[field.name].strip()
                if value == "":
                    if field.required:
                        abort(400)
                    value = None
                employee_data[field.name] = value

        if not employee_data["is_active"]:
            employee_data["is_user"] = False
            if not employee_data["fired_date"]:
                abort(400)
        else:
            employee_data["fired_date"] = None
        if not employee_data["is_user"]:
            employee_data["login"] = None
            employee_data["role"] = None
        else:
            if not employee_data["login"] or not employee_data["email"]:
                abort(400)
            if employee_data["role"] not in [r[1] for r in db.get_id_name("roles")]:
                abort(400)

        new_hash = None
        new_password = request.form.get("password", "")
        if new_password != "" and ("admin" in permissions or "self" in permissions):
            if len(new_password) < 8:
                abort(400)
            new_hash = generate_password_hash(new_password)
            employee_data["password_hash"] = new_hash
        if employee_data["is_user"] and not old_data["is_user"] and new_hash is None:
            abort(400)
        if uid == 0:
            for field in FIELDS:
                if field.required and not employee_data[field.name]:
                    abort(400)
            employee_data["email"] = employee_data["email"] or None
            try:
                new_id = db.insert_employee(employee_data)
            except (IntegrityError, DataError):
                abort(400)
            return redirect(url_for('employee', uid=new_id, edit=False))

        was_user: bool = old_data["is_user"]
        creds_modified: bool = (new_hash is not None
                                or employee_data["is_user"] != old_data["is_user"]
                                or employee_data["login"] != old_data["login"]
                                or employee_data["role"] != old_data["role"])

        try:
            db.update_employee_data_by_id(uid, employee_data)
        except (IntegrityError, DataError):
            abort(400)
        if creds_modified and was_user:
            db.increment_session_version(uid)
            if uid == current_user.id:
                logout_user()
                session.clear()
                abort(401)
        return redirect(url_for('employee', uid=uid, edit=False))






#        employee_data = {
#                "id": uid,
#                "name": current_user.name, 
#                "position": "", 
#                "is_active": True, 
#                "fired_date": "", 
#                "branch": "", 
#                "hired_date": "", 
#                "salary": 42, 
#                "email": current_user.email, 
#                "phone_number": "", 
#                "is_user": True,
#                "login": current_user.login,
#                "role": current_user.role}



#@app.route("/user")
#@access_required(["any"])
#def user():
#    return render_template("/user/index.html", user=current_user)

@app.route("/admin")
@access_required(["admin"])
def admin():
    abort(404)

@app.route("/users")
@access_required(["admin"])
def users():
    abort(404)

@app.route("/branches")
@access_required(["admin"])
def branches():
    abort(404)



# errorhandlers

@app.errorhandler(404)
def handle_404(code):
    print("SERV: 404 NOT FOUND")
    return redirect(url_for("not_found_404"))

@app.errorhandler(401)
def handle_401(code):
    print("SERV: 401 UNAUTHORIZED")
    return redirect(url_for("login"))

@app.errorhandler(403)
def handle_403(code):
    print("SERV: 403 FORBIDDEN")
    return redirect(url_for("forbidden"))

@app.errorhandler(400)
def handle_400(code):
    print("SERV: 400 BAD request")
    return redirect(url_for("bad_request"))



@app.route("/400/")
def bad_request():
        return render_template("/400/index.html") 

@app.route("/404/")
def not_found_404():
        return render_template("/404/index.html") 

@app.route("/403/")
def forbidden():
        return render_template("/403/index.html")
