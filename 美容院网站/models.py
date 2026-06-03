# 美容院管理系统 - 数据库模型
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model, UserMixin):
    """用户表 - 存储所有角色用户信息"""
    __tablename__ = 'users'
    __table_args__ = (
        db.Index('idx_user_phone', 'phone'),
        db.Index('idx_user_role_status', 'role', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, comment='姓名')
    phone = db.Column(db.String(20), unique=True, nullable=False, comment='手机号')
    password = db.Column(db.String(255), nullable=False, comment='密码')
    role = db.Column(db.String(20), nullable=False, default='customer',
                     comment='角色: customer/staff/manager')
    level_id = db.Column(db.Integer, db.ForeignKey('member_levels.id'),
                         default=1, comment='会员等级ID')
    points = db.Column(db.Integer, default=0, comment='积分')
    balance = db.Column(db.Float, default=0.0, comment='余额')
    status = db.Column(db.String(20), default='active', comment='状态: active/inactive')
    nickname = db.Column(db.String(50), comment='昵称')
    birthday = db.Column(db.Date, comment='生日')
    avatar = db.Column(db.String(255), comment='头像URL')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建时间')

    # 关联关系
    level = db.relationship('MemberLevel', backref='users')
    staff_info = db.relationship('Staff', backref='user', uselist=False)

    @property
    def is_active(self):
        """账户是否激活 — 从数据库 status 字段读取"""
        return self.status == 'active'

    def set_password(self, password):
        """设置加密密码"""
        self.password = generate_password_hash(password)

    def check_password(self, password):
        """验证密码"""
        return check_password_hash(self.password, password)

    def __repr__(self):
        return f'<User {self.name} {self.phone} [{self.role}]>'

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'phone': self.phone,
            'role': self.role,
            'points': self.points,
            'balance': self.balance,
            'status': self.status
        }


class MemberLevel(db.Model):
    """会员等级表"""
    __tablename__ = 'member_levels'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, comment='等级名称')
    discount_rate = db.Column(db.Float, nullable=False, default=1.0, comment='折扣率')
    points_threshold = db.Column(db.Integer, default=0, comment='升级所需积分阈值')
    description = db.Column(db.Text, comment='等级描述')

    def __repr__(self):
        return f'<MemberLevel {self.name}>'


class Category(db.Model):
    """项目分类表"""
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, comment='分类名称')
    description = db.Column(db.String(200), comment='分类描述')

    services = db.relationship('Service', backref='category', lazy='dynamic')

    def __repr__(self):
        return f'<Category {self.name}>'


class Service(db.Model):
    """服务项目表"""
    __tablename__ = 'services'
    __table_args__ = (
        db.Index('idx_service_status', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), nullable=False, comment='项目名称')
    description = db.Column(db.Text, comment='项目描述')
    duration = db.Column(db.Integer, nullable=False, comment='时长(分钟)')
    price_original = db.Column(db.Float, nullable=False, comment='原价')
    price_member = db.Column(db.Float, nullable=False, comment='会员价')
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'),
                           nullable=False, comment='分类ID')
    status = db.Column(db.String(20), default='active', comment='状态: active/inactive')
    image_url = db.Column(db.String(255), comment='图片URL')

    appointments = db.relationship('Appointment', backref='service', lazy='dynamic')

    def __repr__(self):
        return f'<Service {self.name}>'


class Staff(db.Model):
    """员工表"""
    __tablename__ = 'staff'
    __table_args__ = (
        db.Index('idx_staff_position_status', 'position', 'work_status'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'),
                       unique=True, nullable=False, comment='关联用户ID')
    position = db.Column(db.String(50), nullable=False,
                        comment='职位: receptionist/beautician')
    work_status = db.Column(db.String(20), default='active',
                           comment='工作状态: active/on_leave/resigned')
    hire_date = db.Column(db.Date, comment='入职日期')
    specialty = db.Column(db.String(200), comment='专长技能')
    avatar = db.Column(db.String(255), comment='头像URL')

    appointments = db.relationship('Appointment', backref='staff', lazy='dynamic')
    schedules = db.relationship('Schedule', backref='staff', lazy='dynamic')
    performances = db.relationship('Performance', backref='staff', lazy='dynamic')

    def __repr__(self):
        return f'<Staff {self.position}>'


class Appointment(db.Model):
    """预约表"""
    __tablename__ = 'appointments'
    __table_args__ = (
        db.Index('idx_appt_date', 'appointment_date'),
        db.Index('idx_appt_status', 'status'),
        db.Index('idx_appt_customer', 'customer_id'),
        db.Index('idx_appt_staff_date', 'staff_id', 'appointment_date'),
        db.Index('idx_appt_date_status', 'appointment_date', 'status'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('users.id'),
                           nullable=False, comment='顾客ID')
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'),
                          nullable=False, comment='服务项目ID')
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'),
                        comment='美容师ID')
    appointment_date = db.Column(db.Date, nullable=False, comment='预约日期')
    time_slot = db.Column(db.String(20), nullable=False, comment='时间段')
    status = db.Column(db.String(20), default='pending',
                      comment='状态: pending/confirmed/completed/cancelled')
    remarks = db.Column(db.Text, comment='备注')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建时间')

    customer = db.relationship('User', foreign_keys=[customer_id], backref='appointments')
    consumption = db.relationship('Consumption', backref='appointment', uselist=False)
    performance = db.relationship('Performance', backref='appointment', uselist=False)

    def __repr__(self):
        return f'<Appointment {self.appointment_date} {self.time_slot} [{self.status}]>'


