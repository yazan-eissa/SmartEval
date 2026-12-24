import unittest
from app import app, db, User
from werkzeug.security import generate_password_hash



class TestLogout(unittest.TestCase):

    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()

        with app.app_context():
            db.create_all()
            # ✅ You must CREATE the variable 'user' before using it
            user = User(full_name="Test User", email="test@example.com", role="student")
            user.set_password("password123")  # Now 'user' exists, so this works
            db.session.add(user)
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self):
        return self.client.post(
            "/login",
            data={
                "email": "testlogout@example.com",
                "password": "password"
            },
            follow_redirects=True
        )

    def test_logout_success(self):
        # Login first
        response = self.login()
        self.assertEqual(response.status_code, 200)

        # Logout
        response = self.client.get("/logout", follow_redirects=True)

        # Assert logout page or redirect
        self.assertEqual(response.status_code, 200)