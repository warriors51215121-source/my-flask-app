import sqlite3
import hashlib
import os
from datetime import datetime

DATABASE = 'rental.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # Users table
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE NOT NULL,
        phone TEXT,
        profile_pic TEXT DEFAULT 'default.png',
        subscription_plan TEXT DEFAULT 'free',
        wallet_balance REAL DEFAULT 0.0,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # OTP table
    cursor.execute('''CREATE TABLE IF NOT EXISTS otp_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL,
        otp TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        is_used INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # Vehicles table
    cursor.execute('''CREATE TABLE IF NOT EXISTS vehicles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL,
        brand TEXT NOT NULL,
        model TEXT NOT NULL,
        year INTEGER,
        color TEXT,
        plate_number TEXT UNIQUE,
        image_url TEXT,
        gallery TEXT,
        hourly_rate REAL NOT NULL,
        daily_rate REAL NOT NULL,
        monthly_rate REAL NOT NULL,
        fuel_type TEXT DEFAULT 'Petrol',
        transmission TEXT DEFAULT 'Manual',
        seats INTEGER DEFAULT 5,
        features TEXT,
        is_available INTEGER DEFAULT 1,
        latitude REAL DEFAULT 9.9252,
        longitude REAL DEFAULT 78.1198,
        location_name TEXT DEFAULT 'Madurai, Tamil Nadu',
        description TEXT,
        rating REAL DEFAULT 4.5,
        total_rides INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # Bookings table
    cursor.execute('''CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        vehicle_id INTEGER NOT NULL,
        pickup_location TEXT,
        pickup_lat REAL,
        pickup_lng REAL,
        start_datetime TEXT NOT NULL,
        end_datetime TEXT NOT NULL,
        duration_type TEXT NOT NULL,
        duration_value INTEGER NOT NULL,
        base_cost REAL NOT NULL,
        discount_amount REAL DEFAULT 0,
        total_cost REAL NOT NULL,
        coupon_code TEXT,
        payment_method TEXT DEFAULT 'cash',
        status TEXT DEFAULT 'pending',
        qr_token TEXT UNIQUE,
        admin_verified INTEGER DEFAULT 0,
        verified_at TEXT,
        special_requests TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (vehicle_id) REFERENCES vehicles(id)
    )''')

    # Admin users table
    cursor.execute('''CREATE TABLE IF NOT EXISTS admin_users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # Coupons table
    cursor.execute('''CREATE TABLE IF NOT EXISTS coupons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        description TEXT,
        discount_type TEXT DEFAULT 'percent',
        discount_value REAL NOT NULL,
        min_booking_amount REAL DEFAULT 0,
        max_discount REAL DEFAULT 0,
        max_uses INTEGER DEFAULT 100,
        used_count INTEGER DEFAULT 0,
        valid_from TEXT,
        valid_until TEXT,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # Subscription plans table
    cursor.execute('''CREATE TABLE IF NOT EXISTS subscription_plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        duration_days INTEGER NOT NULL,
        discount_percent REAL DEFAULT 0,
        max_bookings INTEGER DEFAULT -1,
        features TEXT,
        is_active INTEGER DEFAULT 1
    )''')

    # User subscriptions table
    cursor.execute('''CREATE TABLE IF NOT EXISTS user_subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        plan_id INTEGER NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (plan_id) REFERENCES subscription_plans(id)
    )''')

    # Reviews table
    cursor.execute('''CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        vehicle_id INTEGER NOT NULL,
        booking_id INTEGER NOT NULL,
        rating INTEGER NOT NULL,
        comment TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (vehicle_id) REFERENCES vehicles(id)
    )''')

    conn.commit()
    seed_data(conn, cursor)
    conn.close()
    print("✅ Database initialized successfully!")

def seed_data(conn, cursor):
    # Check if already seeded
    cursor.execute("SELECT COUNT(*) FROM vehicles")
    if cursor.fetchone()[0] > 0:
        return

    # Admin user
    admin_pass = hashlib.sha256("Admin@123".encode()).hexdigest()
    cursor.execute("""INSERT OR IGNORE INTO admin_users (username, email, password_hash) 
                      VALUES (?, ?, ?)""",
                   ("admin", "warriors51215121@gmail.com", admin_pass))

    # Vehicles - Cars
    cars = [
        ("car", "Maruti", "Swift", 2022, "Red", "TN59 CA1001",
         "https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?w=800",
         '["https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?w=800","https://images.unsplash.com/photo-1533473359331-0135ef1b58bf?w=800"]',
         120, 900, 18000, "Petrol", "Manual", 5,
         '["AC","Music System","Airbags","Power Windows"]',
         1, 9.9252, 78.1198, "Madurai Junction",
         "Compact city car perfect for daily commute. Fuel efficient and easy to drive.", 4.6, 142),

        ("car", "Hyundai", "i20", 2023, "White", "TN59 CB2002",
         "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=800",
         '["https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=800","https://images.unsplash.com/photo-1485291571150-772bcfc10da5?w=800"]',
         140, 1100, 22000, "Petrol", "Automatic", 5,
         '["AC","Sunroof","Wireless Charging","360 Camera"]',
         1, 9.9312, 78.1265, "Anna Nagar, Madurai",
         "Premium hatchback with sunroof. Best for weekend trips and city drives.", 4.8, 98),

        ("car", "Honda", "City", 2022, "Silver", "TN59 CC3003",
         "https://images.unsplash.com/photo-1609752946610-b1c39d47be41?w=800",
         '["https://images.unsplash.com/photo-1609752946610-b1c39d47be41?w=800","https://images.unsplash.com/photo-1618843479313-40f8afb4b4d8?w=800"]',
         180, 1400, 28000, "Petrol", "Automatic", 5,
         '["AC","Honda Sensing","Lane Assist","Heated Seats"]',
         1, 9.9180, 78.1090, "Bypass Road, Madurai",
         "Executive sedan with advanced safety features. Ideal for business travel.", 4.7, 211),

        ("car", "Toyota", "Innova Crysta", 2022, "Pearl White", "TN59 CD4004",
         "https://images.unsplash.com/photo-1568605117036-5fe5e7bab0b7?w=800",
         '["https://images.unsplash.com/photo-1568605117036-5fe5e7bab0b7?w=800","https://images.unsplash.com/photo-1503736334956-4c8f8e92946d?w=800"]',
         250, 2000, 40000, "Diesel", "Automatic", 7,
         '["AC","7 Seats","Roof Rails","Premium Audio"]',
         1, 9.9400, 78.1400, "Thirunagar, Madurai",
         "7-seater MPV perfect for family trips and group travel.", 4.9, 87),

        ("car", "Kia", "Seltos", 2023, "Steel Silver", "TN59 CE5005",
         "https://images.unsplash.com/photo-1619767886558-efdc259cde1a?w=800",
         '["https://images.unsplash.com/photo-1619767886558-efdc259cde1a?w=800","https://images.unsplash.com/photo-1541899481282-d53bffe3c35d?w=800"]',
         200, 1600, 32000, "Petrol", "Automatic", 5,
         '["AC","Panoramic Sunroof","Bose Sound","ADAS"]',
         1, 9.9050, 78.1100, "KK Nagar, Madurai",
         "Feature-loaded SUV with panoramic sunroof and premium sound system.", 4.8, 156),

        ("car", "Mahindra", "Thar", 2022, "Rocky Beige", "TN59 CF6006",
         "https://images.unsplash.com/photo-1526726538690-5cbf956ae2fd?w=800",
         '["https://images.unsplash.com/photo-1526726538690-5cbf956ae2fd?w=800","https://images.unsplash.com/photo-1511919884226-fd3cad34687c?w=800"]',
         300, 2400, 48000, "Diesel", "Manual", 4,
         '["4x4","Removable Roof","Off-road Mode","Adventure Package"]',
         1, 9.9600, 78.0900, "Vilangudi, Madurai",
         "Rugged off-roader for adventure seekers. Perfect for weekend getaways.", 4.9, 63),
    ]

    for car in cars:
        cursor.execute("""INSERT INTO vehicles 
            (type,brand,model,year,color,plate_number,image_url,gallery,hourly_rate,daily_rate,
             monthly_rate,fuel_type,transmission,seats,features,is_available,latitude,longitude,
             location_name,description,rating,total_rides)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", car)

    # Vehicles - Bikes
    bikes = [
        ("bike", "Royal Enfield", "Classic 350", 2022, "Stealth Black", "TN59 BA1001",
         "https://images.unsplash.com/photo-1558981285-6f0c68243f60?w=800",
         '["https://images.unsplash.com/photo-1558981285-6f0c68243f60?w=800","https://images.unsplash.com/photo-1591637333184-19aa84b3e01f?w=800"]',
         60, 450, 9000, "Petrol", "Manual", 2,
         '["ABS","Trip Meter","Navigation Mount","Luggage Carrier"]',
         1, 9.9252, 78.1198, "Madurai Junction",
         "Iconic cruiser bike. Perfect for long highway rides and city touring.", 4.8, 328),

        ("bike", "Honda", "Activa 6G", 2023, "Pearl Precious White", "TN59 BB2002",
         "https://images.unsplash.com/photo-1609630875171-b1321377ee65?w=800",
         '["https://images.unsplash.com/photo-1609630875171-b1321377ee65?w=800","https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=800"]',
         40, 300, 6000, "Petrol", "Automatic", 2,
         '["CBS","LED Lights","USB Charging","Storage Space"]',
         1, 9.9312, 78.1265, "Anna Nagar, Madurai",
         "India's best-selling scooter. Easy to ride, great mileage, ideal for city use.", 4.6, 512),

        ("bike", "TVS", "Apache RTR 200", 2022, "Racing Red", "TN59 BC3003",
         "https://images.unsplash.com/photo-1568772585407-9361f9bf3a87?w=800",
         '["https://images.unsplash.com/photo-1568772585407-9361f9bf3a87?w=800","https://images.unsplash.com/photo-1558981852-426c349-c89c-6c9c91a34cfd?w=800"]',
         70, 550, 11000, "Petrol", "Manual", 2,
         '["ABS","Bluetooth","Slipper Clutch","LED DRLs"]',
         1, 9.9180, 78.1090, "Bypass Road, Madurai",
         "Sport bike with aggressive styling and thrilling performance.", 4.7, 189),

        ("bike", "Bajaj", "Pulsar NS200", 2022, "Graphite Black", "TN59 BD4004",
         "https://images.unsplash.com/photo-1571068316344-75bc76f77890?w=800",
         '["https://images.unsplash.com/photo-1571068316344-75bc76f77890?w=800"]',
         65, 500, 10000, "Petrol", "Manual", 2,
         '["ABS","Perimeter Frame","Liquid Cooled","Monoshock"]',
         1, 9.9400, 78.1400, "Thirunagar, Madurai",
         "Naked street fighter with liquid-cooled engine. Best in class performance.", 4.5, 274),

        ("bike", "Ather", "450X", 2023, "Space Grey", "TN59 BE5005",
         "https://images.unsplash.com/photo-1558618047-3c8c76ca7d13?w=800",
         '["https://images.unsplash.com/photo-1558618047-3c8c76ca7d13?w=800"]',
         55, 400, 8000, "Electric", "Automatic", 2,
         '["Touch Screen","OTA Updates","Fast Charge","Auto Hold"]',
         1, 9.9050, 78.1100, "KK Nagar, Madurai",
         "Premium electric scooter. Zero emissions, smart connected features.", 4.9, 145),

        ("bike", "Royal Enfield", "Himalayan 411", 2022, "Rock Red", "TN59 BF6006",
         "https://images.unsplash.com/photo-1609630875171-b1321377ee65?w=800",
         '["https://images.unsplash.com/photo-1609630875171-b1321377ee65?w=800"]',
         80, 600, 12000, "Petrol", "Manual", 2,
         '["ABS","GPS","Windscreen","Crash Guards"]',
         1, 9.9600, 78.0900, "Vilangudi, Madurai",
         "Adventure tourer built for Himalayan roads. GPS equipped for exploration.", 4.8, 96),
    ]

    for bike in bikes:
        cursor.execute("""INSERT INTO vehicles 
            (type,brand,model,year,color,plate_number,image_url,gallery,hourly_rate,daily_rate,
             monthly_rate,fuel_type,transmission,seats,features,is_available,latitude,longitude,
             location_name,description,rating,total_rides)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", bike)

    # Coupons
    coupons = [
        ("WELCOME20", "20% off for new users", "percent", 20, 500, 500, 1000, 0, 
         "2024-01-01", "2026-12-31"),
        ("FLAT200", "₹200 flat discount", "flat", 200, 800, 0, 500, 0, 
         "2024-01-01", "2026-12-31"),
        ("BIKE10", "10% off on bike rentals", "percent", 10, 200, 300, 2000, 0, 
         "2024-01-01", "2026-12-31"),
        ("WEEKEND30", "30% off on weekends", "percent", 30, 1000, 1000, 200, 0, 
         "2024-01-01", "2026-12-31"),
        ("MONTHLY15", "15% off on monthly rentals", "percent", 15, 5000, 3000, 500, 0, 
         "2024-01-01", "2026-12-31"),
    ]
    for c in coupons:
        cursor.execute("""INSERT OR IGNORE INTO coupons 
            (code,description,discount_type,discount_value,min_booking_amount,max_discount,
             max_uses,used_count,valid_from,valid_until)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", c)

    # Subscription plans
    plans = [
        ("Basic", "Perfect for occasional riders", 299, 30, 5, 5, 
         '["5% discount on all rentals","Priority booking","Email support"]'),
        ("Premium", "Best for frequent users", 799, 30, 15, 20, 
         '["15% discount on all rentals","Priority booking","24/7 support","Free insurance","Free pickup"]'),
        ("Elite", "Ultimate rental experience", 1499, 30, 25, -1, 
         '["25% discount on all rentals","VIP support","Free insurance","Free pickup & drop","Dedicated agent","Lounge access"]'),
    ]
    for p in plans:
        cursor.execute("""INSERT OR IGNORE INTO subscription_plans 
            (name,description,price,duration_days,discount_percent,max_bookings,features)
            VALUES (?,?,?,?,?,?,?)""", p)

    conn.commit()
    print("✅ Sample data seeded successfully!")

if __name__ == '__main__':
    init_db()
