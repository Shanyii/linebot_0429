import os
import sys
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv

import yfinance as yf
from sqlalchemy import create_engine, Column, Integer, String, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker

# 引入 v3 SDK
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    PushMessageRequest,
    TextMessage
)
from linebot.v3.webhooks import (
    MessageEvent,
    TextMessageContent
)

load_dotenv()

# --- Database Setup ---
DATABASE_URL = "sqlite:///./stock_bot.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class UserStock(Base):
    __tablename__ = "user_stocks"
    id = Column(Integer, primary_key=True, index=True)
    line_user_id = Column(String, index=True)
    stock_symbol = Column(String, index=True)
    __table_args__ = (UniqueConstraint('line_user_id', 'stock_symbol', name='_user_stock_uc'),)

Base.metadata.create_all(bind=engine)
# ----------------------

# --- LINE Bot Setup ---
channel_secret = os.getenv('LINE_CHANNEL_SECRET', None)
channel_access_token = os.getenv('LINE_CHANNEL_ACCESS_TOKEN', None)

if channel_secret is None or channel_access_token is None:
    print('Specify LINE_CHANNEL_SECRET and LINE_CHANNEL_ACCESS_TOKEN as environment variables.')
    sys.exit(1)

handler = WebhookHandler(channel_secret)
configuration = Configuration(access_token=channel_access_token)

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield

app = FastAPI(lifespan=lifespan)

# --- Background Tasks Logic ---
def fetch_stock_price(symbol: str) -> str:
    """透過 yfinance 取得股價"""
    try:
        # 如果是台灣數字代號，補上 .TW
        query_symbol = symbol + ".TW" if symbol.isdigit() else symbol
        ticker = yf.Ticker(query_symbol)
        data = ticker.fast_info
        
        last_price = data.get('lastPrice')
        prev_close = data.get('previousClose')
        
        if last_price is None or prev_close is None:
            # 嘗試使用 history
            hist = ticker.history(period="1d")
            if hist.empty:
                return f"找不到 {symbol} 的股價資訊，請確認代號是否正確。"
            last_price = hist['Close'].iloc[-1]
            prev_close = ticker.info.get('previousClose', last_price)
        
        change = last_price - prev_close
        change_pct = (change / prev_close) * 100
        sign = "+" if change > 0 else ""
        
        return f"【{symbol}】\n最新價: {last_price:.2f}\n漲跌: {sign}{change:.2f} ({sign}{change_pct:.2f}%)"
    except Exception as e:
        return f"查詢 {symbol} 失敗: {str(e)}"

def process_stock_query_background(user_id: str, symbol: str):
    """背景執行：查詢單一股票並 Push 回覆"""
    result_text = fetch_stock_price(symbol)
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.push_message_with_http_info(
            PushMessageRequest(
                to=user_id,
                messages=[TextMessage(text=result_text)]
            )
        )

def process_my_stocks_background(user_id: str):
    """背景執行：查詢使用者的自選股並 Push 回覆"""
    db = SessionLocal()
    try:
        stocks = db.query(UserStock).filter(UserStock.line_user_id == user_id).all()
        if not stocks:
            result_text = "您的自選股清單目前為空。\n您可以輸入 `+股票代號` 來加入追蹤。"
        else:
            results = []
            for s in stocks:
                results.append(fetch_stock_price(s.stock_symbol))
            result_text = "\n---\n".join(results)
    finally:
        db.close()

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.push_message_with_http_info(
            PushMessageRequest(
                to=user_id,
                messages=[TextMessage(text=result_text)]
            )
        )

# --- FastAPI Routes ---
@app.post("/callback")
async def callback(request: Request, background_tasks: BackgroundTasks):
    signature = request.headers.get('X-Line-Signature', '')
    body = await request.body()
    body_str = body.decode('utf-8')

    try:
        # FastAPI 中 handler 還是會阻塞，如果處理太久會導致 LINE timeout
        # 所以在 handler 中我們會將耗時工作交給 BackgroundTasks
        handler.handle(body_str, signature)
    except InvalidSignatureError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    except Exception as e:
        print(f"Error handling webhook: {e}")
        # 無論如何回傳 200，避免 LINE 重試
        return PlainTextResponse("OK")

    return PlainTextResponse("OK")

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_id = event.source.user_id
    text = event.message.text.strip()
    reply_token = event.reply_token

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        db = SessionLocal()

        try:
            if text.startswith("+"):
                # 加入自選股
                symbol = text[1:].strip().upper()
                if not symbol:
                    reply_text = "請輸入正確格式，例如: +2330"
                else:
                    existing = db.query(UserStock).filter_by(line_user_id=user_id, stock_symbol=symbol).first()
                    if existing:
                        reply_text = f"{symbol} 已經在您的自選股清單中了。"
                    else:
                        new_stock = UserStock(line_user_id=user_id, stock_symbol=symbol)
                        db.add(new_stock)
                        db.commit()
                        reply_text = f"已成功將 {symbol} 加入自選股清單。"
                
                line_bot_api.reply_message_with_http_info(
                    ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=reply_text)])
                )

            elif text.startswith("-"):
                # 移除自選股
                symbol = text[1:].strip().upper()
                if not symbol:
                    reply_text = "請輸入正確格式，例如: -2330"
                else:
                    existing = db.query(UserStock).filter_by(line_user_id=user_id, stock_symbol=symbol).first()
                    if existing:
                        db.delete(existing)
                        db.commit()
                        reply_text = f"已將 {symbol} 從自選股清單中移除。"
                    else:
                        reply_text = f"您的清單中沒有 {symbol}。"

                line_bot_api.reply_message_with_http_info(
                    ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=reply_text)])
                )

            elif text == "我的自選股":
                # 查詢自選股 (耗時操作，交給獨立執行緒，Webhook 先回覆一段文字並 return 200)
                reply_text = "正在為您查詢自選股清單最新報價，請稍候..."
                line_bot_api.reply_message_with_http_info(
                    ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=reply_text)])
                )
                threading.Thread(target=process_my_stocks_background, args=(user_id,)).start()

            else:
                # 假設輸入的是單一股票代號，查詢股價 (耗時操作，交給獨立執行緒)
                symbol = text.upper()
                reply_text = f"正在查詢 {symbol} 的最新報價，請稍候..."
                line_bot_api.reply_message_with_http_info(
                    ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=reply_text)])
                )
                threading.Thread(target=process_stock_query_background, args=(user_id, symbol)).start()

        finally:
            db.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
