import os, sys, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import app, get_db  # noqa: E402

client = app.test_client()


def test_health():
    assert client.get("/health").json == {"status": "ok"}


def test_student_crud_and_search():
    client.post("/students/save", data={"full_name": "Ali Valiyev", "class_name": "9-A",
                                        "parent_name": "Vali", "parent_contact": "998901112233"})
    assert b"Ali Valiyev" in client.get("/students?q=Ali").data
    assert b"Ali Valiyev" not in client.get("/students?q=Zzz").data
    client.post("/students/1/save", data={"full_name": "Ali V.", "class_name": "9-B"})
    assert b"Ali V." in client.get("/students").data
    client.post("/students/1/delete")
    assert b"Ali V." not in client.get("/students").data


def test_grade_validation_and_local_notification():
    client.post("/students/save", data={"full_name": "Vali", "class_name": "8-A"})
    client.post("/subjects", data={"name": "Matematika", "teacher": "Karimov"})
    with app.app_context():
        db = get_db()
        sid = db.execute("SELECT id FROM students WHERE full_name='Vali'").fetchone()[0]
        subj = db.execute("SELECT id FROM subjects WHERE name='Matematika'").fetchone()[0]
    client.post("/grades", data={"student_id": sid, "subject_id": subj, "value": 9})   # noto'g'ri baho
    client.post("/grades", data={"student_id": sid, "subject_id": subj, "value": 2})   # xabarnoma
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM grades").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 1
