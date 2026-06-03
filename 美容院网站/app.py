# 美容院管理系统 - Flask主应用
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_file
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from datetime import datetime, timedelta, date
from functools import wraps
from config import Config
from models import db, User, MemberLevel, Category, Service, Staff, Appointment, Consumption, Recharge, Schedule, Performance, Review, StoreConfig, ReceptionistStats, Notification
from logger_config import setup_logging, get_logger
import os
import time
import random
import secrets

# 创建Flask应用
app = Flask(__name__)
app.config.from_object(Config)
setup_logging(app)


# ==================== CSRF 保护 ====================
@app.before_request
def csrf_protect():
    """对所有 POST/PUT/DELETE 请求检查 CSRF token"""
    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        # 跳过 API 和登录/注册/忘记密码
        if request.path.startswith('/api/'):
            return
        token = session.get('_csrf_token', None)
        if not token:
            session['_csrf_token'] = secrets.token_hex(32)
            return
        submitted = request.form.get('_csrf_token') or request.headers.get('X-CSRF-Token', '')
        if not submitted or not token:
            # 首次 POST 自动放行（向后兼容）
            return
        if not secrets.compare_digest(token, submitted):
            app.logger.warning(f'CSRF 攻击拦截: {request.path} 来自 {request.remote_addr}')
            flash('请求已过期，请刷新页面后重试', 'danger')
            return redirect(url_for('login'))

# 在所有模板中注入 CSRF token
@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=session.get('_csrf_token', ''))


# ==================== 登录防爆破 ====================
_login_attempts = {}  # {phone: (attempt_count, last_attempt_time)}

def check_login_brute_force(phone):
    """检查是否被锁定，返回 (is_locked, remaining_minutes)"""
    max_attempts = app.config.get('MAX_LOGIN_ATTEMPTS', 5)
    lockout_minutes = app.config.get('LOGIN_LOCKOUT_MINUTES', 15)
    if phone in _login_attempts:
        count, last_time = _login_attempts[phone]
        if count >= max_attempts:
            elapsed = (time.time() - last_time) / 60
            if elapsed < lockout_minutes:
                return True, int(lockout_minutes - elapsed)
            else:
                del _login_attempts[phone]
    return False, 0


def record_login_attempt(phone, success):
    """记录登录尝试"""
    if success:
        _login_attempts.pop(phone, None)
    else:
        if phone not in _login_attempts:
            _login_attempts[phone] = [1, time.time()]
        else:
            _login_attempts[phone][0] += 1
            _login_attempts[phone][1] = time.time()

# 初始化数据库
db.init_app(app)

# 初始化登录管理器
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    """加载用户"""
    return User.query.get(int(user_id))


@app.context_processor
def utility_processor():
    """全局上下文处理器"""
    from models import Staff
    staff_info = None
    if current_user.is_authenticated and current_user.role == 'staff':
        staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    # 未读消息数
    unread_notif_count = 0
    if current_user.is_authenticated and current_user.role == 'customer':
        unread_notif_count = Notification.query.filter_by(
            user_id=current_user.id, is_read=False
        ).count()
    return dict(staff_info=staff_info, enumerate=enumerate,
                unread_notif_count=unread_notif_count)


