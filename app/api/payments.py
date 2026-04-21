from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, date, timedelta
from typing import Optional
import json
import logging
import secrets
import hashlib

from ..database import get_db
from ..core.auth import get_current_student, get_current_admin
from ..services.email_service import send_payment_confirmation

router = APIRouter()
logger = logging.getLogger(__name__)

class PaymentRequest(BaseModel):
    student_id: int
    months: int
    amount: float
    payment_method: str = 'cash'
    transaction_id: Optional[str] = None

@router.post("/create")
async def create_payment(
    payment_req: PaymentRequest,
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Create a new payment/subscription (Admin only)"""
    if payment_req.months not in [1, 2, 5]:
        raise HTTPException(400, "Invalid subscription duration")
    
    # Get student details
    student = db.execute(
        text("SELECT roll_number, full_name, email FROM students WHERE id = :id"),
        {"id": payment_req.student_id}
    ).first()
    
    if not student:
        raise HTTPException(404, "Student not found")
    
    # Check existing active subscription
    active = db.execute(
        text("""
            SELECT id, expiry_date FROM subscriptions 
            WHERE student_id = :id AND expiry_date >= CURDATE()
            ORDER BY expiry_date DESC LIMIT 1
        """),
        {"id": payment_req.student_id}
    ).first()
    
    start_date = date.today()
    expiry_date = start_date + timedelta(days=30 * payment_req.months)
    
    # If has active subscription, extend from expiry date
    if active:
        start_date = active[1] + timedelta(days=1)
        expiry_date = start_date + timedelta(days=30 * payment_req.months)
    
    # Generate unique transaction ID
    transaction_id = payment_req.transaction_id or f"TXN_{datetime.now().strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}"
    
    # Create subscription
    subscription_result = db.execute(
        text("""
            INSERT INTO subscriptions 
            (student_id, roll_number, student_name, months, amount_paid, 
             payment_method, payment_status, start_date, expiry_date, created_by)
            VALUES (:sid, :roll, :name, :months, :amount, :method, 'paid', :start, :expiry, :admin_id)
        """),
        {
            "sid": payment_req.student_id,
            "roll": student[0],
            "name": student[1],
            "months": payment_req.months,
            "amount": payment_req.amount,
            "method": payment_req.payment_method,
            "start": start_date,
            "expiry": expiry_date,
            "admin_id": current_admin['id']
        }
    )
    subscription_id = subscription_result.lastrowid
    
    # Create payment transaction record
    db.execute(
        text("""
            INSERT INTO payment_transactions 
            (subscription_id, student_id, amount, payment_method, transaction_id, payment_status)
            VALUES (:sub_id, :sid, :amount, :method, :txn_id, 'paid')
        """),
        {
            "sub_id": subscription_id,
            "sid": payment_req.student_id,
            "amount": payment_req.amount,
            "method": payment_req.payment_method,
            "txn_id": transaction_id
        }
    )
    
    db.commit()
    
    # Send email notification
    await send_payment_confirmation(student[1], student[2], payment_req.months, expiry_date, payment_req.amount)
    
    return {
        "message": "Payment processed successfully",
        "subscription_id": subscription_id,
        "transaction_id": transaction_id,
        "start_date": str(start_date),
        "expiry_date": str(expiry_date),
        "amount": payment_req.amount
    }

@router.post("/student/purchase")
async def student_purchase_subscription(
    months: int,
    payment_method: str = 'cash',
    current_student: dict = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    """Student self-purchase subscription"""
    if months not in [1, 2, 5]:
        raise HTTPException(400, "Invalid subscription duration")
    
    # Calculate amount (example pricing)
    pricing = {1: 1500, 2: 2800, 5: 6500}
    amount = pricing[months]
    
    # Get student details
    student = db.execute(
        text("SELECT roll_number, full_name, email FROM students WHERE id = :id"),
        {"id": current_student['id']}
    ).first()
    
    # Check existing subscription
    active = db.execute(
        text("""
            SELECT id, expiry_date FROM subscriptions 
            WHERE student_id = :id AND expiry_date >= CURDATE()
            ORDER BY expiry_date DESC LIMIT 1
        """),
        {"id": current_student['id']}
    ).first()
    
    start_date = date.today()
    expiry_date = start_date + timedelta(days=30 * months)
    
    if active:
        start_date = active[1] + timedelta(days=1)
        expiry_date = start_date + timedelta(days=30 * months)
    
    # Generate QR code
    from ..services.qr_service import generate_qr_code
    qr_path, qr_data = generate_qr_code(current_student['id'], student[0], student[1])
    
    # Create subscription
    subscription_result = db.execute(
        text("""
            INSERT INTO subscriptions 
            (student_id, roll_number, student_name, months, amount_paid, 
             payment_method, payment_status, start_date, expiry_date, 
             qr_code_path, qr_code_data)
            VALUES (:sid, :roll, :name, :months, :amount, :method, 'paid', 
                    :start, :expiry, :qr_path, :qr_data)
        """),
        {
            "sid": current_student['id'],
            "roll": student[0],
            "name": student[1],
            "months": months,
            "amount": amount,
            "method": payment_method,
            "start": start_date,
            "expiry": expiry_date,
            "qr_path": qr_path,
            "qr_data": qr_data
        }
    )
    subscription_id = subscription_result.lastrowid
    
    # Create payment record
    transaction_id = f"TXN_{datetime.now().strftime('%Y%m%d%H%M%S')}_{current_student['id']}"
    db.execute(
        text("""
            INSERT INTO payment_transactions 
            (subscription_id, student_id, amount, payment_method, transaction_id, payment_status)
            VALUES (:sub_id, :sid, :amount, :method, :txn_id, 'paid')
        """),
        {
            "sub_id": subscription_id,
            "sid": current_student['id'],
            "amount": amount,
            "method": payment_method,
            "txn_id": transaction_id
        }
    )
    
    db.commit()
    
    # Send confirmation email
    await send_payment_confirmation(student[1], student[2], months, expiry_date, amount)
    
    return {
        "success": True,
        "message": "Subscription purchased successfully",
        "subscription_id": subscription_id,
        "transaction_id": transaction_id,
        "start_date": str(start_date),
        "expiry_date": str(expiry_date),
        "amount": amount,
        "qr_code_url": f"/{qr_path}",
        "qr_data": qr_data
    }

@router.get("/transactions")
async def get_payment_transactions(
    current_admin: dict = Depends(get_current_admin),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0
):
    """Get all payment transactions (Admin only)"""
    results = db.execute(
        text("""
            SELECT 
                pt.id, pt.transaction_id, pt.amount, pt.payment_method, 
                pt.payment_status, pt.created_at,
                s.roll_number, s.full_name, s.email,
                sub.months, sub.start_date, sub.expiry_date
            FROM payment_transactions pt
            JOIN students s ON pt.student_id = s.id
            JOIN subscriptions sub ON pt.subscription_id = sub.id
            ORDER BY pt.created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        {"limit": limit, "offset": offset}
    ).fetchall()
    
    transactions = []
    for row in results:
        transactions.append({
            "id": row[0],
            "transaction_id": row[1],
            "amount": float(row[2]),
            "payment_method": row[3],
            "status": row[4],
            "created_at": str(row[5]),
            "student": {
                "roll_number": row[6],
                "name": row[7],
                "email": row[8]
            },
            "subscription": {
                "months": row[9],
                "start_date": str(row[10]),
                "expiry_date": str(row[11])
            }
        })
    
    # Get total count
    total = db.execute(text("SELECT COUNT(*) FROM payment_transactions")).scalar()
    
    return {
        "transactions": transactions,
        "total": total,
        "limit": limit,
        "offset": offset
    }