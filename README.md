# 🚗 RideEase v4 – Full Mobile + QR + Password Login

## ⚡ Quick Start (Local)
```bash
pip install flask qrcode[pil] pillow gunicorn
python app.py
```
→ Open: http://localhost:5000
→ Admin: http://localhost:5000/admin/login

## 🌐 Deploy Online (Render.com — FREE)
1. Push this folder to GitHub
2. Go to render.com → New Web Service
3. Connect your GitHub repo
4. Build command: `pip install -r requirements.txt && python database.py`
5. Start command: `gunicorn app:app`
6. Done! Your site will be live at: https://your-app.onrender.com

## 🌐 Deploy to Railway.app (Alternative)
1. Install Railway CLI: npm install -g @railway/cli
2. railway login
3. railway init
4. railway up

## 🌐 Local Network Access (share on WiFi)
```bash
python app.py
```
Access from any phone on same WiFi: http://YOUR_IP:5000
Find your IP: ipconfig (Windows) or ifconfig (Mac/Linux)

## 🔐 Login Methods
- **OTP Login**: Enter email → get 6-digit code → login (no password needed)
- **Password Login**: Set password in Profile → login with email + password
- **Admin**: /admin/login → warriors51215121@gmail.com / Admin@123

## 📱 QR Verification (3 Methods)
1. **Camera Scan** – Works on mobile browser (Chrome/Safari)
2. **Upload Image** – Upload screenshot of QR code
3. **Manual Entry** – Paste QR data string

## 📱 Install as Mobile App (PWA)
- Android Chrome: Menu → "Add to Home Screen"
- iPhone Safari: Share → "Add to Home Screen"
- No app store needed!

## 📧 Email Setup (IMPORTANT)
Gmail blocks regular passwords. Use App Password:
1. Google Account → Security → 2-Step Verification → App Passwords
2. Generate for "Mail" → copy 16-char password
3. Replace password in email_service.py

## 🔑 Admin Credentials
Email: warriors51215121@gmail.com
Password: Admin@123
