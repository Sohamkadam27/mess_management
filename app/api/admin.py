from fastapi import APIRouter, Depends, HTTPException, Query, Form
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
import json
import logging
import hashlib

from ..database import get_db
from ..core.auth import get_current_admin

router = APIRouter()
logger = logging.getLogger(__name__)

def hash_password(password: str) -> str:
    """Hash password using SHA256"""
    return hashlib.sha256(password.encode()).hexdigest()

@router.get("/dashboard/stats")
async def get_dashboard_stats(
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get all dashboard statistics"""
    today = date.today()
    week_ago = today - timedelta(days=7)
    month_ago = today - timedelta(days=30)
    
    # Student statistics
    student_stats = db.execute(
        text("""
            SELECT 
                COUNT(*) as total_students,
                SUM(CASE WHEN created_at >= :week_ago THEN 1 ELSE 0 END) as new_this_week,
                SUM(CASE WHEN created_at >= :month_ago THEN 1 ELSE 0 END) as new_this_month
            FROM students
            WHERE is_active = 1
        """),
        {"week_ago": week_ago, "month_ago": month_ago}
    ).first()
    
    # Today's attendance
    today_attendance = db.execute(
        text("""
            SELECT 
                COUNT(*) as total_present,
                SUM(CASE WHEN status = 'late' THEN 1 ELSE 0 END) as late_count
            FROM attendance
            WHERE attendance_date = :today
        """),
        {"today": today}
    ).first()
    
    total_students = student_stats[0] or 0
    present_today = today_attendance[0] or 0
    
    # Active subscriptions
    subscription_stats = db.execute(
        text("""
            SELECT 
                COUNT(*) as active_subscriptions,
                SUM(CASE WHEN expiry_date <= DATE_ADD(CURDATE(), INTERVAL 7 DAY) THEN 1 ELSE 0 END) as expiring_soon,
                SUM(CASE WHEN expiry_date < CURDATE() THEN 1 ELSE 0 END) as expired
            FROM subscriptions
            WHERE payment_status = 'paid'
        """)
    ).first()
    
    # Revenue statistics
    revenue_stats = db.execute(
        text("""
            SELECT 
                SUM(CASE WHEN DATE(created_at) = CURDATE() THEN amount ELSE 0 END) as today,
                SUM(CASE WHEN DATE(created_at) >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) THEN amount ELSE 0 END) as this_week,
                SUM(CASE WHEN MONTH(created_at) = MONTH(CURDATE()) THEN amount ELSE 0 END) as this_month
            FROM payment_transactions
            WHERE payment_status = 'paid'
        """)
    ).first()
    
    # Feedback statistics
    feedback_stats = db.execute(
        text("""
            SELECT 
                COUNT(*) as total_feedback,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN priority = 'high' AND status = 'pending' THEN 1 ELSE 0 END) as high_priority
            FROM feedback
        """)
    ).first()
    
    # Department wise distribution
    departments = db.execute(
        text("""
            SELECT department, COUNT(*) as count
            FROM students
            WHERE is_active = 1
            GROUP BY department
            ORDER BY count DESC
            LIMIT 5
        """)
    ).fetchall()
    
    return {
        "students": {
            "total": total_students,
            "new_this_week": student_stats[1] or 0,
            "new_this_month": student_stats[2] or 0
        },
        "attendance": {
            "total_students": total_students,
            "present_today": present_today,
            "absent_today": total_students - present_today,
            "attendance_percentage": round((present_today / total_students * 100) if total_students > 0 else 0, 2),
            "late_today": today_attendance[1] or 0
        },
        "subscriptions": {
            "active": subscription_stats[0] or 0,
            "expiring_soon": subscription_stats[1] or 0,
            "expired": subscription_stats[2] or 0
        },
        "revenue": {
            "today": float(revenue_stats[0] or 0),
            "this_week": float(revenue_stats[1] or 0),
            "this_month": float(revenue_stats[2] or 0)
        },
        "feedback": {
            "total": feedback_stats[0] or 0,
            "pending": feedback_stats[1] or 0,
            "high_priority": feedback_stats[2] or 0
        },
        "department_distribution": [
            {"department": row[0], "count": row[1]} for row in departments
        ],
        "last_updated": datetime.now().isoformat()
    }

@router.get("/dashboard/attendance-trend")
async def get_attendance_trend(
    days: int = 30,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get attendance trend for last N days"""
    results = db.execute(
        text("""
            SELECT 
                attendance_date,
                COUNT(*) as present_count,
                SUM(CASE WHEN status = 'late' THEN 1 ELSE 0 END) as late_count
            FROM attendance
            WHERE attendance_date >= DATE_SUB(CURDATE(), INTERVAL :days DAY)
            GROUP BY attendance_date
            ORDER BY attendance_date ASC
        """),
        {"days": days}
    ).fetchall()
    
    trend_data = []
    for row in results:
        trend_data.append({
            "date": str(row[0]),
            "present": row[1],
            "late": row[2]
        })
    
    return {
        "days": days,
        "data": trend_data
    }

