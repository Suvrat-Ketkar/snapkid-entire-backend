# Telegram Webhook Setup Scripts

Three automation levels to set up ngrok + Telegram webhook registration.

## Quick Start

### 🚀 **Option 1: All-in-One (Recommended!)**

**Start backend + Telegram webhook together in one command:**

```powershell
cd c:\Suvrat\Internship\X44\snapkid-backend
powershell -ExecutionPolicy Bypass .\scripts\start-dev-with-telegram.ps1
```

This does **everything automatically**:
1. Starts FastAPI backend at `http://127.0.0.1:8000`
2. Waits 5 seconds for backend to initialize
3. Starts ngrok on port 8000 (if not running)
4. Extracts the public HTTPS URL
5. Registers the webhook with Telegram
6. Keeps everything running
7. **Press Ctrl+C to stop everything gracefully** (stops backend + ngrok + unregisters webhook)

**Best for:** Local development — one terminal, no manual steps, zero manual cleanup.

**Status output:**
```
[2/4] Starting FastAPI backend...
      [OK] Backend started
[3/4] Waiting 5 seconds for backend to initialize...
      [5] [4] [3] [2] [1]
[4/4] Starting Telegram webhook setup...
      [OK] Telegram webhook script started

Services running:
  • Backend:          http://127.0.0.1:8000
  • Telegram Webhook: https://[ngrok-url]/api/v1/telegram/webhook
  • Telegram Bot:     https://t.me/SnapKid_bot
```

---

### **Option 2: Webhook-Only Setup (ngrok not running)**

```powershell
powershell -ExecutionPolicy Bypass .\scripts\setup-telegram-webhook.ps1
```

Use this if you want the **backend started separately**. This script:
1. Checks if ngrok is installed
2. Starts ngrok on port 8000 (if not running)
3. Extracts the public HTTPS URL automatically
4. Registers the webhook with Telegram
5. Keeps running and listening for messages
6. Cleans up on exit (stops ngrok, unregisters webhook)

Press **Enter** to stop when done.

**Best for:** Debugging backend separately, or skipping backend startup.

---

### **Option 3: Quick Register (ngrok already running)**

```powershell
powershell -ExecutionPolicy Bypass .\scripts\register-telegram-webhook.ps1
```

Use this when:
- ngrok is already running in another terminal
- The URL changed and needs re-registration
- You just need to re-register the webhook

**Best for:** Quick URL updates without restarting everything.

---

## Prerequisites

1. **uv package manager** (for Option 1):
   - Test: `uv --version`
   - Install: https://docs.astral.sh/uv/getting-started/

2. **ngrok installed**: https://ngrok.com/download
   - Test: `ngrok --version`
   - Windows: `winget install ngrok`
   
3. **Bot token in .env**:
   ```
   TELEGRAM_HTTP_API=8706812360:AAEJhNCN3W-DVt2v1w45nDVyfWN4D_Ae-Sg
   ```

---

## Script Details

### **start-dev-with-telegram.ps1** (All-in-One)

Orchestrates the complete dev environment:
- Starts FastAPI backend using `uv run uvicorn`
- Waits 5 seconds for initialization
- Starts ngrok + webhook setup script
- Monitors both processes
- **Ctrl+C stops everything and cleans up gracefully**

Parameters (optional):
```powershell
.\scripts\start-dev-with-telegram.ps1 -Host 127.0.0.1 -Port 8000 -WaitSeconds 5
```

### **setup-telegram-webhook.ps1** (Webhook-Only)

Starts ngrok and registers webhook (backend must be running separately):
- Checks if ngrok is installed
- Starts ngrok on port 8000 (if not running)
- Extracts the public HTTPS URL automatically
- Registers the webhook with Telegram
- Keeps running and listening for messages
- Cleans up on exit (stops ngrok, unregisters webhook)

### **register-telegram-webhook.ps1** (Quick Register)

Re-registers webhook when URL changes (ngrok must already be running):
- Queries ngrok's local API
- Extracts the current HTTPS URL
- Registers with Telegram
- Exits immediately

---

## How It Works

1. **Script starts ngrok** → creates public HTTPS tunnel to localhost:8000
2. **Script extracts URL** from ngrok's local API (http://127.0.0.1:4040)
3. **Script registers webhook** → tells Telegram where to send updates
4. **Parent opens bot** → shares phone → backend saves `telegram_chat_id`
5. **Admin publishes photo** → backend sends it to parent's Telegram
6. **Parent receives photo** instantly on Telegram!

---

## Testing

**With Option 1 (All-in-One):**
```powershell
cd c:\Suvrat\Internship\X44\snapkid-backend
powershell -ExecutionPolicy Bypass .\scripts\start-dev-with-telegram.ps1
```
Then skip to step 2 below.

**With Option 2 or 3 (separately):**

1. Start your backend:
   ```powershell
   cd c:\Suvrat\Internship\X44\snapkid-backend
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

2. On your phone, open bot: **https://t.me/SnapKid_bot**

3. Send `/start`

4. Tap **"Share my phone number"** button

5. You'll get: `[OK] You're registered!` ✓

6. Publish a photo in the admin panel

7. **Photo arrives on Telegram instantly!**

---

## Troubleshooting

### "No HTTPS tunnel found"
```
[ERROR] No HTTPS tunnel found. Is ngrok running?
```
**Fix (Option 2/3):** Open another terminal and run:
```powershell
ngrok http 8000
```
**Fix (Option 1):** The script should have started it automatically. Check if ngrok is installed:
```powershell
ngrok --version
```

### Port 8000 already in use
```
[ERROR] ... Address already in use
```
**Fix:** Kill the existing process or use a different port:
```powershell
netstat -ano | findstr :8000
taskkill /PID <PID> /F
```

### "Could not unregister webhook"
This only happens on cleanup and usually doesn't matter. Telegram will timeout the webhook anyway after 24 hours.

### Webhook expires after ngrok restarts
Free ngrok gets a new URL on restart. Just re-run Option 2 or 3 to re-register the new URL.

---

## For Production

Instead of ngrok, deploy to a real server:
- **AWS Lambda** with API Gateway
- **Heroku** / **Railway** / **Render**
- **DigitalOcean** App Platform
- **Your own VPS** with nginx

Use your domain instead of ngrok URL:
```
https://yourdomain.com/api/v1/telegram/webhook
```

Webhook stays valid permanently — no restarts needed!

---

## Files

- `start-dev-with-telegram.ps1` — All-in-one: starts backend + ngrok + webhook registration (NEW!)
- `setup-telegram-webhook.ps1` — Full automation (start ngrok + register webhook)
- `register-telegram-webhook.ps1` — Quick register only (ngrok must be running)
- `README-TELEGRAM.md` — This file

