# 🤖 Telegram Channel Welcome Bot

## ✅ Setup Guide (Sirf 3 Steps!)

### Step 1 — config.py Edit Karo
```python
BOT_TOKEN = "apna_bot_token_yahan"   # BotFather se lena
ADMIN_IDS = [123456789, 987654321]    # Apne 2 admin Telegram IDs
CHANNEL_ID = -1001234567890           # Channel ka ID (-100 se shuru hoga)
```

### Step 2 — Install Karo
```bash
pip install -r requirements.txt
```

### Step 3 — Run Karo
```bash
python main.py
```

---

## 🎉 Welcome Message Setup (Admin Panel Se)

Bot start karne ke baad `/admin` command bhejo, phir:

1. **🎉 Welcome Msg Setup** pe click karo
2. Wahan ye sab set kar sakte ho:

| Option | Kya Karta Hai |
|--------|---------------|
| 💬 Text Msg | Pehla plain text welcome message |
| 🎬 Video | Video file + uske saath buttons |
| 📱 APK | APK/Document file + uske saath buttons |
| 🎤 Voice | Voice message |
| 🔘 Global Buttons | Sab messages ke saath aane wale buttons |

### Button System:
- **Video Buttons** — Sirf video ke saath aayenge
- **APK Buttons** — Sirf APK ke saath aayenge
- **Global Buttons** — Jis media ke specific buttons nahi, unke saath aayenge
- Buttons mein **color** aur **row** set kar sakte ho (same row = side by side)

### Message Variables:
- `{name}` → User ka first name
- `{bot}` → Bot ka naam

---

## 📊 Admin Panel Features

| Feature | Description |
|---------|-------------|
| 📊 Stats | Total users, media status, button count |
| 👥 Pending | Pending join requests dekhna + Accept/Reject All |
| ✅ Auto Accept | ON/OFF toggle — Auto approve join requests |
| 📢 Broadcast | Sab users ko koi bhi message bhejo |
| 🎉 Welcome Msg Setup | Welcome content manage karo |
| 🤖 Bot Name | Bot ka display naam change karo |

---

## 🔧 Channel Setup

1. Bot ko channel ka **Admin** banao
2. Bot ko **"Approve new members"** permission do
3. Channel ID pane ke liye: `@userinfobot` se check karo ya channel link se

---

## 📝 Notes

- Sirf `config.py` edit karo — baaki sab Admin Panel se hoga
- `bot_data.db` file automatically ban jayegi (SQLite database)
- `/skip` — Caption upload karte waqt skip karne ke liye
