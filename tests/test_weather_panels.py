"""The weather of the panels went through the removed server file."""

from core import weather_met
from plugins import _live_panels_data


def test_the_weather_panel_gets_its_forecast(monkeypatch):
    now = dict.fromkeys(
        ("humidity", "wind_kmh", "wind_from", "pressure_hpa", "feels_c"), 1.0
    )
    now |= {"time": "2026-12-29T10:00", "temp_c": 4.0, "symbol": "rain", "is_day": True}
    day = {"date": "2026-12-29", "symbol": "fair", "max_c": 5, "min_c": 1}
    day |= dict.fromkeys(
        ("rain_mm", "rain_pct", "sunrise", "sunset", "wind_kmh", "uv"), 0
    )
    forecast = {
        "place": "Tashkent, Uzbekistan",
        "lat": 41.3,
        "lon": 69.2,
        "utc_offset_s": 18000,
        "now": now,
        "hourly": [],
        "daily": [day],
    }
    monkeypatch.setattr(weather_met, "forecast_days", lambda _city: forecast)
    place, data = _live_panels_data.weather_for("Tashkent")
    assert place["name"] == "Tashkent" and data["current"]["temperature_2m"] == 4.0
