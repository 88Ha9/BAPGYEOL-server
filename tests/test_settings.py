"""급식 설정과 입력 검증."""


def test_settings_null_before_saved(owner):
    r = owner.get("/settings")
    assert r.status_code == 200 and r.get_json() == {"success": True, "data": None}
    r = owner.dev("GET", "/settings")
    assert r.get_json() == {"success": True, "data": None}


def test_put_and_get_settings(owner):
    d = owner.configure(300, 100, 180)
    assert d["daily_max_g"] == 300 and d["per_meal_g"] == 100 and d["min_interval_min"] == 180
    assert d["updated_at"].endswith("+09:00")
    assert owner.get("/settings").get_json()["data"] == d
    assert owner.dev("GET", "/settings").get_json()["data"] == {**d, "demo": False}   # 급식기에는 시연 여부도 준다
    d2 = owner.configure(250, 50, 60)
    assert d2["per_meal_g"] == 50


def test_settings_validation(owner):
    cases = [
        ({"daily_max_g": 100, "per_meal_g": 200, "min_interval_min": 60}, {"per_meal_g"}),
        ({"daily_max_g": 0, "per_meal_g": 0, "min_interval_min": -1},
         {"daily_max_g", "per_meal_g", "min_interval_min"}),
        ({"daily_max_g": 300, "per_meal_g": 100}, {"min_interval_min"}),
        ({"daily_max_g": "300", "per_meal_g": 1.5, "min_interval_min": True},
         {"daily_max_g", "per_meal_g", "min_interval_min"}),
    ]
    for body, fields in cases:
        r = owner.put("/settings", body)
        e = r.get_json()["error"]
        assert r.status_code == 400 and e["code"] == "VALIDATION_ERROR", body
        assert {f["field"] for f in e["fields"]} == fields, body
    r = owner.put("/settings", {"daily_max_g": 100, "per_meal_g": 200, "min_interval_min": 60})
    assert r.get_json()["error"]["message"] == "1회 급여량은 하루 최대 급여량보다 클 수 없습니다."
    assert owner.get("/settings").get_json()["data"] is None
