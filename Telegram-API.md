This markdown guide outlines the technical setup and workflow for your preschool's photo-sharing system.

---

# 📸 Preschool Photo Sharing System: Telegram Bot API

This guide explains how to build a system that allows parents to register with a school bot so you can send them daily activity photos using the **Telegram Bot API**.

## 1. Prerequisites
* **Python 3.10+** installed on your computer.
* A **Telegram Account**.
* **Library:** We will use `python-telegram-bot`, the most stable wrapper for the API.
    ```bash
    pip install python-telegram-bot
    ```

---

## 2. Step 1: Create Your Bot
1.  Message **@BotFather** on Telegram.
2.  Send `/newbot`.
3.  Choose a name (e.g., `LittleExplorersBot`) and a username.
4.  **Save the API Token** provided. You will need this for your code.

---

## 3. Step 2: The "Opt-In" Registration Flow
Because Telegram prevents bots from messaging random phone numbers, parents must "register" once. This links their **Telegram Chat ID** to their **Phone Number** in your records.

### The Logic:
1.  Parent opens the bot link.
2.  Bot sends a "Welcome" message with a **"Share Contact"** button.
3.  Parent clicks the button.
4.  Bot receives the phone number and the unique `chat_id`.
5.  You save this pair (Phone + Chat ID) into a simple file or database.

---

## 4. Step 3: Implementation Code

### Part A: The Registration Bot (`register.py`)
Run this script once and ask parents to interact with the bot.

```python
from telegram import Update, KeyboardButton, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

TOKEN = 'YOUR_BOT_TOKEN_HERE'

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Create a button to request the phone number
    contact_button = KeyboardButton(text="Register with Phone Number", request_contact=True)
    reply_markup = ReplyKeyboardMarkup([[contact_button]], one_time_keyboard=True)
    
    await update.message.reply_text(
        "Welcome to Preschool Updates! Please click the button below to register.",
        reply_markup=reply_markup
    )

async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    phone = contact.phone_number
    chat_id = update.message.chat_id
    
    # In a real app, save this to a database or CSV
    print(f"SAVED: Phone {phone} is linked to Chat ID {chat_id}")
    
    await update.message.reply_text("✅ Registration complete! You will now receive daily photos.")

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.CONTACT, handle_contact))
    app.run_polling()
```

### Part B: The Photo Sender (`send_photos.py`)
Use this script daily to blast photos to the registered parents.

```python
import asyncio
from telegram import Bot

TOKEN = 'YOUR_BOT_TOKEN_HERE'
# Example: List of registered Chat IDs from your database
PARENTS = [12345678, 87654321] 

async def send_daily_update():
    bot = Bot(token=TOKEN)
    photo_path = 'today_activity.jpg'
    caption_text = "🌟 Today's Highlight: Painting and Storytime! 🎨📚"

    for chat_id in PARENTS:
        try:
            await bot.send_photo(
                chat_id=chat_id,
                photo=open(photo_path, 'rb'),
                caption=caption_text
            )
            print(f"Sent to {chat_id}")
        except Exception as e:
            print(f"Failed to send to {chat_id}: {e}")

if __name__ == "__main__":
    asyncio.run(send_daily_update())
```

---

## 5. Summary of the Daily Workflow
1.  **Capture:** Take photos during the preschool day.
2.  **Organize:** Save the best photo as `today_activity.jpg` in your project folder.
3.  **Run:** Execute the `send_photos.py` script.
4.  **Done:** All registered parents receive the photo instantly.

---

## 6. Privacy Best Practices
* **Explicit Consent:** Ensure your school enrollment forms include a "Telegram Photo Sharing" opt-in.
* **Security:** Never share your **API Token**. If leaked, anyone can control your bot.
* **Private Groups:** If you prefer parents to interact with each other, you can use the bot to invite them to a **Private Telegram Group** instead of 1-on-1 messages.