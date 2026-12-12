import json
import urllib.request
from datetime import datetime, timezone, timedelta

TW_TZ = timezone(timedelta(hours=8))

def fetch_open_meteo_batch(peaks):
    lats = ",".join(str(p["lat"]) for p in peaks)
    lons = ",".join(str(p["lon"]) for p in peaks)
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lats}&longitude={lons}"
        f"&hourly=temperature_2m,precipitation_probability,cloud_cover,wind_speed_10m,wind_direction_10m"
        f"&timezone=Asia%2FTaipei&forecast_days=5"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Taiwan3DXiaobaiyue/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data if isinstance(data, list) else [data]

def score_peak(peak, hourly, current_month):
    # Pick midday weekend or next-24h window (index 12 as representative daytime)
    idx = min(12, len(hourly["time"]) - 1)
    rain_prob = hourly["precipitation_probability"][idx] or 0
    wind_kmh = hourly["wind_speed_10m"][idx] or 0
    cloud = hourly["cloud_cover"][idx] or 0
    temp = hourly["temperature_2m"][idx] or 20

    # 1. Weather score (50 pts max)
    weather_score = max(0, 50 - rain_prob * 0.45 - max(0, wind_kmh - 20) * 0.8 - cloud * 0.1)

    # 2. Seasonal match score (30 pts max)
    season_tags = peak.get("season_tags", [])
    month_map = {
        1: ["cherry_blossom", "maple"], 2: ["cherry_blossom", "maple"], 3: ["cherry_blossom", "azalea"],
        4: ["azalea", "all_season"], 5: ["azalea", "all_season"],
        10: ["silver_grass", "maple"], 11: ["silver_grass", "maple"], 12: ["silver_grass", "maple"]
    }
    target_tags = month_map.get(current_month, ["all_season"])
    season_score = 30 if any(t in season_tags for t in target_tags) else 15

    # 3. Accessibility / Difficulty score (20 pts max)
    diff_map = {"低": 20, "低-中": 15, "中": 10}
    diff_score = diff_map.get(peak.get("difficulty", "低-中"), 15)

    total = round(weather_score + season_score + diff_score, 1)
    return {
        "score": total,
        "temp": temp,
        "rain_prob": rain_prob,
        "cloud_cover": cloud,
        "wind_speed": wind_kmh,
        "wind_dir": hourly["wind_direction_10m"][idx] or 0,
        "hourly": {
            "time": hourly["time"][:48],
            "temp": hourly["temperature_2m"][:48],
            "rain_prob": hourly["precipitation_probability"][:48],
            "cloud": hourly["cloud_cover"][:48],
            "wind_speed": hourly["wind_speed_10m"][:48],
            "wind_dir": hourly["wind_direction_10m"][:48],
        }
    }

def main():
    with open("data/xiaobaiyue_master.json", "r", encoding="utf-8") as f:
        peaks = json.load(f)

    now_tw = datetime.now(TW_TZ)
    results = {}
    ranked = []

    # Batch 50 peaks per request (2 requests total for all 100 peaks)
    for i in range(0, len(peaks), 50):
        batch = peaks[i : i + 50]
        responses = fetch_open_meteo_batch(batch)
        for peak, res in zip(batch, responses):
            info = score_peak(peak, res["hourly"], now_tw.month)
            results[str(peak["id"])] = info
            ranked.append({
                "id": peak["id"],
                "name": peak["name"],
                "region": peak["region"],
                "elevation_m": peak["elevation_m"],
                "difficulty": peak["difficulty"],
                "score": info["score"],
                "temp": info["temp"],
                "rain_prob": info["rain_prob"]
            })

    ranked.sort(key=lambda x: x["score"], reverse=True)
    output = {
        "updated_at": now_tw.isoformat(),
        "weekend_top10": ranked[:10],
        "peaks": results
    }
    with open("data/live_weather.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False)
    print(f"Updated live_weather.json for {len(peaks)} peaks. Top1: {ranked[0]['name']} ({ranked[0]['score']})")

if __name__ == "__main__":
    main()
