# 系統架構設計文件 (Architecture)

## 1. 系統概述
股票 LINE Bot 是一個讓使用者能夠快速查詢即時股價、並維護個人專屬自選股清單的輕量級應用。
系統採用 Webhook 機制，當使用者在 LINE 官方帳號發送訊息時，LINE Server 會發送 POST Request 至我們的伺服器，伺服器解析後進行相應的商業邏輯處理 (包含股價查詢與資料庫讀寫)，最後再透過 LINE API 回覆訊息給使用者。

## 2. 技術選型 (Tech Stack)
* **前端介面**：LINE App (由 LINE 官方處理 UI 渲染，本專案只需專注於收發訊息)。
* **後端框架**：`FastAPI` (高效能，原生支援非同步處理，適合需要並行處理多個 Webhook 請求的場景)。
* **LINE SDK**：`line-bot-sdk-python` v3 版本 (符合最新官方標準)。
* **資料庫**：`SQLite` + `SQLAlchemy` ORM (輕量、易部署，適合存放簡單的使用者 ID 與自選股對應關係)。
* **第三方 API**：`yfinance` (用於取得 Yahoo Finance 的公開股票資訊，無需申請 Key)。
* **背景處理**：FastAPI 原生 `BackgroundTasks` 或 Python `threading` (用來處理需要超過 2-3 秒的網路爬蟲動作，避免 LINE Webhook Timeout)。

## 3. 模組與專案結構
由於這是一個輕量化的專案，所有核心邏輯將集中於 `app.py` 中。未來若功能擴增，可再依領域進行重構。

```
ai_app-main/
├── app.py                # 包含 Webhook 路由、LINE Handler、以及股價處理邏輯。
├── requirements.txt      # 記錄套件相依性 (fastapi, uvicorn, line-bot-sdk, yfinance, sqlalchemy 等)
├── .env                  # 存放 LINE_CHANNEL_SECRET 與 LINE_CHANNEL_ACCESS_TOKEN (不加入版控)
├── .env.example          # 提供給開發者的環境變數範本
├── stock_bot.db          # 系統自動生成的 SQLite 資料庫檔案 (不加入版控)
└── docs/
    ├── PRD.md            # 產品需求文件
    └── ARCHITECTURE.md   # 本架構設計文件
```

### 核心運作流程
1. **Webhook 接收**：`/callback` 路由接收來自 LINE 的 POST 請求，驗證 Signature。
2. **事件分派**：`WebhookHandler` 根據事件類型 (MessageEvent) 與訊息類型 (TextMessage) 將資料派送給對應的函數。
3. **指令解析**：
   - 若為 `2330`：啟動背景任務呼叫 `yfinance` 獲取即時價格，Webhook 立即回傳 HTTP 200 OK。
   - 若為 `+2330`：透過 SQLAlchemy 將資料寫入 SQLite，並立即回覆加入成功。
   - 若為 `-2330`：透過 SQLAlchemy 從 SQLite 移除資料，並立即回覆移除成功。
   - 若為 `我的自選股`：啟動背景任務查詢資料庫中該用戶的清單，再依序呼叫 `yfinance`，Webhook 立即回傳 HTTP 200 OK。
4. **訊息回傳**：若是背景任務，完成後使用 `MessagingApi.push_message()` 或 `reply_message` (若能在秒內完成) 傳送結果給使用者。

## 4. API 與資料庫設計

### 資料庫 Schema (`UserStock` table)
| 欄位名稱 | 型別 | 說明 |
| :--- | :--- | :--- |
| `id` | Integer | Primary Key |
| `line_user_id` | String | 使用者的 LINE UID |
| `stock_symbol` | String | 股票代號 (例如 2330.TW 或 AAPL) |

*(Primary Key 設計：`id` 為主鍵，但確保 `(line_user_id, stock_symbol)` 為 Unique Constraint，避免重複加入)*
