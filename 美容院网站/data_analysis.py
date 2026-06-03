# 美容院管理系统 - 数据分析模块
# 提供RFM客户分层、增强报表、Excel导出功能
import pandas as pd
from datetime import datetime, date, timedelta
from io import BytesIO


class RFMAnalyzer:
    """RFM客户价值分层分析"""

    def __init__(self, db_instance):
        self.db = db_instance

    def analyze(self):
        """执行RFM分析，返回分层结果"""
        from models import User, Consumption
        from sqlalchemy import func

        today = date.today()
        customers = User.query.filter_by(role='customer', status='active').all()
        if not customers:
            return {'summary': {}, 'segments': [], 'detail': []}

        customer_ids = [c.id for c in customers]
        id_to_customer = {c.id: c for c in customers}

        # 批量查询：一次获取所有客户的 RFM 数据
        # 最新消费日期
        latest_rows = self.db.session.query(
            Consumption.customer_id,
            func.max(Consumption.created_at).label('latest')
        ).filter(
            Consumption.customer_id.in_(customer_ids)
        ).group_by(Consumption.customer_id).all()
        latest_map = {row[0]: row[1] for row in latest_rows}

        # 消费次数
        freq_rows = self.db.session.query(
            Consumption.customer_id,
            func.count(Consumption.id).label('cnt')
        ).filter(
            Consumption.customer_id.in_(customer_ids)
        ).group_by(Consumption.customer_id).all()
        freq_map = {row[0]: row[1] for row in freq_rows}

        # 消费总额
        mone_rows = self.db.session.query(
            Consumption.customer_id,
            func.coalesce(func.sum(Consumption.amount), 0).label('total')
        ).filter(
            Consumption.customer_id.in_(customer_ids)
        ).group_by(Consumption.customer_id).all()
        mone_map = {row[0]: float(row[1]) for row in mone_rows}

        records = []
        for c in customers:
            latest = latest_map.get(c.id)
            if latest:
                recency = (today - latest.date()).days
            else:
                recency = (today - c.created_at.date()).days if c.created_at else 365
            frequency = freq_map.get(c.id, 0)
            monetary = mone_map.get(c.id, 0.0)

            records.append({
                'customer_id': c.id,
                'name': c.name,
                'phone': c.phone,
                'recency': recency,
                'frequency': frequency,
                'monetary': monetary,
                'points': c.points,
                'balance': float(c.balance),
            })

        df = pd.DataFrame(records)

        # RFM评分 (5分制，5=最好)
        if len(df) > 0:
            df['r_score'] = pd.cut(df['recency'],
                                    bins=[-1, 7, 30, 90, 180, 36500],
                                    labels=[5, 4, 3, 2, 1]).astype(int)
            df['f_score'] = pd.cut(df['frequency'],
                                    bins=[-1, 0, 2, 5, 10, 99999],
                                    labels=[1, 2, 3, 4, 5]).astype(int)
            df['m_score'] = pd.cut(df['monetary'],
                                    bins=[-1, 100, 500, 2000, 5000, 999999],
                                    labels=[1, 2, 3, 4, 5]).astype(int)

            df['rfm_total'] = df['r_score'] + df['f_score'] + df['m_score']

            def classify(row):
                total = row['rfm_total']
                if total >= 13:
                    return '高价值客户'
                elif total >= 10:
                    return '重要发展客户'
                elif total >= 7:
                    return '一般保持客户'
                elif total >= 5:
                    return '低价值客户'
                else:
                    return '流失风险客户'

            df['segment'] = df.apply(classify, axis=1)

        segment_counts = df['segment'].value_counts().to_dict()
        segment_avg = df.groupby('segment').agg({
            'monetary': 'mean', 'frequency': 'mean', 'recency': 'mean'
        }).round(1).to_dict('index')

        return {
            'summary': {
                'total_customers': len(df),
                'total_revenue': round(df['monetary'].sum(), 2),
                'avg_revenue_per_customer': round(df['monetary'].mean(), 2),
                'segment_distribution': segment_counts,
            },
            'segments': [
                {'name': seg, 'count': cnt,
                 'avg_revenue': round(segment_avg.get(seg, {}).get('monetary', 0), 1),
                 'avg_frequency': round(segment_avg.get(seg, {}).get('frequency', 0), 1)}
                for seg, cnt in segment_counts.items()
            ],
            'detail': df.sort_values('rfm_total', ascending=False).to_dict('records'),
        }


