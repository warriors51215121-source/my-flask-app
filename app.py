from flask import (Flask, render_template, request, redirect, url_for,
                   session, jsonify, flash)
import sqlite3
import hashlib
import secrets
import json
import os
import base64
from datetime import datetime, timedelta
from functools import wraps
from database import get_db, init_db
from email_service import (send_otp_email, send_booking_confirmation,
                            send_booking_cancellation, generate_qr_base64)

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'rideease-super-secret-key-2024-change-this')
app.config['SESSION_COOKIE_HTTPONLY'] = True

# Custom Jinja2 filter
@app.template_filter('from_json')
def from_json_filter(value):
    """Parse JSON string to Python list. Handles already-parsed lists too."""
    if isinstance(value, list):
        return value
    if not value:
        return []
    try:
        result = json.loads(value)
        return result if isinstance(result, list) else []
    except Exception:
        return []

# ─── Decorators ────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to continue.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admin_id' not in session:
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated

# ─── Helpers ───────────────────────────────────────────────────────────────────

def generate_otp():
    return str(secrets.randbelow(900000) + 100000)


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def get_user(user_id):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    db.close()
    return dict(user) if user else None


def calculate_price(hourly_rate, daily_rate, monthly_rate, duration_type, duration_value):
    rate_map = {'hourly': hourly_rate, 'daily': daily_rate, 'monthly': monthly_rate}
    return rate_map.get(duration_type, daily_rate) * duration_value

# ─── Public Routes ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    db = get_db()
    cars = db.execute("SELECT * FROM vehicles WHERE type='car' AND is_available=1 LIMIT 3").fetchall()
    bikes = db.execute("SELECT * FROM vehicles WHERE type='bike' AND is_available=1 LIMIT 3").fetchall()
    plans = db.execute("SELECT * FROM subscription_plans WHERE is_active=1").fetchall()
    stats = {
        'total_vehicles': db.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0],
        'total_users': db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        'total_bookings': db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
        'available_now': db.execute("SELECT COUNT(*) FROM vehicles WHERE is_available=1").fetchone()[0],
    }
    db.close()
    user = get_user(session['user_id']) if 'user_id' in session else None
    return render_template('index.html', cars=[dict(c) for c in cars], bikes=[dict(b) for b in bikes], plans=[dict(p) for p in plans], stats=stats, user=user)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if not email or '@' not in email:
            flash('Please enter a valid email address.', 'error')
            return redirect(url_for('login'))
        otp = generate_otp()
        expires = (datetime.now() + timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
        db = get_db()
        db.execute("UPDATE otp_tokens SET is_used=1 WHERE email=?", (email,))
        db.execute("INSERT INTO otp_tokens (email, otp, expires_at) VALUES (?,?,?)",
                   (email, otp, expires))
        db.commit()
        db.close()
        success, msg = send_otp_email(email, otp)
        if success:
            session['otp_email'] = email
            flash(f'OTP sent to {email}. Check your inbox!', 'success')
            return redirect(url_for('verify_otp'))
        else:
            flash(f'Email error: {msg}. Please check email config.', 'error')
            # For development - show OTP in flash
            flash(f'DEV MODE - OTP: {otp}', 'info')
            session['otp_email'] = email
            return redirect(url_for('verify_otp'))
    return render_template('login.html')


@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    if 'otp_email' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        otp_input = request.form.get('otp', '').strip()
        email = session['otp_email']
        db = get_db()
        record = db.execute(
            "SELECT * FROM otp_tokens WHERE email=? AND otp=? AND is_used=0 ORDER BY id DESC LIMIT 1",
            (email, otp_input)
        ).fetchone()
        if record:
            if datetime.now() <= datetime.strptime(record['expires_at'], '%Y-%m-%d %H:%M:%S'):
                db.execute("UPDATE otp_tokens SET is_used=1 WHERE id=?", (record['id'],))
                # Create or get user
                user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                if not user:
                    db.execute("INSERT INTO users (email) VALUES (?)", (email,))
                    db.commit()
                    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                db.commit()
                db.close()
                session.pop('otp_email', None)
                session['user_id'] = user['id']
                session['user_email'] = email
                flash('Welcome to RideEase! 🎉', 'success')
                return redirect(url_for('dashboard') if user['name'] else url_for('profile'))
            else:
                flash('OTP expired. Please request a new one.', 'error')
        else:
            flash('Invalid OTP. Please try again.', 'error')
        db.close()
    return render_template('otp_verify.html', email=session.get('otp_email'))


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))
# ─── Password Login/Register ───────────────────────────────────────────────────

