# W11 作業：股票 LINE Bot

> **繳交方式**：將你的 GitHub repo 網址貼到作業繳交區
> **作業性質**：個人作業

---

## 作業目標

利用上週設計的 Skill，開發一個股票相關的 LINE Bot。
重點不是功能多寡，而是你設計的 **Skill 品質**——Skill 寫得越具體，AI 產出的程式碼就越接近可以直接執行。

---

## 功能要求（擇一實作）

本專案實作了以下功能：
| 功能 | 說明 |
| --- | --- |
| 追蹤清單 | 儲存使用者的自選股清單到 SQLite (支援 `+代號` 與 `-代號`) |
| 查詢即時價格 | 整合 `yfinance` 取得股價與漲跌幅資訊 (背景多執行緒處理避免 Webhook 逾時) |

### 執行成果

![執行成果](screenshots/result.png)

---

## 繳交項目

你的 GitHub repo 需要包含：

| 項目 | 說明 |
| --- | --- |
| `app.py` | LINE Webhook + yfinance + SQLite 後端 |
| `requirements.txt` | 所有套件 |
| `.env.example` | 環境變數範本（不含真實 token） |
| `.agents/skills/` | 包含 `/linebot-dev` (原題要求之 `/linebot-implement`) 等 Skill |
| `README.md` | 本檔案（含心得報告） |
| `screenshots/chat.png` | LINE Bot 對話截圖（至少一輪完整對話） *(請自行建立資料夾與補上截圖)* |
| `screenshots/result.png` | 執行成果截圖 *(請自行補上截圖)* |

### Skill 要求

`.agents/skills/` 已包含：
- `/linebot-dev`：指導 AI 撰寫 LINE Bot 程式碼，包含 v3 SDK 使用規範、標準寫法與常見地雷（必要）
- `/prd`：建立產品需求文件 (PRD)
- `/architecture`：架構設計，產出系統架構文件
- `/commit`：提交推送，執行 Git 狀態分析與 Commit、Push
- `/test`、`/models` 等輔助 Skill

---

## 專案結構

```text
your-repo/
├── .agents/
│   └── skills/
│       ├── prd/SKILL.md
│       ├── architecture/SKILL.md
│       ├── linebot-dev/SKILL.md
│       ├── commit/SKILL.md
│       ├── implement/SKILL.md
│       ├── models/SKILL.md
│       └── test/SKILL.md
├── docs/
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── MODELS.md
│   └── TEST_PLAN.md
├── screenshots/
│   ├── chat.png   (待補充)
│   └── result.png (待補充)
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

> `.env` 和 `stock_bot.db` 不會被 commit（已加入 `.gitignore`）

---

## 啟動方式

```bash
# 1. 建立虛擬環境 (選擇性)
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. 安裝套件
pip install -r requirements.txt

# 3. 設定環境變數
cp .env.example .env
# 編輯 .env，填入 LINE_CHANNEL_SECRET 與 LINE_CHANNEL_ACCESS_TOKEN

# 4. 啟動 FastAPI
python app.py
# 或使用 uvicorn app:app --port 8000

# 5. 另開終端機啟動 ngrok
ngrok http 8000
# 複製 https 網址，填入 LINE Developers Console 的 Webhook URL（加上 /callback）
# 點「Verify」確認連線正常後，即可開始測試
```

---

## 心得報告

**姓名**：楊姍頤
**學號**：D1185397

**Q1. 你在 `/linebot-implement` (本專案為 `/linebot-dev`) Skill 的「注意事項」寫了哪些規則？為什麼這樣寫？**

> 1. **Webhook 必須捕捉例外並回傳 200 OK**：避免 LINE Server 因為 timeout 或 500 錯誤而不斷發起重試攻擊。
> 2. **Reply Token 單次使用限制**：預防重覆傳送訊息產生 token invalid 的 crash。
> 3. **耗時任務分離**：因為調用 `yfinance` 有延遲，必須丟入獨立 Thread 進行非同步背景處理，否則 Webhook 會超時。

---

**Q2. 你的 Skill 第一次執行後，AI 產出的程式直接能跑嗎？需要修改哪些地方？修改後有沒有更新 Skill？**

> 第一次執行後**無法直接執行**，主要卡在本地相依套件缺少 `fastapi` 以及 `.env` 的 Token 漏填。
> 此外，舊版的 `yfinance` (v0.2.37) 爆發了 `currentTradingPeriod` 的解析錯誤。我隨即升級了 `yfinance` 版本，並在程式碼中主動以 `ticker.history(period="5d")` 避開易損毀的屬性。修改完畢後，已更新至 `.agents/skills/linebot-dev/SKILL.md`。

---

**Q3. 你遇到什麼問題是 AI 沒辦法自己解決、需要你介入處理的？**

> 1. **LINE 權限設定**：AI 沒辦法替我點擊 LINE Developers Console 取得 `Channel Secret` 與 `Access Token`，需要我手動設定。
> 2. **外部 API 改版**：Yahoo Finance 的底層回傳 JSON 異動，AI 仰賴靜態知識無法自行預知，需要透過我發現報錯後介入升級環境。

---

**Q4. 如果你要把這個 LINE Bot 讓朋友使用，你還需要做什麼？**

> 1. 將應用程式從本機 `ngrok` 的臨時代理環境遷移，部署到永續的雲端服務平台 (如 Render, Heroku)。
> 2. 把內嵌的 SQLite 更換成可靠的正式資料庫 (如 PostgreSQL)。
> 3. 優化股票錯誤代碼提示，並提供 LINE 圖文選單 (Rich Menu) 以達最佳使用者體驗。