class Consumption(db.Model):
    """消费记录表"""
    __tablename__ = 'consumptions'
    __table_args__ = (
        db.Index('idx_cons_customer', 'customer_id'),
        db.Index('idx_cons_date', 'created_at'),
        db.Index('idx_cons_customer_date', 'customer_id', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('users.id'),
                           nullable=False, comment='顾客ID')
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointments.id'),
                              comment='预约ID')
    amount = db.Column(db.Float, nullable=False, comment='消费金额')
    payment_method = db.Column(db.String(20), nullable=False,
                              comment='支付方式: cash/wechat/alipay/balance')
    points_earned = db.Column(db.Integer, default=0, comment='获得积分')
    discount = db.Column(db.Float, default=0.0, comment='折扣金额')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='消费时间')

    customer = db.relationship('User', foreign_keys=[customer_id],
                              backref='consumptions')

    def __repr__(self):
        return f'<Consumption {self.amount} on {self.created_at}>'


class Recharge(db.Model):
    """充值记录表"""
    __tablename__ = 'recharges'
    __table_args__ = (
        db.Index('idx_rec_customer', 'customer_id'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('users.id'),
                           nullable=False, comment='顾客ID')
    amount = db.Column(db.Float, nullable=False, comment='充值金额')
    bonus = db.Column(db.Float, default=0.0, comment='赠送金额')
    payment_method = db.Column(db.String(20), nullable=False,
                              comment='支付方式')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='充值时间')

    customer = db.relationship('User', foreign_keys=[customer_id],
                              backref='recharges')

    def __repr__(self):
        return f'<Recharge {self.amount}>'


class Schedule(db.Model):
    """排班表"""
    __tablename__ = 'schedules'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'),
                        nullable=False, comment='员工ID')
    week_day = db.Column(db.Integer, nullable=False,
                        comment='星期: 1-7 (周一到周日)')
    start_time = db.Column(db.String(10), nullable=False, comment='开始时间')
    end_time = db.Column(db.String(10), nullable=False, comment='结束时间')
    is_working = db.Column(db.Boolean, default=True, comment='是否工作')

    def __repr__(self):
        return f'<Schedule day={self.week_day}>'


class Performance(db.Model):
    """业绩表"""
    __tablename__ = 'performance'
    __table_args__ = (
        db.Index('idx_perf_staff', 'staff_id'),
        db.Index('idx_perf_date', 'created_at'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'),
                        nullable=False, comment='员工ID')
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointments.id'),
                              unique=True, comment='预约ID')
    commission = db.Column(db.Float, default=0.0, comment='提成金额')
    service_amount = db.Column(db.Float, default=0.0, comment='服务金额')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='记录时间')

    def __repr__(self):
        return f'<Performance commission={self.commission}>'


class Review(db.Model):
    """评价表"""
    __tablename__ = 'reviews'
    __table_args__ = (
        db.Index('idx_review_staff', 'staff_id'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('users.id'),
                           nullable=False, comment='顾客ID')
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'),
                        nullable=False, comment='美容师ID')
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointments.id'),
                              unique=True, comment='预约ID')
    rating = db.Column(db.Integer, nullable=False, comment='评分: 1-5星')
    content = db.Column(db.Text, comment='评价内容')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='评价时间')

    customer = db.relationship('User', foreign_keys=[customer_id], backref='reviews')
    staff = db.relationship('Staff', foreign_keys=[staff_id], backref='reviews')

    def __repr__(self):
        return f'<Review rating={self.rating}>'


class StoreConfig(db.Model):
    """门店配置表"""
    __tablename__ = 'store_config'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    key = db.Column(db.String(50), unique=True, nullable=False, comment='配置键')
    value = db.Column(db.Text, comment='配置值')
    description = db.Column(db.String(200), comment='配置说明')


class ReceptionistStats(db.Model):
    """前台业务统计表"""
    __tablename__ = 'receptionist_stats'
    __table_args__ = (
        db.Index('idx_rstats_staff_date', 'staff_id', 'stat_date'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'),
                        nullable=False, comment='前台ID')
    stat_date = db.Column(db.Date, nullable=False, comment='统计日期')
    recharge_count = db.Column(db.Integer, default=0, comment='充值次数')
    recharge_amount = db.Column(db.Float, default=0.0, comment='充值金额')
    checkout_count = db.Column(db.Integer, default=0, comment='收银次数')
    checkout_amount = db.Column(db.Float, default=0.0, comment='收银金额')
    appointment_count = db.Column(db.Integer, default=0, comment='预约次数')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='记录时间')

    staff = db.relationship('Staff', foreign_keys=[staff_id], backref='stats')

    def __repr__(self):
        return f'<ReceptionistStats {self.stat_date}>'


class Notification(db.Model):
    """消息通知表"""
    __tablename__ = 'notifications'
    __table_args__ = (
        db.Index('idx_notif_user_unread', 'user_id', 'is_read'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, comment='接收用户ID')
    title = db.Column(db.String(100), nullable=False, comment='通知标题')
    content = db.Column(db.Text, comment='通知内容')
    type = db.Column(db.String(20), default='system', comment='类型: system/appointment/promotion')
    is_read = db.Column(db.Boolean, default=False, comment='是否已读')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建时间')

    user = db.relationship('User', backref='notifications')

    def __repr__(self):
        return f'<Notification {self.title}>'