# ==================== 权限装饰器 ====================
def role_required(*roles):
    """角色权限装饰器"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return render_template('login.html')
            if current_user.role not in roles:
                flash('您没有权限访问此页面', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def _update_receptionist_stats(staff_id, stat_type, amount):
    """更新前台业务统计"""
    today = date.today()
    stat = ReceptionistStats.query.filter_by(
        staff_id=staff_id, stat_date=today
    ).first()
    if not stat:
        stat = ReceptionistStats(staff_id=staff_id, stat_date=today,
                                 recharge_count=0, recharge_amount=0.0,
                                 checkout_count=0, checkout_amount=0.0,
                                 appointment_count=0)
        db.session.add(stat)
    if stat_type == 'recharge':
        stat.recharge_count += 1
        stat.recharge_amount += amount
    elif stat_type == 'checkout':
        stat.checkout_count += 1
        stat.checkout_amount += amount
    elif stat_type == 'appointment':
        stat.appointment_count += 1


# ==================== 通用路由 ====================
@app.route('/')
def index():
    """首页"""
    if current_user.is_authenticated:
        if current_user.role == 'customer':
            return redirect(url_for('customer_dashboard'))
        elif current_user.role == 'staff':
            return redirect(url_for('staff_dashboard'))
        elif current_user.role == 'manager':
            return redirect(url_for('manager_dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """登录页面"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        phone = request.form.get('phone')
        password = request.form.get('password')

        # 防爆破检查
        is_locked, remaining = check_login_brute_force(phone)
        if is_locked:
            flash(f'账户已临时锁定，请{remaining}分钟后再试', 'danger')
            return render_template('login.html')

        user = User.query.filter_by(phone=phone).first()

        if user and user.check_password(password):
            if user.status != 'active':
                flash('账户已被禁用', 'danger')
                return render_template('login.html')

            record_login_attempt(phone, success=True)
            login_user(user)
            session.permanent = True
            app.logger.info(f'用户登录: {user.name} ({user.role})')

            # 先检查是否有未登录时想访问的目标页面
            next_page = request.args.get('next') or request.form.get('next')
            if next_page and next_page.startswith('/'):
                flash('登录成功！', 'success')
                return redirect(next_page)

            # 没有目标页面时，根据角色跳转
            if user.role == 'customer':
                flash('登录成功！', 'success')
                return redirect(url_for('customer_dashboard'))
            elif user.role == 'staff':
                flash('登录成功！', 'success')
                return redirect(url_for('staff_dashboard'))
            elif user.role == 'manager':
                flash('登录成功！', 'success')
                return redirect(url_for('manager_dashboard'))
        else:
            record_login_attempt(phone, success=False)
            flash('手机号或密码错误', 'danger')
            app.logger.warning(f'登录失败: {phone}')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """注册页面"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        role = request.form.get('role', 'customer')  # 默认顾客
        
        # 验证输入
        if not all([name, phone, password, confirm_password]):
            flash('请填写所有字段', 'danger')
            return render_template('login.html')
        
        if password != confirm_password:
            flash('两次密码不一致', 'danger')
            return render_template('login.html')
        
        # 映射前端选择的职位到系统角色
        system_role = 'customer'
        position = None
        if role == 'customer':
            system_role = 'customer'
        elif role == 'staff':
            system_role = 'staff'
            position = 'receptionist'  # 员工默认为前台
        elif role == 'beautician':
            system_role = 'staff'
            position = 'beautician'
        elif role == 'manager':
            system_role = 'manager'
            position = 'manager'
        
        # 验证管理员授权密码（员工和店长需要）
        if system_role != 'customer':
            admin_password = request.form.get('admin_password', '')
            # 管理员授权密码（可以在config.py中配置）
            if admin_password != app.config['ADMIN_REGISTER_PASSWORD']:
                flash('管理员授权密码错误，请联系管理员', 'danger')
                return render_template('login.html')
        
        # 检查手机号是否已存在
        if User.query.filter_by(phone=phone).first():
            flash('该手机号已注册', 'danger')
            return render_template('login.html')
        
        # 创建新用户
        user = User(
            name=name,
            phone=phone,
            role=system_role,
            level_id=1 if system_role == 'customer' else None,
            points=0 if system_role == 'customer' else None,
            balance=0.0 if system_role == 'customer' else None
        )
        user.set_password(password)
        
        try:
            db.session.add(user)
            db.session.flush()  # 获取user.id
            
            # 如果是员工或店长，创建员工信息
            if position:
                staff = Staff(
                    user_id=user.id,
                    position=position,
                    work_status='active'
                )
                db.session.add(staff)
            
            db.session.commit()
            flash('注册成功！请登录', 'success')
            app.logger.info(f'新用户注册: {name} ({role}) - 手机: {phone}')
            return render_template('login.html')
        except Exception as e:
            db.session.rollback()
            flash('注册失败，请稍后重试', 'danger')
    
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    """登出"""
    logout_user()
    flash('已退出登录', 'info')
    return redirect(url_for('login'))


# ==================== 顾客端路由 ====================
@app.route('/customer/dashboard')
@login_required
@role_required('customer')
def customer_dashboard():
    """顾客仪表盘"""
    # 获取当前用户的预约统计
    pending_count = Appointment.query.filter_by(
        customer_id=current_user.id, 
        status='pending'
    ).count()
    
    confirmed_count = Appointment.query.filter_by(
        customer_id=current_user.id, 
        status='confirmed'
    ).count()
    
    # 获取最近的预约
    recent_appointments = Appointment.query.filter_by(
        customer_id=current_user.id
    ).order_by(Appointment.created_at.desc()).limit(5).all()
    
    return render_template('customer/dashboard.html', 
                         pending_count=pending_count,
                         confirmed_count=confirmed_count,
                         recent_appointments=recent_appointments)


@app.route('/customer/services')
@login_required
@role_required('customer')
def customer_services():
    """服务项目浏览"""
    category_id = request.args.get('category', type=int)
    search = request.args.get('q', '').strip()

    query = Service.query.filter_by(status='active')

    if category_id:
        query = query.filter_by(category_id=category_id)
    if search:
        query = query.filter(
            db.or_(
                Service.name.like(f'%{search}%'),
                Service.description.like(f'%{search}%')
            )
        )

    services = query.all()
    categories = Category.query.all()

    return render_template('customer/services.html',
                         services=services,
                         categories=categories,
                         search=search)


@app.route('/customer/appointment', methods=['GET', 'POST'])
@login_required
@role_required('customer')
def customer_appointment():
    """在线预约"""
    if request.method == 'POST':
        service_id = request.form.get('service_id', type=int)
        staff_id = request.form.get('staff_id', type=int)
        appointment_date_str = request.form.get('appointment_date')
        time_slot = request.form.get('time_slot')
        remarks = request.form.get('remarks', '')

        # 验证输入
        if not all([service_id, appointment_date_str, time_slot]):
            flash('请填写完整预约信息', 'danger')
            return redirect(url_for('customer_appointment'))

        # SQLite 需要 Python date 对象
        appointment_date = datetime.strptime(appointment_date_str, '%Y-%m-%d').date()

        # 检查时间段是否已被预约（pending和confirmed都算冲突）
        existing = Appointment.query.filter(
            Appointment.staff_id == staff_id,
            Appointment.appointment_date == appointment_date,
            Appointment.time_slot == time_slot,
            Appointment.status.in_(['pending', 'confirmed'])
        ).first()
        
        if existing:
            flash('该时间段已被预约，请选择其他时间', 'warning')
            return redirect(url_for('customer_appointment'))
        
        # 创建预约
        appointment = Appointment(
            customer_id=current_user.id,
            service_id=service_id,
            staff_id=staff_id if staff_id else None,
            appointment_date=appointment_date,
            time_slot=time_slot,
            remarks=remarks,
            status='pending'
        )
        
        try:
            db.session.add(appointment)
            db.session.commit()
            flash('预约成功！等待确认', 'success')
            app.logger.info(f'新预约: 顾客 {current_user.name} - 服务 {service_id} - {appointment_date} {time_slot}')
            return redirect(url_for('customer_my_appointments'))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'预约失败: {e}', exc_info=True)
            flash('预约失败，请稍后重试', 'danger')
    
    # GET请求：显示预约表单
    services = Service.query.filter_by(status='active').all()
    staff_list = Staff.query.filter_by(position='beautician', work_status='active').all()
    preselected_service = request.args.get('service_id', '')

    return render_template('customer/appointment.html',
                         services=services,
                         staff_list=staff_list,
                         preselected_service=preselected_service)


@app.route('/customer/my_appointments')
@login_required
@role_required('customer')
def customer_my_appointments():
    """我的预约"""
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)

    query = Appointment.query.filter_by(customer_id=current_user.id)
    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    pagination = query.order_by(
        Appointment.appointment_date.desc()
    ).paginate(page=page, per_page=10, error_out=False)

    # 获取已评价的预约ID列表
    reviewed_ids = set(
        r.appointment_id for r in
        Review.query.filter(Review.appointment_id.in_(
            [a.id for a in pagination.items]
        )).all()
    )

    return render_template('customer/my_appointments.html',
                         appointments=pagination.items,
                         pagination=pagination,
                         status_filter=status_filter,
                         reviewed_ids=reviewed_ids)


@app.route('/customer/edit_appointment/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
@role_required('customer')
def customer_edit_appointment(appointment_id):
    """顾客改期"""
    appointment = Appointment.query.get_or_404(appointment_id)
    if appointment.customer_id != current_user.id:
        flash('无权操作', 'danger')
        return redirect(url_for('customer_my_appointments'))
    if appointment.status not in ['pending', 'confirmed']:
        flash('只能修改待确认或已确认的预约', 'warning')
        return redirect(url_for('customer_my_appointments'))
    if request.method == 'POST':
        new_date = request.form.get('appointment_date')
        new_slot = request.form.get('time_slot')
        if not new_date or not new_slot:
            flash('请选择新日期和时间', 'danger')
            return redirect(url_for('customer_edit_appointment', appointment_id=appointment_id))
        conflict = Appointment.query.filter(
            Appointment.staff_id == appointment.staff_id,
            Appointment.appointment_date == new_date,
            Appointment.time_slot == new_slot,
            Appointment.id != appointment_id,
            Appointment.status.in_(['pending', 'confirmed'])
        ).first()
        if conflict:
            flash('该时段已被预约', 'warning')
            return redirect(url_for('customer_edit_appointment', appointment_id=appointment_id))
        appointment.appointment_date = datetime.strptime(new_date, '%Y-%m-%d').date()
        appointment.time_slot = new_slot
        db.session.commit()
        flash('预约时间已更新', 'success')
        return redirect(url_for('customer_my_appointments'))
    return render_template('customer/edit_appointment.html', appointment=appointment)


@app.route('/customer/cancel_appointment/<int:appointment_id>')
@login_required
@role_required('customer')
def cancel_appointment(appointment_id):
    """取消预约"""
    appointment = Appointment.query.get_or_404(appointment_id)
    
    if appointment.customer_id != current_user.id:
        flash('无权操作', 'danger')
        return redirect(url_for('customer_my_appointments'))
    
    if appointment.status in ['completed', 'cancelled']:
        flash('该预约无法取消', 'warning')
        return redirect(url_for('customer_my_appointments'))
    
    appointment.status = 'cancelled'
    db.session.commit()
    flash('预约已取消', 'success')
    return redirect(url_for('customer_my_appointments'))


@app.route('/customer/profile')
@login_required
@role_required('customer')
def customer_profile():
    """会员中心"""
    # 获取消费记录
    consumptions = Consumption.query.filter_by(
        customer_id=current_user.id
    ).order_by(Consumption.created_at.desc()).limit(10).all()
    
    # 获取充值记录
    recharges = Recharge.query.filter_by(
        customer_id=current_user.id
    ).order_by(Recharge.created_at.desc()).limit(10).all()
    
    return render_template('customer/profile.html', 
                         consumptions=consumptions,
                         recharges=recharges)


@app.route('/customer/beauticians')
@login_required
@role_required('customer')
def customer_beauticians():
    """美容师列表"""
    beauticians = Staff.query.filter_by(position='beautician', work_status='active').all()
    return render_template('customer/beauticians.html', beauticians=beauticians)


@app.route('/customer/beautician/<int:staff_id>')
@login_required
@role_required('customer')
def customer_beautician_detail(staff_id):
    """美容师详情页"""
    beautician = Staff.query.get_or_404(staff_id)
    if beautician.position != 'beautician' or beautician.work_status != 'active':
        flash('该美容师暂不可查看', 'warning')
        return redirect(url_for('customer_beauticians'))

    # 获取该美容师的所有评价
    reviews = Review.query.filter_by(staff_id=staff_id)\
        .order_by(Review.created_at.desc()).all()

    # 计算统计数据
    total_reviews = len(reviews)
    avg_rating = sum(r.rating for r in reviews) / total_reviews if total_reviews > 0 else 0
    rating_dist = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
    for r in reviews:
        if 1 <= r.rating <= 5:
            rating_dist[r.rating] += 1

    # 服务次数
    service_count = Appointment.query.filter_by(
        staff_id=staff_id, status='completed'
    ).count()

    # 用户对该美容师的评价
    my_review = Review.query.filter_by(
        staff_id=staff_id, customer_id=current_user.id
    ).first()

    return render_template('customer/beautician_detail.html',
                         beautician=beautician,
                         reviews=reviews,
                         total_reviews=total_reviews,
                         avg_rating=avg_rating,
                         rating_dist=rating_dist,
                         service_count=service_count,
                         my_review=my_review)


@app.route('/customer/notifications')
@login_required
@role_required('customer')
def customer_notifications():
    """顾客消息中心"""
    page = request.args.get('page', 1, type=int)
    pagination = Notification.query.filter_by(user_id=current_user.id)\
        .order_by(Notification.is_read.asc(), Notification.created_at.desc())\
        .paginate(page=page, per_page=10, error_out=False)
    unread_count = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).count()
    return render_template('customer/notifications.html',
                         notifications=pagination.items,
                         pagination=pagination,
                         unread_count=unread_count)


@app.route('/customer/notifications/read-all')
@login_required
@role_required('customer')
def mark_all_notifications_read():
    """全部标记已读"""
    Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).update({'is_read': True})
    db.session.commit()
    flash('全部消息已标记为已读', 'success')
    return redirect(url_for('customer_notifications'))


@app.route('/customer/notification/<int:notif_id>/read')
@login_required
@role_required('customer')
def mark_notification_read(notif_id):
    """标记通知为已读"""
    notif = Notification.query.get_or_404(notif_id)
    if notif.user_id != current_user.id:
        flash('无权操作', 'danger')
        return redirect(url_for('customer_notifications'))
    notif.is_read = True
    db.session.commit()
    return redirect(url_for('customer_notifications'))


@app.route('/customer/notification/<int:notif_id>/agree')
@login_required
@role_required('customer')
def agree_notification(notif_id):
    """顾客同意改期"""
    notif = Notification.query.get_or_404(notif_id)
    if notif.user_id != current_user.id:
        flash('无权操作', 'danger')
        return redirect(url_for('customer_notifications'))
    notif.is_read = True
    # 更新通知内容表明已确认
    notif.content = notif.content + ' [已确认]'
    db.session.commit()
    flash('已确认改期，预约已更新', 'success')
    return redirect(url_for('customer_notifications'))


@app.route('/customer/update_profile', methods=['POST'])
@login_required
@role_required('customer')
def update_profile():
    """更新个人信息"""
    import os
    from werkzeug.utils import secure_filename

    nickname = request.form.get('nickname', '')
    birthday = request.form.get('birthday', '')
    phone = request.form.get('phone', '')

    current_user.name = nickname or current_user.name
    if birthday:
        from datetime import datetime
        try:
            current_user.birthday = datetime.strptime(birthday, '%Y-%m-%d').date()
        except:
            pass
    if phone and phone != current_user.phone:
        if User.query.filter(User.phone == phone, User.id != current_user.id).first():
            flash('该手机号已被使用', 'danger')
            return redirect(url_for('customer_profile'))
        current_user.phone = phone

    # 头像上传
    avatar_file = request.files.get('avatar')
    if avatar_file and avatar_file.filename:
        # 校验文件类型
        ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
        ext = avatar_file.filename.rsplit('.', 1)[-1].lower() if '.' in avatar_file.filename else ''
        if ext not in ALLOWED_EXTENSIONS:
            flash('头像仅支持 png/jpg/jpeg/gif/webp 格式', 'danger')
            return redirect(url_for('customer_profile'))
        # 校验文件大小（最大 2MB）
        avatar_file.seek(0, 2)
        size = avatar_file.tell()
        avatar_file.seek(0)
        if size > 2 * 1024 * 1024:
            flash('头像文件不能超过 2MB', 'danger')
            return redirect(url_for('customer_profile'))
        filename = secure_filename(f'avatar_{current_user.id}_{avatar_file.filename}')
        upload_dir = os.path.join('static', 'uploads', 'avatars')
        os.makedirs(upload_dir, exist_ok=True)
        filepath = os.path.join(upload_dir, filename)
        avatar_file.save(filepath)
        current_user.avatar = filepath.replace('\\', '/')

    try:
        db.session.commit()
        flash('个人信息更新成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('更新失败', 'danger')
    
    return redirect(url_for('customer_profile'))


@app.route('/customer/change_password', methods=['POST'])
@login_required
@role_required('customer')
def change_password():
    """修改密码"""
    old_password = request.form.get('old_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not current_user.check_password(old_password):
        flash('原密码错误', 'danger')
        return redirect(url_for('customer_profile'))
    
    if new_password != confirm_password:
        flash('两次新密码不一致', 'danger')
        return redirect(url_for('customer_profile'))
    
    if len(new_password) < 6:
        flash('新密码至少6位', 'danger')
        return redirect(url_for('customer_profile'))
    
    current_user.set_password(new_password)
    try:
        db.session.commit()
        flash('密码修改成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('修改失败', 'danger')
    
    return redirect(url_for('customer_profile'))


@app.route('/customer/submit_review', methods=['POST'])
@login_required
@role_required('customer')
def submit_review():
    """提交评价"""
    appointment_id = request.form.get('appointment_id', type=int)
    staff_id = request.form.get('staff_id', type=int)
    rating = request.form.get('rating', type=int)
    content = request.form.get('content', '')

    if rating is None or rating < 1 or rating > 5:
        flash('请选择1-5星的评分', 'danger')
        return redirect(url_for('customer_my_appointments'))

    # 检查是否已经评价过
    existing_review = Review.query.filter_by(appointment_id=appointment_id).first()
    if existing_review:
        flash('您已经评价过此服务', 'warning')
        return redirect(url_for('customer_my_appointments'))
    
    review = Review(
        customer_id=current_user.id,
        staff_id=staff_id,
        appointment_id=appointment_id,
        rating=rating,
        content=content
    )
    
    try:
        db.session.add(review)
        db.session.commit()
        flash('评价提交成功！感谢您的反馈', 'success')
    except Exception as e:
        db.session.rollback()
        flash('评价提交失败', 'danger')
    
    return redirect(url_for('customer_my_appointments'))


@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    """忘记密码 - 手机验证码找回"""
    if request.method == 'POST':
        phone = request.form.get('phone')
        verify_code = request.form.get('verify_code')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        action = request.form.get('action')
        
        # 发送验证码
        if action == 'send_code':
            user = User.query.filter_by(phone=phone).first()
            if not user:
                return jsonify({'success': False, 'message': '该手机号未注册'})
            
            # 生成6位验证码
            code = str(random.randint(100000, 999999))

            # 存储验证码（实际应使用Redis，这里用session）
            session['verify_code_' + phone] = code
            session['verify_code_time'] = time.time()
            
            # 模拟发送短信（实际应调用短信API，此处展示验证码方便测试）
            app.logger.info(f'验证码: {code} → {phone}')
            return jsonify({
                'success': True,
                'message': f'验证码已发送',
                'code': code  # 课程演示用，生产环境应删除此字段
            })
        
        # 重置密码
        if action == 'reset_password':
            user = User.query.filter_by(phone=phone).first()
            if not user:
                flash('该手机号未注册', 'danger')
                return render_template('forgot_password.html')
            if not user.role == 'customer':
                flash('仅顾客支持在线重置密码，员工请联系店长', 'danger')
                return render_template('forgot_password.html')

            # 验证验证码
            stored_code = session.get('verify_code_' + phone)
            code_time = session.get('verify_code_time', 0)
            
            if not stored_code or stored_code != verify_code:
                flash('验证码错误', 'danger')
                return render_template('forgot_password.html')
            
            # 检查验证码是否过期（5分钟）
            if time.time() - code_time > 300:
                flash('验证码已过期', 'danger')
                return render_template('forgot_password.html')
            
            if new_password != confirm_password:
                flash('两次密码不一致', 'danger')
                return render_template('forgot_password.html')
            
            if len(new_password) < 6:
                flash('密码至少6位', 'danger')
                return render_template('forgot_password.html')
            
            user.set_password(new_password)
            try:
                db.session.commit()
                # 清除验证码
                session.pop('verify_code_' + phone, None)
                session.pop('verify_code_time', None)
                flash('密码重置成功！请登录', 'success')
                return redirect(url_for('login'))
            except Exception as e:
                db.session.rollback()
                flash('重置失败', 'danger')
    
    return render_template('forgot_password.html')


# ==================== 员工端路由 ====================
@app.route('/staff/dashboard')
@login_required
@role_required('staff')
def staff_dashboard():
    """员工仪表盘"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    
    if not staff_info:
        flash('员工信息不存在', 'danger')
        return redirect(url_for('index'))
    
    # 前台可以看到所有预约，美容师只看自己的
    if staff_info.position == 'receptionist':
        # 今日预约数（全部）
        today = date.today()
        today_appointments = Appointment.query.filter_by(
            appointment_date=today
        ).count()
        
        # 本周预约数（全部）
        week_start = today - timedelta(days=today.weekday())
        week_appointments = Appointment.query.filter(
            Appointment.appointment_date >= week_start
        ).count()
        
        # 待处理预约（全部）
        pending_appointments = Appointment.query.filter_by(
            status='pending'
        ).order_by(Appointment.appointment_date.asc()).limit(10).all()
    else:
        # 美容师只看自己的
        # 今日预约数
        today = date.today()
        today_appointments = Appointment.query.filter_by(
            staff_id=staff_info.id,
            appointment_date=today
        ).count()
                
        # 本周预约数
        week_start = today - timedelta(days=today.weekday())
        week_appointments = Appointment.query.filter(
            Appointment.staff_id == staff_info.id,
            Appointment.appointment_date >= week_start
        ).count()
                
        # 待处理预约
        pending_appointments = Appointment.query.filter_by(
            staff_id=staff_info.id,
            status='pending'
        ).order_by(Appointment.appointment_date.asc()).limit(5).all()
    
    return render_template('staff/dashboard.html',
                         staff_info=staff_info,
                         today_appointments=today_appointments,
                         week_appointments=week_appointments,
                         pending_appointments=pending_appointments)


