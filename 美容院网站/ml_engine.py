# 美容院管理系统 - 机器学习引擎
# 提供服务推荐、客流预测、流失预警功能
import numpy as np
from collections import Counter
from datetime import datetime, timedelta, date
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class RecommendationEngine:
    """基于内容的服务推荐引擎 - 使用TF-IDF和余弦相似度"""

    def __init__(self, db_instance):
        self.db = db_instance

    def _get_user_profile(self, customer_id):
        """获取用户画像：消费过的服务类别及频次"""
        from models import Consumption, Appointment, Service, Category
        consumptions = (
            Consumption.query
            .join(Appointment, Consumption.appointment_id == Appointment.id)
            .join(Service, Appointment.service_id == Service.id)
            .filter(Consumption.customer_id == customer_id)
            .all()
        )
        category_counter = Counter()
        service_ids = set()
        for c in consumptions:
            if c.appointment:
                service = c.appointment.service
                if service:
                    category_counter[service.category_id] += 1
                    service_ids.add(service.id)
        return category_counter, service_ids

    def recommend(self, customer_id, top_n=5):
        """为指定客户推荐服务项目"""
        from models import Service, Category
        all_services = Service.query.filter_by(status='active').all()
        if not all_services:
            return []

        cat_counter, used_ids = self._get_user_profile(customer_id)

        # 预加载所有分类到字典，避免 N+1 查询
        categories = {c.id: c for c in Category.query.all()}

        # 构建服务特征文本用于TF-IDF
        service_texts = []
        for s in all_services:
            cat = categories.get(s.category_id)
            cat_name = cat.name if cat else ""
            text = f"{s.name} {cat_name} {s.description or ''}"
            service_texts.append(text)

        # TF-IDF向量化
        vectorizer = TfidfVectorizer(token_pattern=r'(?u)\b\w+\b')
        try:
            service_vectors = vectorizer.fit_transform(service_texts)
        except ValueError:
            return all_services[:top_n]

        # 构建用户偏好向量（使用预加载的 categories 字典）
        if cat_counter:
            user_profile_text = " ".join([
                f"{categories[cid].name} " * min(freq, 5)
                for cid, freq in cat_counter.most_common()
                if cid in categories
            ])
            try:
                user_vector = vectorizer.transform([user_profile_text])
                similarities = cosine_similarity(user_vector, service_vectors).flatten()
            except Exception:
                similarities = np.ones(len(all_services))
        else:
            # 新用户：按热门程度推荐
            similarities = np.ones(len(all_services))

        # 对已消费的服务降权
        for i, s in enumerate(all_services):
            if s.id in used_ids:
                similarities[i] *= 0.3

        # 按相似度排序
        ranked = sorted(
            zip(all_services, similarities),
            key=lambda x: x[1],
            reverse=True
        )
        return [s for s, _ in ranked[:top_n]]


