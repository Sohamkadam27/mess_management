// Load dashboard stats
async function loadDashboardStats() {
    try {
        const stats = await apiCall('/api/admin/stats');
        
        document.getElementById('totalStudents').textContent = stats.total_students;
        document.getElementById('todayAttendance').textContent = stats.today_attendance;
        document.getElementById('activeSubscriptions').textContent = stats.active_subscriptions;
        document.getElementById('monthlyRevenue').textContent = `₹${stats.monthly_revenue.toLocaleString()}`;
        document.getElementById('pendingFeedback').textContent = stats.pending_compliments || 0;
        
        // Calculate attendance percentage
        const percentage = stats.total_students > 0 
            ? ((stats.today_attendance / stats.total_students) * 100).toFixed(1)
            : 0;
        document.getElementById('attendancePercentage').textContent = `${percentage}%`;
        
    } catch (error) {
        console.error('Error loading stats:', error);
    }
}

// Load students list
async function loadStudents(search = '') {
    const url = search ? `/api/admin/students?search=${encodeURIComponent(search)}` : '/api/admin/students';
    
    try {
        const data = await apiCall(url);
        const tbody = document.getElementById('studentsTableBody');
        
        if (!data.students || data.students.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">No students found</td></tr>';
            return;
        }
        
        tbody.innerHTML = data.students.map(student => `
            <tr>
                <td>${student.roll_number}</td>
                <td>${student.full_name}</td>
                <td>${student.department}</td>
                <td>Year ${student.year}</td>
                <td>${student.email}</td>
                <td>${student.phone || '-'}</td>
                <td>
                    ${student.has_subscription ? 
                        `<span class="badge badge-success">Active till ${formatDate(student.subscription_expiry)}</span>` : 
                        '<span class="badge badge-danger">No Subscription</span>'}
                </td>
                <td>
                    <button class="btn btn-sm btn-primary" onclick="markAttendance(${student.id})">Mark</button>
                    <button class="btn btn-sm btn-success" onclick="addSubscription(${student.id})">Subscribe</button>
                    <button class="btn btn-sm btn-warning" onclick="toggleStudentStatus(${student.id})">
                        ${student.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                </td>
            </tr>
        `).join('');
        
    } catch (error) {
        console.error('Error loading students:', error);
    }
}

// Toggle student status
async function toggleStudentStatus(studentId) {
    if (!confirm('Are you sure?')) return;
    
    try {
        await apiCall(`/api/admin/students/${studentId}/toggle`, {
            method: 'PUT'
        });
        
        showAlert('Student status updated', 'success');
        loadStudents();
    } catch (error) {
        console.error('Error:', error);
    }
}

// Mark attendance manually
async function markAttendance(studentId) {
    const date = new Date().toISOString().split('T')[0];
    if (confirm(`Mark attendance for today (${date})?`)) {
        try {
            await apiCall('/api/admin/attendance/mark', {
                method: 'POST',
                body: JSON.stringify({
                    student_id: studentId,
                    date_str: date,
                    status: 'present'
                })
            });
            showAlert('Attendance marked successfully!', 'success');
            if (typeof loadAttendance === 'function') loadAttendance();
        } catch (error) {
            showAlert(error.message, 'danger');
        }
    }
}

