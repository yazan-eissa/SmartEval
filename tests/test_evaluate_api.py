import sys
import os
import unittest
from datetime import datetime
from werkzeug.security import generate_password_hash

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, Event, Project, User

class TestEvaluateAPI(unittest.TestCase):

    #Turns on Flask testing mode, disables CSRF, uses an in-memory SQLite database, and creates a test client.
    #Creates all DB tables so the test can insert Event/User/Project records.
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.client = app.test_client()
        with app.app_context():
            db.create_all()

    #Builds required data in the DB (Event, Judge user, Student user, and a Project) and logs in as the judge using the session.
    #Sends an evaluation payload with an invalid score (innovation = 15) and checks the API returns 400 and ok is False.
    def test_api_evaluate_rejects_score_out_of_range(self):
        # 1. Setup Data
        with app.app_context():
            # Create Event & User & Project
            event = Event(name="Test Event", date=datetime(2025, 1, 1))
            db.session.add(event)
            
            judge = User(full_name="Judge", email="judge@test.com", password_hash=generate_password_hash("123"), role="judge")
            db.session.add(judge)
            
            student = User(full_name="S", email="s@s.com", password_hash="x", role="student")
            db.session.add(student)
            
            db.session.commit() # Commit to get IDs

            project = Project(name="Test P", event_id=event.id, student_id=student.id, category="AI")
            db.session.add(project)
            db.session.commit()
            
            self.p_id = project.id
            self.judge_id = judge.id

        # 2. Login as Judge (CRITICAL FIX: This prevents the 302 Redirect)
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.judge_id)
            sess["role"] = "judge"

        payload = {
            "project_id": self.p_id,
            "innovation": 15,   # invalid (>10)
            "clarity": 5,
            "completeness": 5,
            "comments": "test"
        }

        # 3. Make request
        resp = self.client.post("/api/evaluate", json=payload)
        
        # Now we should get 400 Bad Request (Validation Error)
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data["ok"])

if __name__ == "__main__":
    unittest.main()