@app.route('/set-password', methods=['GET','POST'])
@login_required
def set_password():
    user = get_user(session['user_id'])
    if request.method == 'POST':
        password = request.form.get('password','')
        confirm  = request.form.get('confirm','')
        if len(password) < 6:
            flash('Password must be at least 6 characters.','error')
        elif password != confirm:
            flash('Passwords do not match.','error')
        else:
            db = get_db()
            db.execute("UPDATE users SET password_hash=?, login_method='both' WHERE id=?",
                       (hash_password(password), session['user_id']))
            db.commit(); db.close()
            flash('Password set! You can now login with email + password.','success')
            return redirect(url_for('profile'))
    return render_template('set_password.html', user=user)


@app.route('/login-password', methods=['GET','POST'])
def login_password():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email    = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        db.close()
        if user and user['password_hash'] and user['password_hash'] == hash_password(password):
            session['user_id']    = user['id']
            session['user_email'] = user['email']
            flash(f"Welcome back, {user['name'] or email.split('@')[0]}! 🎉",'success')
            return redirect(url_for('dashboard'))
        flash('Invalid email or password.','error')
    return render_template('login_password.html')


# ─── QR Upload Verification (Admin) ───────────────────────────────────────────

@app.route('/admin/verify-qr-upload', methods=['POST'])
@admin_required
def admin_verify_qr_upload():
    """Decode QR from uploaded image using pyzbar/zxing, fallback to manual parse."""
    qr_text = None

    # Try file upload
    if 'qr_image' in request.files:
        f = request.files['qr_image']
        if f and f.filename:
            try:
                from PIL import Image
                import io
                img_bytes = f.read()
                img = Image.open(io.BytesIO(img_bytes))
                try:
                    from pyzbar.pyzbar import decode
                    decoded = decode(img)
                    if decoded:
                        qr_text = decoded[0].data.decode('utf-8')
                except ImportError:
                    pass
                if not qr_text:
                    # Try zxing
                    try:
                        import zxing
                        reader = zxing.BarCodeReader()
                        import tempfile, os as _os
                        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                            img.save(tmp.name)
                            result = reader.decode(tmp.name)
                            _os.unlink(tmp.name)
                            if result:
                                qr_text = result.raw
                    except ImportError:
                        pass
            except Exception as e:
                return jsonify({'success': False, 'message': f'Image error: {str(e)}'})

    # Also accept raw text from form
    if not qr_text:
        qr_text = request.form.get('qr_text','').strip()

    if not qr_text:
        return jsonify({'success': False, 'message': 'Could not read QR code. Use manual entry instead.'})

    # Parse the QR data
    return _do_verify_qr(qr_text)


@app.route('/admin/verify-booking', methods=['POST'])
@admin_required
def admin_verify_booking():
    data = request.get_json() or {}
    qr_data = data.get('qr_data','').strip()
    if not qr_data:
        qr_data = request.form.get('qr_data','').strip()
    return _do_verify_qr(qr_data)


def _do_verify_qr(qr_data):
    """Core QR verification logic — shared by camera scan, upload, and manual entry."""
    try:
        parts = {}
        for p in qr_data.split('|'):
            if ':' in p:
                k, v = p.split(':', 1)
                parts[k] = v
        bid   = int(parts.get('BID', 0))
        token = parts.get('TOKEN','')
    except Exception:
        return jsonify({'success': False, 'message': 'Invalid QR code format'})

    db = get_db()
    booking = db.execute("""SELECT b.*, u.name, u.email, v.brand, v.model, v.plate_number
                              FROM bookings b JOIN users u ON b.user_id=u.id
                              JOIN vehicles v ON b.vehicle_id=v.id
                              WHERE b.id=? AND b.qr_token=?""", (bid, token)).fetchone()
    if not booking:
        db.close()
        return jsonify({'success': False, 'message': 'Booking not found or invalid QR token'})

    already = bool(booking['admin_verified'])
    if not already:
        db.execute("UPDATE bookings SET admin_verified=1, verified_at=? WHERE id=?",
                   (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), bid))
        db.commit()
    db.close()
    return jsonify({'success': True, 'already_verified': already, 'booking': dict(booking)})