// Add subscription for student
async function addSubscription(studentId) {
    const months = prompt('Enter duration (1, 2, or 5 months):', '1');
    if (months && [1, 2, 5].includes(parseInt(months))) {
        const amount = months == 1 ? 1500 : months == 2 ? 2800 : 6500;
        const method = prompt('Payment method (cash/card/upi):', 'cash');
        
        try {
            const response = await fetch('/api/payments/create', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${authToken}`
                },
                body: JSON.stringify({
                    student_id: studentId,
                    months: parseInt(months),
                    amount: amount,
                    payment_method: method
                })
            });
            
            if (response.ok) {
                showAlert('Subscription created successfully!', 'success');
                if (typeof loadSubscriptions === 'function') loadSubscriptions();
            } else {
                const error = await response.json();
                showAlert(error.detail || 'Failed to create subscription', 'danger');
            }
        } catch (error) {
            showAlert(error.message, 'danger');
        }
    }
}

// Load subscriptions (for manage_subscriptions.html)
async function loadSubscriptions() {
    const tbody = document.getElementById('subscriptionsTableBody');
    if (!tbody) return;
    
    try {
        const data = await apiCall('/api/admin/subscriptions');
        
        if (!data.subscriptions || data.subscriptions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">No subscriptions found</td></tr>';
            return;
        }
        
        tbody.innerHTML = data.subscriptions.map(sub => `
            <tr>
                <td>${sub.roll_number}</td>
                <td>${sub.full_name}</td>
                <td>${sub.months} month(s)</td>
                <td>₹${sub.amount_paid}</td>
                <td>${formatDate(sub.start_date)}</td>
                <td>${formatDate(sub.expiry_date)}</td>
                <td>
                    <span class="badge ${sub.days_left <= 7 ? 'badge-warning' : 'badge-success'}">
                        ${sub.days_left} days
                    </span>
                </td>
                <td>
                    ${sub.days_left > 0 ? 
                        '<span class="badge badge-success">Active</span>' : 
                        '<span class="badge badge-danger">Expired</span>'}
                </td>
            </tr>
        `).join('');
        
    } catch (error) {
        console.error('Error loading subscriptions:', error);
        tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">Error loading subscriptions</td></tr>';
    }
}

// Create subscription (for manage_subscriptions.html)
async function createSubscription() {
    const rollNumber = document.getElementById('subRollNumber')?.value;
    const months = parseInt(document.getElementById('subMonths')?.value);
    const paymentMethod = document.getElementById('paymentMethod')?.value;
    
    if (!rollNumber || !months) {
        showAlert('Please fill all fields', 'warning');
        return;
    }
    
    const amount = months === 1 ? 1500 : months === 2 ? 2800 : 6500;
    
    try {
        // First get student ID
        const students = await apiCall('/api/admin/students');
        const student = students.students.find(s => s.roll_number === rollNumber);
        
        if (!student) {
            showAlert('Student not found!', 'danger');
            return;
        }
        
        const response = await fetch('/api/payments/create', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({
                student_id: student.id,
                months: months,
                amount: amount,
                payment_method: paymentMethod
            })
        });
        
        if (response.ok) {
            showAlert('Subscription created successfully!', 'success');
            loadSubscriptions();
            document.getElementById('subRollNumber').value = '';
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Failed to create subscription', 'danger');
        }
    } catch (error) {
        showAlert('Error: ' + error.message, 'danger');
    }
}

// Load attendance (for manage_attendance.html)
async function loadAttendance() {
    const dateInput = document.getElementById('attendanceDate');
    if (!dateInput) return;
    
    const date = dateInput.value;
    if (!date) return;
    
    try {
        const data = await apiCall(`/api/admin/attendance/${date}`);
        
        const summaryDiv = document.getElementById('attendanceSummary');
        if (summaryDiv) {
            summaryDiv.innerHTML = `
                <div class="stats-grid" style="margin-bottom: 20px;">
                    <div class="stat-card">
                        <h3>Total Students</h3>
                        <div class="stat-number">${data.total}</div>
                    </div>
                    <div class="stat-card">
                        <h3>Present</h3>
                        <div class="stat-number" style="color: #10b981;">${data.present}</div>
                    </div>
                    <div class="stat-card">
                        <h3>Absent</h3>
                        <div class="stat-number" style="color: #ef4444;">${data.absent}</div>
                    </div>
                    <div class="stat-card">
                        <h3>Attendance %</h3>
                        <div class="stat-number">${data.percentage}%</div>
                    </div>
                </div>
            `;
        }
        
        const tbody = document.getElementById('attendanceTableBody');
        if (tbody) {
            tbody.innerHTML = data.students.map(student => `
                <tr>
                    <td>${student.roll_number}</td>
                    <td>${student.name}</td>
                    <td>${student.department}</td>
                    <td>
                        ${student.has_subscription ? 
                            '<span class="badge badge-success">Active</span>' : 
                            '<span class="badge badge-danger">No Subscription</span>'}
                    </td>
                    <td>
                        ${student.status === 'present' ? 
                            `<span class="badge badge-success">${student.status}</span>` : 
                            `<span class="badge badge-danger">${student.status}</span>`}
                    </td>
                    <td>${student.time || '-'}</td>
                    <td>
                        ${student.status !== 'present' && student.has_subscription ?
                            `<button class="btn btn-sm btn-primary" onclick="markAttendanceManually(${student.id})">
                                Mark Present
                            </button>` : 
                            student.status !== 'present' && !student.has_subscription ?
                            '<span class="badge badge-warning">Need Subscription</span>' :
                            '<span class="badge badge-success">Completed</span>'}
                    </td>
                </tr>
            `).join('');
        }
        
    } catch (error) {
        console.error('Error loading attendance:', error);
        showAlert('Failed to load attendance data', 'danger');
    }
}

// Mark attendance manually (for manage_attendance.html)
async function markAttendanceManually(studentId) {
    const date = document.getElementById('attendanceDate').value;
    if (confirm(`Mark attendance for student on ${date}?`)) {
        try {
            await apiCall('/api/admin/attendance/mark', {
                method: 'POST',
                body: JSON.stringify({
                    student_id: studentId,
                    date_str: date,
                    status: 'present'
                })
            });
            showAlert('Attendance marked successfully!', 'success');
            loadAttendance();
        } catch (error) {
            showAlert('Failed to mark attendance: ' + error.message, 'danger');
        }
    }
}

// Initialize based on current page
document.addEventListener('DOMContentLoaded', () => {
    const path = window.location.pathname;
    
    if (path === '/admin/dashboard') {
        loadDashboardStats();
        setInterval(loadDashboardStats, 30000);
    } else if (path === '/admin/students') {
        loadStudents();
    } else if (path === '/admin/attendance') {
        // Set default date to today
        const dateInput = document.getElementById('attendanceDate');
        if (dateInput) {
            dateInput.value = new Date().toISOString().split('T')[0];
            loadAttendance();
        }
    } else if (path === '/admin/subscriptions') {
        loadSubscriptions();
        setInterval(loadSubscriptions, 30000);
    }
});