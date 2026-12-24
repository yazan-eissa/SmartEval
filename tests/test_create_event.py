import sys
import os
import unittest
from datetime import date, timedelta

# Fix path to import app
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app, db, Event, User

class TestCreateEvent(unittest.TestCase):

    #Sets the Flask app into testing mode, disables CSRF, uses an in-memory SQLite DB, and creates a test client.
    #Drops and recreates all tables before each test to start with a clean database (prevents unique constraint errors).
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.client = app.test_client()
        with app.app_context():
            # Nuclear option: Wipe DB clean to prevent "Unique Constraint" errors
            db.drop_all()
            db.create_all()

    #Creates (or fetches) an admin user in the database and stores their id in self.admin_id.
    #Logs in by manually setting session values so the test client is treated as authenticated admin.
    def create_admin_and_login(self):
        # Helper to create admin and log them in
        with app.app_context():
            # Check if exists first
            admin = User.query.filter_by(email="admin@test.com").first()
            if not admin:
                admin = User(full_name="Admin", email="admin@test.com", password_hash="x", role="admin")
                db.session.add(admin)
                db.session.commit()
            
            # ✅ FIX: Ensure we store the ID regardless of creation path
            self.admin_id = admin.id
        
        # Manually set session
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.admin_id)
            sess["role"] = "admin"

    #Logs in as admin, then sends valid event data with a future date to /api/events.
    #Expects a success redirect (302/303) and confirms the event was saved in the database correctly.
    def test_create_event_success(self):
        """US 5.8: Verify creating an event with valid data (Future Date)."""
        self.create_admin_and_login()
        
        tomorrow = date.today() + timedelta(days=1)
        valid_data = {
            "name": "Future Event",
            "date": tomorrow.strftime("%Y-%m-%d"),
            "tracks": "AI",
            "description": "Valid event"
        }

        # Use the route from your snippet
        response = self.client.post('/api/events', data=valid_data, follow_redirects=False)
        
        # Expect redirect (302) on success
        self.assertIn(response.status_code, [302, 303])
        
        with app.app_context():
            event = Event.query.filter_by(name="Future Event").first()
            self.assertIsNotNone(event)
            self.assertEqual(event.tracks, "AI")

    #Logs in as admin, then sends event data with a past date to /api/events.
    #Expects a redirect back (302/303) and confirms the event was NOT saved in the database.
    def test_create_event_past_date_failure(self):
        """US 5.9: Verify submitting a past date returns a validation error."""
        self.create_admin_and_login()
        
        yesterday = date.today() - timedelta(days=1)
        invalid_data = {
            "name": "Past Event Failure Test",
            "date": yesterday.strftime("%Y-%m-%d"),
            "tracks": "Cyber",
            "description": "This should fail"
        }

        response = self.client.post('/api/events', data=invalid_data, follow_redirects=False)
        
        # Expect redirect (302) (likely back to form with flash message)
        self.assertIn(response.status_code, [302, 303])

        # Ensure it was NOT saved
        with app.app_context():
            event = Event.query.filter_by(name="Past Event Failure Test").first()
            self.assertIsNone(event)

if __name__ == "__main__":
    unittest.main()