# ─── User Routes ───────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    user = get_user(session['user_id'])
    bookings = db.execute("""SELECT b.*, v.brand, v.model, v.type, v.image_url 
                             FROM bookings b JOIN vehicles v ON b.vehicle_id=v.id 
                             WHERE b.user_id=? ORDER BY b.created_at DESC LIMIT 5""",
                          (session['user_id'],)).fetchall()
    active_booking = db.execute("""SELECT b.*, v.brand, v.model, v.plate_number, v.image_url
                                   FROM bookings b JOIN vehicles v ON b.vehicle_id=v.id
                                   WHERE b.user_id=? AND b.status='confirmed'
                                   ORDER BY b.created_at DESC LIMIT 1""",
                                (session['user_id'],)).fetchone()
    stats = {
        'total_bookings': db.execute("SELECT COUNT(*) FROM bookings WHERE user_id=?", 
                                     (session['user_id'],)).fetchone()[0],
        'total_spent': db.execute("SELECT COALESCE(SUM(total_cost),0) FROM bookings WHERE user_id=? AND status!='cancelled'",
                                  (session['user_id'],)).fetchone()[0],
        'active_bookings': db.execute("SELECT COUNT(*) FROM bookings WHERE user_id=? AND status='confirmed'",
                                      (session['user_id'],)).fetchone()[0],
    }
    nearby = db.execute("SELECT * FROM vehicles WHERE is_available=1 ORDER BY RANDOM() LIMIT 4").fetchall()
    db.close()
    bookings_list = [dict(b) for b in bookings]
    nearby_list = [dict(v) for v in nearby]
    active_booking_dict = dict(active_booking) if active_booking else None
    return render_template('dashboard.html', user=user, bookings=bookings_list,
                           active_booking=active_booking_dict, stats=stats, nearby=nearby_list)


@app.route('/vehicles')
@login_required
def vehicles():
    db = get_db()
    vtype = request.args.get('type', 'all')
    fuel = request.args.get('fuel', '')
    transmission = request.args.get('transmission', '')
    sort = request.args.get('sort', 'rating')
    search = request.args.get('search', '')

    query = "SELECT * FROM vehicles WHERE 1=1"
    params = []
    if vtype != 'all':
        query += " AND type=?"
        params.append(vtype)
    if fuel:
        query += " AND fuel_type=?"
        params.append(fuel)
    if transmission:
        query += " AND transmission=?"
        params.append(transmission)
    if search:
        query += " AND (brand LIKE ? OR model LIKE ?)"
        params.extend([f'%{search}%', f'%{search}%'])
    
    sort_map = {'rating': 'rating DESC', 'price_low': 'daily_rate ASC',
                'price_high': 'daily_rate DESC', 'popular': 'total_rides DESC'}
    query += f" ORDER BY {sort_map.get(sort, 'rating DESC')}"
    
    vehicles_list = db.execute(query, params).fetchall()
    user = get_user(session['user_id'])
    db.close()
    return render_template('vehicles.html', vehicles=[dict(v) for v in vehicles_list], user=user,
                           vtype=vtype, sort=sort, search=search)


@app.route('/vehicles/<int:vid>')
@login_required
def vehicle_detail(vid):
    db = get_db()
    vehicle = db.execute("SELECT * FROM vehicles WHERE id=?", (vid,)).fetchone()
    if not vehicle:
        flash('Vehicle not found.', 'error')
        return redirect(url_for('vehicles'))
    reviews = db.execute("""SELECT r.*, u.name, u.email FROM reviews r 
                             JOIN users u ON r.user_id=u.id 
                             WHERE r.vehicle_id=? ORDER BY r.created_at DESC""", (vid,)).fetchall()
    similar = db.execute("""SELECT * FROM vehicles WHERE type=? AND id!=? AND is_available=1 
                             ORDER BY RANDOM() LIMIT 3""", (vehicle['type'], vid)).fetchall()
    user = get_user(session['user_id'])
    db.close()
    gallery = json.loads(vehicle['gallery']) if vehicle['gallery'] else [vehicle['image_url']]
    return render_template('vehicle_detail.html', vehicle=dict(vehicle), reviews=[dict(r) for r in reviews],
                           similar=[dict(s) for s in similar], user=user, gallery=gallery)


