import smtplib
import ssl
import io
import base64
try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False
    print("WARNING: qrcode not installed. Run: pip install qrcode[pil] pillow")
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from datetime import datetime

EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USER = 'warriors51215121@gmail.com'
# NOTE: Use Gmail App Password (not regular password)
# Go to Google Account → Security → 2-Step Verification → App passwords
# Generate app password for "Mail" → use that here
EMAIL_PASSWORD = 'Sujan@123'

BRAND_COLOR = '#6C63FF'
BRAND_NAME = 'RideEase Rentals'


def send_email(to_email, subject, html_body, images=None):
    """Send HTML email with optional embedded images."""
    try:
        msg = MIMEMultipart('related')
        msg['Subject'] = subject
        msg['From'] = f"{BRAND_NAME} <{EMAIL_USER}>"
        msg['To'] = to_email

        alt = MIMEMultipart('alternative')
        msg.attach(alt)
        alt.attach(MIMEText(html_body, 'html'))

        if images:
            for cid, img_data in images.items():
                img = MIMEImage(img_data)
                img.add_header('Content-ID', f'<{cid}>')
                img.add_header('Content-Disposition', 'inline')
                msg.attach(img)

        context = ssl.create_default_context()
        with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT) as server:
            server.ehlo()
            server.starttls(context=context)
            server.login(EMAIL_USER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_USER, to_email, msg.as_string())
        return True, "Email sent successfully"
    except Exception as e:
        print(f"Email error: {e}")
        return False, str(e)


def generate_qr_code(data):
    """Generate QR code and return as bytes."""
    if not HAS_QRCODE:
        # Return a 1x1 transparent PNG as placeholder
        return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1a1a2e", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def generate_qr_base64(data):
    """Generate QR code and return as base64 string."""
    qr_bytes = generate_qr_code(data)
    return base64.b64encode(qr_bytes).decode('utf-8')

def get_qr_data_string(booking_id, qr_token, user_email):
    """Get the QR data string for a booking."""
    return f"RIDEEASE|BID:{booking_id}|TOKEN:{qr_token}|USER:{user_email}"


def send_otp_email(to_email, otp, user_name="User"):
    """Send OTP verification email."""
    html = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#0f0c29;font-family:'Segoe UI',sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0">
<tr><td align="center" style="padding:40px 20px;">
<table width="600" style="background:linear-gradient(135deg,rgba(255,255,255,0.1),rgba(255,255,255,0.05));border:1px solid rgba(255,255,255,0.2);border-radius:20px;overflow:hidden;">
<tr>
  <td style="background:linear-gradient(135deg,#6C63FF,#FF6584);padding:40px;text-align:center;">
    <h1 style="color:white;margin:0;font-size:32px;letter-spacing:2px;">🚗 RideEase</h1>
    <p style="color:rgba(255,255,255,0.8);margin:10px 0 0;">Your Premium Rental Partner</p>
  </td>
</tr>
<tr>
  <td style="padding:40px;background:#1a1a2e;color:white;">
    <h2 style="color:#6C63FF;margin:0 0 20px;">Hello {user_name}! 👋</h2>
    <p style="color:#a0a0c0;line-height:1.6;margin:0 0 30px;">
      Your One-Time Password (OTP) for RideEase login is:
    </p>
    <div style="background:linear-gradient(135deg,#6C63FF,#FF6584);border-radius:15px;padding:30px;text-align:center;margin:20px 0;">
      <div style="font-size:48px;font-weight:900;color:white;letter-spacing:15px;font-family:monospace;">{otp}</div>
      <p style="color:rgba(255,255,255,0.7);margin:10px 0 0;font-size:13px;">Valid for 10 minutes only</p>
    </div>
    <p style="color:#a0a0c0;font-size:13px;margin:20px 0 0;">
      ⚠️ Never share this OTP with anyone. RideEase will never ask for your OTP.<br>
      If you didn't request this, please ignore this email.
    </p>
  </td>
</tr>
<tr>
  <td style="background:#0f0c29;padding:20px;text-align:center;">
    <p style="color:#555;font-size:12px;margin:0;">© 2024 RideEase Rentals | HK Rentals</p>
  </td>
