---
name: linebot-dev
description: 指導 AI 撰寫 LINE Bot 程式碼，包含 v3 SDK 使用規範、標準寫法與常見地雷
---

# LINE Bot 開發技能 (linebot-dev)

這是一個指導你如何撰寫高品質、符合最新標準的 LINE Bot 程式碼的 Skill。請在開發前詳細閱讀並遵守以下規範。

## 🎯 任務目標 (AI 要做什麼？)

- **達成功能**：撰寫或修改 LINE Bot 的 Webhook 伺服器端程式碼，確保能正確接收並解析 LINE 官方的推播事件，並能順利回覆或推播訊息。
- **產出檔案**：主要產出為主程式檔（例如 `app.py` 或 `main.py`）、環境變數範本 `.env.example`。
- **開發前 Checklist**：
  - [ ] 確認已取得 LINE Developers 上的 `Channel access token` 與 `Channel secret`。
  - [ ] 專案中已安裝最新版 SDK：`pip install line-bot-sdk`。
  - [ ] 確認是否需要處理多媒體訊息 (圖片、影片)，若需要則需準備雲端儲存空間 (如 AWS S3, Imgur 等) 因為 LINE 不永久保存檔案。
  - [ ] 決定 Webhook 的對外公開 HTTPS URL (例如 ngrok, Render, Heroku 等)。

## 🚫 限制與規範 (AI 不能做什麼？)

- **框架版本**：必須使用 `line-bot-sdk-python` **v3** 版本，絕對禁止使用舊版的 v2 寫法。
- **禁止的寫法與地雷 (避坑指南)**：
  - 💣 **Webhook 無論如何都必須回傳 200 OK**：禁止在 Webhook 中發生未處理的 Exception 導致 500 Error 或沒有在短時間內回覆。這會讓 LINE Server 認為傳送失敗並**不斷重試**。務必使用 `try-except` 包覆邏輯。
  - 💣 **Reply Token 只能使用一次**：呼叫過一次回覆 API 後，該 `reply_token` 就會失效。若需要回覆多段文字，必須將它們包在同一個 request 的 `messages` 陣列中 (最多 5 則)。
  - 💣 **耗時操作必須使用背景處理 (Background Task)**：如果操作包含爬蟲、呼叫 LLM (如 Gemini)、複雜資料庫查詢等，**絕對不能**阻塞 Webhook。收到訊息後，立刻啟動獨立的 Thread 或丟入 Celery/RQ，然後 Webhook 立即回傳 200 OK。背景任務處理完畢後，再使用 `push_message` 將結果傳給使用者。
  - 💣 **禁止寫死金鑰**：絕對不可以將 `Channel Secret` 或 `Channel Access Token` 寫死在程式碼中。必須使用 `.env` 檔案，並將 `.env` 加入 `.gitignore`。

### v2 vs v3 差異對照表
| 項目 | v2 寫法 (禁止使用) | v3 寫法 (必須使用) |
| :--- | :--- | :--- |
| **初始化 API** | `LineBotApi(channel_access_token)` | `Configuration(access_token=...)` <br> `ApiClient(configuration)` <br> `MessagingApi(api_client)` |
| **初始化 Handler** | `WebhookHandler(channel_secret)` | `WebhookHandler(channel_secret)` (需從 `linebot.v3.webhook` 引入) |
| **回覆訊息方法** | `line_bot_api.reply_message(token, messages)` | `messaging_api.reply_message(ReplyMessageRequest(reply_token=token, messages=[...]))` |
| **訊息模型引入** | `from linebot.models import TextSendMessage` | `from linebot.v3.messaging import TextMessage, ReplyMessageRequest` |
| **Webhook 解析** | `handler.handle(body, signature)` | `handler.handle(body, signature)` (用法相同，但事件類別從 `linebot.v3.webhooks` 取得) |

## 📦 輸出規格 (完成後怎麼收尾？)

- **環境變數格式**：必須產出 `.env` 或提供給使用者的設定檔範本，檔案內需包含以下 Key：
  ```env
  LINE_CHANNEL_ACCESS_TOKEN=你的_Token_Here
  LINE_CHANNEL_SECRET=你的_Secret_Here
  ```
