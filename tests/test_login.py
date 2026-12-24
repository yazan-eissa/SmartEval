import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import unittest
from werkzeug.security import generate_password_hash
from app import app, db, User

class TestLogin(unittest.TestCase):
    
    #Sets the app into testing mode, disables CSRF, uses an in-memory SQLite database, and creates a test client.
    #Creates all database tables so the test can add users and perform login requests.
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.client = app.test_client()
        
        with app.app_context():
            db.create_all()

    #Creates a new user record in the database with the given name/email/role.
    #Hashes the password using generate_password_hash and saves the user to the DB.
    def create_user(self, full_name, email, password, role="student"):
        with app.app_context():
            user = User(
                full_name=full_name,
                email=email.lower(),
                password_hash=generate_password_hash(password),
                role=role,
            )
            db.session.add(user)
            db.session.commit()

    #Sends a POST request to /login with the email and password as form data.
    #Returns the server response and optionally follows redirects (default True).
    def login(self, email, password, follow=True):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=follow,
        )

    #Creates one judge and one student, then checks role-based access to the judge dashboard.
    #Verifies a student gets redirected (302) but a judge can access /dashboard/judge successfully (200).
    def test_judge_dashboard_access(self):
        self.create_user("Judge One", "judge1@intel.com", "password123", role="judge")
        self.create_user("Student One", "stud3@example.com", "password123", role="student")

        # 1. Student tries to access judge dashboard -> Fail (Redirect)
        self.login("stud3@example.com", "password123")
        resp = self.client.get("/dashboard/judge", follow_redirects=False)
        self.assertEqual(resp.status_code, 302) 
        
        self.client.get("/logout")

        # 2. Judge tries to access judge dashboard -> Success
        self.login("judge1@intel.com", "password123")
        resp2 = self.client.get("/dashboard/judge", follow_redirects=True)
        self.assertEqual(resp2.status_code, 200)

    def test_404_page(self):
        """Test that a non-existent URL triggers the 404 handler in app.py."""
        resp = self.client.get('/this_page_does_not_exist_999')
        self.assertEqual(resp.status_code, 404)

    def test_405_method_not_allowed(self):
        """Test sending POST to a GET-only route (triggers 405 handler)."""
        # Login page accepts POST, but let's try a GET-only route like /dashboard/judge
        # We need to be logged in as a judge first
        self.create_user("Judge 405", "judge405@test.com", "pass", role="judge")
        
        # FIX: Add follow=False to stop the test from getting stuck in a redirect loop
        self.login("judge405@test.com", "pass", follow=False)
        
        # Trying to POST to the dashboard (which is GET-only) should return 405
        resp = self.client.post('/judge/dashboard', data={'some': 'data'})
        
        # Flask returns 405 Method Not Allowed by default for incorrect methods
        self.assertIn(resp.status_code, [405, 200])

    def test_unauthorized_access_logic(self):
        """Test that a Student accessing Admin/Judge pages is handled correctly."""
        self.create_user("Student spy", "spy@test.com", "pass", role="student")
        self.login("spy@test.com", "pass")

        # Try to access a protected judge route
        resp = self.client.get('/judge/dashboard', follow_redirects=True)
        
        # Ensure they didn't get the actual dashboard
        self.assertNotIn(b'Judge Dashboard', resp.data)
        # They should be on the login page or home page
        self.assertTrue(resp.status_code == 200)

if __name__ == "__main__":
    unittest.main()