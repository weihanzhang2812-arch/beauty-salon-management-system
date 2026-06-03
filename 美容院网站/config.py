# 美容院管理系统配置文件
import os
import secrets

class Config:
    """应用配置类"""
    # 密钥配置 — 优先从环境变量读取，否则随机生成
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)

    # 管理员授权密码 — 员工/店长注册时需要
    # 生产环境务必通过环境变量覆盖此默认值
    ADMIN_REGISTER_PASSWORD = os.environ.get('ADMIN_REGISTER_PASSWORD') or 'admin888'

    # 数据库配置
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'mysql+pymysql://root:123456@localhost:3306/beauty_salon?charset=utf8mb4'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False

    # 分页配置
    ITEMS_PER_PAGE = 10

    # 会话配置
    PERMANENT_SESSION_LIFETIME = 3600  # 1小时
    SESSION_COOKIE_SECURE = os.environ.get('HTTPS', '').lower() == 'true'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # 时区配置
    TIMEZONE = 'Asia/Shanghai'

    # 调试模式
    DEBUG = os.environ.get('FLASK_DEBUG', '').lower() == 'true'

    # 登录安全
    MAX_LOGIN_ATTEMPTS = 5           # 最大登录尝试次数
    LOGIN_LOCKOUT_MINUTES = 15       # 锁定时间（分钟）
