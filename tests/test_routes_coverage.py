import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), '..')))

import unittest
from app import app, db, User

class TestBasicRoutes(unittest.TestCase):

    #Puts the app in testing mode, disables CSRF, uses an in-memory SQLite DB, and creates a test client.
    #Creates all database tables so the app can run routes that depend on the DB.
    def setUp(self):
        app.config['TESTING'] = True
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()
        with app.app_context():
            db.create_all()

    #Sends a GET request to / (home).
    #Confirms it redirects (302), meaning the app likely sends unauthenticated users to /login.
    # 1. Test Public Pages (No login required)
    def test_home_page(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302) # Expect redirect to login

    #Sends a GET request to /register.
    #Confirms the registration page loads successfully with HTTP 200.
    def test_register_page_loads(self):
        response = self.client.get('/register')
        self.assertEqual(response.status_code, 200)

    #Sends a GET request to /login.
    #Confirms the login page loads successfully with HTTP 200.
    def test_login_page_loads(self):
        response = self.client.get('/login')
        self.assertEqual(response.status_code, 200)

    #Requests a route that doesn’t exist.
    #Confirms the server returns 404 Not Found.
    # 2. Test 404 Page
    def test_404_page(self):
        response = self.client.get('/this-page-does-not-exist')
        self.assertEqual(response.status_code, 404)

    #Tries to access /dashboard/student without being logged in.
    #Confirms the app redirects (302) to protect the dashboard.
    # 3. Test Redirects (Accessing protected pages without login)
    def test_dashboard_redirect(self):
        response = self.client.get('/dashboard/student')
        # Should redirect (302) to login page
        self.assertEqual(response.status_code, 302) 

    #Tries to access /submit-project without being logged in.
    #Confirms the app redirects (302), meaning submission requires authentication.
    def test_submit_project_redirect(self):
        response = self.client.get('/submit-project')
        self.assertEqual(response.status_code, 302)

if __name__ == "__main__":
    unittest.main()