"""
Unit & API Tests untuk jumlah kalori Cutting/Bulking yang bisa diinput sendiri oleh pengguna.
"""

import json
import unittest

from app import app, auth_service
from services.calorie_service import CalorieService


class TestCustomGoalCaloriesService(unittest.TestCase):
    def setUp(self):
        self.service = CalorieService()
        # Pria 65kg/170cm/22th, aktivitas ringan -> BMR 1580ish, TDEE 2210
        self.args = ("male", 65, 170, 22, 1.375)

    def test_default_delta_is_300_when_not_provided(self):
        cutting = self.service.calculate_profile_metrics(*self.args, goal="cutting")
        bulking = self.service.calculate_profile_metrics(*self.args, goal="bulking")
        self.assertEqual(cutting["calorie_adjustment"], -300)
        self.assertEqual(bulking["calorie_adjustment"], 300)
        self.assertEqual(cutting["goal_calories"], 300)

    def test_custom_bulking_delta(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="bulking", goal_calories=1000)
        self.assertEqual(res["calorie_adjustment"], 1000)
        self.assertEqual(res["daily_calorie_target"], res["tdee"] + 1000)
        self.assertEqual(res["goal_calories"], 1000)

    def test_custom_cutting_delta(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="cutting", goal_calories=500)
        self.assertEqual(res["calorie_adjustment"], -500)
        self.assertEqual(res["daily_calorie_target"], res["tdee"] - 500)

    def test_cutting_never_goes_below_bmr(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="cutting", goal_calories=1000)
        self.assertEqual(res["daily_calorie_target"], res["bmr"])
        self.assertGreaterEqual(res["daily_calorie_target"], res["bmr"])

    def test_maintain_ignores_goal_calories(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="maintain", goal_calories=1000)
        self.assertEqual(res["daily_calorie_target"], res["tdee"])
        self.assertEqual(res["calorie_adjustment"], 0)

    def test_blank_string_falls_back_to_default(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="bulking", goal_calories="  ")
        self.assertEqual(res["calorie_adjustment"], 300)

    def test_numeric_string_is_accepted(self):
        res = self.service.calculate_profile_metrics(*self.args, goal="bulking", goal_calories="700")
        self.assertEqual(res["calorie_adjustment"], 700)

    def test_invalid_values_are_rejected(self):
        for bad in (0, -50, 3001, "abc", float("nan"), float("inf"), True):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    self.service.calculate_profile_metrics(*self.args, goal="cutting", goal_calories=bad)


class TestCustomGoalCaloriesApi(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.username = "goal_cal_user"
        self.password = "password123"
        try:
            auth_service.register(self.username, self.password, "Goal Cal User")
        except ValueError:
            pass
        user = auth_service.login(self.username, self.password)
        self.user_id = user["id"]
        with self.client.session_transaction() as sess:
            sess["user_id"] = user["id"]
            sess["username"] = user["username"]
            sess["display_name"] = user["display_name"]

    def _post(self, **overrides):
        payload = {"gender": "male", "weight": 65, "height": 170, "age": 22, "activity_level": 1.375}
        payload.update(overrides)
        return self.client.post(
            "/api/calculate-bmr", data=json.dumps(payload), content_type="application/json"
        )

    def test_custom_bulking_is_applied_and_persisted(self):
        res = self._post(goal="bulking", goal_calories=1000)
        body = json.loads(res.data)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(body["data"]["daily_calorie_target"], 3210)

        user = auth_service.get_user_by_id(self.user_id)
        self.assertEqual(user["goal"], "bulking")
        self.assertEqual(user["goal_calories"], 1000)

        me = json.loads(self.client.get("/api/auth/me").data)
        self.assertEqual(me["data"]["goal_calories"], 1000)

    def test_custom_cutting_is_persisted(self):
        res = self._post(goal="cutting", goal_calories=400)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(json.loads(res.data)["data"]["daily_calorie_target"], 1810)
        self.assertEqual(auth_service.get_user_by_id(self.user_id)["goal_calories"], 400)

    def test_invalid_goal_calories_returns_400(self):
        res = self._post(goal="cutting", goal_calories=99999)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(json.loads(res.data)["status"], "error")

    def test_switching_to_maintain_keeps_saved_amount(self):
        self._post(goal="bulking", goal_calories=800)
        self._post(goal="maintain", goal_calories=None)
        user = auth_service.get_user_by_id(self.user_id)
        self.assertEqual(user["goal"], "maintain")
        self.assertEqual(user["goal_calories"], 800)


if __name__ == "__main__":
    unittest.main()
