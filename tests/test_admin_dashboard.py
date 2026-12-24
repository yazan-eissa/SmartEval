import sys
import os
import unittest
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app, db, User

class TestAdminDashboard(unittest.TestCase):
    #Prepares the test environment: turns on testing mode, disables CSRF, uses an in-memory SQLite database, and creates a test client.
    #Creates the DB tables and inserts an admin user, saving its id so we can log in during tests.
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.client = app.test_client()
        with app.app_context():
            db.create_all()
            # Create Admin
            admin = User(full_name="Admin", email="admin@test.com", password_hash="x", role="admin")
            db.session.add(admin)
            db.session.commit()
            self.admin_id = admin.id

    #Logs in as the admin by manually setting the session values (so the request is treated as authenticated/admin).
    #Sends a GET request to /dashboard/admin and checks it returns 200 and contains expected admin/dashboard text.
    def test_admin_dashboard_loads(self):
        # Login
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.admin_id)
            sess["role"] = "admin"

        # Hit the dashboard
        resp = self.client.get('/dashboard/admin', follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        # Check for some admin text likely to be there
        self.assertTrue(b"Admin" in resp.data or b"Dashboard" in resp.data)

if __name__ == "__main__":
    unittest.main()