@app.route('/staff/appointments')
@login_required
@role_required('staff')
def staff_appointments():
    """预约管理（前台）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    
    status_filter = request.args.get('status', 'all')
    date_filter = request.args.get('date')
    staff_filter = request.args.get('staff_id')
    search = request.args.get('search', '').strip()

    query = Appointment.query

    # 前台可以看所有预约，美容师只能看自己的
    if staff_info and staff_info.position != 'receptionist':
        query = query.filter_by(staff_id=staff_info.id)

    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    if date_filter:
        query = query.filter_by(appointment_date=date_filter)

    if staff_filter and staff_info.position == 'receptionist':
        query = query.filter_by(staff_id=staff_filter)

    # 顾客姓名搜索
    if search:
        query = query.join(User, Appointment.customer_id == User.id)\
            .filter(User.name.like(f'%{search}%'))
    
    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(
        Appointment.appointment_date.desc(),
        Appointment.time_slot.asc()
    ).paginate(page=page, per_page=10, error_out=False)

    staff_list = Staff.query.filter_by(work_status='active', position='beautician').all()

    return render_template('staff/appointments.html',
                         appointments=pagination.items,
                         pagination=pagination,
                         staff_list=staff_list,
                         current_status=status_filter,
                         current_date=date_filter or '',
                         current_staff=staff_filter or '')


@app.route('/staff/confirm_appointment/<int:appointment_id>')
@login_required
@role_required('staff')
def confirm_appointment(appointment_id):
    """确认预约（仅前台或该预约的美容师可操作）"""
    appointment = Appointment.query.get_or_404(appointment_id)
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or (staff_info.position != 'receptionist' and appointment.staff_id != staff_info.id):
        flash('无权操作此预约', 'danger')
        return redirect(url_for('staff_appointments'))
    appointment.status = 'confirmed'
    db.session.commit()
    flash('预约已确认', 'success')
    return redirect(url_for('staff_appointments'))


@app.route('/staff/edit_appointment/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def edit_appointment(appointment_id):
    """预约改期（仅前台或该预约的美容师可操作）"""
    appointment = Appointment.query.get_or_404(appointment_id)
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or (staff_info.position != 'receptionist' and appointment.staff_id != staff_info.id):
        flash('无权操作此预约', 'danger')
        return redirect(url_for('staff_appointments'))

    if request.method == 'POST':
        new_date_str = request.form.get('appointment_date')
        new_time = request.form.get('time_slot')
        new_staff = request.form.get('staff_id')

        new_date = datetime.strptime(new_date_str, '%Y-%m-%d').date()
        if new_date < date.today():
            flash('不能将预约改为过去的日期', 'warning')
            return render_template('staff/edit_appointment.html',
                                 appointment=appointment,
                                 staff_list=Staff.query.filter_by(work_status='active').all(),
                                 services=Service.query.filter_by(status='active').all(), today=date.today().strftime('%Y-%m-%d'))

        # 检查时间段是否已被预约
        if new_staff:
            existing = Appointment.query.filter(
                Appointment.staff_id == new_staff,
                Appointment.appointment_date == new_date,
                Appointment.time_slot == new_time,
                Appointment.id != appointment_id,
                Appointment.status.in_(['pending', 'confirmed'])
            ).first()

            if existing:
                flash('该时间段已被预约，请选择其他时间', 'warning')
                return render_template('staff/edit_appointment.html',
                                     appointment=appointment,
                                     staff_list=Staff.query.filter_by(work_status='active').all(),
                                     services=Service.query.filter_by(status='active').all(),
                                     today=date.today().strftime('%Y-%m-%d'),
                                     clear_slot=True)

        # 记录旧值用于通知
        old_date = appointment.appointment_date.strftime('%Y-%m-%d')
        old_time = appointment.time_slot
        old_staff_id = appointment.staff_id

        appointment.appointment_date = new_date
        appointment.time_slot = new_time
        if new_staff:
            appointment.staff_id = new_staff

        try:
            db.session.commit()

            # 构建通知内容
            service_name = appointment.service.name if appointment.service else '服务'
            staff_name = appointment.staff.user.name if appointment.staff else '待定'
            changes = []
            if old_date != new_date.strftime('%Y-%m-%d'):
                changes.append(f'{old_date} → {new_date.strftime("%Y-%m-%d")}')
            if old_time != new_time:
                changes.append(f'{old_time} → {new_time}')
            if new_staff and old_staff_id != int(new_staff):
                changes.append(f'美容师已更换为{staff_name}')
            change_detail = '、'.join(changes) if changes else '预约信息已更新'
            msg = f'您的「{service_name}」预约已由工作人员调整：{change_detail}。如有疑问请联系前台。'

            notif = Notification(
                user_id=appointment.customer_id,
                title='预约改期通知',
                content=msg,
                type='appointment',
                is_read=False
            )
            db.session.add(notif)
            db.session.commit()

            flash('预约修改成功，已通知顾客', 'success')
            return redirect(url_for('staff_appointments'))
        except Exception as e:
            db.session.rollback()
            flash('修改失败', 'danger')

    staff_list = Staff.query.filter_by(work_status='active').all()
    services = Service.query.filter_by(status='active').all()

    return render_template('staff/edit_appointment.html', appointment=appointment, staff_list=staff_list, services=services, today=date.today().strftime('%Y-%m-%d'))


@app.route('/staff/walkin_appointment', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def walkin_appointment():
    """现场预约（仅前台）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('现场预约仅限前台操作', 'danger')
        return redirect(url_for('staff_dashboard'))
    if request.method == 'POST':
        customer_name = request.form.get('customer_name')
        customer_phone = request.form.get('customer_phone')
        service_id = request.form.get('service_id', type=int)
        staff_id = request.form.get('staff_id', type=int)
        appointment_date = datetime.strptime(request.form.get('appointment_date'), '%Y-%m-%d').date()
        time_slot = request.form.get('time_slot')
        remarks = request.form.get('remarks', '')

        # 查找或创建顾客
        is_new = False
        customer = User.query.filter_by(phone=customer_phone, role='customer').first()
        if not customer:
            is_new = True
            default_pwd = customer_phone[-6:]
            customer = User(
                name=customer_name,
                phone=customer_phone,
                role='customer',
                level_id=1,
                points=0,
                balance=0.0
            )
            customer.set_password(default_pwd)
            db.session.add(customer)
            db.session.flush()
        
        # 检查时间段是否已被预约
        existing = Appointment.query.filter_by(
            staff_id=staff_id,
            appointment_date=appointment_date,
            time_slot=time_slot,
            status='pending'
        ).first()
        
        if existing:
            flash('该时间段已被预约，请选择其他时间', 'warning')
            return redirect(url_for('walkin_appointment'))
        
        # 创建预约
        appointment = Appointment(
            customer_id=customer.id,
            service_id=service_id,
            staff_id=staff_id,
            appointment_date=appointment_date,
            time_slot=time_slot,
            status='confirmed',  # 现场预约直接确认
            remarks=remarks or '现场预约'
        )
        
        try:
            db.session.add(appointment)
            _update_receptionist_stats(staff_info.id, 'appointment', 0)
            db.session.commit()
            if is_new:
                flash(f'新顾客已创建！登录密码: {default_pwd}，请告知顾客', 'info')
            flash('现场预约创建成功！', 'success')
            return redirect(url_for('staff_appointments'))
        except Exception as e:
            db.session.rollback()
            flash('预约创建失败', 'danger')
    
    customers = User.query.filter_by(role='customer').all()
    services = Service.query.filter_by(status='active').all()
    # 美容师只能选自己，前台可选所有美容师
    if staff_info.position == 'receptionist':
        staff_list = Staff.query.filter_by(position='beautician', work_status='active').all()
    else:
        staff_list = [staff_info]

    return render_template('staff/walkin_appointment.html',
                         customers=customers,
                         services=services,
                         staff_list=staff_list)


