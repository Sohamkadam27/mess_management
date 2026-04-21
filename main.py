"""
GCEK Mess Management System - Complete with Barcode/QR and Meal Tracking
"""

from fastapi import FastAPI, Depends, HTTPException, Request, Form, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from datetime import datetime, timedelta, date
from typing import Optional, List
import os
import json
import logging
import hashlib
import qrcode
from io import BytesIO
import base64

# ==================== SETUP ====================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
import mysql.connector
from mysql.connector import pooling

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "Soh@mk@d@m27",
    "database": "gcek_mess_db",
}

try:
    pool = pooling.MySQLConnectionPool(pool_name="mypool", pool_size=5, **DB_CONFIG)
    logger.info("✅ Database connected successfully")
except Exception as e:
    pool = None
    logger.error(f"❌ Database Error: {e}")

def get_db():
    if not pool:
        raise HTTPException(500, "Database not connected")
    return pool.get_connection()

# ==================== SECURITY ====================
from jose import jwt
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

SECRET_KEY = "your-secret-key-change-this-2024"
ALGORITHM = "HS256"

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return hash_password(plain_password) == hashed_password

security = HTTPBearer()

def create_token(data: dict):
    data["exp"] = datetime.utcnow() + timedelta(minutes=60)
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(t):
    try: 
        return jwt.decode(t, SECRET_KEY, algorithms=[ALGORITHM])
    except: 
        return None

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    data = decode_token(credentials.credentials)
    if not data:
        raise HTTPException(401, "Invalid token")
    return data

async def get_current_student(current_user: dict = Depends(get_current_user)):
    if current_user.get("type") != "student":
        raise HTTPException(403, "Student access required")
    return current_user

async def get_current_admin(current_user: dict = Depends(get_current_user)):
    if current_user.get("type") != "admin":
        raise HTTPException(403, "Admin access required")
    return current_user

# ==================== CREATE APP ====================
app = FastAPI(title="GCEK Mess Management System")

# Add CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create directories
os.makedirs("static/barcodes", exist_ok=True)
os.makedirs("static/qrcodes", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("templates", exist_ok=True)
os.makedirs("uploads", exist_ok=True)

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

# ==================== MODELS ====================
class StudentRegister(BaseModel):
    full_name: str
    roll_number: str
    email: str
    department: str
    year: int
    phone: Optional[str] = None
    password: str

class StudentLogin(BaseModel):
    roll_number: str
    password: str

class AdminLogin(BaseModel):
    username: str
    password: str

class AdminRegister(BaseModel):
    username: str
    email: str
    full_name: str
    password: str

class MealAttendance(BaseModel):
    roll_number: str
    meal_type: str
    date: Optional[str] = None

# ==================== PAGE ROUTES ====================
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})

@app.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    return templates.TemplateResponse("admin_dashboard.html", {"request": request})

@app.get("/admin/students", response_class=HTMLResponse)
async def manage_students_page(request: Request):
    return templates.TemplateResponse("manage_students.html", {"request": request})

@app.get("/admin/attendance", response_class=HTMLResponse)
async def manage_attendance_page(request: Request):
    return templates.TemplateResponse("manage_attendance.html", {"request": request})

@app.get("/admin/subscriptions", response_class=HTMLResponse)
async def manage_subscriptions_page(request: Request):
    return templates.TemplateResponse("manage_subscriptions.html", {"request": request})

@app.get("/admin/billing", response_class=HTMLResponse)
async def admin_billing(request: Request):
    return templates.TemplateResponse("admin_billing.html", {"request": request})

@app.get("/student/dashboard", response_class=HTMLResponse)
async def student_dashboard(request: Request):
    return templates.TemplateResponse("student_dashboard.html", {"request": request})

@app.get("/student/barcode", response_class=HTMLResponse)
async def student_barcode_page(request: Request):
    return templates.TemplateResponse("student_barcode.html", {"request": request})

@app.get("/student/bill", response_class=HTMLResponse)
async def student_bill_page(request: Request):
    return templates.TemplateResponse("student_bill.html", {"request": request})

@app.get("/attendance/scan", response_class=HTMLResponse)
async def qr_scanner_page(request: Request):
    return templates.TemplateResponse("qr_scanner.html", {"request": request})

