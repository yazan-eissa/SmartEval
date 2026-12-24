import sys
import os
import unittest

# Fix path so we can import 'app'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from scoring_service import auto_assign_projects_to_judges

class TestAutoAssign(unittest.TestCase):

    #Creates one judge and one project that both have the "cyber" tag.
    #Checks that the project gets assigned to that judge and the judge’s load becomes 1.
    def test_cyber_tag_matches(self):
        """Basic match: Judge has 'cyber', Project has 'cyber'."""
        judges = [{"id": 1, "name": "Judge A", "tags": ["cyber"], "max_projects": 3}]
        projects = [{"id": 101, "title": "Project Cyber", "tags": ["cyber"]}]

        assignments, loads = auto_assign_projects_to_judges(judges, projects)

        self.assertEqual(assignments[101], 1)
        self.assertEqual(loads[1], 1)

    #Creates a judge with max_projects = 1 and gives two matching AI projects.
    #Verifies the judge receives only 1 project, and the other project stays unassigned.
    def test_judge_capacity_limit_respected(self):
        """Ensure a judge does not get more projects than 'max_projects'."""
        judges = [
            {"id": 1, "name": "Judge Busy", "tags": ["AI"], "max_projects": 1}
        ]
        projects = [
            {"id": 201, "title": "AI 1", "tags": ["AI"]},
            {"id": 202, "title": "AI 2", "tags": ["AI"]},
        ]

        assignments, loads = auto_assign_projects_to_judges(judges, projects)

        # Judge 1 should have exactly 1 project (his limit)
        self.assertEqual(loads[1], 1)
        
        # One project should be assigned, the other unassigned (None)
        assigned_count = sum(1 for pid, jid in assignments.items() if jid == 1)
        self.assertEqual(assigned_count, 1)

    #Creates a judge with tag Biology and a project with tag Robotics (no match).
    #Assumes strict matching: checks the project assignment is None and the judge load stays 0.
    def test_no_matching_tags_fallback(self):
        """
        If judge tags don't match, verify behavior.
        (Depending on your logic, they might get assigned randomly or not at all).
        This test assumes strictly NO assignment if tags don't match.
        """
        judges = [{"id": 1, "name": "Judge A", "tags": ["Biology"], "max_projects": 5}]
        projects = [{"id": 301, "title": "Robotics", "tags": ["Robotics"]}]

        assignments, loads = auto_assign_projects_to_judges(judges, projects)

        # Expect no assignment if your logic is strict
        self.assertIsNone(assignments.get(301))
        self.assertEqual(loads[1], 0)

    #Calls the function with no judges and no projects to ensure it doesn’t crash.
    #Confirms it returns empty dictionaries for assignments and loads.
    def test_empty_lists_handle_gracefully(self):
        """Ensure code doesn't crash with empty input."""
        assignments, loads = auto_assign_projects_to_judges([], [])
        self.assertEqual(assignments, {})
        self.assertEqual(loads, {})

    #Creates two judges with the same tag and two projects that match that tag.
    #Confirms both projects are assigned and the total assigned load equals 2.
    def test_multiple_judges_competition(self):
        """Test distribution between two available judges."""
        judges = [
            {"id": 1, "name": "J1", "tags": ["Common"], "max_projects": 10},
            {"id": 2, "name": "J2", "tags": ["Common"], "max_projects": 10}
        ]
        projects = [
            {"id": 401, "title": "P1", "tags": ["Common"]},
            {"id": 402, "title": "P2", "tags": ["Common"]}
        ]

        assignments, loads = auto_assign_projects_to_judges(judges, projects)

        # Both projects should be assigned
        self.assertIsNotNone(assignments[401])
        self.assertIsNotNone(assignments[402])
        # Total load should be 2
        self.assertEqual(sum(loads.values()), 2)

if __name__ == "__main__":
    unittest.main()