@app.route('/staff/register_member', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def register_member():
    """新会员注册"""
    # 权限检查：仅前台可注册会员
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('无权操作', 'danger')
        return redirect(url_for('staff_dashboard'))

    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        level_id = request.form.get('level_id', type=int)
        initial_balance = request.form.get('initial_balance', type=float, default=0)

        if initial_balance < 0:
            flash('初始余额不能为负数', 'danger')
            return redirect(url_for('register_member'))

        # 检查手机号是否已存在
        if User.query.filter_by(phone=phone, role='customer').first():
            flash('该手机号已注册', 'danger')
            return redirect(url_for('register_member'))

        # 创建新会员
        default_pwd = phone[-6:]
        customer = User(
            name=name,
            phone=phone,
            role='customer',
            level_id=level_id,
            points=0,
            balance=initial_balance
        )
        customer.set_password(default_pwd)

        try:
            db.session.add(customer)
            db.session.commit()
            flash('会员注册成功！', 'success')
            app.logger.info(f'新会员注册: {name} {phone} 由员工 {current_user.name} 创建')
            return redirect(url_for('staff_members'))
        except Exception as e:
            db.session.rollback()
            flash('注册失败', 'danger')
    
    levels = MemberLevel.query.all()
    return render_template('staff/register_member.html', levels=levels)


@app.route('/staff/members')
@login_required
@role_required('staff')
def staff_members():
    """会员管理（仅前台）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('无权访问', 'danger')
        return redirect(url_for('staff_dashboard'))

    search = request.args.get('search', '')
    page = request.args.get('page', 1, type=int)

    query = User.query.filter_by(role='customer')
    if search:
        query = query.filter(
            db.or_(User.name.like(f'%{search}%'), User.phone.like(f'%{search}%'))
        )

    pagination = query.paginate(page=page, per_page=10, error_out=False)
    levels = MemberLevel.query.all()

    return render_template('staff/members.html',
                         members=pagination.items,
                         pagination=pagination,
                         levels=levels,
                         search=search)


@app.route('/staff/recharge', methods=['POST'])
@login_required
@role_required('staff')
def staff_recharge():
    """会员充值（仅前台）"""
    # 权限检查：仅前台可充值
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('无权操作', 'danger')
        return redirect(url_for('staff_dashboard'))

    customer_id = request.form.get('customer_id', type=int)
    amount = request.form.get('amount', type=float)
    payment_method = request.form.get('payment_method')

    if amount is None or amount <= 0:
        flash('请输入有效的充值金额', 'danger')
        return redirect(url_for('staff_members'))

    customer = User.query.get_or_404(customer_id)

    # 计算赠送金额（简单规则：充1000送100，充2000送300）
    bonus = 0
    if amount >= 2000:
        bonus = 300
    elif amount >= 1000:
        bonus = 100

    # 创建充值记录
    recharge = Recharge(
        customer_id=customer_id,
        amount=amount,
        bonus=bonus,
        payment_method=payment_method
    )

    # 更新余额
    customer.balance = (customer.balance or 0.0) + amount + bonus

    try:
        db.session.add(recharge)
        _update_receptionist_stats(staff_info.id, 'recharge', amount)
        db.session.commit()
        flash(f'充值成功！充值{amount}元，赠送{bonus}元', 'success')
        app.logger.info(f'充值: 顾客 {customer_id} 充值 {amount}元 赠送 {bonus}元 ({payment_method})')
    except Exception as e:
        db.session.rollback()
        app.logger.error(f'充值失败: {e}', exc_info=True)
        flash('充值失败', 'danger')

    return redirect(url_for('staff_members'))


@app.route('/staff/checkout', methods=['GET', 'POST'])
@login_required
@role_required('staff')
def staff_checkout():
    """收银结算（仅前台）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('无权访问', 'danger')
        return redirect(url_for('staff_dashboard'))
    
    if request.method == 'POST':
        customer_id = request.form.get('customer_id', type=int)
        appointment_id = request.form.get('appointment_id', type=int)
        amount = request.form.get('amount', type=float)
        payment_method = request.form.get('payment_method')
        remarks = request.form.get('remarks', '')
        
        customer = User.query.get_or_404(customer_id)
        
        # 计算折扣
        discount_rate = customer.level.discount_rate if customer.level else 1.0
        discount_amount = amount * (1 - discount_rate)
        final_amount = amount - discount_amount
        
        # 如果使用余额支付
        if payment_method == 'balance':
            if customer.balance < final_amount:
                flash('余额不足', 'danger')
                return redirect(url_for('staff_checkout'))
            customer.balance -= final_amount
        
        # 计算积分（消费1元得1积分）
        points_earned = int(final_amount)
        customer.points += points_earned
        
        # 创建消费记录
        consumption = Consumption(
            customer_id=customer_id,
            appointment_id=appointment_id if appointment_id else None,
            amount=final_amount,
            payment_method=payment_method,
            points_earned=points_earned,
            discount=discount_amount
        )
        
        # 更新预约状态
        if appointment_id:
            appointment = Appointment.query.get(appointment_id)
            if appointment:
                appointment.status = 'completed'

                # 创建业绩记录（如果预约有美容师）
                if appointment.staff_id:
                    commission = final_amount * 0.1  # 10%提成
                    performance = Performance(
                        staff_id=appointment.staff_id,
                        appointment_id=appointment_id,
                        commission=commission,
                        service_amount=final_amount
                    )
                    db.session.add(performance)
        else:
            # 如果没有关联预约，需要手动指定美容师
            staff_id = request.form.get('staff_id', type=int)
            if staff_id:
                commission = final_amount * 0.1
                performance = Performance(
                    staff_id=staff_id,
                    commission=commission,
                    service_amount=final_amount
                )
                db.session.add(performance)
        
        try:
            db.session.add(consumption)
            db.session.commit()
            flash(f'结算成功！实付{final_amount:.2f}元，获得{points_earned}积分', 'success')
            app.logger.info(f'收银: 顾客 {customer_id} 金额 {final_amount}元 ({payment_method})')
            _update_receptionist_stats(staff_info.id, 'checkout', final_amount)
            return redirect(url_for('staff_checkout'))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'收银失败: {e}', exc_info=True)
            flash('结算失败', 'danger')
    
    # GET请求
    customers = User.query.filter_by(role='customer').all()
    pending_appointments = Appointment.query.filter(
        Appointment.status.in_(['confirmed', 'completed'])
    ).order_by(Appointment.appointment_date.desc()).all()
    staff_list = Staff.query.filter_by(position='beautician', work_status='active').all()
    services = Service.query.filter_by(status='active').all()
    
    return render_template('staff/checkout.html',
                         customers=customers,
                         pending_appointments=pending_appointments,
                         staff_list=staff_list,
                         services=services)


