import sys
import os
from datetime import datetime

# Add parent directory to path to find app.py
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, User, Project, Event
import unittest
from werkzeug.security import generate_password_hash

class TestProjectSubmission(unittest.TestCase):

    #Configures the app for testing, creates a file-based SQLite DB, builds tables, and inserts a test event + a student with a real hashed password.
    #Logs in as that student using /login so the test client keeps the login session cookie for later requests.
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        
        # Use a file-based DB so the User data persists
        self.db_path = os.path.join(os.getcwd(), 'test_submit.db')
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + self.db_path
        
        self.app = app.test_client()
        
        with app.app_context():
            db.create_all()
            
            # Create Event
            evt = Event(name="Test Event", date=datetime(2025, 1, 1), tracks="AI")
            db.session.add(evt)
            
            # --- FIX PART 1: Create User with a known password hash ---
            student = User(
                full_name="Alice Student", 
                email="alice@test.com", 
                # We hash 'password123' so we can actually use it to log in below
                password_hash=generate_password_hash("password123"), 
                role="student"
            )
            db.session.add(student)
            
            db.session.commit()

            # Store IDs for the tests to use
            self.test_student_id = student.id
            self.test_event_id = evt.id

        # --- FIX PART 2: Log in as the student ---
        # This sets the session cookie in self.app so subsequent requests represent Alice
        self.app.post('/login', data={
            'email': 'alice@test.com',
            'password': 'password123'
        }, follow_redirects=True)

    #Simulates a student login by manually setting session fields (user_id and role).
    #This bypasses the real login route and forces the client to act as an authenticated student.
    def login_mock_student(self, user_id):
        """Simulates the session login"""
        with self.app.session_transaction() as sess:
            sess['user_id'] = user_id
            sess['role'] = 'student'

    #Logs in and submits a project to /submit-project including event_id.
    #Checks a success message appears and confirms in the DB the project is saved and linked to the correct
    def test_successful_submission_and_linking(self):
        """Verify project is saved and linked to the student_id (US 10.3)"""
        # 1. Log in
        self.login_mock_student(self.test_student_id)
        
        # 2. Submit Project (Include event_id!)
        response = self.app.post('/submit-project', data={
            'name': 'Green Energy App',
            'category': 'Sustainability',
            'description': 'An app to track carbon footprints.',
            'team_members': 'Alice, Charlie',
            'contact_email': 'alice@test.com',
            'event_id': self.test_event_id
        }, follow_redirects=True)

        # 3. Assert Success
        self.assertIn(b"Project submitted successfully!", response.data)        
        # 4. Verify DB Linkage
        with app.app_context():
            proj = Project.query.filter_by(name='Green Energy App').first()
            self.assertIsNotNone(proj)
            self.assertEqual(proj.student_id, self.test_student_id)
            self.assertEqual(proj.event_id, self.test_event_id)

    #Logs in and submits an incomplete project form (missing a required field like name).
    #Verifies the response contains an error indication (expects "failed" in the page text).
    def test_failed_submission_missing_fields(self):
        """Verify error message when fields are empty (US 10.2)"""
        self.login_mock_student(self.test_student_id)
        
        # Submit with empty name (should fail)
        response = self.app.post('/submit-project', data={
            'name': '', 
            'category': 'Sustainability',
            'event_id': self.test_event_id
        }, follow_redirects=True)
        
        # Check for error message
        self.assertIn(b"failed", response.data.lower())

    #Removes the DB session and drops all tables after each test.
    #Deletes the temporary SQLite file test_submit.db so tests don’t interfere with each other.
    def tearDown(self):
        """Clean up the database file after tests"""
        with app.app_context():
            db.session.remove()
            db.drop_all()
        
        # ✅ Cleanup: Delete the temporary file
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except PermissionError:
                pass

if __name__ == "__main__":
    unittest.main()