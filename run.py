import uvicorn

if __name__ == "__main__":
    print("=" * 60)
    print("🍽️ GCEK Mess Management System")
    print("=" * 60)
    print("📱 Web Interface: http://localhost:8000")
    print("👨‍💼 Admin Login: http://localhost:8000/admin/dashboard")
    print("📷 QR Scanner: http://localhost:8000/attendance/scan")
    print("=" * 60)
    
    # Import app from app module
    from app import app
    
    # Run with app object
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_level="info"
    )