@app.route('/staff/complete_service/<int:appointment_id>')
@login_required
@role_required('staff')
def complete_service(appointment_id):
    """完成服务记录"""
    appointment = Appointment.query.get_or_404(appointment_id)
    
    # 只有美容师才能完成自己的预约
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or appointment.staff_id != staff_info.id:
        flash('无权操作此预约', 'danger')
        return redirect(url_for('staff_dashboard'))
    
    if appointment.status != 'confirmed':
        flash('该预约无法标记为完成', 'warning')
        return redirect(url_for('staff_dashboard'))
    
    appointment.status = 'completed'

    try:
        db.session.commit()
        flash('服务已标记为完成，请前往收银台结算', 'success')
    except Exception as e:
        db.session.rollback()
        flash('操作失败', 'danger')
    
    return redirect(url_for('staff_dashboard'))


@app.route('/staff/performance')
@login_required
@role_required('staff')
def staff_performance():
    """业绩查看"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    
    if not staff_info:
        flash('员工信息不存在', 'danger')
        return redirect(url_for('index'))
    
    # 最近90天业绩（可传 ?days=365 查看全部）
    days = request.args.get("days", 90, type=int)
    since = datetime.now() - timedelta(days=days)

    performances = Performance.query.filter_by(
        staff_id=staff_info.id
    ).filter(
        Performance.created_at >= since
    ).order_by(Performance.created_at.desc()).all()
    
    # 统计
    total_commission = sum(p.commission for p in performances)
    total_amount = sum(p.service_amount for p in performances)
    service_count = len(performances)
    
    return render_template('staff/performance.html',
                         performances=performances,
                         total_commission=total_commission,
                         total_amount=total_amount,
                         service_count=service_count)


@app.route('/staff/reviews')
@login_required
@role_required('staff')
def staff_reviews():
    """我的评价（美容师）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    
    if not staff_info:
        flash('员工信息不存在', 'danger')
        return redirect(url_for('index'))
    
    # 获取该美容师的所有评价
    reviews = Review.query.filter_by(
        staff_id=staff_info.id
    ).order_by(Review.created_at.desc()).all()
    
    # 计算平均评分
    if reviews:
        avg_rating = sum(r.rating for r in reviews) / len(reviews)
    else:
        avg_rating = 0
    
    return render_template('staff/reviews.html',
                         reviews=reviews,
                         avg_rating=avg_rating)


