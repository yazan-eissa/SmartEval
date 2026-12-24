# SmartEval - Team 10

> Team project (BS-SEF-2025, Team 10). My part: unit tests and code reviews.
## Conference Presentations Evaluating System

### 1. GitHub Repository
**Link:** https://github.com/BS-SEF-2025/bs-sef-2025-team10.git

### 2. Project Overview
SmartEval is a web application designed to manage conference pressentations. It allows:
* **Organizers** to create events and manage users.
* **Students** to submit projects.
* **Reviewers** to evaluate projects using a weighted scoring algorithm.

### 3. Installation & Setup
**Prerequisites:** Python 3.8+

1.  **Clone or Unzip** the project folder.
2.  **Create a Virtual Environment** (Optional but recommended):
    ```bash
    python -m venv venv
    source venv/bin/activate  # Mac/Linux
    venv\Scripts\activate     # Windows
    ```
3.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

### 4. Database Configuration
* The system uses **SQLite**.
* No external server configuration is required.
* The database file (`instance/smarteval.db`) is created automatically when the application is run for the first time.


### 5. How to Run 
Run the application using the following command:
```bash
python app.py
```

### 6. Testing & Coverage
To run the automated test suite and check code coverage (currently >70%):
```bash
coverage run -m unittest discover tests
coverage report -m
```

### 7. Changes to Requirements & Architecture
* Logic Separation: We moved the complex scoring logic and judge assignment algorithms out of app.py and into scoring_service.py. This ensures separation of concerns (Ref: US-9.2).
* Strict Date Validation: We added strict server-side validation to prevent creating events in the past (Ref: US-5.9).

### 8. graph TD
    A[Student Logged In] --> B[Access Submission Page]
    B --> C[Fill Project Details]
    C --> D{Validation Check}
    D -- Missing Fields --> B
    D -- Valid Data --> E[Link to Active Event ID]
    E --> F[Save to Database]
    F --> G[Redirect to Success Page]