class EnhancedReporter:
    """增强数据分析报表"""

    def __init__(self, db_instance):
        self.db = db_instance

    def service_correlation(self):
        """服务项目关联分析 - 哪些服务经常一起被购买"""
        from models import Consumption, Appointment

        # 获取每个客户消费过的服务列表
        customers_services = {}
        consumptions = (
            Consumption.query
            .join(Appointment, Consumption.appointment_id == Appointment.id)
            .filter(Appointment.service_id.isnot(None))
            .all()
        )
        for c in consumptions:
            if c.appointment and c.appointment.service_id:
                cid = c.customer_id
                sid = c.appointment.service_id
                if cid not in customers_services:
                    customers_services[cid] = set()
                customers_services[cid].add(sid)

        # 计算服务对的共现次数
        from models import Service
        pair_counts = {}
        for sid_set in customers_services.values():
            sids = sorted(sid_set)
            for i in range(len(sids)):
                for j in range(i + 1, len(sids)):
                    pair = (sids[i], sids[j])
                    pair_counts[pair] = pair_counts.get(pair, 0) + 1

        # 取Top关联对
        top_pairs = sorted(pair_counts.items(), key=lambda x: x[1], reverse=True)[:15]
        result = []
        for (s1, s2), count in top_pairs:
            svc1 = Service.query.get(s1)
            svc2 = Service.query.get(s2)
            if svc1 and svc2:
                result.append({
                    'service_a': svc1.name,
                    'service_b': svc2.name,
                    'co_occurrence': count,
                })
        return result

    def pareto_analysis(self):
        """帕累托分析 - 计算前20%客户贡献的营收占比"""
        from models import User, Consumption
        results = self.db.session.query(
            Consumption.customer_id,
            self.db.func.sum(Consumption.amount).label('total')
        ).group_by(Consumption.customer_id).order_by(
            self.db.desc(self.db.func.sum(Consumption.amount))
        ).all()

        if not results:
            return None

        total_revenue = sum(float(r.total) for r in results)
        top_20_count = max(1, int(len(results) * 0.2))
        top_20_revenue = sum(float(r.total) for r in results[:top_20_count])
        top_20_pct = round(top_20_revenue / total_revenue * 100, 1) if total_revenue > 0 else 0

        # 累计占比曲线数据（降采样到20个点，避免图表卡顿）
        cumulative = []
        cum = 0
        step = max(1, len(results) // 20)
        for i in range(0, len(results), step):
            chunk = results[i:i + step]
            cum += sum(float(r.total) for r in chunk)
            pct = round(min(i + step, len(results)) / len(results) * 100, 0)
            cum_pct = round(cum / total_revenue * 100, 1) if total_revenue > 0 else 0
            cumulative.append({'customer_pct': pct, 'revenue_pct': cum_pct})
        # 确保最后一个点是100%
        if cumulative and cumulative[-1]['customer_pct'] < 100:
            cumulative.append({'customer_pct': 100, 'revenue_pct': 100})

        # Top客户明细（批量查询，避免N+1问题）
        top_ids = [r.customer_id for r in results[:top_20_count]]
        users_map = {u.id: u for u in User.query.filter(User.id.in_(top_ids)).all()}
        top_customers = []
        for r in results[:top_20_count]:
            user = users_map.get(r.customer_id)
            top_customers.append({
                'name': user.name if user else '未知',
                'phone': user.phone if user else '',
                'revenue': round(float(r.total), 2),
                'share_pct': round(float(r.total) / total_revenue * 100, 1) if total_revenue > 0 else 0,
            })

        return {
            'total_customers': len(results),
            'total_revenue': round(total_revenue, 2),
            'top_20_count': top_20_count,
            'top_20_revenue': round(top_20_revenue, 2),
            'top_20_pct': top_20_pct,
            'cumulative': cumulative,
            'top_customers': top_customers,
        }

    def weekly_trend(self):
        """周度趋势分析"""
        from models import Consumption, Appointment
        today = date.today()
        start = today - timedelta(days=63)

        daily_data = []
        for i in range(63):
            d = start + timedelta(days=i)
            revenue = self.db.session.query(
                self.db.func.coalesce(self.db.func.sum(Consumption.amount), 0)
            ).filter(
                self.db.func.date(Consumption.created_at) == d
            ).scalar()
            appointments = Appointment.query.filter(
                Appointment.appointment_date == d
            ).count()
            daily_data.append({
                'date': d.strftime('%Y-%m-%d'),
                'revenue': float(revenue),
                'appointments': appointments,
                'weekday': d.weekday(),
            })

        df = pd.DataFrame(daily_data)
        if len(df) == 0:
            return []

        df['week'] = df.index // 7
        weekly = df.groupby('week').agg({
            'revenue': 'sum', 'appointments': 'sum'
        }).round(1)

        weeks = []
        for idx, row in weekly.iterrows():
            week_start = (start + timedelta(days=int(idx) * 7)).strftime('%m/%d')
            weeks.append({
                'label': f'第{int(idx)+1}周({week_start}起)',
                'revenue': round(row['revenue'], 1),
                'appointments': int(row['appointments']),
            })
        return weeks

    def customer_lifetime_value(self):
        """客户终身价值分析"""
        from models import Consumption
        results = self.db.session.query(
            Consumption.customer_id,
            self.db.func.count(Consumption.id).label('count'),
            self.db.func.sum(Consumption.amount).label('total'),
            self.db.func.avg(Consumption.amount).label('avg_amount'),
            self.db.func.max(Consumption.created_at).label('last_date'),
            self.db.func.min(Consumption.created_at).label('first_date'),
        ).group_by(Consumption.customer_id).all()

        # 批量加载所有用户到字典
        customer_ids = [r.customer_id for r in results]
        from models import User
        users = User.query.filter(User.id.in_(customer_ids)).all()
        user_map = {u.id: u for u in users}

        clv_data = []
        for r in results:
            user = user_map.get(r.customer_id)
            if not user:
                continue
            days_active = max((r.last_date - r.first_date).days, 1) if r.last_date and r.first_date else 1
            monthly_freq = r.count / max(days_active / 30.0, 1)
            estimated_annual = monthly_freq * 12 * r.avg_amount if r.avg_amount else 0

            clv_data.append({
                'customer_id': r.customer_id,
                'name': user.name,
                'phone': user.phone,
                'total_spent': round(float(r.total), 2),
                'order_count': r.count,
                'avg_order': round(float(r.avg_amount or 0), 2),
                'estimated_annual_value': round(float(estimated_annual), 2),
            })

        clv_data.sort(key=lambda x: x['estimated_annual_value'], reverse=True)
        return clv_data[:20]


class ExcelExporter:
    """Excel报表导出"""

    @staticmethod
    def export_rfm(analysis_result):
        """导出RFM分析结果"""
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # 概览sheet
            summary = analysis_result.get('summary', {})
            pd.DataFrame([summary]).to_excel(writer, sheet_name='概览', index=False)

            # 分层sheet
            segments = analysis_result.get('segments', [])
            if segments:
                pd.DataFrame(segments).to_excel(writer, sheet_name='客户分层', index=False)

            # 明细sheet
            detail = analysis_result.get('detail', [])
            if detail:
                df_detail = pd.DataFrame(detail)
                cols = ['name', 'phone', 'recency', 'frequency', 'monetary',
                        'r_score', 'f_score', 'm_score', 'rfm_total', 'segment']
                df_detail = df_detail[[c for c in cols if c in df_detail.columns]]
                df_detail.to_excel(writer, sheet_name='客户明细', index=False)

        output.seek(0)
        return output

    @staticmethod
    def export_weekly_report(weekly_data):
        """导出周度趋势报表"""
        output = BytesIO()
        df = pd.DataFrame(weekly_data)
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='周度趋势', index=False)
        output.seek(0)
        return output

    @staticmethod
    def export_clv(clv_data):
        """导出客户终身价值分析"""
        output = BytesIO()
        df = pd.DataFrame(clv_data)
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='客户终身价值', index=False)
        output.seek(0)
        return output