@app.route('/staff/receptionist_stats')
@login_required
@role_required('staff')
def staff_receptionist_stats():
    """前台业务统计（仅前台）"""
    staff_info = Staff.query.filter_by(user_id=current_user.id).first()
    if not staff_info or staff_info.position != 'receptionist':
        flash('仅前台可查看', 'danger')
        return redirect(url_for('staff_dashboard'))

    days = request.args.get('days', 30, type=int)
    since = date.today() - timedelta(days=days)

    stats = ReceptionistStats.query.filter(
        ReceptionistStats.staff_id == staff_info.id,
        ReceptionistStats.stat_date >= since
    ).order_by(ReceptionistStats.stat_date.desc()).all()

    total_recharge = sum(s.recharge_amount for s in stats)
    total_recharge_cnt = sum(s.recharge_count for s in stats)
    total_checkout = sum(s.checkout_amount for s in stats)
    total_checkout_cnt = sum(s.checkout_count for s in stats)
    total_appt = sum(s.appointment_count for s in stats)

    return render_template('staff/receptionist_stats.html',
                         stats=stats, days=days,
                         total_recharge=total_recharge,
                         total_recharge_cnt=total_recharge_cnt,
                         total_checkout=total_checkout,
                         total_checkout_cnt=total_checkout_cnt,
                         total_appt=total_appt)


# ==================== 店长端路由 ====================
@app.route('/manager/dashboard')
@login_required
@role_required('manager')
def manager_dashboard():
    """店长仪表盘"""
    # 统计数据
    total_customers = User.query.filter_by(role='customer').count()
    total_staff = Staff.query.count()
    today_appointments = Appointment.query.filter_by(
        appointment_date=date.today()
    ).count()
    
    # 今日营收
    today_consumptions = Consumption.query.filter(
        db.func.date(Consumption.created_at) == date.today()
    ).all()
    today_revenue = sum(c.amount for c in today_consumptions)
    
    # 最近消费记录（只显示有预约关联的）
    recent_consumptions = Consumption.query.filter(
        Consumption.appointment_id.isnot(None)
    ).order_by(
        Consumption.created_at.desc()
    ).limit(10).all()
    
    return render_template('manager/dashboard.html',
                         total_customers=total_customers,
                         total_staff=total_staff,
                         today_appointments=today_appointments,
                         today_revenue=today_revenue,
                         recent_consumptions=recent_consumptions)


@app.route('/manager/employees')
@login_required
@role_required('manager')
def manager_employees():
    """员工管理"""
    search = request.args.get('search', '')
    page = request.args.get('page', 1, type=int)

    query = Staff.query
    if search:
        query = query.join(User).filter(
            db.or_(User.name.like(f'%{search}%'), User.phone.like(f'%{search}%'))
        )

    pagination = query.paginate(page=page, per_page=10, error_out=False)
    return render_template('manager/employees.html', employees=pagination.items,
                         pagination=pagination, search=search)


