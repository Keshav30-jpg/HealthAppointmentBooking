import os
import random
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, g, send_from_directory, Response
)
import sqlite3
from werkzeug.utils import secure_filename
from datetime import date, datetime

# ---------- CONFIG ----------
APP_ROOT = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(APP_ROOT, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXT = {'pdf', 'png', 'jpg', 'jpeg'}

app = Flask(__name__)
app.secret_key = "supersecretkey_change_me"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
DATABASE = os.path.join(APP_ROOT, 'database.db')


# ---------- DB HELPERS ----------
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_conn(exc):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


# ---------- INIT DB ----------
def init_db():
    """Initialize the database with required tables if they don't exist."""
    with app.app_context():
        db = get_db()
        c = db.cursor()

        # users table
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT CHECK(role IN ('patient','doctor','admin')) NOT NULL DEFAULT 'patient',
                profile_img TEXT
            )
        ''')

        # doctors table
        c.execute('''
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                specialization TEXT,
                phone TEXT,
                availability TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        ''')

        # appointments table
        c.execute('''
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                doctor_id INTEGER,
                doctor_name TEXT,
                appointment_date TEXT,
                appointment_time TEXT,
                status TEXT CHECK(status IN ('pending','confirmed','cancelled')) DEFAULT 'pending',
                prescription_file TEXT,
                created_at TEXT,
                FOREIGN KEY(patient_id) REFERENCES users(id),
                FOREIGN KEY(doctor_id) REFERENCES doctors(id)
            )
        ''')

        # feedback table
        c.execute('''
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                doctor_id INTEGER,
                rating INTEGER,
                comment TEXT,
                created_at TEXT,
                FOREIGN KEY(patient_id) REFERENCES users(id),
                FOREIGN KEY(doctor_id) REFERENCES doctors(id)
            )
        ''')


        db.commit()

        # create default admin if none
        c.execute("SELECT * FROM users WHERE role='admin'")
        if c.fetchone() is None:
            c.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                      ("Admin", "admin@health.com", "admin123", "admin"))
            db.commit()

# ---------- UTILITIES ----------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT


def login_required(role=None):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            if 'user_id' not in session:
                flash("Please login first", "info")
                return redirect(url_for('login'))
            if role and session.get('role') != role:
                flash("Access denied", "danger")
                return redirect(url_for('index'))
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return decorator


# ---------- STATIC DOCTOR DATA ----------
famous_doctors = [
    {"name": "Dr. Devi Shetty", "specialization": "Cardiologist", "availability": "Free Today"},
    {"name": "Dr. Naresh Trehan", "specialization": "Cardiac Surgeon", "availability": "Busy Today"},
    {"name": "Dr. Poonam Khetrapal Singh", "specialization": "Public Health Expert", "availability": "Free Today"},
    {"name": "Dr. Sudhansu Bhattacharyya", "specialization": "Orthopedic Surgeon", "availability": "Free Tomorrow"},
    {"name": "Dr. Randeep Guleria", "specialization": "Pulmonologist", "availability": "Busy Today"},
    {"name": "Dr. ENT Kumar", "specialization": "ENT Specialist", "availability": "Free Today"},
    {"name": "Dr. Aparna Govil", "specialization": "Gastroenterologist", "availability": "Free Today"},
    {"name": "Dr. Balamurugan", "specialization": "Neurologist", "availability": "Busy Today"},
    {"name": "Dr. Priya Raman", "specialization": "Dermatologist", "availability": "Free Today"},
    {"name": "Dr. Sanjay Patel", "specialization": "General Physician", "availability": "Free Today"}
]


# ---------- ROUTES ----------
@app.route('/')
def index():
    return render_template('index.html')


# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password'].strip()
        role = request.form.get('role', 'patient')
        specialization = request.form.get('specialization', 'General')
        db = get_db()
        try:
            db.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                       (name, email, password, role))
            db.commit()
            if role == 'doctor':
                uid = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()['id']
                db.execute("INSERT INTO doctors (user_id,specialization) VALUES (?,?)", (uid, specialization))
                db.commit()
            flash("Registered successfully. Please login.", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Email already registered.", "danger")
    return render_template('register.html')


# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password'].strip()
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=? AND password=?", (email, password)).fetchone()
        if user:
            session['user_id'] = user['id']
            session['name'] = user['name']
            session['role'] = user['role']
            flash("Logged in successfully", "success")
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user['role'] == 'doctor':
                return redirect(url_for('doctor_dashboard'))
            else:
                return redirect(url_for('patient_dashboard'))
        else:
            flash("Invalid credentials", "danger")
    return render_template('login.html')


# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out", "info")
    return redirect(url_for('index'))


# ---------- PATIENT DASHBOARD ----------
@app.route('/patient/dashboard')
@login_required(role='patient')
def patient_dashboard():
    uid = session['user_id']
    db = get_db()
    total_appts = db.execute("SELECT COUNT(*) FROM appointments WHERE patient_id=?", (uid,)).fetchone()[0]
    doctors_count = db.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    return render_template('patient_dashboard.html', total_appts=total_appts, doctors_count=doctors_count)


# ---------- DOCTORS PAGE ----------
@app.route('/doctors')
def doctors_list():
    # Randomize availability dynamically
    for doc in famous_doctors:
        doc["availability"] = random.choice(["Free Today", "Busy Today", "Available Tomorrow"])
    return render_template('doctors_list.html', docs=famous_doctors)


# Doctor dashboard
@app.route('/doctor/dashboard')
@login_required(role='doctor')
def doctor_dashboard():
    db = get_db()
    doc = db.execute("SELECT d.* FROM doctors d JOIN users u ON d.user_id=u.id WHERE u.id=?", (session['user_id'],)).fetchone()
    if not doc:
        flash("Doctor profile missing", "warning")
        return redirect(url_for('index'))
    doc_id = doc['id']
    total_appts = db.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=?", (doc_id,)).fetchone()[0]
    todays = db.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND appointment_date=?", (doc_id, date.today().isoformat())).fetchone()[0]
    avg = db.execute("SELECT AVG(rating) as avg FROM feedback WHERE doctor_id=?", (doc_id,)).fetchone()['avg'] or 0
    return render_template('doctor_dashboard.html', total_appts=total_appts, todays=todays, avg=round(avg, 1))


# Admin dashboard + analytics JSON
@app.route('/admin/dashboard')
@login_required(role='admin')
def admin_dashboard():
    db = get_db()
    total_patients = db.execute("SELECT COUNT(*) FROM users WHERE role='patient'").fetchone()[0]
    total_doctors = db.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    total_appts = db.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
    appts_today = db.execute("SELECT COUNT(*) FROM appointments WHERE appointment_date=?", (date.today().isoformat(),)).fetchone()[0]
    return render_template('admin_dashboard.html', total_patients=total_patients, total_doctors=total_doctors, total_appts=total_appts, appts_today=appts_today)


@app.route('/admin/analytics_data')
@login_required(role='admin')
def admin_analytics_data():
    db = get_db()
    labels = []
    data = []
    for i in range(6, -1, -1):
        d = date.fromordinal(date.today().toordinal() - i)
        ds = d.isoformat()
        count = db.execute("SELECT COUNT(*) FROM appointments WHERE appointment_date=?", (ds,)).fetchone()[0]
        labels.append(ds)
        data.append(count)
    return jsonify({'labels': labels, 'data': data})


@app.route('/book', methods=['GET', 'POST'])
@login_required(role='patient')
def book_appointment():
    db = get_db()
    if request.method == 'POST':
        doctor_name = request.form.get('doctor_name')
        appointment_date = request.form.get('appointment_date')
        symptoms = request.form.get('symptoms', '')

        if not appointment_date:
            flash("Please select a valid appointment date", "danger")
            return redirect(url_for('book_appointment'))

        if not doctor_name:
            flash("Please select a doctor", "danger")
            return redirect(url_for('book_appointment'))

        db.execute("""
            INSERT INTO appointments (patient_id, doctor_name, appointment_date, created_at)
            VALUES (?, ?, ?, ?)
        """, (session['user_id'], doctor_name, appointment_date, datetime.now().isoformat()))
        db.commit()

        flash("Appointment booked successfully!", "success")
        return redirect(url_for('appointments'))

    return render_template('book_appointment.html', doctors=famous_doctors)


# Patient appointments with search & pagination
@app.route('/appointments')
@login_required(role='patient')
def appointments():
    db = get_db()
    uid = session['user_id']
    q_doctor = request.args.get('doctor', '').strip()
    q_date = request.args.get('date', '').strip()
    page = int(request.args.get('page', 1))
    per_page = 6
    params = [uid]
    where = "WHERE patient_id=?"
    if q_doctor:
        where += " AND doctor_name LIKE ?"
        params.append(f"%{q_doctor}%")
    if q_date:
        where += " AND appointment_date=?"
        params.append(q_date)
    total = db.execute(f"SELECT COUNT(*) FROM appointments {where}", params).fetchone()[0]
    pages = (total + per_page - 1) // per_page
    offset = (page - 1) * per_page
    params.extend([per_page, offset])
    rows = db.execute(f"SELECT * FROM appointments {where} ORDER BY appointment_date DESC LIMIT ? OFFSET ?", params).fetchall()
    return render_template('appointments.html', rows=rows, page=page, pages=pages, q_doctor=q_doctor, q_date=q_date)


# Admin view & export appointments
@app.route('/admin/appointments')
@login_required(role='admin')
def admin_appointments():
    db = get_db()
    q_patient = request.args.get('patient', '').strip()
    q_doctor = request.args.get('doctor', '').strip()
    page = int(request.args.get('page', 1))
    per_page = 10
    cond = []
    params = []
    if q_patient:
        cond.append("u.name LIKE ?"); params.append(f"%{q_patient}%")
    if q_doctor:
        cond.append("a.doctor_name LIKE ?"); params.append(f"%{q_doctor}%")
    where = "WHERE " + " AND ".join(cond) if cond else ""
    total = db.execute(f"SELECT COUNT(*) FROM appointments a JOIN users u ON a.patient_id=u.id {where}", params).fetchone()[0]
    pages = (total + per_page - 1) // per_page
    offset = (page - 1) * per_page
    params.extend([per_page, offset])
    rows = db.execute(f"""SELECT a.id, u.name as patient, u.email, a.doctor_name, a.appointment_date, a.appointment_time, a.status
                          FROM appointments a JOIN users u ON a.patient_id=u.id
                          {where} ORDER BY a.appointment_date DESC LIMIT ? OFFSET ?""", params).fetchall()
    return render_template('admin_appointments.html', rows=rows, page=page, pages=pages, q_patient=q_patient, q_doctor=q_doctor)


@app.route('/admin/export_csv')
@login_required(role='admin')
def admin_export_csv():
    db = get_db()
    rows = db.execute("""SELECT a.id, u.name as patient, u.email, a.doctor_name, a.appointment_date, a.appointment_time, a.status
                          FROM appointments a JOIN users u ON a.patient_id=u.id ORDER BY a.appointment_date DESC""").fetchall()
    si = "ID,Patient,Email,Doctor,Date,Time,Status\n"
    for r in rows:
        si += f"{r['id']},{r['patient']},{r['email']},{r['doctor_name']},{r['appointment_date']},{r['appointment_time']},{r['status']}\n"
    return Response(si, mimetype='text/csv', headers={"Content-disposition": "attachment; filename=appointments.csv"})


# Doctor profile + patient feedback
@app.route('/doctor/<int:doctor_id>', methods=['GET', 'POST'])
def doctor_profile(doctor_id):
    db = get_db()
    doc = db.execute("SELECT d.*, u.name, u.email FROM doctors d JOIN users u ON d.user_id=u.id WHERE d.id=?", (doctor_id,)).fetchone()
    if not doc:
        flash("Doctor not found", "danger")
        return redirect(url_for('doctors_list'))
    if request.method == 'POST':
        if session.get('role') != 'patient':
            flash("Only patients can submit feedback", "danger")
            return redirect(url_for('doctor_profile', doctor_id=doctor_id))
        rating = int(request.form['rating'])
        comment = request.form.get('comment', '').strip()
        db.execute("INSERT INTO feedback (patient_id,doctor_id,rating,comment,created_at) VALUES (?,?,?,?,?)",
                   (session['user_id'], doctor_id, rating, comment, datetime.now().isoformat()))
        db.commit()
        flash("Feedback submitted", "success")
        return redirect(url_for('doctor_profile', doctor_id=doctor_id))
    feedback = db.execute("SELECT f.*, u.name FROM feedback f JOIN users u ON f.patient_id=u.id WHERE f.doctor_id=? ORDER BY f.created_at DESC", (doctor_id,)).fetchall()
    avg = db.execute("SELECT AVG(rating) as avg FROM feedback WHERE doctor_id=?", (doctor_id,)).fetchone()['avg'] or 0
    return render_template('doctor_profile.html', doc=doc, feedback=feedback, avg=round(avg, 1))


# Doctor appointments (doctor side)
@app.route('/doctor/appointments')
@login_required(role='doctor')
def doctor_appointments():
    db = get_db()
    doc = db.execute("SELECT d.id FROM doctors d JOIN users u ON d.user_id=u.id WHERE u.id=?", (session['user_id'],)).fetchone()
    if not doc:
        flash("Doctor profile not found", "warning")
        return redirect(url_for('index'))
    doc_id = doc['id']
    page = int(request.args.get('page', 1)); per_page = 8
    total = db.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=?", (doc_id,)).fetchone()[0]
    pages = (total + per_page - 1) // per_page
    offset = (page - 1) * per_page
    rows = db.execute("SELECT a.*, u.name as patient_name FROM appointments a JOIN users u ON a.patient_id=u.id WHERE a.doctor_id=? ORDER BY a.appointment_date DESC LIMIT ? OFFSET ?", (doc_id, per_page, offset)).fetchall()
    return render_template('doctor_appointments.html', rows=rows, page=page, pages=pages)


# Upload prescription (doctor)
@app.route('/upload_prescription/<int:appointment_id>', methods=['GET', 'POST'])
@login_required(role='doctor')
def upload_prescription(appointment_id):
    db = get_db()
    if request.method == 'POST':
        if 'prescription' not in request.files:
            flash("No file selected", "danger")
            return redirect(request.url)
        f = request.files['prescription']
        if f.filename == '' or not allowed_file(f.filename):
            flash("Invalid file", "danger")
            return redirect(request.url)
        filename = secure_filename(f"appt_{appointment_id}_{f.filename}")
        f.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        db.execute("UPDATE appointments SET prescription_file=? WHERE id=?", (filename, appointment_id))
        db.commit()
        flash("Prescription uploaded", "success")
        return redirect(url_for('doctor_appointments'))
    appt = db.execute("SELECT * FROM appointments WHERE id=?", (appointment_id,)).fetchone()
    return render_template('upload_prescription.html', appt=appt)


# Download prescription
@app.route('/download_prescription/<filename>')
def download_prescription(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)


# Print appointment slip
@app.route('/appointment/print/<int:appointment_id>')
@login_required()
def appointment_print(appointment_id):
    db = get_db()
    appt = db.execute("""SELECT a.*, p.name as patient_name, du.name as doctor_user_name
                         FROM appointments a
                         JOIN users p ON a.patient_id=p.id
                         JOIN doctors d ON a.doctor_id=d.id
                         JOIN users du ON d.user_id=du.id
                         WHERE a.id=?""", (appointment_id,)).fetchone()
    if not appt:
        flash("Appointment not found", "danger")
        return redirect(url_for('index'))
    return render_template('appointment_print.html', appt=appt)


# Symptom checker (basic rule-based)
SYMPTOM_RULES = {
    'fever,cough': "Common cold / flu. Rest, hydrate, consider antipyretic.",
    'headache,nausea': "Possible migraine - rest & analgesic. Seek doctor if severe.",
    'stomach pain,diarrhea': "Possible gastroenteritis - hydrate, ORS. See doctor if severe.",
    'chest pain,shortness of breath': "Serious - seek emergency care immediately."
}


# ---------- SYMPTOM CHECKER ----------
@app.route('/symptom_checker', methods=['GET', 'POST'])
def symptom_checker():
    result = None
    symptom = ''
    if request.method == 'POST':
        symptom = request.form.get('symptom', '').lower().strip()
        remedies = {
            "fever": "Drink plenty of water, take paracetamol if needed, and rest. If fever persists more than 3 days, see a doctor.",
            "cough": "Stay hydrated, avoid cold drinks, and take warm fluids with honey. If dry cough continues, consult a doctor.",
            "cold": "Take steam inhalation, warm soup, and vitamin C. Avoid dusty environments.",
            "headache": "Take rest, avoid bright lights, and drink enough water. If severe, consult a physician.",
            "stomach pain": "Eat light food, drink ORS, and avoid spicy items. If pain continues, get a medical checkup.",
            "diarrhea": "Stay hydrated, drink ORS, and eat bananas or rice. Visit doctor if symptoms persist.",
        }
        result = remedies.get(symptom, "No exact match found. Please consult a physician if symptoms persist.")
    return render_template('symptom_checker.html', result=result, symptom=symptom)



# Start app
if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True)




