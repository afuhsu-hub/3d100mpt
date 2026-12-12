# 100 Minor Peaks Taiwan (100MPT) — 3D 台灣小百岳探索平台

零資料庫、極簡自動化上線架構：**Cloudflare Pages (前台) + GitHub Actions (每 3 小時氣象排程) + 靜態語音導覽**。

## 資料夾結構
- `index.html`：100MPT 雙層沉浸式 3D 前端（全台灣 3D 島嶼 Zoom In ＋ 100 座 25 km² 清晰 3D 地形 ＋ 24H 日夜星空 ＋ 風吹植披）
- `data/xiaobaiyue_master.json`：100 座小百岳完整主資料
- `data/peaks.json` / `trails.json` / `peak_seasons.json`：正規化關聯資料集
- `scripts/update_weather.py` & `.github/workflows/update_weather.yml`：自動抓取 Open-Meteo 預報並產出 `data/live_weather.json`（含週末推薦 Top 10）
- `scripts/generate_audio_guide.py` & `audio/`：離線生成 100 座《山的故事》MP3 導覽音檔

## 上線部署 3 步驟
1. 將本資料夾所有檔案（包含隱藏的 `.github/`）推上新的 GitHub Repository。
2. 至 GitHub Repo 的 **Actions** 啟用 `Update Xiaobaiyue Live Weather`（可先手動 Run 一次產出 `data/live_weather.json`）。
3. 登入 **Cloudflare Pages** 連結該 Repo（Framework preset 選 `None`，Build output directory 留空 `/`），數秒內即可完成全球 CDN 上線！