@router.get("/students-with-attendance")
async def get_students_with_attendance(
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get all students with today's attendance status"""
    today = date.today()
    
    results = db.execute(
        text("""
            SELECT 
                s.id, s.full_name, s.roll_number, s.email, s.department, 
                s.year, s.phone, s.is_active, s.created_at,
                a.status as today_status,
                a.attendance_time as today_time,
                CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= CURDATE() 
                     THEN 1 ELSE 0 END as has_active_subscription,
                sub.expiry_date as subscription_expiry
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id AND a.attendance_date = :today
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= CURDATE() AND sub.payment_status = 'paid'
            GROUP BY s.id
            ORDER BY s.roll_number
        """),
        {"today": today}
    ).fetchall()
    
    students = []
    for row in results:
        students.append({
            "id": row[0],
            "full_name": row[1],
            "roll_number": row[2],
            "email": row[3],
            "department": row[4],
            "year": row[5],
            "phone": row[6],
            "is_active": row[7],
            "created_at": str(row[8]) if row[8] else None,
            "today_status": row[9] or "absent",
            "today_time": str(row[10]) if row[10] else None,
            "has_active_subscription": row[11] == 1,
            "subscription_expiry": str(row[12]) if row[12] else None
        })
    
    return {"students": students}

@router.get("/student-attendance/{student_id}")
async def get_student_attendance_history(
    student_id: int,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get attendance history for a specific student"""
    results = db.execute(
        text("""
            SELECT 
                attendance_date as date,
                attendance_time as time,
                status
            FROM attendance
            WHERE student_id = :student_id
            ORDER BY attendance_date DESC
            LIMIT 30
        """),
        {"student_id": student_id}
    ).fetchall()
    
    attendance = []
    for row in results:
        attendance.append({
            "date": str(row[0]),
            "time": str(row[1]) if row[1] else None,
            "status": row[2] or "absent"
        })
    
    return {"attendance": attendance}

@router.get("/students")
async def get_all_students(
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db),
    search: Optional[str] = None,
    department: Optional[str] = None,
    year: Optional[int] = None,
    limit: int = 100,
    offset: int = 0
):
    """Get all students with filters"""
    query = """
        SELECT 
            s.id, s.roll_number, s.full_name, s.department, s.year, 
            s.email, s.phone, s.is_active, s.created_at,
            CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= CURDATE() 
                 THEN 1 ELSE 0 END as has_active_subscription,
            sub.expiry_date as subscription_expiry
        FROM students s
        LEFT JOIN subscriptions sub ON s.id = sub.student_id 
            AND sub.expiry_date >= CURDATE() AND sub.payment_status = 'paid'
        WHERE 1=1
    """
    params = {}
    
    if search:
        query += " AND (s.roll_number LIKE :search OR s.full_name LIKE :search OR s.email LIKE :search)"
        params["search"] = f"%{search}%"
    
    if department:
        query += " AND s.department = :dept"
        params["dept"] = department
    
    if year:
        query += " AND s.year = :year"
        params["year"] = year
    
    query += " GROUP BY s.id ORDER BY s.roll_number LIMIT :limit OFFSET :offset"
    params["limit"] = limit
    params["offset"] = offset
    
    results = db.execute(text(query), params).fetchall()
    
    students = []
    for row in results:
        students.append({
            "id": row[0],
            "roll_number": row[1],
            "full_name": row[2],
            "department": row[3],
            "year": row[4],
            "email": row[5],
            "phone": row[6],
            "is_active": row[7],
            "created_at": str(row[8]) if row[8] else None,
            "has_active_subscription": row[9] == 1,
            "subscription_expiry": str(row[10]) if row[10] else None
        })
    
    # Get total count
    count_query = "SELECT COUNT(*) FROM students WHERE 1=1"
    if search:
        count_query += f" AND (roll_number LIKE '%{search}%' OR full_name LIKE '%{search}%' OR email LIKE '%{search}%')"
    if department:
        count_query += f" AND department = '{department}'"
    if year:
        count_query += f" AND year = {year}"
    
    total = db.execute(text(count_query)).scalar()
    
    return {
        "students": students,
        "total": total,
        "limit": limit,
        "offset": offset
    }

@router.post("/students")
async def add_student(
    full_name: str = Form(...),
    roll_number: str = Form(...),
    email: str = Form(...),
    department: str = Form(...),
    year: int = Form(...),
    phone: str = Form(None),
    password: str = Form(...),
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Add a new student"""
    # Check if student exists
    existing = db.execute(
        text("SELECT id FROM students WHERE roll_number = :roll OR email = :email"),
        {"roll": roll_number, "email": email}
    ).first()
    
    if existing:
        raise HTTPException(400, "Student with this roll number or email already exists")
    
    # Generate QR code
    qr_code = f"STUDENT:{roll_number}:"
    
    # Insert student
    password_hash = hash_password(password)
    result = db.execute(
        text("""
            INSERT INTO students (full_name, roll_number, email, department, year, phone, password_hash, qr_code)
            VALUES (:name, :roll, :email, :dept, :year, :phone, :pwd, :qr)
        """),
        {
            "name": full_name,
            "roll": roll_number,
            "email": email,
            "dept": department,
            "year": year,
            "phone": phone,
            "pwd": password_hash,
            "qr": qr_code
        }
    )
    
    student_id = result.lastrowid
    
    # Update QR code with actual ID
    db.execute(
        text("UPDATE students SET qr_code = CONCAT(:qr_prefix, :roll, ':', :id) WHERE id = :id"),
        {"qr_prefix": "STUDENT:", "roll": roll_number, "id": student_id}
    )
    
    db.commit()
    
    return {"message": "Student added successfully", "student_id": student_id}

@router.put("/students/{student_id}/toggle-status")
async def toggle_student_status(
    student_id: int,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Activate/deactivate student account"""
    student = db.execute(
        text("SELECT is_active FROM students WHERE id = :id"),
        {"id": student_id}
    ).first()
    
    if not student:
        raise HTTPException(404, "Student not found")
    
    new_status = not student[0]
    db.execute(
        text("UPDATE students SET is_active = :status WHERE id = :id"),
        {"status": new_status, "id": student_id}
    )
    db.commit()
    
    return {
        "message": f"Student {'activated' if new_status else 'deactivated'} successfully",
        "is_active": new_status
    }

@router.delete("/students/{student_id}")
async def delete_student(
    student_id: int,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Delete a student permanently"""
    # Get student info first
    student = db.execute(
        text("SELECT id, full_name, roll_number FROM students WHERE id = :id"),
        {"id": student_id}
    ).first()
    
    if not student:
        raise HTTPException(404, "Student not found")
    
    # Delete student (cascade will delete related records)
    db.execute(
        text("DELETE FROM students WHERE id = :id"),
        {"id": student_id}
    )
    db.commit()
    
    return {
        "message": f"Student {student[1]} ({student[2]}) has been deleted successfully",
        "student_id": student_id
    }

@router.post("/attendance/mark")
async def mark_attendance_manual(
    student_id: int,
    date_str: str,
    status: str = "present",
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Manually mark attendance for a student"""
    # Check if already marked
    existing = db.execute(
        text("SELECT id FROM attendance WHERE student_id = :sid AND attendance_date = :date"),
        {"sid": student_id, "date": date_str}
    ).first()
    
    if existing:
        raise HTTPException(400, "Attendance already marked for this date")
    
    # Check if student has active subscription
    subscription = db.execute(
        text("""
            SELECT id FROM subscriptions 
            WHERE student_id = :sid AND expiry_date >= :date AND payment_status = 'paid'
        """),
        {"sid": student_id, "date": date_str}
    ).first()
    
    if not subscription:
        raise HTTPException(400, "Student has no active subscription")
    
    # Mark attendance
    current_time = datetime.now().strftime("%H:%M:%S")
    db.execute(
        text("""
            INSERT INTO attendance (student_id, attendance_date, attendance_time, status, marked_by)
            VALUES (:sid, :date, :time, :status, :admin_id)
        """),
        {
            "sid": student_id,
            "date": date_str,
            "time": current_time,
            "status": status,
            "admin_id": current_admin["id"]
        }
    )
    db.commit()
    
    return {"message": "Attendance marked successfully"}

@router.get("/attendance/{date_str}")
async def get_attendance_by_date(
    date_str: str,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get attendance for a specific date"""
    results = db.execute(
        text("""
            SELECT 
                s.id, s.roll_number, s.full_name as name, s.department,
                a.attendance_time as time, a.status,
                CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= :date THEN 1 ELSE 0 END as has_subscription
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id AND a.attendance_date = :date
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= :date AND sub.payment_status = 'paid'
            WHERE s.is_active = 1
            GROUP BY s.id
            ORDER BY s.roll_number
        """),
        {"date": date_str}
    ).fetchall()
    
    students = []
    present_count = 0
    
    for row in results:
        is_present = row[5] is not None
        if is_present:
            present_count += 1
        
        students.append({
            "id": row[0],
            "roll_number": row[1],
            "name": row[2],
            "department": row[3],
            "time": str(row[4]) if row[4] else None,
            "status": row[5] or "absent",
            "has_subscription": bool(row[6])
        })
    
    total_students = len(students)
    
    return {
        "date": date_str,
        "total": total_students,
        "present": present_count,
        "absent": total_students - present_count,
        "percentage": round((present_count / total_students * 100) if total_students > 0 else 0, 2),
        "students": students
    }

@router.get("/subscriptions")
async def get_all_subscriptions(
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get all subscriptions with student details"""
    results = db.execute(
        text("""
            SELECT 
                s.roll_number, s.full_name,
                sub.months, sub.amount_paid, 
                sub.start_date, sub.expiry_date,
                DATEDIFF(sub.expiry_date, CURDATE()) as days_left,
                sub.payment_status
            FROM subscriptions sub
            JOIN students s ON sub.student_id = s.id
            WHERE sub.payment_status = 'paid'
            ORDER BY sub.expiry_date ASC
        """)
    ).fetchall()
    
    subscriptions = []
    for row in results:
        subscriptions.append({
            "roll_number": row[0],
            "full_name": row[1],
            "months": row[2],
            "amount_paid": float(row[3]),
            "start_date": str(row[4]),
            "expiry_date": str(row[5]),
            "days_left": row[6],
            "payment_status": row[7]
        })
    
    return {"subscriptions": subscriptions}

@router.post("/subscriptions/create")
async def create_subscription(
    student_id: int,
    months: int,
    amount: float,
    payment_method: str = "cash",
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Create a new subscription for a student"""
    if months not in [1, 2, 5]:
        raise HTTPException(400, "Invalid subscription duration")
    
    # Get student details
    student = db.execute(
        text("SELECT roll_number, full_name FROM students WHERE id = :id"),
        {"id": student_id}
    ).first()
    
    if not student:
        raise HTTPException(404, "Student not found")
    
    # Check existing active subscription
    active = db.execute(
        text("""
            SELECT expiry_date FROM subscriptions 
            WHERE student_id = :sid AND expiry_date >= CURDATE() AND payment_status = 'paid'
            ORDER BY expiry_date DESC LIMIT 1
        """),
        {"sid": student_id}
    ).first()
    
    start_date = date.today()
    expiry_date = start_date + timedelta(days=30 * months)
    
    if active:
        start_date = active[0] + timedelta(days=1)
        expiry_date = start_date + timedelta(days=30 * months)
    
    # Create subscription
    result = db.execute(
        text("""
            INSERT INTO subscriptions 
            (student_id, roll_number, student_name, months, amount_paid, 
             payment_method, payment_status, start_date, expiry_date)
            VALUES (:sid, :roll, :name, :months, :amount, :method, 'paid', :start, :expiry)
        """),
        {
            "sid": student_id,
            "roll": student[0],
            "name": student[1],
            "months": months,
            "amount": amount,
            "method": payment_method,
            "start": start_date,
            "expiry": expiry_date
        }
    )
    
    subscription_id = result.lastrowid
    
    # Create payment record
    transaction_id = f"TXN_{datetime.now().strftime('%Y%m%d%H%M%S')}_{student_id}"
    db.execute(
        text("""
            INSERT INTO payment_transactions 
            (subscription_id, student_id, amount, payment_method, transaction_id, payment_status)
            VALUES (:sub_id, :sid, :amount, :method, :txn, 'paid')
        """),
        {
            "sub_id": subscription_id,
            "sid": student_id,
            "amount": amount,
            "method": payment_method,
            "txn": transaction_id
        }
    )
    
    db.commit()
    
    return {
        "message": "Subscription created successfully",
        "subscription_id": subscription_id,
        "start_date": str(start_date),
        "expiry_date": str(expiry_date)
    }

@router.get("/reports/expiring-subscriptions")
async def get_expiring_subscriptions(
    days: int = 7,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get subscriptions expiring in next N days"""
    results = db.execute(
        text("""
            SELECT 
                s.roll_number, s.full_name, s.email, s.phone, s.department,
                sub.expiry_date, sub.months, sub.amount_paid,
                DATEDIFF(sub.expiry_date, CURDATE()) as days_left
            FROM subscriptions sub
            JOIN students s ON sub.student_id = s.id
            WHERE sub.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL :days DAY)
            AND sub.payment_status = 'paid'
            ORDER BY sub.expiry_date ASC
        """),
        {"days": days}
    ).fetchall()
    
    subscriptions = []
    for row in results:
        subscriptions.append({
            "roll_number": row[0],
            "name": row[1],
            "email": row[2],
            "phone": row[3],
            "department": row[4],
            "expiry_date": str(row[5]),
            "months": row[6],
            "amount_paid": float(row[7]),
            "days_left": row[8]
        })
    
    return {
        "subscriptions": subscriptions,
        "count": len(subscriptions),
        "days_threshold": days
    }

@router.post("/send-notification")
async def send_notification_to_students(
    title: str,
    message: str,
    student_ids: Optional[List[int]] = None,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Send notification to students"""
    if student_ids:
        # Send to specific students
        for student_id in student_ids:
            db.execute(
                text("""
                    INSERT INTO notifications (student_id, title, message, type, created_by, status)
                    VALUES (:sid, :title, :msg, 'admin', :admin_id, 'pending')
                """),
                {"sid": student_id, "title": title, "msg": message, "admin_id": current_admin['id']}
            )
    else:
        # Send to all active students
        db.execute(
            text("""
                INSERT INTO notifications (student_id, title, message, type, created_by, status)
                SELECT id, :title, :msg, 'admin', :admin_id, 'pending'
                FROM students WHERE is_active = 1
            """),
            {"title": title, "msg": message, "admin_id": current_admin['id']}
        )
    
    db.commit()
    
    return {"message": "Notifications queued successfully", "recipients": len(student_ids) if student_ids else "all"}