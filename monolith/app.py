import os
import sqlite3
from datetime import date

import requests
from flask import Flask, g, jsonify, redirect, render_template, request, url_for, flash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret")
DB_PATH = os.getenv("DB_PATH", "ediary.db")
NOTIFY_URL = os.getenv("NOTIFY_URL", "")          # bo'sh bo'lsa - ichki (monolit) rejim
NOTIFY_API_KEY = os.getenv("NOTIFY_API_KEY", "")

SCHEMA = """
CREATE TABLE IF NOT EXISTS students(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL, class_name TEXT NOT NULL,
  parent_name TEXT, parent_contact TEXT);
CREATE TABLE IF NOT EXISTS subjects(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE, teacher TEXT);
CREATE TABLE IF NOT EXISTS grades(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  value INTEGER NOT NULL CHECK(value BETWEEN 1 AND 5), grade_date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attendance(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  att_date TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER, message TEXT, created TEXT);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.executescript(SCHEMA)
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ---------- Ota-onalarga xabarnoma ----------
def send_notification(db, student, text):
    """NOTIFY_URL berilsa - mikroservisga REST orqali, aks holda ichki modul."""
    if NOTIFY_URL:
        try:
            requests.post(
                NOTIFY_URL.rstrip("/") + "/notify",
                json={"student_id": student["id"], "student_name": student["full_name"],
                      "contact": student["parent_contact"], "message": text},
                headers={"X-API-Key": NOTIFY_API_KEY}, timeout=3)
        except requests.RequestException as exc:
            app.logger.warning("Xabarnoma servisi javob bermadi: %s", exc)
    else:
        db.execute("INSERT INTO notifications(student_id,message,created) VALUES(?,?,?)",
                   (student["id"], text, date.today().isoformat()))
        db.commit()


# ---------- Bosh sahifa ----------
@app.route("/")
def index():
    db = get_db()
    counts = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("students", "subjects", "grades", "attendance")}
    return render_template("index.html", counts=counts, remote=bool(NOTIFY_URL))


@app.route("/health")
def health():
    return jsonify(status="ok")


# ---------- O'quvchilar (CRUD + qidiruv) ----------
@app.route("/students")
def students():
    q = request.args.get("q", "").strip()
    rows = get_db().execute(
        "SELECT * FROM students WHERE full_name LIKE ? OR class_name LIKE ? ORDER BY full_name",
        (f"%{q}%", f"%{q}%")).fetchall()
    return render_template("students.html", rows=rows, q=q)


@app.route("/students/save", methods=["POST"])
@app.route("/students/<int:sid>/save", methods=["POST"])
def student_save(sid=None):
    f = request.form
    name, cls = f.get("full_name", "").strip(), f.get("class_name", "").strip()
    if not name or not cls:
        flash("F.I.Sh. va sinf majburiy!")
        return redirect(url_for("students"))
    db = get_db()
    if sid:
        db.execute("UPDATE students SET full_name=?,class_name=?,parent_name=?,parent_contact=? WHERE id=?",
                   (name, cls, f.get("parent_name"), f.get("parent_contact"), sid))
    else:
        db.execute("INSERT INTO students(full_name,class_name,parent_name,parent_contact) VALUES(?,?,?,?)",
                   (name, cls, f.get("parent_name"), f.get("parent_contact")))
    db.commit()
    return redirect(url_for("students"))


@app.route("/students/<int:sid>/edit")
def student_edit(sid):
    s = get_db().execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    return render_template("student_edit.html", s=s)


@app.route("/students/<int:sid>/delete", methods=["POST"])
def student_delete(sid):
    db = get_db()
    db.execute("DELETE FROM students WHERE id=?", (sid,))
    db.commit()
    return redirect(url_for("students"))


# ---------- Fanlar (CRUD) ----------
@app.route("/subjects", methods=["GET", "POST"])
def subjects():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Fan nomi majburiy!")
        else:
            try:
                db.execute("INSERT INTO subjects(name,teacher) VALUES(?,?)",
                           (name, request.form.get("teacher")))
                db.commit()
            except sqlite3.IntegrityError:
                flash("Bunday fan allaqachon mavjud!")
        return redirect(url_for("subjects"))
    return render_template("subjects.html", rows=db.execute("SELECT * FROM subjects ORDER BY name").fetchall())


@app.route("/subjects/<int:sid>/update", methods=["POST"])
def subject_update(sid):
    db = get_db()
    db.execute("UPDATE subjects SET name=?, teacher=? WHERE id=?",
               (request.form["name"].strip(), request.form.get("teacher"), sid))
    db.commit()
    return redirect(url_for("subjects"))


@app.route("/subjects/<int:sid>/delete", methods=["POST"])
def subject_delete(sid):
    db = get_db()
    db.execute("DELETE FROM subjects WHERE id=?", (sid,))
    db.commit()
    return redirect(url_for("subjects"))


# ---------- Baholar ----------
@app.route("/grades", methods=["GET", "POST"])
def grades():
    db = get_db()
    if request.method == "POST":
        try:
            sid, subj, val = int(request.form["student_id"]), int(request.form["subject_id"]), int(request.form["value"])
        except (KeyError, ValueError):
            flash("Noto'g'ri ma'lumot!")
            return redirect(url_for("grades"))
        if not 1 <= val <= 5:
            flash("Baho 1 dan 5 gacha bo'lishi kerak!")
            return redirect(url_for("grades"))
        db.execute("INSERT INTO grades(student_id,subject_id,value,grade_date) VALUES(?,?,?,?)",
                   (sid, subj, val, date.today().isoformat()))
        db.commit()
        if val <= 2:
            st = db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
            send_notification(db, st, f"{st['full_name']} bugun {val} baho oldi.")
        return redirect(url_for("grades"))
    rows = db.execute("""SELECT g.id, s.full_name, sb.name AS subject, g.value, g.grade_date
        FROM grades g JOIN students s ON s.id=g.student_id JOIN subjects sb ON sb.id=g.subject_id
        ORDER BY g.id DESC LIMIT 100""").fetchall()
    return render_template("grades.html", rows=rows,
                           students=db.execute("SELECT id,full_name FROM students ORDER BY full_name").fetchall(),
                           subjects=db.execute("SELECT id,name FROM subjects ORDER BY name").fetchall())


@app.route("/grades/<int:gid>/delete", methods=["POST"])
def grade_delete(gid):
    db = get_db()
    db.execute("DELETE FROM grades WHERE id=?", (gid,))
    db.commit()
    return redirect(url_for("grades"))


# ---------- Davomat ----------
@app.route("/attendance", methods=["GET", "POST"])
def attendance():
    db = get_db()
    if request.method == "POST":
        status = request.form.get("status")
        if status not in ("keldi", "kelmadi", "kech qoldi"):
            flash("Noto'g'ri holat!")
            return redirect(url_for("attendance"))
        sid = int(request.form["student_id"])
        db.execute("INSERT INTO attendance(student_id,att_date,status) VALUES(?,?,?)",
                   (sid, date.today().isoformat(), status))
        db.commit()
        if status == "kelmadi":
            st = db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
            send_notification(db, st, f"{st['full_name']} bugun darsga kelmadi.")
        return redirect(url_for("attendance"))
    rows = db.execute("""SELECT a.id, s.full_name, a.att_date, a.status FROM attendance a
        JOIN students s ON s.id=a.student_id ORDER BY a.id DESC LIMIT 100""").fetchall()
    return render_template("attendance.html", rows=rows,
                           students=db.execute("SELECT id,full_name FROM students ORDER BY full_name").fetchall())


@app.route("/attendance/<int:aid>/delete", methods=["POST"])
def attendance_delete(aid):
    db = get_db()
    db.execute("DELETE FROM attendance WHERE id=?", (aid,))
    db.commit()
    return redirect(url_for("attendance"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
