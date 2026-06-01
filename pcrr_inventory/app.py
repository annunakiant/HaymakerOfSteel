import os
from flask import Flask, render_template, redirect, url_for, request, flash, send_from_directory, jsonify
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from models import db, User, Item, Checkout, RequestOrder, ServiceChecklist, Job, JobPhoto
from forms import LoginForm, RegisterForm, ItemForm, CheckoutForm, RequestForm, ServiceChecklistForm, JobForm, PhotoUploadForm
from datetime import datetime
from PIL import Image
import smtplib
from email.message import EmailMessage

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png','jpg','jpeg','gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

app = Flask(__name__)
app.config.from_pyfile('.env', silent=True)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///inventory.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or 'dev-secret'

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

class LoginUser(UserMixin):
    def __init__(self, user):
        self.id = user.id
        self.username = user.username
        self.role = user.role

@login_manager.user_loader
def load_user(user_id):
    u = User.query.get(int(user_id))
    if u:
        return LoginUser(u)
    return None

@app.route('/')
@login_required
def dashboard():
    items = Item.query.order_by(Item.name).all()
    jobs = Job.query.order_by(Job.created_at.desc()).limit(20).all()
    checkouts = Checkout.query.order_by(Checkout.timestamp.desc()).limit(10).all()
    requests = RequestOrder.query.order_by(RequestOrder.created_at.desc()).limit(10).all()
    return render_template('dashboard.html', items=items, jobs=jobs, checkouts=checkouts, requests=requests)

