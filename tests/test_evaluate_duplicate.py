import sys
import os
import unittest
from datetime import datetime
from werkzeug.security import generate_password_hash

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import Event as well
from app import app, db, User, Project, Event

class TestEvaluateDuplicate(unittest.TestCase):

    #Configures the app for testing (TESTING=True, CSRF off, in-memory SQLite) and creates the test client.
    #Drops and recreates all tables so every test starts with a clean DB (avoids UNIQUE constraint errors).
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.client = app.test_client()
        with app.app_context():
            # ✅ FIX: Wipe the DB clean before creating new tables
            # This prevents "UNIQUE constraint failed" errors from previous tests
            db.drop_all()
            db.create_all()

    #Creates the needed records (Event, Judge user, Student user, Project) and logs in as the judge using the session.
    #Submits the same evaluation twice: the first must succeed (200), and the second must be rejected as duplicate (400 or 409).
    def test_api_evaluate_rejects_duplicate_submission(self):
        # 1. Setup Data
        with app.app_context():
            # Create an Event first
            event = Event(name="Test Event", date=datetime(2025, 1, 1))
            db.session.add(event)
            db.session.commit()

            judge = User(full_name="Judge One", email="judge@test.com", role="judge", password_hash=generate_password_hash("123"))
            student = User(full_name="Student One", email="student@test.com", role="student", password_hash=generate_password_hash("123"))
            db.session.add(judge)
            db.session.add(student)
            db.session.commit()
            
            # Link Project to the Event
            project = Project(
                name="Cyber", 
                description="Desc", 
                category="Cyber", 
                student_id=student.id,
                event_id=event.id 
            )
            db.session.add(project)
            db.session.commit()
            
            self.judge_id = judge.id
            self.project_id = project.id

        # 2. Login as Judge
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.judge_id) 
            sess["role"] = "judge"

        payload = {
            "project_id": self.project_id,
            "innovation": 8, "clarity": 8, "completeness": 8,
            "comments": "Good"
        }

        # 3. First Submit -> Success
        r1 = self.client.post("/api/evaluate", json=payload)
        self.assertEqual(r1.status_code, 200)

        # 4. Second Submit -> Fail (Duplicate)
        r2 = self.client.post("/api/evaluate", json=payload)
        # Expecting error (400 or 409 depending on app logic)
        self.assertIn(r2.status_code, [400, 409]) 

if __name__ == "__main__":
    unittest.main()