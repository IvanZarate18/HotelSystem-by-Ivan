from flask import Flask, render_template, redirect, url_for, request, Response
from flask_sqlalchemy import SQLAlchemy
from flask_socketio import SocketIO, send
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from collections import Counter
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'hotelsystembyivan'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
db = SQLAlchemy(app)
socketio = SocketIO(app)
login_manager = LoginManager()
login_manager.init_app(app)

ROLES = ['gerente', 'recepcionista', 'camarista', 'seguridad']

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    password = db.Column(db.String(80))
    role = db.Column(db.String(20))
    online = db.Column(db.Boolean, default=False)
    last_seen_report_id = db.Column(db.Integer, default=0)

class Report(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(10))
    status = db.Column(db.String(20))
    description = db.Column(db.Text)
    reporter = db.Column(db.String(80))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(10))
    assigned_to = db.Column(db.String(80))
    status = db.Column(db.String(20), default='pendiente')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        if role not in ROLES:
            return "Rol inválido"
        user = User(username=username, password=password, role=role)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('register.html', roles=ROLES)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username, password=password).first()
        if user:
            login_user(user)
            user.online = True
            db.session.commit()
            return redirect(url_for('dashboard'))
        return "Credenciales incorrectas"
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    current_user.online = False
    db.session.commit()
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    new_reports = 0
    if current_user.role == 'gerente':
        latest = Report.query.order_by(Report.id.desc()).first()
        if latest and latest.id > (current_user.last_seen_report_id or 0):
            new_reports = latest.id - (current_user.last_seen_report_id or 0)
    return render_template('dashboard.html', user=current_user, new_reports=new_reports)

@app.route('/report', methods=['GET', 'POST'])
@login_required
def report():
    if request.method == 'POST':
        room = request.form['room']
        status = request.form['status']
        description = request.form['description']
        new_report = Report(room=room, status=status, description=description, reporter=current_user.username)
        db.session.add(new_report)
        db.session.commit()
        return redirect(url_for('dashboard'))
    return render_template('report.html')

@app.route('/my_reports')
@login_required
def my_reports():
    reports = Report.query.filter_by(reporter=current_user.username).order_by(Report.id.desc()).all()
    return render_template('my_reports.html', reports=reports)

@app.route('/view_reports')
@login_required
def view_reports():
    if current_user.role != 'gerente':
        return "Acceso denegado"
    all_reports = Report.query.order_by(Report.id.desc()).all()
    if all_reports:
        current_user.last_seen_report_id = all_reports[0].id
        db.session.commit()
    return render_template('view_reports.html', reports=all_reports)

@app.route('/export_reports')
@login_required
def export_reports():
    if current_user.role != 'gerente':
        return "Acceso denegado"
    reports = Report.query.order_by(Report.id.desc()).all()
    lines = []
    for r in reports:
        line = f"ID: {r.id} | Habitación: {r.room} | Estado: {r.status} | Descripción: {r.description or '—'} | Reportado por: {r.reporter} | Fecha: {r.timestamp.strftime('%Y-%m-%d %H:%M')}"
        lines.append(line)
    content = "\n".join(lines)
    return Response(content, mimetype='text/plain',
                    headers={"Content-Disposition": "attachment;filename=reportes_habitaciones.txt"})

@app.route('/online_users')
@login_required
def online_users():
    if current_user.role != 'gerente':
        return "Acceso denegado"
    users = User.query.filter_by(online=True).all()
    return render_template('online_users.html', users=users)

@app.route('/statistics')
@login_required
def statistics():
    if current_user.role != 'gerente':
        return "Acceso denegado"
    total = Report.query.count()
    limpias = Report.query.filter_by(status='limpia').count()
    problemas = Report.query.filter_by(status='problema').count()
    por_empleado = Counter([r.reporter for r in Report.query.all()])
    empleado_top = por_empleado.most_common(1)[0] if por_empleado else ('Nadie', 0)
    por_habitacion = Counter([r.room for r in Report.query.all()])
    habitacion_top = por_habitacion.most_common(1)[0] if por_habitacion else ('Ninguna', 0)
    return render_template('estadisticas.html', total=total, limpias=limpias, problemas=problemas,
                           empleado_top=empleado_top, habitacion_top=habitacion_top)

@app.route('/assign_task', methods=['GET', 'POST'])
@login_required
def assign_task():
    if current_user.role != 'gerente':
        return "Acceso denegado"
    camaristas = User.query.filter_by(role='camarista').all()
    if request.method == 'POST':
        room = request.form['room']
        assigned_to = request.form['assigned_to']
        task = Task(room=room, assigned_to=assigned_to)
        db.session.add(task)
        db.session.commit()
        return redirect(url_for('dashboard'))
    return render_template('assign_task.html', camaristas=camaristas)

@app.route('/my_tasks')
@login_required
def my_tasks():
    if current_user.role != 'camarista':
        return "Acceso denegado"
    tasks = Task.query.filter_by(assigned_to=current_user.username).all()
    return render_template('my_tasks.html', tasks=tasks)

@app.route('/complete_task/<int:task_id>')
@login_required
def complete_task(task_id):
    task = Task.query.get(task_id)
    if not task or task.assigned_to != current_user.username:
        return "Acceso denegado"
    task.status = 'completada'
    db.session.commit()
    return redirect(url_for('my_tasks'))

@app.route('/chat')
@login_required
def chat():
    return render_template('chat.html')

@socketio.on('message')
def handleMessage(msg):
    send(msg, broadcast=True)

# ✅ Para Render (web pública), usa este host y puerto
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    socketio.run(app, host='0.0.0.0', port=10000)