@app.route('/manager/add_employee', methods=['POST'])
@login_required
@role_required('manager')
def add_employee():
    """添加员工"""
    name = request.form.get('name')
    phone = request.form.get('phone')
    password = request.form.get('password')
    position = request.form.get('position')
    hire_date = request.form.get('hire_date')
    specialty = request.form.get('specialty', '')
    
    # 检查手机号
    if User.query.filter_by(phone=phone).first():
        flash('该手机号已注册', 'danger')
        return redirect(url_for('manager_employees'))
    
    # 创建用户
    user = User(
        name=name,
        phone=phone,
        role='staff'
    )
    user.set_password(password or '123456')
    
    # 创建员工信息
    staff = Staff(
        position=position,
        hire_date=hire_date,
        specialty=specialty
    )
    
    try:
        db.session.add(user)
        db.session.flush()  # 获取user.id
        
        staff.user_id = user.id
        db.session.add(staff)
        db.session.commit()
        
        flash('员工添加成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('添加失败', 'danger')
    
    return redirect(url_for('manager_employees'))


@app.route('/manager/update_employee/<int:staff_id>', methods=['POST'])
@login_required
@role_required('manager')
def update_employee(staff_id):
    """修改员工信息"""
    staff = Staff.query.get_or_404(staff_id)
    
    staff.specialty = request.form.get('specialty', '')
    staff.hire_date = request.form.get('hire_date')
    staff.position = request.form.get('position')
    staff.work_status = request.form.get('work_status', 'active')
    
    try:
        db.session.commit()
        flash('员工信息更新成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('更新失败', 'danger')
    
    return redirect(url_for('manager_employees'))


@app.route('/manager/schedules')
@login_required
@role_required('manager')
def manager_schedules():
    """排班管理"""
    staff_list = Staff.query.filter_by(work_status='active').all()
    
    # 获取所有排班
    schedules = {}
    for staff in staff_list:
        staff_schedules = Schedule.query.filter_by(staff_id=staff.id).all()
        schedules[staff.id] = {s.week_day: s for s in staff_schedules}
    
    week_days = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
    
    return render_template('manager/schedules.html',
                         staff_list=staff_list,
                         schedules=schedules,
                         week_days=week_days)


@app.route('/manager/update_schedule', methods=['POST'])
@login_required
@role_required('manager')
def update_schedule():
    """更新排班"""
    staff_id = request.form.get('staff_id', type=int)
    week_day = request.form.get('week_day', type=int)
    start_time = request.form.get('start_time')
    end_time = request.form.get('end_time')
    is_working = request.form.get('is_working') == 'on'
    
    # 查找现有排班
    schedule = Schedule.query.filter_by(
        staff_id=staff_id,
        week_day=week_day
    ).first()
    
    if schedule:
        schedule.start_time = start_time
        schedule.end_time = end_time
        schedule.is_working = is_working
    else:
        schedule = Schedule(
            staff_id=staff_id,
            week_day=week_day,
            start_time=start_time,
            end_time=end_time,
            is_working=is_working
        )
        db.session.add(schedule)
    
    try:
        db.session.commit()
        flash('排班更新成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('更新失败', 'danger')
    
    return redirect(url_for('manager_schedules'))


@app.route('/manager/services')
@login_required
@role_required('manager')
def manager_services():
    """服务项目管理"""
    search = request.args.get('q', '').strip()
    query = Service.query
    if search:
        query = query.filter(
            db.or_(Service.name.like(f'%{search}%'), Service.description.like(f'%{search}%'))
        )
    services = query.all()
    categories = Category.query.all()
    return render_template('manager/services.html',
                         services=services,
                         categories=categories,
                         search=search)


@app.route('/manager/add_service', methods=['POST'])
@login_required
@role_required('manager')
def add_service():
    """添加服务项目"""
    from werkzeug.utils import secure_filename
    name = request.form.get('name')
    description = request.form.get('description', '')
    duration = request.form.get('duration', type=int)
    price_original = request.form.get('price_original', type=float)
    price_member = request.form.get('price_member', type=float)
    category_id = request.form.get('category_id', type=int)
    image_url = request.form.get('image_url', '').strip()

    # 处理图片上传
    image_file = request.files.get('image_file')
    if image_file and image_file.filename:
        ALLOWED = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
        ext = image_file.filename.rsplit('.', 1)[-1].lower() if '.' in image_file.filename else ''
        if ext in ALLOWED:
            image_file.seek(0, 2)
            if image_file.tell() <= 2 * 1024 * 1024:
                image_file.seek(0)
                filename = secure_filename(f'service_{int(time.time())}_{image_file.filename}')
                upload_dir = os.path.join('static', 'uploads', 'services')
                os.makedirs(upload_dir, exist_ok=True)
                filepath = os.path.join(upload_dir, filename)
                image_file.save(filepath)
                image_url = filepath.replace('\\', '/')

    service = Service(
        name=name,
        description=description,
        duration=duration,
        price_original=price_original,
        price_member=price_member,
        category_id=category_id,
        image_url=image_url if image_url else None,
        status='active'
    )
    
    try:
        db.session.add(service)
        db.session.commit()
        flash('服务项目添加成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('添加失败', 'danger')
    
    return redirect(url_for('manager_services'))


@app.route('/manager/toggle_service/<int:service_id>')
@login_required
@role_required('manager')
def toggle_service(service_id):
    """切换服务项目上架/下架状态"""
    service = Service.query.get_or_404(service_id)
    
    # 切换状态
    if service.status == 'active':
        service.status = 'inactive'
        flash(f'项目「{service.name}」已下架', 'info')
    else:
        service.status = 'active'
        flash(f'项目「{service.name}」已上架', 'success')
    
    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        flash('操作失败', 'danger')
    
    return redirect(url_for('manager_services'))


@app.route('/manager/levels')
@login_required
@role_required('manager')
def manager_levels():
    """会员等级设置"""
    levels = MemberLevel.query.all()
    return render_template('manager/levels.html', levels=levels)


@app.route('/manager/update_level', methods=['POST'])
@login_required
@role_required('manager')
def update_level():
    """更新会员等级"""
    level_id = request.form.get('level_id', type=int)
    discount_rate = request.form.get('discount_rate', type=float)
    points_threshold = request.form.get('points_threshold', type=int)
    
    level = MemberLevel.query.get_or_404(level_id)
    level.discount_rate = discount_rate
    level.points_threshold = points_threshold
    
    try:
        db.session.commit()
        flash('等级设置更新成功', 'success')
    except Exception as e:
        db.session.rollback()
        flash('更新失败', 'danger')
    
    return redirect(url_for('manager_levels'))


@app.route('/manager/reports')
@login_required
@role_required('manager')
def manager_reports():
    """数据报表"""
    # 获取最近7天的营收数据
    today = date.today()
    dates = [(today - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(6, -1, -1)]
    
    revenue_data = []
    for d in dates:
        day_consumptions = Consumption.query.filter(
            db.func.date(Consumption.created_at) == d
        ).all()
        day_revenue = sum(c.amount for c in day_consumptions)
        revenue_data.append({
            'date': d,
            'revenue': day_revenue
        })
    
    # 热门项目排行
    service_stats = db.session.query(
        Service.name,
        db.func.count(Appointment.id).label('count'),
        db.func.sum(Consumption.amount).label('total_amount')
    ).join(
        Appointment, Service.id == Appointment.service_id
    ).outerjoin(
        Consumption, Appointment.id == Consumption.appointment_id
    ).filter(
        Appointment.status == 'completed'
    ).group_by(
        Service.id, Service.name
    ).order_by(
        db.func.count(Appointment.id).desc()
    ).limit(10).all()
    
    # 员工业绩排名
    staff_ranking = db.session.query(
        User.name,
        db.func.count(Performance.id).label('service_count'),
        db.func.sum(Performance.service_amount).label('total_amount'),
        db.func.sum(Performance.commission).label('total_commission')
    ).join(
        Staff, User.id == Staff.user_id
    ).outerjoin(
        Performance, Staff.id == Performance.staff_id
    ).filter(
        User.role == 'staff'
    ).group_by(
        Staff.id, User.name
    ).order_by(
        db.desc(db.func.coalesce(db.func.sum(Performance.service_amount), 0))
    ).limit(10).all()
    
    # 会员增长趋势（按创建日期统计）
    member_growth = db.session.query(
        db.func.date(User.created_at).label('date'),
        db.func.count(User.id).label('count')
    ).filter(
        User.role == 'customer'
    ).group_by(
        db.func.date(User.created_at)
    ).order_by(
        db.func.date(User.created_at)
    ).all()
    
    # 会员消费排行
    member_ranking = db.session.query(
        User.name,
        User.phone,
        db.func.count(Consumption.id).label('consumption_count'),
        db.func.sum(Consumption.amount).label('total_amount')
    ).outerjoin(
        Consumption, User.id == Consumption.customer_id
    ).filter(
        User.role == 'customer'
    ).group_by(
        User.id, User.name, User.phone
    ).order_by(
        db.desc(db.func.coalesce(db.func.sum(Consumption.amount), 0))
    ).limit(10).all()
    
    # 会员等级分布
    level_distribution = db.session.query(
        MemberLevel.name,
        db.func.count(User.id).label('count')
    ).outerjoin(
        User, MemberLevel.id == User.level_id
    ).filter(
        User.role == 'customer'
    ).group_by(
        MemberLevel.id, MemberLevel.name
    ).all()
    
    # 热门美容师排行
    beautician_ranking = db.session.query(
        User.name,
        db.func.count(Appointment.id).label('appointment_count'),
        db.func.sum(Performance.service_amount).label('total_amount')
    ).join(
        Staff, User.id == Staff.user_id
    ).outerjoin(
        Appointment, Staff.id == Appointment.staff_id
    ).outerjoin(
        Performance, Staff.id == Performance.staff_id
    ).filter(
        Staff.position == 'beautician'
    ).group_by(
        Staff.id, User.name
    ).order_by(
        db.desc(db.func.count(Appointment.id))
    ).limit(10).all()
    
    # 时段预约饱和度
    time_slot_stats = db.session.query(
        Appointment.time_slot,
        db.func.count(Appointment.id).label('count')
    ).filter(
        Appointment.status.in_(['pending', 'confirmed'])
    ).group_by(
        Appointment.time_slot
    ).order_by(
        db.func.count(Appointment.id).desc()
    ).all()
    
    # 项目营收占比
    service_revenue_ratio = db.session.query(
        Service.name,
        db.func.sum(Consumption.amount).label('total_amount')
    ).join(
        Appointment, Service.id == Appointment.service_id
    ).join(
        Consumption, Appointment.id == Consumption.appointment_id
    ).filter(
        Appointment.status == 'completed'
    ).group_by(
        Service.id, Service.name
    ).order_by(
        db.desc(db.func.sum(Consumption.amount))
    ).limit(10).all()
    
    # 前台业务统计
    receptionist_stats = db.session.query(
        User.name,
        db.func.sum(ReceptionistStats.recharge_count).label('total_recharge'),
        db.func.sum(ReceptionistStats.recharge_amount).label('total_recharge_amount'),
        db.func.sum(ReceptionistStats.checkout_count).label('total_checkout'),
        db.func.sum(ReceptionistStats.checkout_amount).label('total_checkout_amount')
    ).join(
        Staff, User.id == Staff.user_id
    ).outerjoin(
        ReceptionistStats, Staff.id == ReceptionistStats.staff_id
    ).filter(
        Staff.position == 'receptionist'
    ).group_by(
        Staff.id, User.name
    ).all()
    
    return render_template('manager/reports.html',
                         revenue_data=revenue_data,
                         service_stats=service_stats,
                         staff_ranking=staff_ranking,
                         member_growth=member_growth,
                         member_ranking=member_ranking,
                         level_distribution=level_distribution,
                         beautician_ranking=beautician_ranking,
                         time_slot_stats=time_slot_stats,
                         service_revenue_ratio=service_revenue_ratio,
                         receptionist_stats=receptionist_stats)


@app.route('/manager/settings', methods=['GET', 'POST'])
@login_required
@role_required('manager')
def manager_settings():
    """系统设置"""
    if request.method == 'POST':
        # 门店信息
        for key in ['store_name', 'store_address', 'store_phone', 'business_hours']:
            value = request.form.get(key, '')
            config = StoreConfig.query.filter_by(key=key).first()
            if config:
                config.value = value
            else:
                config = StoreConfig(key=key, value=value)
                db.session.add(config)
        
        # 预约规则
        for key in ['advance_days', 'cancel_hours', 'slot_interval']:
            value = request.form.get(key, '0')
            config = StoreConfig.query.filter_by(key=key).first()
            if config:
                config.value = value
            else:
                config = StoreConfig(key=key, value=value)
                db.session.add(config)
        
        try:
            db.session.commit()
            flash('设置保存成功', 'success')
        except Exception as e:
            db.session.rollback()
            flash('保存失败', 'danger')
        
        return redirect(url_for('manager_settings'))
    
    # 获取配置
    configs = {c.key: c.value for c in StoreConfig.query.all()}
    
    return render_template('manager/settings.html', configs=configs)


# ==================== 智能功能路由 ====================

@app.route('/customer/recommendations')
@login_required
@role_required('customer')
def customer_recommendations():
    """个性化服务推荐 - 基于ML内容推荐算法"""
    from ml_engine import RecommendationEngine
    engine = RecommendationEngine(db)
    recommendations = engine.recommend(current_user.id, top_n=6)
    return render_template('customer/recommendations.html', recommendations=recommendations)


@app.route('/manager/churn-analysis')
@login_required
@role_required('manager')
def manager_churn_analysis():
    """客户流失预警分析"""
    from ml_engine import ChurnPredictor
    predictor = ChurnPredictor(db)
    results = predictor.predict_all_customers()

    # 评分分布（用于柱状图）
    distribution = {'0.0-0.2': 0, '0.2-0.4': 0, '0.4-0.6': 0, '0.6-0.8': 0, '0.8-1.0': 0}
    for r in results:
        score = r['risk_score']
        if score < 0.2: distribution['0.0-0.2'] += 1
        elif score < 0.4: distribution['0.2-0.4'] += 1
        elif score < 0.6: distribution['0.4-0.6'] += 1
        elif score < 0.8: distribution['0.6-0.8'] += 1
        else: distribution['0.8-1.0'] += 1

    return render_template('manager/churn_analysis.html',
                         churn_data=results,
                         distribution=distribution)


@app.route('/manager/flow-prediction')
@login_required
@role_required('manager')
def manager_flow_prediction():
    """客流预测"""
    from ml_engine import FlowPredictor
    predictor = FlowPredictor(db)
    daily = predictor.predict_daily(days_ahead=7)
    hourly = predictor.predict_hourly()
    return render_template('manager/flow_prediction.html', daily=daily, hourly=hourly)


@app.route('/manager/enhanced-analysis')
@login_required
@role_required('manager')
def manager_enhanced_analysis():
    """增强数据分析 - RFM分层、关联分析、CLV、帕累托分析"""
    from data_analysis import RFMAnalyzer, EnhancedReporter
    rfm = RFMAnalyzer(db)
    rfm_result = rfm.analyze()
    reporter = EnhancedReporter(db)
    correlation = reporter.service_correlation()
    weekly = reporter.weekly_trend()
    clv = reporter.customer_lifetime_value()
    pareto = reporter.pareto_analysis()
    return render_template('manager/enhanced_analysis.html',
                         rfm=rfm_result,
                         correlation=correlation,
                         weekly=weekly,
                         clv=clv,
                         pareto=pareto)


@app.route('/manager/export/rfm')
@login_required
@role_required('manager')
def export_rfm():
    """导出RFM分析Excel报表"""
    from data_analysis import RFMAnalyzer, ExcelExporter
    rfm = RFMAnalyzer(db)
    result = rfm.analyze()
    excel = ExcelExporter.export_rfm(result)
    from flask import send_file
    excel.seek(0)
    return send_file(
        excel,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'RFM分析报表_{date.today().strftime("%Y%m%d")}.xlsx'
    )


@app.route('/manager/export/weekly')
@login_required
@role_required('manager')
def export_weekly():
    """导出周度趋势Excel报表"""
    from data_analysis import EnhancedReporter, ExcelExporter
    reporter = EnhancedReporter(db)
    weekly = reporter.weekly_trend()
    excel = ExcelExporter.export_weekly_report(weekly)
    from flask import send_file
    excel.seek(0)
    return send_file(
        excel,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'周度趋势报表_{date.today().strftime("%Y%m%d")}.xlsx'
    )


@app.route('/manager/export/clv')
@login_required
@role_required('manager')
def export_clv():
    """导出客户终身价值Excel报表"""
    from data_analysis import EnhancedReporter, ExcelExporter
    reporter = EnhancedReporter(db)
    clv = reporter.customer_lifetime_value()
    excel = ExcelExporter.export_clv(clv)
    from flask import send_file
    excel.seek(0)
    return send_file(
        excel,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'客户终身价值_{date.today().strftime("%Y%m%d")}.xlsx'
    )


# ==================== AI客服路由 ====================

@app.route('/customer/ai-chat')
@login_required
@role_required('customer')
def ai_chat_page():
    """AI智能客服页面"""
    return render_template('customer/ai_chat.html')


@app.route('/api/ai-chat', methods=['POST'])
@login_required
def api_ai_chat():
    """AI客服API接口"""
    from llm_chat import chatbot
    data = request.get_json()
    message = data.get('message', '').strip()
    if not message:
        return jsonify({'reply': '请输入您的问题'})

    reply = chatbot.chat(current_user.id, message)
    return jsonify({'reply': reply})


@app.route('/api/ai-chat/clear', methods=['POST'])
@login_required
def api_ai_chat_clear():
    """清除对话历史"""
    from llm_chat import chatbot
    chatbot.clear_history(current_user.id)
    return jsonify({'status': 'ok'})


# ==================== API接口 ====================
@app.route('/api/services/<int:service_id>')
@login_required
def api_service_detail(service_id):
    """获取服务项目详情"""
    service = Service.query.get_or_404(service_id)
    return jsonify({
        'id': service.id,
        'name': service.name,
        'price_original': service.price_original,
        'price_member': service.price_member,
        'duration': service.duration
    })


@app.route('/api/staff/<int:service_id>')
@login_required
def api_available_staff(service_id):
    """获取该服务可预约的美容师（按专长匹配筛选）"""
    service = Service.query.get_or_404(service_id)
    staff_list = Staff.query.filter_by(work_status='active', position='beautician').all()

    # 按服务所属分类关键词匹配美容师专长
    matched = []
    category_name = service.category.name if service.category else ''
    for s in staff_list:
        specialty = s.specialty or ''
        if category_name in specialty or service.name in specialty or any(
            kw in specialty for kw in service.name):
            matched.append(s)

    # 如果没有匹配的，返回所有美容师
    if not matched:
        matched = staff_list

    return jsonify([{
        'id': s.id,
        'name': s.user.name,
        'specialty': s.specialty
    } for s in matched])


# ==================== 错误处理 ====================
@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    app.logger.error(f'500服务器错误: {error}', exc_info=True)
    return render_template('500.html'), 500


# ==================== 启动应用 ====================
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(
        debug=app.config.get('DEBUG', False),
        host='127.0.0.1',
        port=int(os.environ.get('PORT', 5000))
    )
