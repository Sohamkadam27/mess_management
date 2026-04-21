// Load student dashboard
async function loadStudentDashboard() {
    try {
        // Load profile
        const profile = await apiCall('/api/student/profile');
        document.getElementById('studentName').textContent = profile.full_name;
        document.getElementById('studentRoll').textContent = profile.roll_number;
        
        // Load subscription
        const subscription = await apiCall('/api/student/subscription');
        if (subscription.has_subscription) {
            document.getElementById('subscriptionStatus').innerHTML = `
                <div class="badge badge-success">Active</div>
                <p>Expires: ${formatDate(subscription.expiry_date)}</p>
                <p>Days Left: ${subscription.days_left}</p>
                <a href="${subscription.qr_code_url}" target="_blank" class="btn btn-primary">View QR Code</a>
            `;
        } else {
            document.getElementById('subscriptionStatus').innerHTML = `
                <div class="badge badge-danger">No Active Subscription</div>
                <button class="btn btn-primary" onclick="purchaseSubscription()">Purchase Subscription</button>
            `;
        }
        
        // Load attendance
        const attendance = await apiCall('/api/student/attendance');
        
        // Today's status
        const todayHtml = attendance.today.marked ?
            `<span class="badge badge-success">✓ Marked at ${formatTime(attendance.today.time)}</span>` :
            '<span class="badge badge-danger">✗ Not marked yet</span>';
        document.getElementById('todayStatus').innerHTML = todayHtml;
        
        // Monthly stats
        document.getElementById('monthlyStats').innerHTML = `
            <div class="stat-card">
                <h3>Total Days</h3>
                <div class="stat-number">${attendance.monthly.total}</div>
            </div>
            <div class="stat-card">
                <h3>Present</h3>
                <div class="stat-number" style="color: #10b981;">${attendance.monthly.present}</div>
            </div>
            <div class="stat-card">
                <h3>Attendance %</h3>
                <div class="stat-number">${attendance.monthly.percentage}%</div>
            </div>
        `;
        
        // Recent attendance
        const tbody = document.getElementById('recentAttendance');
        if (attendance.recent.length === 0) {
            tbody.innerHTML = '<tr><td colspan="3" style="text-align: center;">No attendance records</td></tr>';
        } else {
            tbody.innerHTML = attendance.recent.map(att => `
                <tr>
                    <td>${formatDate(att.date)}</td>
                    <td>${formatTime(att.time)}</td>
                    <td><span class="badge badge-success">${att.status}</span></td>
                </tr>
            `).join('');
        }
        
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

// Purchase subscription
async function purchaseSubscription() {
    const months = prompt('Enter duration (1, 2, or 5 months):', '1');
    if (!months || ![1, 2, 5].includes(parseInt(months))) {
        showAlert('Please enter 1, 2, or 5', 'warning');
        return;
    }
    
    const method = prompt('Payment method (cash/card/upi):', 'cash');
    
    try {
        const result = await apiCall(`/api/student/subscription/purchase?months=${months}&payment_method=${method}`, {
            method: 'POST'
        });
        
        if (result.success) {
            showAlert('Subscription purchased successfully!', 'success');
            setTimeout(() => window.location.reload(), 1500);
        }
    } catch (error) {
        showAlert(error.message, 'danger');
    }
}

// Load profile
async function loadProfile() {
    try {
        const profile = await apiCall('/api/student/profile');
        
        document.getElementById('fullName').value = profile.full_name;
        document.getElementById('rollNumber').innerHTML = `<strong>${profile.roll_number}</strong>`;
        document.getElementById('department').innerHTML = `<strong>${profile.department}</strong>`;
        document.getElementById('year').innerHTML = `<strong>Year ${profile.year}</strong>`;
        document.getElementById('email').innerHTML = `<strong>${profile.email}</strong>`;
        document.getElementById('phone').value = profile.phone || '';
        document.getElementById('memberSince').innerHTML = `<strong>${formatDate(profile.created_at)}</strong>`;
        
        if (profile.profile_picture) {
            document.getElementById('profileImage').src = '/' + profile.profile_picture;
        }
        
    } catch (error) {
        console.error('Error loading profile:', error);
    }
}

// Update profile
async function updateProfile(event) {
    event.preventDefault();
    
    const formData = new FormData(event.target);
    
    try {
        const response = await fetch('/api/student/profile', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${authToken}`
            },
            body: formData
        });
        
        if (response.ok) {
            showAlert('Profile updated successfully!', 'success');
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Update failed', 'danger');
        }
    } catch (error) {
        showAlert(error.message, 'danger');
    }
}

// Upload profile photo
async function uploadPhoto(file) {
    const formData = new FormData();
    formData.append('file', file);
    
    try {
        const response = await fetch('/api/student/upload-photo', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`
            },
            body: formData
        });
        
        if (response.ok) {
            showAlert('Photo uploaded!', 'success');
            setTimeout(() => window.location.reload(), 1000);
        }
    } catch (error) {
        showAlert('Upload failed', 'danger');
    }
}

// Submit feedback
async function submitFeedback(event) {
    event.preventDefault();
    
    const formData = new FormData(event.target);
    
    try {
        const response = await fetch('/api/student/feedback', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`
            },
            body: formData
        });
        
        if (response.ok) {
            showAlert('Feedback submitted! Thank you.', 'success');
            event.target.reset();
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Submission failed', 'danger');
        }
    } catch (error) {
        showAlert(error.message, 'danger');
    }
}

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    const path = window.location.pathname;
    
    if (path === '/student/dashboard') {
        loadStudentDashboard();
        setInterval(loadStudentDashboard, 30000);
    } else if (path === '/student/profile') {
        loadProfile();
    }
});