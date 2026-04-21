from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from datetime import datetime, date, timedelta
from typing import Optional, List
from pydantic import BaseModel
import calendar
import logging

from ..database import get_db
from ..core.auth import get_current_student, get_current_admin

router = APIRouter()
logger = logging.getLogger(__name__)

class BulkAttendance(BaseModel):
    date: str
    student_ids: List[int]
    status: str = 'present'

@router.post("/mark/{student_id}")
async def mark_attendance_manual(
    student_id: int,
    status: str = 'present',
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Manually mark attendance (Admin only)"""
    today = date.today()
    
    # Check if already marked
    existing = db.execute(
        text("SELECT id FROM attendance WHERE student_id = :sid AND attendance_date = :date"),
        {"sid": student_id, "date": today}
    ).first()
    
    if existing:
        raise HTTPException(400, "Attendance already marked for today")
    
    now = datetime.now()
    db.execute(
        text("""
            INSERT INTO attendance (student_id, attendance_date, attendance_time, status, marked_by)
            VALUES (:sid, :date, :time, :status, :admin_id)
        """),
        {
            "sid": student_id,
            "date": today,
            "time": now.strftime("%H:%M:%S"),
            "status": status,
            "admin_id": current_admin['id']
        }
    )
    db.commit()
    
    return {"message": f"Attendance marked as {status}", "student_id": student_id}

@router.post("/bulk")
async def bulk_mark_attendance(
    bulk_data: BulkAttendance,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Bulk mark attendance for multiple students"""
    marked_count = 0
    already_marked = 0
    
    for student_id in bulk_data.student_ids:
        # Check if already marked
        existing = db.execute(
            text("SELECT id FROM attendance WHERE student_id = :sid AND attendance_date = :date"),
            {"sid": student_id, "date": bulk_data.date}
        ).first()
        
        if not existing:
            db.execute(
                text("""
                    INSERT INTO attendance (student_id, attendance_date, attendance_time, status, marked_by)
                    VALUES (:sid, :date, NOW(), :status, :admin_id)
                """),
                {
                    "sid": student_id,
                    "date": bulk_data.date,
                    "status": bulk_data.status,
                    "admin_id": current_admin['id']
                }
            )
            marked_count += 1
        else:
            already_marked += 1
    
    db.commit()
    
    return {
        "message": f"Bulk attendance completed",
        "marked": marked_count,
        "already_marked": already_marked,
        "total": len(bulk_data.student_ids)
    }

@router.get("/today")
async def get_today_attendance(
    current_student: dict = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    """Check today's attendance status for student"""
    today = date.today()
    
    result = db.execute(
        text("""
            SELECT attendance_time, status, 
                   (SELECT expiry_date FROM subscriptions 
                    WHERE student_id = :sid AND expiry_date >= CURDATE() 
                    ORDER BY expiry_date DESC LIMIT 1) as expiry_date
            FROM attendance 
            WHERE student_id = :sid AND attendance_date = :date
        """),
        {"sid": current_student['id'], "date": today}
    ).first()
    
    # Check subscription status
    subscription = db.execute(
        text("""
            SELECT expiry_date, DATEDIFF(expiry_date, CURDATE()) as days_left
            FROM subscriptions 
            WHERE student_id = :sid AND expiry_date >= CURDATE() 
            ORDER BY expiry_date DESC LIMIT 1
        """),
        {"sid": current_student['id']}
    ).first()
    
    has_subscription = subscription is not None
    days_left = subscription[1] if subscription else 0
    
    if result:
        return {
            "marked": True,
            "time": str(result[0]),
            "status": result[1],
            "has_subscription": has_subscription,
            "subscription_days_left": days_left
        }
    
    return {
        "marked": False,
        "has_subscription": has_subscription,
        "subscription_days_left": days_left
    }

@router.get("/history")
async def get_attendance_history(
    current_student: dict = Depends(get_current_student),
    db: Session = Depends(get_db),
    month: Optional[int] = None,
    year: Optional[int] = None
):
    """Get student's attendance history with monthly view"""
    if not month:
        month = date.today().month
    if not year:
        year = date.today().year
    
    # Get attendance for the month
    results = db.execute(
        text("""
            SELECT attendance_date, attendance_time, status
            FROM attendance
            WHERE student_id = :sid 
            AND MONTH(attendance_date) = :month 
            AND YEAR(attendance_date) = :year
            ORDER BY attendance_date ASC
        """),
        {"sid": current_student['id'], "month": month, "year": year}
    ).fetchall()
    
    # Create calendar view
    num_days = calendar.monthrange(year, month)[1]
    attendance_map = {row[0].day: {"time": str(row[1]), "status": row[2]} for row in results}
    
    calendar_data = []
    for day in range(1, num_days + 1):
        date_obj = date(year, month, day)
        calendar_data.append({
            "day": day,
            "date": str(date_obj),
            "is_weekend": date_obj.weekday() >= 5,
            "attendance": attendance_map.get(day)
        })
    
    # Get statistics
    stats = db.execute(
        text("""
            SELECT 
                COUNT(*) as total_days,
                SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) as present_days,
                SUM(CASE WHEN status = 'late' THEN 1 ELSE 0 END) as late_days
            FROM attendance
            WHERE student_id = :sid 
            AND MONTH(attendance_date) = :month 
            AND YEAR(attendance_date) = :year
        """),
        {"sid": current_student['id'], "month": month, "year": year}
    ).first()
    
    total = stats[0] or 0
    present = stats[1] or 0
    late = stats[2] or 0
    
    return {
        "year": year,
        "month": month,
        "month_name": calendar.month_name[month],
        "calendar": calendar_data,
        "statistics": {
            "total_days": total,
            "present_days": present,
            "late_days": late,
            "absent_days": total - present,
            "attendance_percentage": round((present / total * 100) if total > 0 else 0, 2)
        }
    }

@router.get("/admin/daily/{date_str}")
async def get_daily_attendance_report(
    date_str: str,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get complete attendance report for a date (Admin only)"""
    # Validate date
    try:
        report_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except:
        raise HTTPException(400, "Invalid date format. Use YYYY-MM-DD")
    
    # Get all students with their attendance
    results = db.execute(
        text("""
            SELECT 
                s.id, s.roll_number, s.full_name, s.department, s.year,
                a.attendance_time, a.status, a.marked_by,
                CASE WHEN sub.id IS NOT NULL AND sub.expiry_date >= :date THEN 1 ELSE 0 END as has_subscription
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id AND a.attendance_date = :date
            LEFT JOIN subscriptions sub ON s.id = sub.student_id 
                AND sub.expiry_date >= :date AND sub.payment_status = 'paid'
            WHERE s.is_active = 1
            GROUP BY s.id
            ORDER BY s.roll_number
        """),
        {"date": report_date}
    ).fetchall()
    
    attendance_list = []
    present_count = 0
    late_count = 0
    absent_count = 0
    no_subscription_count = 0
    
    for row in results:
        is_present = row[5] is not None
        status = row[6] if row[6] else 'absent'
        has_subscription = row[7] == 1
        
        if is_present:
            present_count += 1
            if status == 'late':
                late_count += 1
        else:
            absent_count += 1
        
        if not has_subscription:
            no_subscription_count += 1
        
        attendance_list.append({
            "student_id": row[0],
            "roll_number": row[1],
            "name": row[2],
            "department": row[3],
            "year": row[4],
            "time": str(row[5]) if row[5] else None,
            "status": status,
            "has_subscription": has_subscription
        })
    
    total_students = len(attendance_list)
    
    return {
        "date": date_str,
        "day_name": report_date.strftime("%A"),
        "total_students": total_students,
        "present": present_count,
        "absent": absent_count,
        "late": late_count,
        "no_subscription": no_subscription_count,
        "attendance_percentage": round((present_count / total_students * 100) if total_students > 0 else 0, 2),
        "students": attendance_list
    }

@router.get("/admin/monthly/{year}/{month}")
async def get_monthly_attendance_summary(
    year: int,
    month: int,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Get monthly attendance summary (Admin only)"""
    # Get daily attendance counts
    results = db.execute(
        text("""
            SELECT 
                attendance_date,
                COUNT(*) as total_present,
                SUM(CASE WHEN status = 'late' THEN 1 ELSE 0 END) as late_count
            FROM attendance
            WHERE YEAR(attendance_date) = :year AND MONTH(attendance_date) = :month
            GROUP BY attendance_date
            ORDER BY attendance_date
        """),
        {"year": year, "month": month}
    ).fetchall()
    
    daily_data = {}
    for row in results:
        daily_data[str(row[0])] = {
            "present": row[1],
            "late": row[2]
        }
    
    # Get total students
    total_students = db.execute(
        text("SELECT COUNT(*) FROM students WHERE is_active = 1")
    ).scalar()
    
    return {
        "year": year,
        "month": month,
        "month_name": calendar.month_name[month],
        "total_students": total_students,
        "daily_attendance": daily_data
    }