@app.route('/register', methods=['GET','POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('register'))
        pin_hash = generate_password_hash(form.pin.data)
        user = User(username=form.username.data, pin_hash=pin_hash, role=form.role.data)
        db.session.add(user)
        db.session.commit()
        flash('User created. Login with username and your 4-digit PIN.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET','POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and check_password_hash(user.pin_hash, form.pin.data):
            login_user(LoginUser(user))
            return redirect(url_for('dashboard'))
        flash('Invalid username or PIN', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/uploads/<path:filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/item/add', methods=['GET','POST'])
@login_required
def add_item():
    if current_user.role != 'admin':
        flash('Only admins can add items', 'warning')
        return redirect(url_for('dashboard'))
    form = ItemForm()
    if form.validate_on_submit():
        filename = None
        f = form.image.data
        if f and allowed_file(f.filename):
            filename = secure_filename(f.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            f.save(save_path)
            try:
                img = Image.open(save_path)
                img.thumbnail((1200,1200))
                img.save(save_path)
            except Exception:
                pass
        item = Item(name=form.name.data, barcode=form.barcode.data or None,
                    image_filename=filename, quantity=form.quantity.data,
                    description=form.description.data)
        db.session.add(item)
        db.session.commit()
        flash('Item added', 'success')
        return redirect(url_for('dashboard'))
    return render_template('add_item.html', form=form)

@app.route('/item/<int:item_id>')
@login_required
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    history = Checkout.query.filter_by(item_id=item.id).order_by(Checkout.timestamp.desc()).all()
    return render_template('item.html', item=item, history=history)

@app.route('/checkout', methods=['GET','POST'])
@login_required
def checkout():
    form = CheckoutForm()
    if form.validate_on_submit():
        item = None
        if form.barcode.data:
            item = Item.query.filter_by(barcode=form.barcode.data).first()
        if not item and form.item_id.data:
            try:
                item = Item.query.get(int(form.item_id.data))
            except:
                item = None
        if not item:
            flash('Item not found', 'danger')
            return redirect(url_for('checkout'))
        if item.quantity < form.qty.data:
            flash('Not enough quantity available', 'danger')
            return redirect(url_for('checkout'))
        item.quantity -= form.qty.data
        job_id = None
        if form.job_id.data:
            try:
                job_id = int(form.job_id.data)
            except:
                job_id = None
        co = Checkout(item_id=item.id, user_id=current_user.id, qty=form.qty.data, job_id=job_id, note=form.note.data)
        db.session.add(co)
        db.session.commit()
        flash('Checked out', 'success')
        return redirect(url_for('dashboard'))
    return render_template('checkout.html', form=form)

@app.route('/checkin/<int:checkout_id>', methods=['POST'])
@login_required
def checkin(checkout_id):
    co = Checkout.query.get_or_404(checkout_id)
    if co.returned:
        flash('Already returned', 'info')
    else:
        item = Item.query.get(co.item_id)
        item.quantity += co.qty
        co.returned = True
        db.session.commit()
        flash('Item returned', 'success')
    return redirect(url_for('dashboard'))

@app.route('/request', methods=['GET','POST'])
@login_required
def make_request():
    form = RequestForm()
    if form.validate_on_submit():
        r = RequestOrder(item_name=form.item_name.data, qty=form.qty.data,
                         requested_by=current_user.id, note=form.note.data)
        db.session.add(r)
        db.session.commit()
        flash('Request submitted', 'success')
        return redirect(url_for('dashboard'))
    requests = RequestOrder.query.order_by(RequestOrder.created_at.desc()).all()
    return render_template('requests.html', form=form, requests=requests)

@app.route('/request/<int:req_id>/status/<string:status>')
@login_required
def change_request_status(req_id, status):
    if current_user.role != 'admin':
        flash('Only admins can change status', 'warning')
        return redirect(url_for('make_request'))
    r = RequestOrder.query.get_or_404(req_id)
    r.status = status
    db.session.commit()
    flash('Status updated', 'success')
    return redirect(url_for('make_request'))

@app.route('/service_checklists', methods=['GET','POST'])
@login_required
def service_checklists():
    if current_user.role != 'admin':
        flash('Only admins can manage checklists', 'warning')
        return redirect(url_for('dashboard'))
    form = ServiceChecklistForm()
    if form.validate_on_submit():
        sc = ServiceChecklist(service_name=form.service_name.data,
                              required_photo_types=form.required_photo_types.data)
        db.session.add(sc)
        db.session.commit()
        flash('Checklist saved', 'success')
        return redirect(url_for('service_checklists'))
    lists = ServiceChecklist.query.order_by(ServiceChecklist.service_name).all()
    return render_template('service_checklists.html', form=form, lists=lists)

@app.route('/job/create', methods=['GET','POST'])
@login_required
def create_job():
    form = JobForm()
    if form.validate_on_submit():
        service_id = None
        if form.service_id.data:
            try:
                service_id = int(form.service_id.data)
            except:
                service_id = None
        assigned_to = None
        if form.assigned_to.data:
            try:
                assigned_to = int(form.assigned_to.data)
            except:
                assigned_to = None
        scheduled_at = None
        if form.scheduled_at.data:
            try:
                scheduled_at = datetime.fromisoformat(form.scheduled_at.data)
            except:
                scheduled_at = None
        j = Job(job_name=form.job_name.data, service_id=service_id, address=form.address.data,
                assigned_to=assigned_to, scheduled_at=scheduled_at, notes=form.notes.data)
        db.session.add(j)
        db.session.commit()
        flash('Job created', 'success')
        return redirect(url_for('dashboard'))
    services = ServiceChecklist.query.all()
    return render_template('create_job.html', form=form, services=services)

@app.route('/job/<int:job_id>', methods=['GET','POST'])
@login_required
def job_detail(job_id):
    job = Job.query.get_or_404(job_id)
    service = None
    required = []
    if job.service_id:
        service = ServiceChecklist.query.get(job.service_id)
        if service and service.required_photo_types:
            required = [line.strip() for line in service.required_photo_types.splitlines() if line.strip()]
    photos = JobPhoto.query.filter_by(job_id=job.id).order_by(JobPhoto.timestamp.desc()).all()
    form = PhotoUploadForm()
    if request.method == 'POST':
        photo_type = request.form.get('photo_type')
        f = request.files.get('photo')
        if not photo_type or not f:
            flash('Missing photo or type', 'danger')
            return redirect(url_for('job_detail', job_id=job.id))
        if not allowed_file(f.filename):
            flash('Invalid file type', 'danger')
            return redirect(url_for('job_detail', job_id=job.id))
        job_folder = os.path.join(app.config['UPLOAD_FOLDER'], 'jobs', str(job.id))
        os.makedirs(job_folder, exist_ok=True)
        filename = secure_filename(f.filename)
        save_path = os.path.join(job_folder, filename)
        f.save(save_path)
        try:
            img = Image.open(save_path)
            img.thumbnail((1600,1600))
            img.save(save_path)
        except Exception:
            pass
        jp = JobPhoto(job_id=job.id, photo_type=photo_type, filename=os.path.join('jobs', str(job.id), filename),
                      uploaded_by=current_user.id)
        db.session.add(jp)
        db.session.commit()
        flash('Photo uploaded', 'success')
        return redirect(url_for('job_detail', job_id=job.id))
    return render_template('job_detail.html', job=job, service=service, required=required, photos=photos, form=form)

@app.route('/photo/<int:photo_id>')
@login_required
def view_photo(photo_id):
    p = JobPhoto.query.get_or_404(photo_id)
    return send_from_directory(app.config['UPLOAD_FOLDER'], p.filename)

@app.route('/job/<int:job_id>/email', methods=['POST'])
@login_required
def email_job_photos(job_id):
    dest = request.form.get('to') or 'orders@professionalcleaningrrg.com'
    photos = request.form.getlist('photo_ids')
    if not photos:
        flash('No photos selected', 'warning')
        return redirect(url_for('job_detail', job_id=job_id))
    msg = EmailMessage()
    msg['Subject'] = f'Photos for Job {job_id} - PCRR Group'
    msg['From'] = os.environ.get('EMAIL_FROM') or os.environ.get('EMAIL_USER') or 'no-reply@example.com'
    msg['To'] = dest
    msg.set_content(f'Attached are selected photos for job {job_id}.')
    for pid in photos:
        p = JobPhoto.query.get(int(pid))
        if not p:
            continue
        path = os.path.join(app.config['UPLOAD_FOLDER'], p.filename)
        try:
            with open(path,'rb') as f:
                data = f.read()
            subtype = 'jpeg'
            if path.lower().endswith('.png'): subtype='png'
            msg.add_attachment(data, maintype='image', subtype=subtype, filename=os.path.basename(path))
        except Exception:
            continue
    host = os.environ.get('EMAIL_HOST','smtp.gmail.com')
    port = int(os.environ.get('EMAIL_PORT',587))
    user = os.environ.get('EMAIL_USER')
    pwd = os.environ.get('EMAIL_PASS')
    try:
        s = smtplib.SMTP(host,port,timeout=20)
        s.starttls()
        if user and pwd:
            s.login(user,pwd)
        s.send_message(msg)
        s.quit()
        flash('Email sent', 'success')
    except Exception as e:
        flash('Email failed: ' + str(e), 'danger')
    return redirect(url_for('job_detail', job_id=job_id))

if __name__ == '__main__':
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=True)
