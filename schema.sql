-- Create database
CREATE DATABASE IF NOT EXISTS gcek_mess_db;
USE gcek_mess_db;

-- Students table
CREATE TABLE IF NOT EXISTS students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    roll_number VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    department VARCHAR(100) NOT NULL,
    year INT NOT NULL,
    phone VARCHAR(20),
    profile_picture VARCHAR(255),
    password_hash VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_roll (roll_number),
    INDEX idx_email (email)
);

-- Admins table
CREATE TABLE IF NOT EXISTS admins (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    last_login TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_username (username)
);

-- Attendance table
CREATE TABLE IF NOT EXISTS attendance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    attendance_date DATE NOT NULL,
    attendance_time TIME NOT NULL,
    status ENUM('present', 'absent', 'late') DEFAULT 'present',
    marked_by INT,
    qr_code_used VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    UNIQUE KEY unique_attendance (student_id, attendance_date),
    INDEX idx_date (attendance_date)
);

-- Subscriptions table
CREATE TABLE IF NOT EXISTS subscriptions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    roll_number VARCHAR(20),
    student_name VARCHAR(100),
    months INT NOT NULL,
    amount_paid DECIMAL(10,2) NOT NULL,
    payment_method VARCHAR(50),
    payment_status VARCHAR(30) DEFAULT 'paid',
    start_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    qr_code_path VARCHAR(255),
    qr_code_data TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    INDEX idx_expiry (expiry_date),
    INDEX idx_student (student_id)
);

-- Payment transactions table
CREATE TABLE IF NOT EXISTS payment_transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    subscription_id INT NOT NULL,
    student_id INT NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    payment_method VARCHAR(50),
    transaction_id VARCHAR(100) UNIQUE,
    payment_status VARCHAR(30) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    INDEX idx_transaction (transaction_id)
);

-- Feedback table
CREATE TABLE IF NOT EXISTS feedback (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    message TEXT NOT NULL,
    category VARCHAR(50),
    status VARCHAR(30) DEFAULT 'pending',
    resolved_at TIMESTAMP NULL,
    resolved_by INT,
    resolution_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    INDEX idx_status (status)
);

-- Feedback images table
CREATE TABLE IF NOT EXISTS feedback_images (
    id INT AUTO_INCREMENT PRIMARY KEY,
    feedback_id INT NOT NULL,
    image_path VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (feedback_id) REFERENCES feedback(id) ON DELETE CASCADE
);

-- Insert default admin (password: admin123)
INSERT INTO admins (username, email, password_hash) 
SELECT 'admin', 'admin@gcek.ac.in', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewKyBPv2nLHvN/ky'
WHERE NOT EXISTS (SELECT 1 FROM admins WHERE username = 'admin');

-- Insert sample student (password: student123)
INSERT INTO students (full_name, roll_number, email, department, year, password_hash) 
SELECT 'Demo Student', 'CS2024001', 'demo@gcek.ac.in', 'Computer Engineering', 1, '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewKyBPv2nLHvN/ky'
WHERE NOT EXISTS (SELECT 1 FROM students WHERE roll_number = 'CS2024001');

-- Insert sample subscription for demo student
INSERT INTO subscriptions (student_id, roll_number, student_name, months, amount_paid, payment_method, payment_status, start_date, expiry_date) 
SELECT id, 'CS2024001', 'Demo Student', 1, 1500, 'cash', 'paid', CURDATE(), DATE_ADD(CURDATE(), INTERVAL 30 DAY)
FROM students WHERE roll_number = 'CS2024001' 
AND NOT EXISTS (SELECT 1 FROM subscriptions WHERE student_id = (SELECT id FROM students WHERE roll_number = 'CS2024001' LIMIT 1));

SELECT 'Database initialized successfully!' AS Status;