@app.get("/student/profile", response_class=HTMLResponse)
async def student_profile(request: Request):
    return templates.TemplateResponse("profile.html", {"request": request})

# ==================== AUTH API ====================
@app.post("/api/auth/register")
async def register_student(data: StudentRegister):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT id FROM students WHERE roll_number = %s OR email = %s", 
                      (data.roll_number, data.email))
        if cursor.fetchone():
            raise HTTPException(400, "Student with this roll number or email already exists")
        
        password_hash = hash_password(data.password)
        
        cursor.execute("""
            INSERT INTO students (full_name, roll_number, email, department, year, phone, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (data.full_name, data.roll_number, data.email, data.department, 
              data.year, data.phone, password_hash))
        
        student_id = cursor.lastrowid
        
        # Generate barcode
        barcode_data = f"MESS{str(student_id).zfill(6)}"
        cursor.execute("UPDATE students SET barcode = %s WHERE id = %s", (barcode_data, student_id))
        
        conn.commit()
        
        return {"message": "Registration successful! Please login.", "student_id": student_id}
    
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

@app.post("/api/auth/login/student")
async def login_student(data: StudentLogin):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT id, full_name, password_hash, is_active, barcode FROM students WHERE roll_number = %s", 
                      (data.roll_number,))
        student = cursor.fetchone()
        
        if not student or not verify_password(data.password, student["password_hash"]):
            raise HTTPException(401, "Invalid credentials")
        
        if not student["is_active"]:
            raise HTTPException(403, "Account deactivated. Please contact admin.")
        
        token = create_token({"sub": str(student["id"]), "type": "student", "roll": data.roll_number})
        
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_type": "student",
            "user_id": student["id"],
            "name": student["full_name"],
            "barcode": student["barcode"]
        }
    finally:
        cursor.close()
        conn.close()

@app.post("/api/auth/login/admin")
async def login_admin(data: AdminLogin):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT id, username, full_name, password_hash FROM admins WHERE username = %s", (data.username,))
        admin = cursor.fetchone()
        
        if not admin or not verify_password(data.password, admin["password_hash"]):
            raise HTTPException(401, "Invalid credentials")
        
        token = create_token({"sub": str(admin["id"]), "type": "admin", "username": data.username})
        
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_type": "admin",
            "user_id": admin["id"],
            "name": admin["full_name"] if admin["full_name"] else admin["username"]
        }
    finally:
        cursor.close()
        conn.close()

@app.post("/api/admin/register")
async def register_admin(data: AdminRegister, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT id FROM admins WHERE username = %s OR email = %s", 
                      (data.username, data.email))
        if cursor.fetchone():
            raise HTTPException(400, "Admin with this username or email already exists")
        
        password_hash = hash_password(data.password)
        cursor.execute("""
            INSERT INTO admins (username, email, full_name, password_hash)
            VALUES (%s, %s, %s, %s)
        """, (data.username, data.email, data.full_name, password_hash))
        
        conn.commit()
        return {"message": "Admin created successfully", "admin_id": cursor.lastrowid}
    
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

# ==================== SUBSCRIPTION MANAGEMENT API ====================

@app.get("/api/admin/subscriptions")
async def get_all_subscriptions(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("""
            SELECT 
                s.roll_number, 
                s.full_name, 
                sub.months, 
                sub.amount_paid, 
                sub.start_date, 
                sub.expiry_date,
                DATEDIFF(sub.expiry_date, CURDATE()) as days_left,
                sub.payment_status
            FROM subscriptions sub
            JOIN students s ON sub.student_id = s.id
            WHERE sub.payment_status = 'paid'
            ORDER BY sub.expiry_date ASC
        """)
        
        subscriptions = cursor.fetchall()
        for sub in subscriptions:
            sub["start_date"] = str(sub["start_date"])
            sub["expiry_date"] = str(sub["expiry_date"])
            sub["amount_paid"] = float(sub["amount_paid"])
        
        return {"subscriptions": subscriptions}
    finally:
        cursor.close()
        conn.close()

@app.post("/api/payments/create")
async def create_payment(data: dict, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        student_id = data.get("student_id")
        months = data.get("months")
        amount = data.get("amount")
        payment_method = data.get("payment_method")
        
        if not all([student_id, months, amount, payment_method]):
            raise HTTPException(400, "Missing required fields")
        
        cursor.execute("SELECT roll_number, full_name FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        
        if not student:
            raise HTTPException(404, "Student not found")
        
        cursor.execute("""
            SELECT expiry_date FROM subscriptions 
            WHERE student_id = %s AND expiry_date >= CURDATE() AND payment_status = 'paid'
            ORDER BY expiry_date DESC LIMIT 1
        """, (student_id,))
        active = cursor.fetchone()
        
        start_date = date.today()
        expiry_date = start_date + timedelta(days=30 * months)
        
        if active:
            start_date = active["expiry_date"] + timedelta(days=1)
            expiry_date = start_date + timedelta(days=30 * months)
        
        cursor.execute("""
            INSERT INTO subscriptions 
            (student_id, roll_number, student_name, months, amount_paid, 
             payment_method, payment_status, start_date, expiry_date)
            VALUES (%s, %s, %s, %s, %s, %s, 'paid', %s, %s)
        """, (student_id, student["roll_number"], student["full_name"], months, amount,
              payment_method, start_date, expiry_date))
        
        subscription_id = cursor.lastrowid
        
        transaction_id = f"TXN_{datetime.now().strftime('%Y%m%d%H%M%S')}_{student_id}"
        cursor.execute("""
            INSERT INTO payment_transactions 
            (subscription_id, student_id, amount, payment_method, transaction_id, payment_status)
            VALUES (%s, %s, %s, %s, %s, 'paid')
        """, (subscription_id, student_id, amount, payment_method, transaction_id))
        
        conn.commit()
        
        return {
            "message": "Subscription created successfully",
            "subscription_id": subscription_id,
            "transaction_id": transaction_id,
            "start_date": str(start_date),
            "expiry_date": str(expiry_date)
        }
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

# ==================== MEAL ATTENDANCE API (Admin) ====================

@app.post("/api/admin/mark-attendance-by-roll")
async def mark_attendance_by_roll(data: dict, current_user: dict = Depends(get_current_admin)):
    """Mark attendance using roll number (manual entry or barcode scan)"""
    roll_number = data.get("roll_number")
    meal_type = data.get("meal_type", "lunch")
    
    if not roll_number:
        raise HTTPException(400, "Roll number required")
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT id, full_name FROM students WHERE roll_number = %s AND is_active = 1", (roll_number,))
        student = cursor.fetchone()
        
        if not student:
            raise HTTPException(404, "Student not found")
        
        student_id = student[0]
        today = date.today()
        
        cursor.execute("""
            SELECT id FROM meal_attendance 
            WHERE student_id = %s AND attendance_date = %s AND meal_type = %s
        """, (student_id, today, meal_type))
        
        if cursor.fetchone():
            raise HTTPException(400, f"{meal_type} already marked for this student today")
        
        cursor.execute("""
            INSERT INTO meal_attendance (student_id, attendance_date, meal_type, status, marked_by)
            VALUES (%s, %s, %s, 'present', %s)
        """, (student_id, today, meal_type, current_user["id"]))
        
        conn.commit()
        
        return {
            "success": True,
            "message": f"{meal_type} marked for {student[1]}",
            "student_name": student[1],
            "roll_number": roll_number
        }
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

@app.get("/api/admin/today-attendance")
async def get_today_attendance_admin(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        today = date.today()
        
        cursor.execute("""
            SELECT 
                s.roll_number,
                s.full_name,
                s.department,
                ma.meal_type,
                ma.attendance_time
            FROM meal_attendance ma
            JOIN students s ON ma.student_id = s.id
            WHERE ma.attendance_date = %s
            ORDER BY ma.attendance_time DESC
        """, (today,))
        
        attendance = cursor.fetchall()
        
        for record in attendance:
            record["attendance_time"] = str(record["attendance_time"]) if record["attendance_time"] else None
        
        return {"attendance": attendance}
    except Exception as e:
        logger.error(f"Error in get_today_attendance_admin: {e}")
        return {"attendance": []}
    finally:
        cursor.close()
        conn.close()

# ==================== ATTENDANCE MANAGEMENT API ====================

@app.get("/api/admin/attendance/{date_str}")
async def get_attendance_by_date(date_str: str, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("""
            SELECT 
                s.id,
                s.roll_number, 
                s.full_name as name, 
                s.department,
                a.attendance_time as time, 
                COALESCE(a.status, 'absent') as status,
                CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= %s THEN 1 ELSE 0 END as has_subscription
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id AND a.attendance_date = %s
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= %s AND sub.payment_status = 'paid'
            WHERE s.is_active = 1
            ORDER BY s.roll_number
        """, (date_str, date_str, date_str))
        
        students = cursor.fetchall()
        present_count = sum(1 for s in students if s['status'] == 'present')
        
        return {
            "date": date_str,
            "total": len(students),
            "present": present_count,
            "absent": len(students) - present_count,
            "percentage": round((present_count / len(students) * 100) if students else 0, 2),
            "students": students
        }
    finally:
        cursor.close()
        conn.close()

@app.post("/api/admin/attendance/mark")
async def mark_attendance_manual(data: dict, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        student_id = data.get("student_id")
        date_str = data.get("date_str")
        status = data.get("status", "present")
        
        if not student_id or not date_str:
            raise HTTPException(400, "Missing required fields")
        
        cursor.execute("SELECT id FROM attendance WHERE student_id = %s AND attendance_date = %s", (student_id, date_str))
        if cursor.fetchone():
            raise HTTPException(400, "Attendance already marked for this date")
        
        cursor.execute("SELECT id FROM subscriptions WHERE student_id = %s AND expiry_date >= %s AND payment_status = 'paid'", (student_id, date_str))
        if not cursor.fetchone():
            raise HTTPException(400, "Student has no active subscription")
        
        current_time = datetime.now().strftime("%H:%M:%S")
        cursor.execute("""
            INSERT INTO attendance (student_id, attendance_date, attendance_time, status, marked_by)
            VALUES (%s, %s, %s, %s, %s)
        """, (student_id, date_str, current_time, status, int(current_user["sub"])))
        
        conn.commit()
        return {"message": "Attendance marked successfully"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

# ==================== QR CODE API ====================

@app.post("/api/qr/scan")
async def scan_qr_code(data: dict, current_user: dict = Depends(get_current_student)):
    qr_data = data.get("qr_data")
    
    if not qr_data:
        raise HTTPException(400, "QR data required")
    
    try:
        parts = qr_data.split(':')
        if len(parts) == 3 and parts[0] == "STUDENT":
            student_id = int(parts[2])
        else:
            raise HTTPException(401, "Invalid QR code")
    except:
        raise HTTPException(401, "Invalid QR code")
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        today = date.today()
        cursor.execute("SELECT id FROM attendance WHERE student_id = %s AND attendance_date = %s", (student_id, today))
        if cursor.fetchone():
            return {"success": False, "already_marked": True, "message": "Attendance already marked today"}
        
        cursor.execute("SELECT expiry_date FROM subscriptions WHERE student_id = %s AND expiry_date >= CURDATE() AND payment_status = 'paid' LIMIT 1", (student_id,))
        subscription = cursor.fetchone()
        
        if not subscription:
            raise HTTPException(403, "No active subscription")
        
        now = datetime.now()
        cursor.execute("INSERT INTO attendance (student_id, attendance_date, attendance_time, status) VALUES (%s, %s, %s, 'present')", (student_id, today, now.strftime("%H:%M:%S")))
        
        conn.commit()
        
        return {
            "success": True,
            "message": "Attendance marked successfully",
            "time": now.strftime("%H:%M:%S"),
            "date": str(today)
        }
    finally:
        cursor.close()
        conn.close()

# ==================== ATTENDANCE API (Student) ====================
@app.get("/api/attendance/today")
async def get_today_attendance(current_user: dict = Depends(get_current_student)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        student_id = int(current_user["sub"])
        today = date.today()
        
        # Get today's meal attendance
        cursor.execute("""
            SELECT meal_type, attendance_time, status 
            FROM meal_attendance 
            WHERE student_id = %s AND attendance_date = %s
        """, (student_id, today))
        
        meals = cursor.fetchall()
        
        for meal in meals:
            meal["attendance_time"] = str(meal["attendance_time"]) if meal["attendance_time"] else None
        
        # Get subscription info
        cursor.execute("""
            SELECT DATEDIFF(expiry_date, CURDATE()) as days_left 
            FROM subscriptions 
            WHERE student_id = %s AND expiry_date >= CURDATE() AND payment_status = 'paid'
            ORDER BY expiry_date DESC LIMIT 1
        """, (student_id,))
        subscription = cursor.fetchone()
        
        return {
            "marked": len(meals) > 0,
            "meals": meals,
            "meal_count": len(meals),
            "has_subscription": subscription is not None,
            "days_left": subscription["days_left"] if subscription else 0
        }
    except Exception as e:
        logger.error(f"Error in get_today_attendance: {e}")
        return {
            "marked": False,
            "meals": [],
            "meal_count": 0,
            "has_subscription": False,
            "days_left": 0
        }
    finally:
        cursor.close()
        conn.close()

# ==================== SUBSCRIPTION API ====================
@app.post("/api/subscription/purchase")
async def purchase_subscription(months: int, payment_method: str = "cash", current_user: dict = Depends(get_current_student)):
    if months not in [1, 2, 5]:
        raise HTTPException(400, "Invalid duration")
    
    pricing = {1: 1500, 2: 2800, 5: 6500}
    amount = pricing[months]
    student_id = int(current_user["sub"])
    
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT roll_number, full_name FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        
        # Check existing subscription
        cursor.execute("""
            SELECT expiry_date FROM subscriptions 
            WHERE student_id = %s AND expiry_date >= CURDATE() AND payment_status = 'paid'
            ORDER BY expiry_date DESC LIMIT 1
        """, (student_id,))
        active = cursor.fetchone()
        
        start_date = date.today()
        expiry_date = start_date + timedelta(days=30 * months)
        
        if active:
            start_date = active["expiry_date"] + timedelta(days=1)
            expiry_date = start_date + timedelta(days=30 * months)
        
        cursor.execute("""
            INSERT INTO subscriptions (student_id, roll_number, student_name, months, amount_paid, 
                                     payment_method, payment_status, start_date, expiry_date)
            VALUES (%s, %s, %s, %s, %s, %s, 'paid', %s, %s)
        """, (student_id, student["roll_number"], student["full_name"], months, amount,
              payment_method, start_date, expiry_date))
        
        conn.commit()
        
        return {
            "success": True,
            "message": "Subscription purchased successfully",
            "start_date": str(start_date),
            "expiry_date": str(expiry_date),
            "amount": amount
        }
    finally:
        cursor.close()
        conn.close()

@app.get("/api/subscription/status")
async def get_subscription_status(current_user: dict = Depends(get_current_student)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        student_id = int(current_user["sub"])
        cursor.execute("""
            SELECT months, amount_paid, start_date, expiry_date, DATEDIFF(expiry_date, CURDATE()) as days_left
            FROM subscriptions
            WHERE student_id = %s AND expiry_date >= CURDATE() AND payment_status = 'paid'
            ORDER BY expiry_date DESC LIMIT 1
        """, (student_id,))
        sub = cursor.fetchone()
        
        if not sub:
            return {"has_subscription": False}
        
        return {
            "has_subscription": True,
            "months": sub["months"],
            "amount": float(sub["amount_paid"]),
            "start_date": str(sub["start_date"]),
            "expiry_date": str(sub["expiry_date"]),
            "days_left": sub["days_left"]
        }
    finally:
        cursor.close()
        conn.close()

# ==================== STUDENT BARCODE API ====================
@app.get("/api/student/my-barcode")
async def get_student_barcode(current_user: dict = Depends(get_current_student)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        student_id = int(current_user["sub"])
        
        cursor.execute("SELECT id, full_name, roll_number, barcode FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        
        if not student:
            raise HTTPException(404, "Student not found")
        
        # Generate barcode image using QR code
        barcode_value = student["barcode"] if student["barcode"] else f"MESS{str(student_id).zfill(6)}"
        
        # Create QR code
        qr = qrcode.make(barcode_value)
        buffered = BytesIO()
        qr.save(buffered, format="PNG")
        qr_base64 = base64.b64encode(buffered.getvalue()).decode()
        
        return {
            "barcode": barcode_value,
            "barcode_image": f"data:image/png;base64,{qr_base64}",
            "full_name": student["full_name"],
            "roll_number": student["roll_number"]
        }
    finally:
        cursor.close()
        conn.close()

# ==================== ADMIN API ====================
@app.get("/api/admin/stats")
async def get_admin_stats(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT COUNT(*) as total FROM students WHERE is_active = 1")
        students = cursor.fetchone()
        
        today = date.today()
        
        # Meal attendance counts
        cursor.execute("SELECT COUNT(*) as total FROM meal_attendance WHERE attendance_date = %s", (today,))
        total_meals = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) as count FROM meal_attendance WHERE attendance_date = %s AND meal_type = 'breakfast'", (today,))
        breakfast = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) as count FROM meal_attendance WHERE attendance_date = %s AND meal_type = 'lunch'", (today,))
        lunch = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) as count FROM meal_attendance WHERE attendance_date = %s AND meal_type = 'dinner'", (today,))
        dinner = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) as active FROM subscriptions WHERE expiry_date >= CURDATE() AND payment_status = 'paid'")
        subscriptions = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) as total FROM admins")
        admins = cursor.fetchone()
        
        cursor.execute("SELECT COALESCE(SUM(amount), 0) as revenue FROM payment_transactions WHERE MONTH(created_at) = MONTH(CURDATE()) AND payment_status = 'paid'")
        revenue = cursor.fetchone()
        
        return {
            "total_students": students["total"],
            "today_meals": total_meals["total"] if total_meals else 0,
            "breakfast_count": breakfast["count"] if breakfast else 0,
            "lunch_count": lunch["count"] if lunch else 0,
            "dinner_count": dinner["count"] if dinner else 0,
            "active_subscriptions": subscriptions["active"] or 0,
            "total_admins": admins["total"],
            "monthly_revenue": float(revenue["revenue"]) if revenue else 0
        }
    finally:
        cursor.close()
        conn.close()

@app.get("/api/admin/students")
async def get_all_students(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("""
            SELECT s.id, s.full_name, s.roll_number, s.email, s.department, 
                   s.year, s.phone, s.is_active, s.created_at, s.barcode,
                   CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= CURDATE() 
                        THEN 1 ELSE 0 END as has_subscription,
                   sub.expiry_date as subscription_expiry
            FROM students s
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= CURDATE() AND sub.payment_status = 'paid'
            GROUP BY s.id
            ORDER BY s.roll_number
        """)
        students = cursor.fetchall()
        
        for s in students:
            if s.get("created_at"):
                s["created_at"] = str(s["created_at"])
            if s.get("subscription_expiry"):
                s["subscription_expiry"] = str(s["subscription_expiry"])
        
        return {"students": students}
    finally:
        cursor.close()
        conn.close()

@app.get("/api/admin/students-with-attendance")
async def get_students_with_attendance(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        today = date.today()
        
        cursor.execute("""
            SELECT s.id, s.full_name, s.roll_number, s.email, s.department, 
                   s.year, s.phone, s.is_active, s.created_at,
                   COALESCE(a.status, 'absent') as today_status,
                   a.attendance_time as today_time,
                   CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= CURDATE() 
                        THEN 1 ELSE 0 END as has_active_subscription,
                   sub.expiry_date as subscription_expiry
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id AND a.attendance_date = %s
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= CURDATE() AND sub.payment_status = 'paid'
            GROUP BY s.id
            ORDER BY s.roll_number
        """, (today,))
        
        students = cursor.fetchall()
        
        for s in students:
            if s.get("created_at"):
                s["created_at"] = str(s["created_at"])
            if s.get("subscription_expiry"):
                s["subscription_expiry"] = str(s["subscription_expiry"])
            s["today_time"] = str(s["today_time"]) if s.get("today_time") else None
        
        return {"students": students}
    finally:
        cursor.close()
        conn.close()

@app.get("/api/admin/student-attendance/{student_id}")
async def get_student_attendance_history(student_id: int, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("""
            SELECT attendance_date as date, attendance_time as time, status
            FROM attendance
            WHERE student_id = %s
            ORDER BY attendance_date DESC
            LIMIT 30
        """, (student_id,))
        
        attendance = cursor.fetchall()
        
        for record in attendance:
            record["date"] = str(record["date"])
            record["time"] = str(record["time"]) if record["time"] else None
        
        return {"attendance": attendance}
    finally:
        cursor.close()
        conn.close()

@app.post("/api/admin/students")
async def add_student(
    full_name: str = Form(...),
    roll_number: str = Form(...),
    email: str = Form(...),
    department: str = Form(...),
    year: int = Form(...),
    phone: str = Form(None),
    password: str = Form(...),
    current_user: dict = Depends(get_current_admin)
):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT id FROM students WHERE roll_number = %s OR email = %s", (roll_number, email))
        if cursor.fetchone():
            raise HTTPException(400, "Student already exists")
        
        password_hash = hash_password(password)
        
        cursor.execute("""
            INSERT INTO students (full_name, roll_number, email, department, year, phone, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (full_name, roll_number, email, department, year, phone, password_hash))
        
        student_id = cursor.lastrowid
        barcode = f"MESS{str(student_id).zfill(6)}"
        cursor.execute("UPDATE students SET barcode = %s WHERE id = %s", (barcode, student_id))
        
        conn.commit()
        
        return {"message": "Student added successfully", "student_id": student_id}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

@app.put("/api/admin/students/{student_id}/toggle")
async def toggle_student_status(student_id: int, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT is_active FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        
        if not student:
            raise HTTPException(404, "Student not found")
        
        new_status = not student[0]
        cursor.execute("UPDATE students SET is_active = %s WHERE id = %s", (new_status, student_id))
        conn.commit()
        
        return {"message": f"Student {'activated' if new_status else 'deactivated'}"}
    finally:
        cursor.close()
        conn.close()

@app.delete("/api/admin/students/{student_id}")
async def delete_student(student_id: int, current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT id, full_name, roll_number FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        
        if not student:
            raise HTTPException(404, "Student not found")
        
        cursor.execute("DELETE FROM students WHERE id = %s", (student_id,))
        conn.commit()
        
        return {"message": "Student deleted successfully"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

@app.get("/api/admin/admins")
async def get_all_admins(current_user: dict = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT id, username, email, full_name, created_at FROM admins ORDER BY created_at")
        admins = cursor.fetchall()
        
        for a in admins:
            if a.get("created_at"):
                a["created_at"] = str(a["created_at"])
        
        return {"admins": admins}
    finally:
        cursor.close()
        conn.close()

@app.delete("/api/admin/admins/{admin_id}")
async def delete_admin(admin_id: int, current_user: dict = Depends(get_current_admin)):
    if int(current_user["sub"]) == admin_id:
        raise HTTPException(400, "Cannot delete your own account")
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("DELETE FROM admins WHERE id = %s", (admin_id,))
        conn.commit()
        return {"message": "Admin deleted successfully"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        cursor.close()
        conn.close()

# ==================== HEALTH CHECK ====================
@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "timestamp": datetime.now().isoformat(),
        "database": "connected" if pool else "disconnected"
    }

# ==================== UPDATE DATABASE PASSWORDS ====================
def update_passwords():
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE admins SET password_hash = %s WHERE username = %s", 
                      (hash_password("admin123"), "admin"))
        cursor.execute("UPDATE students SET password_hash = %s WHERE roll_number = %s", 
                      (hash_password("student123"), "CS2021001"))
        cursor.execute("UPDATE students SET password_hash = %s WHERE roll_number = %s", 
                      (hash_password("student123"), "CS2024001"))
        conn.commit()
        logger.info("✅ Passwords updated to SHA256")
    except Exception as e:
        logger.error(f"Error updating passwords: {e}")
    finally:
        cursor.close()
        conn.close()

try:
    update_passwords()
except:
    pass

# ==================== RUN THE APP ====================
if __name__ == "__main__":
    import uvicorn
    
    print("=" * 60)
    print("🍽️ GCEK Mess Management System")
    print("=" * 60)
    print(f"📱 Web Interface: http://localhost:8000")
    print(f"👨‍💼 Admin Login: http://localhost:8000/admin/dashboard")
    print(f"📝 Student Register: http://localhost:8000/register")
    print(f"🎫 Student Barcode: http://localhost:8000/student/barcode")
    print(f"📷 QR Scanner: http://localhost:8000/attendance/scan")
    print(f"📚 API Docs: http://localhost:8000/docs")
    print("=" * 60)
    print("\n🔑 Default Login Credentials:")
    print("   Admin:    username='admin', password='admin123'")
    print("   Student:  roll_number='CS2021001', password='student123'")
    print("=" * 60)
    
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)