</tr>
</table>
</td></tr>
</table>
</body>
</html>
"""
    return send_email(to_email, f"🔐 Your RideEase OTP: {otp}", html)


def send_booking_confirmation(to_email, user_name, booking_data, vehicle_data, qr_base64):
    """Send booking confirmation email with QR code."""
    status_color = {
        'confirmed': '#00D4AA',
        'pending': '#FFB800',
        'cancelled': '#FF4757'
    }.get(booking_data.get('status', 'pending'), '#6C63FF')

    duration_text = {
        'hourly': f"{booking_data['duration_value']} Hour(s)",
        'daily': f"{booking_data['duration_value']} Day(s)",
        'monthly': f"{booking_data['duration_value']} Month(s)"
    }.get(booking_data.get('duration_type'), 'N/A')

    html = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#0f0c29;font-family:'Segoe UI',sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0">
<tr><td align="center" style="padding:40px 20px;">
<table width="600" style="border-radius:20px;overflow:hidden;">
<tr>
  <td style="background:linear-gradient(135deg,#6C63FF,#FF6584);padding:40px;text-align:center;">
    <h1 style="color:white;margin:0;font-size:28px;">🎉 Booking Confirmed!</h1>
    <p style="color:rgba(255,255,255,0.8);margin:10px 0 0;">Booking ID: <strong>#{booking_data['id']}</strong></p>
  </td>
</tr>
<tr>
  <td style="background:#1a1a2e;padding:40px;color:white;">
    <p style="color:#a0a0c0;">Hello <strong style="color:white;">{user_name}</strong>,<br>
    Your booking has been confirmed. Show the QR code below to the admin for verification.</p>

    <!-- Vehicle Details -->
    <div style="background:rgba(108,99,255,0.1);border:1px solid rgba(108,99,255,0.3);border-radius:15px;padding:25px;margin:20px 0;">
      <h3 style="color:#6C63FF;margin:0 0 15px;">🚗 Vehicle Details</h3>
      <table width="100%">
        <tr><td style="color:#a0a0c0;padding:5px 0;">Vehicle</td>
            <td style="color:white;text-align:right;"><strong>{vehicle_data['brand']} {vehicle_data['model']}</strong></td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Type</td>
            <td style="color:white;text-align:right;">{vehicle_data['type'].title()}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Plate Number</td>
            <td style="color:white;text-align:right;">{vehicle_data['plate_number']}</td></tr>
      </table>
    </div>

    <!-- Booking Details -->
    <div style="background:rgba(0,212,170,0.1);border:1px solid rgba(0,212,170,0.3);border-radius:15px;padding:25px;margin:20px 0;">
      <h3 style="color:#00D4AA;margin:0 0 15px;">📅 Booking Details</h3>
      <table width="100%">
        <tr><td style="color:#a0a0c0;padding:5px 0;">Start</td>
            <td style="color:white;text-align:right;">{booking_data['start_datetime']}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">End</td>
            <td style="color:white;text-align:right;">{booking_data['end_datetime']}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Duration</td>
            <td style="color:white;text-align:right;">{duration_text}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Pickup</td>
            <td style="color:white;text-align:right;">{booking_data.get('pickup_location','TBD')}</td></tr>
      </table>
    </div>

    <!-- Payment Details -->
    <div style="background:rgba(255,101,132,0.1);border:1px solid rgba(255,101,132,0.3);border-radius:15px;padding:25px;margin:20px 0;">
      <h3 style="color:#FF6584;margin:0 0 15px;">💰 Payment Details</h3>
      <table width="100%">
        <tr><td style="color:#a0a0c0;padding:5px 0;">Base Amount</td>
            <td style="color:white;text-align:right;">₹{booking_data['base_cost']:.2f}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Discount</td>
            <td style="color:#00D4AA;text-align:right;">-₹{booking_data['discount_amount']:.2f}</td></tr>
        <tr style="border-top:1px solid rgba(255,255,255,0.1);">
            <td style="color:white;padding:10px 0 5px;font-weight:bold;font-size:18px;">Total</td>
            <td style="color:#FF6584;text-align:right;font-weight:bold;font-size:22px;">₹{booking_data['total_cost']:.2f}</td></tr>
        <tr><td style="color:#a0a0c0;padding:5px 0;">Payment</td>
            <td style="color:white;text-align:right;">💵 Cash on Pickup</td></tr>
      </table>
    </div>

    <!-- QR Code -->
    <div style="text-align:center;margin:30px 0;">
      <h3 style="color:#6C63FF;margin:0 0 15px;">📱 Verification QR Code</h3>
      <p style="color:#a0a0c0;font-size:13px;margin:0 0 20px;">Show this QR code to the admin for booking verification</p>
      <img src="cid:qrcode" alt="QR Code" style="width:200px;height:200px;border-radius:15px;border:3px solid #6C63FF;">
    </div>

    <p style="color:#555;font-size:12px;text-align:center;margin:30px 0 0;">
      Thank you for choosing RideEase! 🚗<br>
      Contact: warriors51215121@gmail.com | HK Rentals
    </p>
  </td>
</tr>
</table>
</td></tr>
</table>
</body>
</html>
"""
    # Decode QR base64 to bytes for attachment
    qr_bytes = base64.b64decode(qr_base64)
    images = {'qrcode': qr_bytes}
    return send_email(to_email, f"✅ Booking Confirmed - #{booking_data['id']} | RideEase", html, images)


def send_booking_cancellation(to_email, user_name, booking_id, vehicle_name):
    html = f"""
<!DOCTYPE html>
<html>
<body style="margin:0;padding:40px;background:#0f0c29;font-family:'Segoe UI',sans-serif;">
<div style="max-width:600px;margin:auto;background:#1a1a2e;border-radius:20px;padding:40px;border:1px solid rgba(255,71,87,0.3);">
  <h1 style="color:#FF4757;text-align:center;">❌ Booking Cancelled</h1>
  <p style="color:#a0a0c0;">Hello {user_name},</p>
  <p style="color:#a0a0c0;">Your booking <strong style="color:white;">#{booking_id}</strong> for 
  <strong style="color:white;">{vehicle_name}</strong> has been cancelled.</p>
  <p style="color:#555;font-size:12px;">If you have any questions, contact us at warriors51215121@gmail.com</p>
</div>
</body>
</html>
"""
    return send_email(to_email, f"❌ Booking #{booking_id} Cancelled | RideEase", html)