@app.route('/book/<int:vid>', methods=['GET', 'POST'])
@login_required
def book_vehicle(vid):
    db = get_db()
    vehicle = db.execute("SELECT * FROM vehicles WHERE id=? AND is_available=1", (vid,)).fetchone()
    if not vehicle:
        flash('Vehicle not available.', 'error')
        return redirect(url_for('vehicles'))
    
    coupons = db.execute("SELECT * FROM coupons WHERE is_active=1 AND (max_uses=0 OR used_count < max_uses)").fetchall()
    user = get_user(session['user_id'])

    if request.method == 'POST':
        duration_type = request.form.get('duration_type')
        duration_value = int(request.form.get('duration_value', 1))
        start_datetime = request.form.get('start_datetime')
        pickup_location = request.form.get('pickup_location', vehicle['location_name'])
        pickup_lat = request.form.get('pickup_lat', vehicle['latitude'])
        pickup_lng = request.form.get('pickup_lng', vehicle['longitude'])
        coupon_code = request.form.get('coupon_code', '').strip().upper()
        special_requests = request.form.get('special_requests', '')

        # Calculate end datetime
        try:
            start_dt = datetime.strptime(start_datetime, '%Y-%m-%dT%H:%M')
        except:
            start_dt = datetime.now()
        
        delta_map = {
            'hourly': timedelta(hours=duration_value),
            'daily': timedelta(days=duration_value),
            'monthly': timedelta(days=duration_value * 30),
        }
        end_dt = start_dt + delta_map.get(duration_type, timedelta(days=duration_value))
        
        # Calculate base cost
        base_cost = calculate_price(vehicle['hourly_rate'], vehicle['daily_rate'],
                                    vehicle['monthly_rate'], duration_type, duration_value)
        
        # Check subscription discount
        sub = db.execute("""SELECT sp.discount_percent FROM user_subscriptions us
                            JOIN subscription_plans sp ON us.plan_id=sp.id
                            WHERE us.user_id=? AND us.is_active=1 AND us.end_date >= ?""",
                         (session['user_id'], datetime.now().strftime('%Y-%m-%d'))).fetchone()
        sub_discount = (base_cost * sub['discount_percent'] / 100) if sub else 0
        
        # Apply coupon
        discount_amount = sub_discount
        valid_coupon = None
        if coupon_code:
            coupon = db.execute("""SELECT * FROM coupons WHERE code=? AND is_active=1 
                                   AND (max_uses=0 OR used_count < max_uses)
                                   AND (valid_until IS NULL OR valid_until >= ?)""",
                                (coupon_code, datetime.now().strftime('%Y-%m-%d'))).fetchone()
            if coupon and base_cost >= coupon['min_booking_amount']:
                if coupon['discount_type'] == 'percent':
                    coup_discount = base_cost * coupon['discount_value'] / 100
                    if coupon['max_discount'] > 0:
                        coup_discount = min(coup_discount, coupon['max_discount'])
                else:
                    coup_discount = coupon['discount_value']
                discount_amount = max(discount_amount, coup_discount)
                valid_coupon = coupon_code
            elif coupon_code:
                flash('Invalid or expired coupon.', 'warning')
        
        total_cost = max(0, base_cost - discount_amount)
        
        # Generate QR token
        qr_token = secrets.token_urlsafe(32)
        
        # Insert booking
        db.execute("""INSERT INTO bookings 
            (user_id, vehicle_id, pickup_location, pickup_lat, pickup_lng,
             start_datetime, end_datetime, duration_type, duration_value,
             base_cost, discount_amount, total_cost, coupon_code, qr_token, special_requests)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (session['user_id'], vid, pickup_location, pickup_lat, pickup_lng,
                    start_dt.strftime('%Y-%m-%d %H:%M'), end_dt.strftime('%Y-%m-%d %H:%M'),
                    duration_type, duration_value, base_cost, discount_amount, total_cost,
                    valid_coupon, qr_token, special_requests))
        
        # Update vehicle availability
        db.execute("UPDATE vehicles SET is_available=0, total_rides=total_rides+1 WHERE id=?", (vid,))
        
        # Update coupon usage
        if valid_coupon:
            db.execute("UPDATE coupons SET used_count=used_count+1 WHERE code=?", (valid_coupon,))
        
        db.commit()
        booking_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        
        # Send confirmation email
        booking_data = {
            'id': booking_id, 'start_datetime': start_dt.strftime('%d %b %Y %H:%M'),
            'end_datetime': end_dt.strftime('%d %b %Y %H:%M'),
            'duration_type': duration_type, 'duration_value': duration_value,
            'base_cost': base_cost, 'discount_amount': discount_amount,
            'total_cost': total_cost, 'pickup_location': pickup_location, 'status': 'confirmed'
        }
        vehicle_data = {'brand': vehicle['brand'], 'model': vehicle['model'],
                        'type': vehicle['type'], 'plate_number': vehicle['plate_number']}
        
        # Update status to confirmed
        db.execute("UPDATE bookings SET status='confirmed' WHERE id=?", (booking_id,))
        db.commit()
        
        qr_data = f"RIDEEASE|BID:{booking_id}|TOKEN:{qr_token}|USER:{session['user_email']}"
        qr_b64 = generate_qr_base64(qr_data)
        
        # Store QR in booking
        db.execute("UPDATE bookings SET qr_token=? WHERE id=?", (qr_token, booking_id))
        db.commit()
        db.close()
        
        # Send email
        send_booking_confirmation(session['user_email'], user['name'] or 'User',
                                  booking_data, vehicle_data, qr_b64)
        
        flash('🎉 Booking confirmed! Check your email for details and QR code.', 'success')
        return redirect(url_for('booking_detail', bid=booking_id))
    
    db.close()
    return render_template('booking.html', vehicle=dict(vehicle), user=user, coupons=[dict(c) for c in coupons])


@app.route('/bookings')
@login_required
def my_bookings():
    db = get_db()
    status_filter = request.args.get('status', 'all')
    query = """SELECT b.*, v.brand, v.model, v.type, v.image_url, v.plate_number
               FROM bookings b JOIN vehicles v ON b.vehicle_id=v.id 
               WHERE b.user_id=?"""
    params = [session['user_id']]
    if status_filter != 'all':
        query += " AND b.status=?"
        params.append(status_filter)
    query += " ORDER BY b.created_at DESC"
    bookings = db.execute(query, params).fetchall()
    user = get_user(session['user_id'])
    db.close()
    return render_template('my_bookings.html', bookings=[dict(b) for b in bookings], user=user, status_filter=status_filter)


@app.route('/bookings/<int:bid>')
@login_required
def booking_detail(bid):
    db = get_db()
    booking = db.execute("""SELECT b.*, v.brand, v.model, v.type, v.image_url, 
                             v.plate_number, v.fuel_type, v.transmission, v.color
                             FROM bookings b JOIN vehicles v ON b.vehicle_id=v.id 
                             WHERE b.id=? AND b.user_id=?""",
                         (bid, session['user_id'])).fetchone()
    if not booking:
        flash('Booking not found.', 'error')
        return redirect(url_for('my_bookings'))
    
    qr_data = f"RIDEEASE|BID:{bid}|TOKEN:{booking['qr_token']}|USER:{session['user_email']}"
    qr_b64 = generate_qr_base64(qr_data)
    user = get_user(session['user_id'])
    db.close()
    return render_template('booking_detail.html', booking=dict(booking), qr_b64=qr_b64, 
                           qr_data=qr_data, user=user)


@app.route('/bookings/<int:bid>/cancel', methods=['POST'])
@login_required
def cancel_booking(bid):
    db = get_db()
    booking = db.execute("""SELECT b.*, v.brand, v.model FROM bookings b 
                             JOIN vehicles v ON b.vehicle_id=v.id 
                             WHERE b.id=? AND b.user_id=?""",
                         (bid, session['user_id'])).fetchone()
    if booking and booking['status'] == 'confirmed':
        db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (bid,))
        db.execute("UPDATE vehicles SET is_available=1 WHERE id=?", (booking['vehicle_id'],))
        db.commit()
        user = get_user(session['user_id'])
        send_booking_cancellation(session['user_email'], user['name'] or 'User',
                                  bid, f"{booking['brand']} {booking['model']}")
        flash('Booking cancelled successfully.', 'success')
    else:
        flash('Cannot cancel this booking.', 'error')
    db.close()
    return redirect(url_for('my_bookings'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = get_user(session['user_id'])
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        db = get_db()
        db.execute("UPDATE users SET name=?, phone=? WHERE id=?",
                   (name, phone, session['user_id']))
        db.commit()
        db.close()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
    db = get_db()
    reviews = db.execute("""SELECT r.*, v.brand, v.model FROM reviews r 
                             JOIN vehicles v ON r.vehicle_id=v.id 
                             WHERE r.user_id=?""", (session['user_id'],)).fetchall()
    db.close()
    return render_template('profile.html', user=user, reviews=[dict(r) for r in reviews])


@app.route('/subscriptions')
@login_required
def subscriptions():
    db = get_db()
    plans = db.execute("SELECT * FROM subscription_plans WHERE is_active=1").fetchall()
    current_sub = db.execute("""SELECT us.*, sp.name, sp.discount_percent FROM user_subscriptions us
                                 JOIN subscription_plans sp ON us.plan_id=sp.id
                                 WHERE us.user_id=? AND us.is_active=1 AND us.end_date >= ?""",
                              (session['user_id'], datetime.now().strftime('%Y-%m-%d'))).fetchone()
    user = get_user(session['user_id'])
    db.close()
    return render_template('subscriptions.html', plans=[dict(p) for p in plans], current_sub=dict(current_sub) if current_sub else None, user=user)


@app.route('/subscribe/<int:plan_id>', methods=['POST'])
@login_required
def subscribe(plan_id):
    db = get_db()
    plan = db.execute("SELECT * FROM subscription_plans WHERE id=? AND is_active=1", (plan_id,)).fetchone()
    if plan:
        start = datetime.now()
        end = start + timedelta(days=plan['duration_days'])
        db.execute("UPDATE user_subscriptions SET is_active=0 WHERE user_id=?", (session['user_id'],))
        db.execute("""INSERT INTO user_subscriptions (user_id, plan_id, start_date, end_date)
                      VALUES (?,?,?,?)""",
                   (session['user_id'], plan_id, start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d')))
        db.execute("UPDATE users SET subscription_plan=? WHERE id=?", (plan['name'], session['user_id']))
        db.commit()
        flash(f'🎉 {plan["name"]} plan activated! Valid until {end.strftime("%d %b %Y")}', 'success')
    db.close()
    return redirect(url_for('subscriptions'))


@app.route('/verify/<int:bid>/<token>')
def verify_booking(bid, token):
    db = get_db()
    booking = db.execute("""SELECT b.*, u.email, u.name as user_name, v.brand, v.model 
                             FROM bookings b JOIN users u ON b.user_id=u.id 
                             JOIN vehicles v ON b.vehicle_id=v.id 
                             WHERE b.id=? AND b.qr_token=?""", (bid, token)).fetchone()
    db.close()
    if not booking:
        return render_template('verify_result.html', success=False, message="Invalid QR Code")
    return render_template('verify_result.html', success=True, booking=dict(booking))

# ─── API Routes ────────────────────────────────────────────────────────────────

@app.route('/api/calculate-price', methods=['POST'])
@login_required
def calculate_price_api():
    data = request.get_json()
    vid = data.get('vehicle_id')
    duration_type = data.get('duration_type', 'daily')
    duration_value = int(data.get('duration_value', 1))
    coupon_code = data.get('coupon_code', '').upper()
    
    db = get_db()
    vehicle = db.execute("SELECT * FROM vehicles WHERE id=?", (vid,)).fetchone()
    if not vehicle:
        db.close()
        return jsonify({'error': 'Vehicle not found'}), 404
    
    base_cost = calculate_price(vehicle['hourly_rate'], vehicle['daily_rate'],
                                vehicle['monthly_rate'], duration_type, duration_value)
    
    discount = 0
    coupon_msg = ''
    if coupon_code:
        coupon = db.execute("""SELECT * FROM coupons WHERE code=? AND is_active=1 
                               AND (max_uses=0 OR used_count < max_uses)""", (coupon_code,)).fetchone()
        if coupon and base_cost >= coupon['min_booking_amount']:
            if coupon['discount_type'] == 'percent':
                discount = base_cost * coupon['discount_value'] / 100
                if coupon['max_discount'] > 0:
                    discount = min(discount, coupon['max_discount'])
            else:
                discount = coupon['discount_value']
            coupon_msg = f"Coupon applied! ₹{discount:.2f} off"
        else:
            coupon_msg = "Invalid or expired coupon"
    
    db.close()
    return jsonify({
        'base_cost': base_cost,
        'discount': discount,
        'total': max(0, base_cost - discount),
        'coupon_msg': coupon_msg,
        'rate_used': {'hourly': vehicle['hourly_rate'], 'daily': vehicle['daily_rate'],
                      'monthly': vehicle['monthly_rate']}[duration_type]
    })


@app.route('/api/vehicles/nearby')
def nearby_vehicles():
    db = get_db()
    lat = float(request.args.get('lat', 9.9252))
    lng = float(request.args.get('lng', 78.1198))
    vtype = request.args.get('type', 'all')
    
    query = "SELECT * FROM vehicles WHERE is_available=1"
    params = []
    if vtype != 'all':
        query += " AND type=?"
        params.append(vtype)
    query += " LIMIT 6"
    vehicles_list = db.execute(query, params).fetchall()
    db.close()
    return jsonify([dict(v) for v in vehicles_list])

# ─── Admin Routes ──────────────────────────────────────────────────────────────

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        db = get_db()
        admin = db.execute("SELECT * FROM admin_users WHERE email=? AND is_active=1",
                           (email,)).fetchone()
        db.close()
        if admin and admin['password_hash'] == hash_password(password):
            session['admin_id'] = admin['id']
            session['admin_email'] = admin['email']
            flash('Welcome to Admin Panel!', 'success')
            return redirect(url_for('admin_dashboard'))
        flash('Invalid credentials.', 'error')
    return render_template('admin/login.html')


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_id', None)
    session.pop('admin_email', None)
    return redirect(url_for('admin_login'))


@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    db = get_db()
    stats = {
        'total_vehicles': db.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0],
        'available': db.execute("SELECT COUNT(*) FROM vehicles WHERE is_available=1").fetchone()[0],
        'total_users': db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        'total_bookings': db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
        'confirmed': db.execute("SELECT COUNT(*) FROM bookings WHERE status='confirmed'").fetchone()[0],
        'revenue': db.execute("SELECT COALESCE(SUM(total_cost),0) FROM bookings WHERE status!='cancelled'").fetchone()[0],
        'today_bookings': db.execute("SELECT COUNT(*) FROM bookings WHERE date(created_at)=date('now')").fetchone()[0],
        'pending': db.execute("SELECT COUNT(*) FROM bookings WHERE status='pending'").fetchone()[0],
    }
    recent_bookings = db.execute("""SELECT b.*, u.email, u.name, v.brand, v.model 
                                    FROM bookings b JOIN users u ON b.user_id=u.id 
                                    JOIN vehicles v ON b.vehicle_id=v.id 
                                    ORDER BY b.created_at DESC LIMIT 10""").fetchall()
    # Revenue by day for chart
    daily_revenue = db.execute("""SELECT date(created_at) as day, SUM(total_cost) as revenue 
                                   FROM bookings WHERE status!='cancelled' 
                                   GROUP BY date(created_at) ORDER BY day DESC LIMIT 7""").fetchall()
    db.close()
    daily_revenue_list = [{"day": row["day"], "revenue": float(row["revenue"] or 0)} for row in daily_revenue]
    recent_bookings_list = [dict(b) for b in recent_bookings]
    return render_template('admin/dashboard.html', stats=stats,
                           recent_bookings=recent_bookings_list, daily_revenue=daily_revenue_list)


@app.route('/admin/vehicles', methods=['GET', 'POST'])
@admin_required
def admin_vehicles():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            fields = ['type', 'brand', 'model', 'year', 'color', 'plate_number',
                      'image_url', 'hourly_rate', 'daily_rate', 'monthly_rate',
                      'fuel_type', 'transmission', 'seats', 'location_name', 'description']
            data = {f: request.form.get(f, '') for f in fields}
            features = request.form.getlist('features')
            data['features'] = json.dumps(features)
            data['gallery'] = json.dumps([data['image_url']])
            db.execute("""INSERT INTO vehicles (type,brand,model,year,color,plate_number,
                          image_url,gallery,hourly_rate,daily_rate,monthly_rate,fuel_type,
                          transmission,seats,features,location_name,description)
                          VALUES (:type,:brand,:model,:year,:color,:plate_number,:image_url,
                          :gallery,:hourly_rate,:daily_rate,:monthly_rate,:fuel_type,
                          :transmission,:seats,:features,:location_name,:description)""", data)
            db.commit()
            flash('Vehicle added successfully!', 'success')
        elif action == 'toggle':
            vid = request.form.get('vehicle_id')
            current = db.execute("SELECT is_available FROM vehicles WHERE id=?", (vid,)).fetchone()
            if current:
                db.execute("UPDATE vehicles SET is_available=? WHERE id=?",
                           (0 if current[0] else 1, vid))
                db.commit()
                flash('Vehicle availability updated!', 'success')
        elif action == 'delete':
            vid = request.form.get('vehicle_id')
            db.execute("DELETE FROM vehicles WHERE id=?", (vid,))
            db.commit()
            flash('Vehicle deleted.', 'success')

    vehicles_list = db.execute("SELECT * FROM vehicles ORDER BY type, brand").fetchall()
    db.close()
    return render_template('admin/vehicles.html', vehicles=[dict(v) for v in vehicles_list])


@app.route('/admin/bookings')
@admin_required
def admin_bookings():
    db = get_db()
    status = request.args.get('status', 'all')
    query = """SELECT b.*, u.email, u.name, v.brand, v.model, v.type, v.plate_number
               FROM bookings b JOIN users u ON b.user_id=u.id 
               JOIN vehicles v ON b.vehicle_id=v.id WHERE 1=1"""
    params = []
    if status != 'all':
        query += " AND b.status=?"
        params.append(status)
    query += " ORDER BY b.created_at DESC"
    bookings = db.execute(query, params).fetchall()
    db.close()
    return render_template('admin/bookings.html', bookings=[dict(b) for b in bookings], status=status)


@app.route('/admin/bookings/<int:bid>/status', methods=['POST'])
@admin_required
def update_booking_status(bid):
    new_status = request.form.get('status')
    db = get_db()
    booking = db.execute("SELECT * FROM bookings WHERE id=?", (bid,)).fetchone()
    if booking:
        db.execute("UPDATE bookings SET status=? WHERE id=?", (new_status, bid))
        if new_status == 'cancelled':
            db.execute("UPDATE vehicles SET is_available=1 WHERE id=?", (booking['vehicle_id'],))
        db.commit()
        flash(f'Booking #{bid} status updated to {new_status}.', 'success')
    db.close()
    return redirect(url_for('admin_bookings'))


@app.route('/admin/verify-qr')
@admin_required
def admin_verify_qr():
    return render_template('admin/verify_qr.html')


# admin_verify_booking now handled by _do_verify_qr above


@app.route('/admin/users')
@admin_required
def admin_users():
    db = get_db()
    users = db.execute("""SELECT u.*, COUNT(b.id) as booking_count,
                          COALESCE(SUM(CASE WHEN b.status!='cancelled' THEN b.total_cost ELSE 0 END),0) as total_spent
                          FROM users u LEFT JOIN bookings b ON u.id=b.user_id
                          GROUP BY u.id ORDER BY u.created_at DESC""").fetchall()
    db.close()
    return render_template('admin/users.html', users=[dict(u) for u in users])


@app.route('/admin/coupons', methods=['GET', 'POST'])
@admin_required
def admin_coupons():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            db.execute("""INSERT INTO coupons (code, description, discount_type, discount_value,
                          min_booking_amount, max_discount, max_uses, valid_from, valid_until)
                          VALUES (?,?,?,?,?,?,?,?,?)""",
                       (request.form.get('code', '').upper(),
                        request.form.get('description'),
                        request.form.get('discount_type'),
                        float(request.form.get('discount_value', 0)),
                        float(request.form.get('min_booking_amount', 0)),
                        float(request.form.get('max_discount', 0)),
                        int(request.form.get('max_uses', 100)),
                        request.form.get('valid_from'),
                        request.form.get('valid_until')))
            db.commit()
            flash('Coupon added!', 'success')
        elif action == 'toggle':
            cid = request.form.get('coupon_id')
            curr = db.execute("SELECT is_active FROM coupons WHERE id=?", (cid,)).fetchone()
            if curr:
                db.execute("UPDATE coupons SET is_active=? WHERE id=?",
                           (0 if curr[0] else 1, cid))
                db.commit()
                flash('Coupon status updated!', 'success')

    coupons = db.execute("SELECT * FROM coupons ORDER BY created_at DESC").fetchall()
    db.close()
    return render_template('admin/coupons.html', coupons=[dict(c) for c in coupons])


if __name__ == '__main__':
    init_db()
    import os as _os
    debug = _os.environ.get('FLASK_ENV') != 'production'
    port  = int(_os.environ.get('PORT', 5000))
    app.run(debug=debug, host='0.0.0.0', port=port)