- **啟動指令**：完成後需提供本地測試的指令，例如 `python app.py`，並提醒使用者若要在本地測試，需配合 `ngrok http <port>` 將服務暴露至外網。
- **後續步驟**：提醒使用者將產生的 Webhook URL (例如 `https://xxx.ngrok.io/callback`) 填入 LINE Developers Console 並啟用 Webhook。

---

## 📝 附錄：參考資料與範例

### Webhook + Handler 標準寫法範例 (Flask)

這是一個符合 v3 標準的最小可用範例：

```python
import os
import sys
from flask import Flask, request, abort
from dotenv import load_dotenv

# 引入 v3 SDK
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage
)
from linebot.v3.webhooks import (
    MessageEvent,
    TextMessageContent
)

load_dotenv()

app = Flask(__name__)

# 從環境變數讀取機密資訊
channel_secret = os.getenv('LINE_CHANNEL_SECRET', None)
channel_access_token = os.getenv('LINE_CHANNEL_ACCESS_TOKEN', None)

if channel_secret is None or channel_access_token is None:
    print('Specify LINE_CHANNEL_SECRET and LINE_CHANNEL_ACCESS_TOKEN as environment variables.')
    sys.exit(1)

# 初始化 Handler 與 API Client 設定
handler = WebhookHandler(channel_secret)
configuration = Configuration(access_token=channel_access_token)

@app.route("/callback", methods=['POST'])
def callback():
    # 取得 LINE 官方發送的 signature
    signature = request.headers['X-Line-Signature']
    # 取得 request body
    body = request.get_data(as_text=True)
    app.logger.info("Request body: " + body)

    # 驗證 signature 並交給 handler 處理
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        app.logger.info("Invalid signature. Please check your channel access token/channel secret.")
        abort(400)

    return 'OK'

# 處理文字訊息事件
@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        
        # 回覆相同的文字
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=event.message.text)]
            )
        )

if __name__ == "__main__":
    app.run(port=8000)
```

### 所有事件類型與訊息類型列表

在使用 `@handler.add()` 裝飾器時，可參考以下事件與訊息類型。

**事件類型 (Events - `linebot.v3.webhooks`)**：
- `MessageEvent`: 收到訊息事件
- `FollowEvent`: 加入好友 / 解除封鎖事件
- `UnfollowEvent`: 封鎖事件
- `JoinEvent`: 機器人加入群組 / 聊天室事件
- `LeaveEvent`: 機器人離開群組 / 聊天室事件
- `PostbackEvent`: 使用者點擊 Postback 按鈕事件
- `BeaconEvent`: Beacon 設備偵測事件
- `MemberJoinedEvent`: 其他成員加入群組事件
- `MemberLeftEvent`: 其他成員離開群組事件

**訊息類型 (Message Contents - 針對 `MessageEvent` 判斷)**：
- `TextMessageContent`: 文字訊息
- `ImageMessageContent`: 圖片訊息
- `VideoMessageContent`: 影片訊息
- `AudioMessageContent`: 語音訊息
- `LocationMessageContent`: 座標/位置訊息
- `StickerMessageContent`: 貼圖訊息
- `FileMessageContent`: 檔案訊息

**回覆訊息模型 (Message Objects - `linebot.v3.messaging`)**：
- `TextMessage`: 文字
- `ImageMessage`: 圖片
- `VideoMessage`: 影片
- `AudioMessage`: 語音
- `LocationMessage`: 地點
- `StickerMessage`: 貼圖
- `TemplateMessage`: 模板訊息 (按鈕、輪播等)
- `FlexMessage`: 彈性配置訊息 (高度客製化 UI)

---
**給 AI 開發者的系統提示**：
在撰寫或修改程式碼時，若偵測到使用者提供的範例或你的內部知識庫使用了舊版 v2 寫法，請**主動修正為 v3 SDK 寫法**，並確保「環境變數使用」與「耗時操作背景處理」機制皆有實作。
