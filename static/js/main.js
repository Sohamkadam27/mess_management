// Global variables
let currentUser = null;
let authToken = localStorage.getItem('token');

// API calls
async function apiCall(url, options = {}) {
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${authToken}`
        }
    };
    
    const finalOptions = { ...defaultOptions, ...options };
    
    try {
        const response = await fetch(url, finalOptions);
        const data = await response.json();
        
        if (!response.ok) {
            if (response.status === 401) {
                logout();
                throw new Error('Session expired. Please login again.');
            }
            throw new Error(data.detail || 'Something went wrong');
        }
        
        return data;
    } catch (error) {
        console.error('API Error:', error);
        showAlert(error.message, 'danger');
        throw error;
    }
}

// Show alert message
function showAlert(message, type = 'success') {
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type}`;
    alertDiv.innerHTML = message;
    
    const container = document.querySelector('.container') || document.body;
    container.insertBefore(alertDiv, container.firstChild);
    
    setTimeout(() => alertDiv.remove(), 3000);
}

// Format date
function formatDate(dateString) {
    if (!dateString) return '-';
    const date = new Date(dateString);
    return date.toLocaleDateString('en-IN', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
    });
}

// Format time
function formatTime(timeString) {
    if (!timeString) return '-';
    const date = new Date(`2000-01-01T${timeString}`);
    return date.toLocaleTimeString('en-IN', {
        hour: '2-digit',
        minute: '2-digit'
    });
}

// Logout function
function logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('userType');
    localStorage.removeItem('userName');
    window.location.href = '/login';
}

// Check authentication
function checkAuth() {
    if (!authToken) {
        if (!window.location.pathname.includes('/login') && 
            window.location.pathname !== '/') {
            window.location.href = '/login';
        }
        return false;
    }
    return true;
}

// Load user info
function loadUserInfo() {
    const userName = localStorage.getItem('userName');
    const userType = localStorage.getItem('userType');
    
    const userSpan = document.getElementById('userName');
    if (userSpan) {
        userSpan.textContent = userName || 'User';
    }
    
    return { userName, userType };
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    loadUserInfo();
    checkAuth();
});
// API calls
async function apiCall(url, options = {}) {
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${authToken}`
        }
    };
    
    const finalOptions = { ...defaultOptions, ...options };
    
    try {
        const response = await fetch(url, finalOptions);
        const data = await response.json();
        
        if (!response.ok) {
            if (response.status === 401) {
                logout();
                throw new Error('Session expired. Please login again.');
            }
            throw new Error(data.detail || 'Something went wrong');
        }
        
        return data;
    } catch (error) {
        console.error('API Error:', error);
        showAlert(error.message, 'danger');
        throw error;
    }
}

// Show alert message
function showAlert(message, type = 'success') {
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type}`;
    alertDiv.innerHTML = message;
    
    const container = document.querySelector('.container') || document.body;
    container.insertBefore(alertDiv, container.firstChild);
    
    setTimeout(() => alertDiv.remove(), 3000);
}

// Login function
async function login(role, credentials) {
    try {
        const endpoint = role === 'student' ? '/api/auth/login/student' : '/api/auth/login/admin';
        const data = await apiCall(endpoint, {
            method: 'POST',
            body: JSON.stringify(credentials)
        });
        
        localStorage.setItem('token', data.access_token);
        localStorage.setItem('userType', data.user_type);
        localStorage.setItem('userName', data.name);
        
        authToken = data.access_token;
        currentUser = data;
        
        showAlert(`Welcome ${data.name}!`, 'success');
        
        // Redirect based on role
        if (data.user_type === 'admin') {
            window.location.href = '/admin/dashboard';
        } else {
            window.location.href = '/student/dashboard';
        }
        
        return data;
    } catch (error) {
        showAlert(error.message, 'danger');
        return null;
    }
}

// Logout function
function logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('userType');
    localStorage.removeItem('userName');
    authToken = null;
    currentUser = null;
    window.location.href = '/login';
}

// Check authentication
function checkAuth() {
    if (!authToken) {
        if (!window.location.pathname.includes('/login') && 
            window.location.pathname !== '/') {
            window.location.href = '/login';
        }
        return false;
    }
    return true;
}

// Format date
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-IN', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
    });
}

// Format time
function formatTime(timeString) {
    if (!timeString) return '-';
    const date = new Date(`2000-01-01T${timeString}`);
    return date.toLocaleTimeString('en-IN', {
        hour: '2-digit',
        minute: '2-digit'
    });
}

// Load user info
function loadUserInfo() {
    const userName = localStorage.getItem('userName');
    const userType = localStorage.getItem('userType');
    
    const userSpan = document.getElementById('userName');
    if (userSpan) {
        userSpan.textContent = userName || 'User';
    }
    
    return { userName, userType };
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    loadUserInfo();
    checkAuth();
});