class ChurnPredictor:
    """客户流失预测引擎 - 基于RFM特征的多因素评分模型"""

    WEIGHT_RECENCY = 0.35      # 最近消费时间权重
    WEIGHT_FREQUENCY = 0.25    # 消费频率权重
    WEIGHT_MONETARY = 0.20     # 消费金额权重
    WEIGHT_ENGAGEMENT = 0.20   # 互动参与权重

    CHURN_THRESHOLD_HIGH = 0.6
    CHURN_THRESHOLD_MEDIUM = 0.35

    def __init__(self, db_instance):
        self.db = db_instance

    def predict_all_customers(self):
        """预测所有客户流失风险（含详细数据，用于差异化建议）"""
        from models import User, Consumption, Appointment
        customers = User.query.filter_by(role='customer', status='active').all()
        if not customers:
            return []

        customer_ids = [c.id for c in customers]
        today = date.today()

        # 批量查询：一次获取所有客户的消费总额
        spent_rows = self.db.session.query(
            Consumption.customer_id,
            self.db.func.coalesce(self.db.func.sum(Consumption.amount), 0).label('total')
        ).filter(
            Consumption.customer_id.in_(customer_ids)
        ).group_by(Consumption.customer_id).all()
        spent_map = {row[0]: float(row[1]) for row in spent_rows}

        # 批量查询：一次获取所有客户的预约次数
        appt_rows = self.db.session.query(
            Appointment.customer_id,
            self.db.func.count(Appointment.id).label('cnt')
        ).filter(
            Appointment.customer_id.in_(customer_ids),
            Appointment.status == 'completed'
        ).group_by(Appointment.customer_id).all()
        appt_map = {row[0]: row[1] for row in appt_rows}

        results = []
        for customer in customers:
            score = self._calculate_risk(customer, today)
            if score >= self.CHURN_THRESHOLD_HIGH:
                level = 'high'
            elif score >= self.CHURN_THRESHOLD_MEDIUM:
                level = 'medium'
            else:
                level = 'low'
            results.append({
                    'id': customer.id,
                    'name': customer.name,
                    'phone': customer.phone,
                    'risk_score': round(score, 2),
                    'risk_level': level,
                    'total_spent': spent_map.get(customer.id, 0.0),
                    'appointment_count': appt_map.get(customer.id, 0),
                    'points': customer.points,
                    'balance': float(customer.balance),
                })
        results.sort(key=lambda x: x['risk_score'], reverse=True)
        return results

    def predict_single(self, customer_id):
        """预测单个客户流失风险"""
        from models import User
        customer = User.query.get(customer_id)
        if not customer:
            return None
        score = self._calculate_risk(customer, date.today())
        return {
            'id': customer.id,
            'name': customer.name,
            'risk_score': round(score, 2),
            'risk_level': 'high' if score >= self.CHURN_THRESHOLD_HIGH
                          else 'medium' if score >= self.CHURN_THRESHOLD_MEDIUM
                          else 'low',
        }

    def _calculate_risk(self, customer, today):
        """多因素流失风险评分 (0-1, 越高越危险)"""
        from models import Consumption, Appointment

        # 最近消费时间评分
        latest = (
            Consumption.query
            .filter_by(customer_id=customer.id)
            .order_by(Consumption.created_at.desc())
            .first()
        )
        if latest:
            days_since = (today - latest.created_at.date()).days
            recency_score = min(days_since / 180.0, 1.0)
        else:
            days_since = (today - customer.created_at.date()).days if customer.created_at else 180
            recency_score = min(days_since / 180.0, 1.0)

        # 消费频率评分（只看近180天）
        recent_cutoff = today - timedelta(days=180)
        total_appointments = Appointment.query.filter(
            Appointment.customer_id == customer.id,
            Appointment.status == 'completed',
            Appointment.appointment_date >= recent_cutoff
        ).count()
        if total_appointments == 0:
            frequency_score = 1.0
        elif total_appointments < 3:
            frequency_score = 0.7
        elif total_appointments < 6:
            frequency_score = 0.4
        elif total_appointments < 10:
            frequency_score = 0.2
        else:
            frequency_score = 0.05

        # 消费金额评分
        total_spent = self.db.session.query(
            self.db.func.coalesce(self.db.func.sum(Consumption.amount), 0)
        ).filter(Consumption.customer_id == customer.id).scalar()
        if total_spent < 100:
            monetary_score = 0.8
        elif total_spent < 500:
            monetary_score = 0.5
        elif total_spent < 2000:
            monetary_score = 0.25
        else:
            monetary_score = 0.05

        # 互动参与评分（基于积分和余额）
        if customer.balance > 200 or customer.points > 1000:
            engagement_score = 0.1
        elif customer.balance > 50 or customer.points > 300:
            engagement_score = 0.3
        else:
            engagement_score = 0.6

        risk = (
            self.WEIGHT_RECENCY * recency_score +
            self.WEIGHT_FREQUENCY * frequency_score +
            self.WEIGHT_MONETARY * monetary_score +
            self.WEIGHT_ENGAGEMENT * engagement_score
        )
        return min(risk, 1.0)


class FlowPredictor:
    """客流预测引擎 - 基于历史日均值和星期因子"""

    def __init__(self, db_instance):
        self.db = db_instance

    def predict_daily(self, days_ahead=7):
        """预测未来N天的每日客流量（基于历史日均预约数+星期调整）"""
        from models import Appointment
        today = date.today()

        # 统计过去60天各星期几的日均预约量
        weekday_counts = {i: [] for i in range(7)}
        for i in range(60, 0, -1):
            d = today - timedelta(days=i)
            count = Appointment.query.filter(
                Appointment.appointment_date == d,
                Appointment.status.in_(['completed', 'confirmed'])
            ).count()
            weekday_counts[d.weekday()].append(count)

        # 计算每个星期几的日均值
        weekday_avg = {}
        for wd, counts in weekday_counts.items():
            weekday_avg[wd] = np.mean(counts) if counts else 0

        # 总体日均值作为回退
        all_counts = [c for counts in weekday_counts.values() for c in counts]
        overall_avg = np.mean(all_counts) if all_counts else 0

        predictions = []
        for i in range(1, days_ahead + 1):
            pred_date = today + timedelta(days=i)
            weekday = pred_date.weekday()
            # 用该星期几的历史均值，如果没有足够数据则用总体均值
            base = weekday_avg.get(weekday, overall_avg)
            if base < 0.5:
                base = max(base, overall_avg)
            pred_value = max(1, round(base))
            predictions.append({
                'date': pred_date.strftime('%Y-%m-%d'),
                'weekday': ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][weekday],
                'predicted_count': pred_value,
                'confidence': '高' if i <= 3 else '中' if i <= 5 else '低',
            })

        return predictions

    def predict_hourly(self, target_date=None):
        """预测指定日期的分时段客流量"""
        if target_date is None:
            target_date = date.today() + timedelta(days=1)

        from models import Appointment
        time_slots = ['09:00-10:00', '10:00-11:00', '11:00-12:00',
                      '13:00-14:00', '14:00-15:00', '15:00-16:00',
                      '16:00-17:00', '17:00-18:00', '18:00-19:00']

        # 历史同时段平均
        historical_avg = {}
        for slot in time_slots:
            count = Appointment.query.filter(
                Appointment.time_slot == slot,
                Appointment.status.in_(['completed', 'confirmed'])
            ).count()
            historical_avg[slot] = count / 30.0 if count > 0 else 0.5

        # 星期因子
        weekday = target_date.weekday()
        factor = 1.3 if weekday >= 5 else 0.85 if weekday == 1 else 1.0

        predictions = []
        for slot in time_slots:
            pred = max(0.2, historical_avg[slot] * factor)
            predictions.append({
                'time_slot': slot,
                'predicted_count': round(pred, 1),
                'avg_historical': round(historical_avg[slot], 1),
            })
        return predictions
