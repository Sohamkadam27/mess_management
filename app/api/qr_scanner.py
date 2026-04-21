from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, date, time
from typing import Optional
import logging
import json

from ..database import get_db
from ..core.auth import get_current_student, get_current_admin
from ..services.qr_service import verify_qr_code, generate_qr_code

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/scan")
async def scan_qr_code(
    request: Request,
    db: Session = Depends(get_db)
):
    """Scan QR code for attendance marking"""
    try:
        data = await request.json()
        qr_data = data.get('qr_data')
        scanner_type = data.get('scanner_type', 'student')  # 'student' or 'admin'
        
        if not qr_data:
            raise HTTPException(400, "QR data required")
        
        # Verify QR code
        verification = verify_qr_code(qr_data)
        if not verification['valid']:
            # Log failed attempt
            db.execute(
                text("""
                    INSERT INTO qr_code_logs (student_id, qr_code_data, status, error_message, ip_address)
                    VALUES (NULL, :qr_data, 'failed', :error, :ip)
                """),
                {"qr_data": qr_data[:255], "error": verification['error'], "ip": request.client.host}
            )
            db.commit()
            raise HTTPException(401, verification['error'])
        
        student_id = verification['student_id']
        today = date.today()
        
        # Get student info
        student = db.execute(
            text("SELECT roll_number, full_name, is_active FROM students WHERE id = :id"),
            {"id": student_id}
        ).first()
        
        if not student or not student[2]:
            raise HTTPException(404, "Student not found or inactive")
        
        # Check if already marked attendance today
        existing = db.execute(
            text("""
                SELECT id, attendance_time, status FROM attendance 
                WHERE student_id = :id AND attendance_date = :date
            """),
            {"id": student_id, "date": today}
        ).first()
        
        if existing:
            return {
                "success": False,
                "already_marked": True,
                "message": f"Attendance already marked at {existing[1]}",
                "time": str(existing[1]),
                "status": existing[2]
            }
        
        # Check subscription
        subscription = db.execute(
            text("""
                SELECT id, expiry_date, months, amount_paid 
                FROM subscriptions 
                WHERE student_id = :id AND expiry_date >= CURDATE() 
                AND payment_status = 'paid'
                ORDER BY expiry_date DESC LIMIT 1
            """),
            {"id": student_id}
        ).first()
        
        if not subscription:
            raise HTTPException(403, "No active subscription found. Please purchase a subscription.")
        
        # Get attendance settings
        settings = db.execute(
            text("SELECT start_time, end_time, late_mark_after FROM attendance_settings LIMIT 1")
        ).first()
        
        current_time = datetime.now().time()
        status = 'present'
        
        if settings and current_time > settings[2]:
            status = 'late'
        
        # Mark attendance
        now = datetime.now()
        result = db.execute(
            text("""
                INSERT INTO attendance (student_id, attendance_date, attendance_time, status, qr_code_used, ip_address)
                VALUES (:id, :date, :time, :status, :qr_data, :ip)
            """),
            {
                "id": student_id,
                "date": today,
                "time": now.strftime("%H:%M:%S"),
                "status": status,
                "qr_data": qr_data[:255],
                "ip": request.client.host
            }
        )
        
        # Log successful scan
        db.execute(
            text("""
                INSERT INTO qr_code_logs (student_id, qr_code_data, scanned_at, ip_address, status)
                VALUES (:sid, :qr_data, NOW(), :ip, 'success')
            """),
            {"sid": student_id, "qr_data": qr_data[:255], "ip": request.client.host}
        )
        
        db.commit()
        
        days_left = (subscription[1] - today).days
        
        return {
            "success": True,
            "message": f"Attendance marked successfully ({status})",
            "student_name": student[1],
            "roll_number": student[0],
            "time": now.strftime("%H:%M:%S"),
            "date": str(today),
            "status": status,
            "subscription_days_left": days_left,
            "subscription_expiry": str(subscription[1])
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"QR scan error: {str(e)}")
        db.rollback()
        raise HTTPException(500, f"Failed to process QR code: {str(e)}")

@router.get("/generate/{student_id}")
async def generate_student_qr(
    student_id: int,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Generate QR code for student (Admin only)"""
    student = db.execute(
        text("SELECT id, roll_number, full_name FROM students WHERE id = :id"),
        {"id": student_id}
    ).first()
    
    if not student:
        raise HTTPException(404, "Student not found")
    
    qr_path, qr_data = generate_qr_code(student[0], student[1], student[2])
    
    # Update student's QR code
    db.execute(
        text("UPDATE students SET profile_picture = :qr WHERE id = :id"),
        {"qr": qr_path, "id": student_id}
    )
    db.commit()
    
    return {
        "qr_code_url": f"/{qr_path}",
        "qr_data": qr_data,
        "student_id": student[0],
        "roll_number": student[1]
    }

@router.get("/my-qr")
async def get_my_qr(
    current_student: dict = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    """Get current student's QR code"""
    # Check if subscription exists
    subscription = db.execute(
        text("""
            SELECT qr_code_path, qr_code_data FROM subscriptions 
            WHERE student_id = :id AND expiry_date >= CURDATE()
            ORDER BY expiry_date DESC LIMIT 1
        """),
        {"id": current_student['id']}
    ).first()
    
    if not subscription:
        # Generate new QR if no active subscription
        student = db.execute(
            text("SELECT roll_number, full_name FROM students WHERE id = :id"),
            {"id": current_student['id']}
        ).first()
        
        qr_path, qr_data = generate_qr_code(current_student['id'], student[0], student[1])
        
        return {
            "has_active_subscription": False,
            "qr_code_url": f"/{qr_path}",
            "qr_data": qr_data,
            "message": "Generate QR after purchasing subscription"
        }
    
    return {
        "has_active_subscription": True,
        "qr_code_url": f"/{subscription[0]}",
        "qr_data": subscription[1]
    }