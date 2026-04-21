let html5QrCode;
let scanning = false;

// Initialize scanner
async function startScanner() {
    const readerElement = document.getElementById('reader');
    if (!readerElement) return;
    
    html5QrCode = new Html5Qrcode("reader");
    
    const config = {
        fps: 10,
        qrbox: { width: 250, height: 250 },
        aspectRatio: 1.0
    };
    
    try {
        await html5QrCode.start(
            { facingMode: "environment" },
            config,
            onScanSuccess,
            onScanError
        );
        scanning = true;
        document.getElementById('scanStatus').innerHTML = '<span class="badge badge-success">Scanner Active</span>';
    } catch (err) {
        console.error("Unable to start scanner", err);
        document.getElementById('scanStatus').innerHTML = '<span class="badge badge-danger">Camera Error</span>';
        showManualInput();
    }
}

// Stop scanner
function stopScanner() {
    if (html5QrCode && scanning) {
        html5QrCode.stop().then(() => {
            scanning = false;
            document.getElementById('scanStatus').innerHTML = '<span class="badge badge-warning">Scanner Stopped</span>';
        }).catch(err => {
            console.error("Error stopping scanner", err);
        });
    }
}

// On successful scan
async function onScanSuccess(decodedText, decodedResult) {
    stopScanner();
    await processQRCode(decodedText);
}

// On scan error
function onScanError(errorMessage) {
    // Silent fail - scanner keeps trying
}

// Process QR code
async function processQRCode(qrData) {
    const resultDiv = document.getElementById('result');
    resultDiv.innerHTML = '<div class="spinner"></div><p style="text-align: center;">Processing...</p>';
    
    try {
        const response = await fetch('/api/qr/scan', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({ qr_data: qrData })
        });
        
        const data = await response.json();
        
        if (response.ok && data.success) {
            resultDiv.innerHTML = `
                <div class="alert alert-success">
                    <strong>✅ Attendance Marked!</strong><br>
                    Student: ${data.student_name}<br>
                    Time: ${data.time}<br>
                    Date: ${data.date}<br>
                    Subscription: ${data.days_left} days left
                </div>
            `;
            playSuccessSound();
            loadTodayStatus();
            
            // Auto restart scanner after 3 seconds
            setTimeout(() => {
                resultDiv.innerHTML = '';
                startScanner();
            }, 3000);
            
        } else if (data.already_marked) {
            resultDiv.innerHTML = `
                <div class="alert alert-warning">
                    <strong>⚠️ Already Marked!</strong><br>
                    ${data.message}
                </div>
            `;
            setTimeout(() => {
                resultDiv.innerHTML = '';
                startScanner();
            }, 2000);
        } else {
            resultDiv.innerHTML = `
                <div class="alert alert-danger">
                    <strong>❌ Failed!</strong><br>
                    ${data.detail || 'Unknown error'}
                </div>
            `;
            setTimeout(() => {
                resultDiv.innerHTML = '';
                startScanner();
            }, 2000);
        }
        
    } catch (error) {
        resultDiv.innerHTML = `
            <div class="alert alert-danger">
                <strong>❌ Error!</strong><br>
                ${error.message}
            </div>
        `;
        setTimeout(() => {
            resultDiv.innerHTML = '';
            startScanner();
        }, 2000);
    }
}

// Manual QR input
function showManualInput() {
    const manualDiv = document.getElementById('manualInput');
    manualDiv.style.display = manualDiv.style.display === 'none' ? 'block' : 'none';
}

async function processManualQR() {
    const qrText = document.getElementById('qrText').value;
    if (!qrText) {
        showAlert('Please enter QR code data', 'warning');
        return;
    }
    
    stopScanner();
    await processQRCode(qrText);
}

// Load today's attendance status
async function loadTodayStatus() {
    try {
        const attendance = await apiCall('/api/student/attendance');
        const statusDiv = document.getElementById('todayStatus');
        
        if (attendance.today.marked) {
            statusDiv.innerHTML = `
                <div class="alert alert-success">
                    ✅ Attendance marked today at ${formatTime(attendance.today.time)}
                </div>
            `;
        } else {
            statusDiv.innerHTML = `
                <div class="alert alert-warning">
                    ⚠️ Attendance not marked yet today
                </div>
            `;
        }
        
        // Load subscription info
        const subscription = await apiCall('/api/student/subscription');
        const subDiv = document.getElementById('subscriptionInfo');
        
        if (subscription.has_subscription) {
            subDiv.innerHTML = `
                <div class="card">
                    <h3>Subscription Details</h3>
                    <p>Status: <span class="badge badge-success">Active</span></p>
                    <p>Expires: ${formatDate(subscription.expiry_date)}</p>
                    <p>Days Left: <strong>${subscription.days_left}</strong></p>
                    <a href="${subscription.qr_code_url}" target="_blank" class="btn btn-primary">Download QR Code</a>
                </div>
            `;
        } else {
            subDiv.innerHTML = `
                <div class="card">
                    <h3>No Active Subscription</h3>
                    <p>Please purchase a subscription to mark attendance</p>
                    <button class="btn btn-primary" onclick="window.location.href='/student/dashboard'">
                        Purchase Now
                    </button>
                </div>
            `;
        }
        
    } catch (error) {
        console.error('Error loading status:', error);
    }
}

// Play success sound
function playSuccessSound() {
    const audio = new Audio('data:audio/wav;base64,U3RlYWx0aCBzdWNjZXNz');
    audio.play().catch(e => console.log('Audio not supported'));
}

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    if (window.location.pathname === '/attendance/scan') {
        startScanner();
        loadTodayStatus();
        setInterval(loadTodayStatus, 10000);
    }
});