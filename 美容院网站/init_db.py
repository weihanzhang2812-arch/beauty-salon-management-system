# 美容院管理系统 - 完整的测试数据填充脚本（2000+条消费记录）
from app import app, db
from models import User, MemberLevel, Category, Service, Staff, Appointment, Consumption, Recharge, Schedule, Performance, Review, StoreConfig, ReceptionistStats, Notification
from datetime import datetime, date, timedelta
import random

def init_data():
    """初始化丰富的测试数据"""
    with app.app_context():
        db.drop_all()
        db.create_all()
        random.seed(42)

        print("开始创建测试数据...")

        # 1. 会员等级
        levels = [
            MemberLevel(name='普通会员', discount_rate=1.0, points_threshold=0, description='新注册用户'),
            MemberLevel(name='银卡会员', discount_rate=0.95, points_threshold=1000, description='消费满1000积分'),
            MemberLevel(name='金卡会员', discount_rate=0.9, points_threshold=5000, description='消费满5000积分'),
            MemberLevel(name='钻石会员', discount_rate=0.85, points_threshold=10000, description='消费满10000积分')
        ]
        db.session.add_all(levels)
        db.session.commit()
        print("会员等级创建完成")

        # 2. 项目分类
        categories = [
            Category(name='面部护理', description='各类面部美容护理项目'),
            Category(name='身体护理', description='身体按摩、塑形等项目'),
            Category(name='美甲美睫', description='美甲、美睫服务'),
            Category(name='美发造型', description='洗剪吹、染发、烫发等'),
            Category(name='SPA水疗', description='高端SPA水疗服务')
        ]
        db.session.add_all(categories)
        db.session.commit()

        # 3. 服务项目
        services = [
            Service(name='深层清洁护理', description='深层清洁毛孔，去除黑头粉刺，恢复肌肤清透', duration=60, price_original=298, price_member=268, category_id=1,
                   image_url='https://images.pexels.com/photos/3738347/pexels-photo-3738347.jpeg?w=400&h=300&fit=crop'),
            Service(name='补水保湿护理', description='三重玻尿酸深层补水，锁住水分', duration=90, price_original=398, price_member=358, category_id=1,
                   image_url='https://images.pexels.com/photos/5069610/pexels-photo-5069610.jpeg?w=400&h=300&fit=crop'),
            Service(name='抗衰老护理', description='紧致肌肤，淡化细纹，延缓衰老', duration=120, price_original=598, price_member=538, category_id=1,
                   image_url='https://images.pexels.com/photos/4586686/pexels-photo-4586686.jpeg?w=400&h=300&fit=crop'),
            Service(name='美白淡斑护理', description='淡化色斑，提亮肤色，均匀美白', duration=80, price_original=458, price_member=398, category_id=1,
                   image_url='https://images.pexels.com/photos/5938397/pexels-photo-5938397.jpeg?w=400&h=300&fit=crop'),
            Service(name='眼部护理', description='淡化黑眼圈，抚平眼纹', duration=45, price_original=258, price_member=228, category_id=1,
                   image_url='https://images.pexels.com/photos/4586721/pexels-photo-4586721.jpeg?w=400&h=300&fit=crop'),
            Service(name='全身精油按摩', description='芳香精油全身放松，缓解疲劳', duration=90, price_original=498, price_member=448, category_id=2,
                   image_url='https://images.pexels.com/photos/3757656/pexels-photo-3757656.jpeg?w=400&h=300&fit=crop'),
            Service(name='背部经络疏通', description='疏通背部经络，缓解肩颈酸痛', duration=60, price_original=328, price_member=288, category_id=2,
                   image_url='https://images.pexels.com/photos/5793960/pexels-photo-5793960.jpeg?w=400&h=300&fit=crop'),
            Service(name='瘦身塑形', description='局部瘦身，塑造完美曲线', duration=60, price_original=398, price_member=358, category_id=2,
                   image_url='https://images.pexels.com/photos/4662348/pexels-photo-4662348.jpeg?w=400&h=300&fit=crop'),
            Service(name='淋巴排毒', description='促进淋巴循环，排出体内毒素', duration=90, price_original=468, price_member=418, category_id=2,
                   image_url='https://images.pexels.com/photos/5473198/pexels-photo-5473198.jpeg?w=400&h=300&fit=crop'),
            Service(name='精致美甲', description='日式美甲设计，时尚持久', duration=60, price_original=198, price_member=178, category_id=3,
                   image_url='https://images.pexels.com/photos/3997382/pexels-photo-3997382.jpeg?w=400&h=300&fit=crop'),
            Service(name='嫁接睫毛', description='自然浓密睫毛，持久卷翘', duration=90, price_original=298, price_member=268, category_id=3,
                   image_url='https://images.pexels.com/photos/3356716/pexels-photo-3356716.jpeg?w=400&h=300&fit=crop'),
            Service(name='洗剪吹', description='专业发型设计，精致造型', duration=45, price_original=128, price_member=115, category_id=4,
                   image_url='https://images.pexels.com/photos/3993449/pexels-photo-3993449.jpeg?w=400&h=300&fit=crop'),
            Service(name='染发', description='植物染发，色泽自然持久', duration=120, price_original=398, price_member=358, category_id=4,
                   image_url='https://images.pexels.com/photos/3993470/pexels-photo-3993470.jpeg?w=400&h=300&fit=crop'),
            Service(name='烫发', description='韩式烫发，自然蓬松', duration=150, price_original=498, price_member=448, category_id=4,
                   image_url='https://images.pexels.com/photos/3993315/pexels-photo-3993315.jpeg?w=400&h=300&fit=crop'),
            Service(name='经典SPA', description='全身放松SPA，尊享奢宠体验', duration=120, price_original=698, price_member=628, category_id=5,
                   image_url='https://images.pexels.com/photos/3215766/pexels-photo-3215766.jpeg?w=400&h=300&fit=crop'),
            Service(name='芳香SPA', description='精油芳香疗法SPA，身心放松', duration=100, price_original=598, price_member=538, category_id=5,
                   image_url='https://images.pexels.com/photos/4202325/pexels-photo-4202325.jpeg?w=400&h=300&fit=crop'),
            Service(name='头部SPA', description='头部经络按摩，缓解压力', duration=45, price_original=268, price_member=238, category_id=5,
                   image_url='https://images.pexels.com/photos/3738353/pexels-photo-3738353.jpeg?w=400&h=300&fit=crop'),
        ]
        db.session.add_all(services)
        db.session.commit()
        print("服务项目创建完成")

        # 4. 创建大量顾客（100个，支持2000+条消费记录）
        customer_names = [
            '王小红','李美丽','张雪芬','刘丽娟','陈晓丽','杨佳琪','赵美华',
            '黄雅琴','周晓燕','吴婷婷','郑丽丽','孙美玲','何秀兰','林小芳',
            '马晓红','钱思雨','沈婉儿','朱婉婷','许如烟','秦雨薇','莫晓萌',
            '顾清漪','韩若兰','苏小曼','方怡然','柳如眉','江若水','谢婉清',
            '孔晓月','曹梦瑶','宋佳琳','罗素素','裴静怡','龙思源','白素贞',
            '严若曦','丁雅萱','沈碧落','姚紫烟','范青青','钟灵儿','蔡明珠',
            '丁婉清','陆雨薇','崔若兰','苏婉容','邱晓燕','戴思思','侯美琴',
            '谭丽华','毛雪莲','万晓红','段芳华','郝秀英','邵美琪','贾雅芝',
            '武思雨','乔婉儿','贺如玉','赖清漪','潘若兰','葛晓萌','范如烟',
            '任雨薇','姜婉婷','廖小曼','田怡然','石如眉','崔若水','阎婉清',
            '夏晓月','卢梦瑶','邓佳琳','傅素素','吕静怡','董思源','袁若曦',
            '叶雅萱','杜碧落','康紫烟','沈青青','魏晓丽','曾美玲','彭佳琪',
            '萧雅琴','蔡美华','姚晓燕','汤婷婷','余丽丽','尹美玲','熊秀兰',
            '易小芳','常晓红','龚思雨','段婉儿','莫婉婷','江如烟','白玉萍',
        ]

        # 预设不同行为模式的客户数据（覆盖100个客户）
        customer_configs = []
        for i, name in enumerate(customer_names):
            if i < 8:  # 高价值活跃客户
                config = {'level': 4, 'points': (5000, 15000), 'balance': (1000, 5000),
                          'appointments': (18, 30), 'recharges': (3, 6), 'days_ago_range': (1, 14)}
            elif i < 20:  # 中等活跃客户
                config = {'level': (2, 3), 'points': (1000, 6000), 'balance': (300, 2000),
                          'appointments': (8, 16), 'recharges': (1, 3), 'days_ago_range': (1, 30)}
            elif i < 40:  # 普通客户
                config = {'level': (1, 2), 'points': (200, 2000), 'balance': (50, 800),
                          'appointments': (3, 10), 'recharges': (0, 2), 'days_ago_range': (5, 45)}
            elif i < 60:  # 低频客户（有流失风险）
                config = {'level': 1, 'points': (0, 500), 'balance': (0, 300),
                          'appointments': (0, 3), 'recharges': (0, 1), 'days_ago_range': (30, 90)}
            else:  # 沉睡客户（高流失风险）
                config = {'level': 1, 'points': (0, 200), 'balance': (0, 100),
                          'appointments': (0, 1), 'recharges': 0, 'days_ago_range': (60, 180)}
            customer_configs.append(config)

        customers = []
        for i, name in enumerate(customer_names):
            cfg = customer_configs[i]
            level_id = cfg['level'] if isinstance(cfg['level'], int) else random.randint(*cfg['level'])
            points = random.randint(*cfg['points']) if isinstance(cfg['points'], tuple) else random.randint(*cfg['points'])
            balance = round(random.uniform(*cfg['balance']), 2) if isinstance(cfg['balance'], tuple) else round(random.uniform(*cfg['balance']), 2)
            days_ago_range = cfg['days_ago_range']
            created = datetime.now() - timedelta(days=random.randint(*days_ago_range))

            customer = User(
                name=name, phone=f'138{random.randint(10000000, 99999999)}',
                role='customer', level_id=level_id,
                points=points, balance=balance,
                birthday=datetime(1985 + random.randint(0, 18), random.randint(1, 12), random.randint(1, 28)).date(),
                created_at=created
            )
            customer.set_password('123456')
            customers.append(customer)

        # 测试账号
        test_customer = User(name='test1', phone='13800138001', role='customer',
                            level_id=2, points=1500, balance=800)
        test_customer.set_password('123456')
        customers.append(test_customer)

        db.session.add_all(customers)
        db.session.commit()
        print(f"顾客创建完成（共{len(customers)}个）")

        # 5. 员工
        staff_users_data = [
            ('林悦彤', '13900001001', 'beautician', '面部护理专家，10年经验，擅长抗衰和补水项目'),
            ('苏婉清', '13900001002', 'beautician', '身体护理专家，精通精油按摩和淋巴排毒'),
            ('赵雅琳', '13900001003', 'beautician', '全能美容师，SPA水疗和面部护理'),
            ('周思涵', '13900001004', 'beautician', '资深美容师，擅长美甲美睫和精致护理'),
            ('孙晓雯', '13900001005', 'receptionist', '金牌前台，5年接待经验'),
            ('郑雨晴', '13900001006', 'receptionist', '前台接待，客户沟通能力强'),
            ('beautician1', '13900139001', 'beautician', '美容师测试账号'),
            ('receptionist1', '13900139002', 'receptionist', '前台测试账号'),
        ]

        staff_list = []
        staff_users = []
        for name, phone, pos, spec in staff_users_data:
            user = User(name=name, phone=phone, role='staff')
            user.set_password('123456')
            staff_users.append(user)
            db.session.add(user)
            db.session.flush()
            staff = Staff(user_id=user.id, position=pos, work_status='active',
                         hire_date=date.today() - timedelta(days=random.randint(60, 900)),
                         specialty=spec)
            staff_list.append(staff)
            db.session.add(staff)

        db.session.commit()
        print(f"员工创建完成（共{len(staff_list)}个）")

        # 店长
        manager = User(name='manager', phone='13900139000', role='manager')
        manager.set_password('123456')
        db.session.add(manager)
        db.session.commit()
        print("店长创建完成")

        # 6. 大量预约记录（60天历史 + 7天未来）
        time_slots = ['09:00-10:00', '10:00-11:00', '11:00-12:00',
                      '13:00-14:00', '14:00-15:00', '15:00-16:00',
                      '16:00-17:00', '17:00-18:00', '18:00-19:00']
        beauticians = [s for s in staff_list if s.position == 'beautician']
        appointments = []

        # 为每个客户按配置创建不同数量的历史预约
        for i, customer in enumerate(customers):
            cfg = customer_configs[i] if i < len(customer_configs) else None
            if cfg is None:
                num_apts = random.randint(1, 5)
            else:
                num_apts = random.randint(*cfg['appointments']) if isinstance(cfg['appointments'], tuple) else cfg['appointments']

            for _ in range(num_apts):
                days_offset = random.randint(-60, 7)
                apt_date = date.today() + timedelta(days=days_offset)
                if apt_date > date.today():
                    status = random.choices(['pending', 'confirmed'], weights=[40, 60])[0]
                else:
                    status = random.choices(['completed', 'cancelled'], weights=[85, 15])[0]

                appointment = Appointment(
                    customer_id=customer.id,
                    service_id=random.choice(services).id,
                    staff_id=random.choice(beauticians).id,
                    appointment_date=apt_date,
                    time_slot=random.choice(time_slots),
                    status=status,
                    remarks=random.choice(['', '', '', '请提前准备', '首次体验', '老顾客'])
                )
                appointments.append(appointment)

        db.session.add_all(appointments)
        db.session.commit()
        print(f"预约记录创建完成（共{len(appointments)}条）")

        # 7. 消费记录
        consumptions = []
        payment_methods = ['cash', 'wechat', 'alipay', 'balance']
        completed_appointments = [apt for apt in appointments if apt.status == 'completed']

        for apt in completed_appointments:
            service = Service.query.get(apt.service_id)
            base_amount = service.price_member if service else 300
            discount = base_amount * random.choice([0, 0, 0.05, 0.1])
            amount = base_amount - discount
            days_ago = (date.today() - apt.appointment_date).days
            created = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23))

            consumption = Consumption(
                customer_id=apt.customer_id,
                appointment_id=apt.id,
                amount=amount,
                payment_method=random.choice(payment_methods),
                points_earned=int(amount),
                discount=discount,
                created_at=created
            )
            consumptions.append(consumption)

        # 额外无预约消费
        for _ in range(40):
            days_ago = random.randint(0, 60)
            created = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23))
            amount = random.uniform(100, 800)
            consumption = Consumption(
                customer_id=random.choice(customers).id,
                appointment_id=None,
                amount=amount,
                payment_method=random.choice(payment_methods),
                points_earned=int(amount),
                discount=amount * 0.1 if random.random() > 0.5 else 0,
                created_at=created
            )
            consumptions.append(consumption)

        db.session.add_all(consumptions)
        db.session.commit()
        print(f"预约关联消费创建完成（共{len(consumptions)}条）")

        # 批量生成大量独立消费记录以达到2000+条（帕累托分布：前20%客户贡献60%+营收）
        bulk_consumptions = []
        payment_methods = ['cash', 'wechat', 'alipay', 'balance']
        # 按客户索引加权：前20%客户获得60%消费，中间30%获得25%，后50%获得15%
        vip_customers = customers[:20]    # 前20%
        mid_customers = customers[20:50]  # 中间30%
        low_customers = customers[50:]    # 后50%
        for _ in range(1900):
            days_ago = random.randint(0, 180)
            if days_ago == 0 and random.random() < 0.9:
                days_ago = random.randint(1, 180)
            created = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23))
            # 加权选择客户 + 金额
            r = random.random()
            if r < 0.60:
                customer = random.choice(vip_customers)
                amount = round(random.choice([298, 358, 398, 448, 498, 598]), 2)
            elif r < 0.85:
                customer = random.choice(mid_customers)
                amount = round(random.choice([168, 198, 228, 268, 298, 358]), 2)
            else:
                customer = random.choice(low_customers)
                amount = round(random.choice([98, 128, 168, 198, 228]), 2)
            bulk_consumptions.append(Consumption(
                customer_id=customer.id,
                appointment_id=None,
                amount=amount,
                payment_method=random.choice(payment_methods),
                points_earned=int(amount),
                discount=round(amount * random.choice([0, 0, 0.05, 0.1]), 2),
                created_at=created
            ))
        db.session.add_all(bulk_consumptions)
        db.session.commit()
        total_cons = len(consumptions) + len(bulk_consumptions)
        print(f"消费记录创建完成（共{total_cons}条）")

        # 8. 充值记录（180天，大幅增加）
        recharges = []
        for _ in range(150):
            days_ago = random.randint(0, 180)
            created = datetime.now() - timedelta(days=days_ago)
            amount = random.choice([200, 300, 500, 500, 1000, 1000, 2000, 2000, 3000, 5000])
            bonus = 300 if amount >= 2000 else (100 if amount >= 1000 else 0)
            recharge = Recharge(
                customer_id=random.choice(customers).id,
                amount=amount, bonus=bonus,
                payment_method=random.choice(['cash', 'wechat', 'alipay']),
                created_at=created
            )
            recharges.append(recharge)
        db.session.add_all(recharges)
        db.session.commit()
        print(f"充值记录创建完成（共{len(recharges)}条）")

        # 9. 排班
        schedules = []
        for staff in staff_list:
            for day in range(1, 8):
                schedules.append(Schedule(
                    staff_id=staff.id, week_day=day,
                    start_time='09:00', end_time='18:00',
                    is_working=(day != random.randint(1, 7))
                ))
        db.session.add_all(schedules)
        db.session.commit()
        print("排班记录创建完成")

        # 10. 业绩记录
        performances = []
        for apt in completed_appointments:
            if apt.staff_id:
                service = Service.query.get(apt.service_id)
                amount = service.price_member if service else 300
                commission = round(amount * 0.1, 2)
                days_ago = (date.today() - apt.appointment_date).days
                created = datetime.now() - timedelta(days=days_ago, hours=random.randint(0, 23))
                performances.append(Performance(
                    staff_id=apt.staff_id, appointment_id=apt.id,
                    commission=commission, service_amount=amount, created_at=created
                ))
        db.session.add_all(performances)
        db.session.commit()
        print(f"业绩记录创建完成（共{len(performances)}条）")

        # 11. 评价 — 丰富的多样化模拟数据，每位美容师有针对性好评
        reviews = []
        # 通用好评模板
        generic_good = [
            '技术非常好，服务态度也很棒！',
            '很专业的美容师，强烈推荐！',
            '效果不错，下次还会来',
            '手法轻柔，非常舒服的体验',
            '非常满意，五星好评！',
            '环境好，服务好，值得推荐',
            '美容师很细心，讲解详细',
            '做完皮肤明显改善了',
            '体验感很好，已经是常客了',
            '手法专业，态度亲切',
        ]
        # 针对不同美容师的个性化评价（与 init 数据中的员工 specialty 对应）
        beautician_reviews = {
            '林悦彤': [  # 面部护理专家
                ('林老师的面部手法太好了，做完皮肤水润透亮！', 5),
                ('抗衰老护理效果显著，眼角的细纹淡了很多，非常满意', 5),
                ('补水保湿项目做完皮肤像喝饱了水，林老师很耐心讲解日常保养', 5),
                ('林老师的深层清洁做得特别彻底，毛孔干净了很多', 5),
                ('面部护理只找林老师，技术一流，手法温柔', 5),
                ('第一次来做抗衰护理，效果超出预期，会继续来', 4),
                ('朋友推荐来的，确实名不虚传，补水面膜敷完脸嫩嫩的', 5),
                ('林老师推荐的产品也很好用，很专业', 4),
                ('做了三次补水护理了，皮肤状态明显改善', 4),
                ('手法很细腻，全程很放松，差点睡着了哈哈', 5),
            ],
            '苏婉清': [  # 身体护理专家
                ('苏老师的精油按摩太舒服了，肩颈酸痛缓解很多', 5),
                ('全身精油按摩完感觉轻了十斤，苏老师手法力道恰到好处', 5),
                ('淋巴排毒效果很好，做完感觉整个人通畅了', 5),
                ('背部经络疏通后腰不酸了，苏老师找到了我所有的结节', 5),
                ('每次来都找苏老师，精油的味道也很好闻', 5),
                ('瘦身塑形坚持了三个月，腰围小了5cm，感谢苏老师', 5),
                ('身体护理做得非常细致，每个部位都照顾到了', 4),
                ('按摩完回家睡得特别香，苏老师的手法太赞了', 5),
                ('第一次体验淋巴排毒，苏老师讲解得很清楚', 4),
                ('很专业，会根据身体状况调整按摩重点', 4),
            ],
            '赵雅琳': [  # 全能美容师
                ('赵老师真的全能！面部和身体都做得特别好', 5),
                ('SPA水疗项目体验超棒，赵老师手法温柔专业', 5),
                ('面部护理配合SPA一起做，效果加倍', 5),
                ('赵老师态度特别好，全程关心我的感受', 5),
                ('经典SPA项目太享受了，下次带闺蜜一起来', 5),
                ('面部做完皮肤透亮，SPA把疲劳都冲走了', 5),
                ('赵老师每次都会根据我的皮肤状态调整方案', 4),
                ('很满意赵老师的服务，已经办了年卡', 5),
            ],
            '周思涵': [  # 美甲美睫专家
                ('周老师做的美甲超精致，朋友都问在哪做的', 5),
                ('嫁接睫毛效果太自然了，像自己的睫毛一样', 5),
                ('美甲的颜色搭配很好看，周老师审美在线', 5),
                ('睫毛接完一个月了还很翘，技术没得说', 5),
                ('周老师很细心，每一个指甲都处理得很完美', 5),
                ('做美甲只认周老师，款式时尚不撞款', 5),
                ('美甲和睫毛一起做很方便，效果都很好', 4),
                ('这次的美甲款式太喜欢了，已经预约了下个月', 5),
            ],
        }

        used_appt_ids = set()
        # 先为有 staff 的已完成预约创建评价
        for apt in completed_appointments:
            if apt.id in used_appt_ids:
                continue
            if not apt.staff_id:
                continue
            # 找到对应美容师名字
            staff_obj = next((s for s in beauticians if s.id == apt.staff_id), None)
            if not staff_obj:
                continue
            beautician_name = staff_obj.user.name

            # 70% 概率创建评价
            if random.random() < 0.7:
                used_appt_ids.add(apt.id)
                # 优先使用该美容师的个性化评价
                personalized = beautician_reviews.get(beautician_name, [])
                if personalized and random.random() < 0.8:
                    content, rating = random.choice(personalized)
                else:
                    content = random.choice(generic_good)
                    rating = random.choices([4, 5, 5, 3, 5], weights=[20, 40, 20, 10, 10])[0]

                reviews.append(Review(
                    customer_id=apt.customer_id,
                    staff_id=apt.staff_id,
                    appointment_id=apt.id,
                    rating=rating,
                    content=content
                ))

        # 补充额外评价：为每位美容师随机分配给更多顾客（不关联具体预约）
        for staff_obj in beauticians:
            beautician_name = staff_obj.user.name
            personalized = beautician_reviews.get(beautician_name, [])
            # 从顾客池随机选一些顾客给评价
            extra_customers = random.sample(customers, min(random.randint(15, 30), len(customers)))
            for customer in extra_customers:
                if len([r for r in reviews if getattr(r, 'staff_id', None) == staff_obj.id and getattr(r, 'customer_id', None) == customer.id]) > 0:
                    continue
                if personalized and random.random() < 0.85:
                    content, rating = random.choice(personalized)
                else:
                    content = random.choice(generic_good)
                    rating = random.choices([3, 4, 5, 5, 4], weights=[5, 25, 50, 15, 5])[0]
                reviews.append(Review(
                    customer_id=customer.id,
                    staff_id=staff_obj.id,
                    appointment_id=None,
                    rating=rating,
                    content=content
                ))

        db.session.add_all(reviews)
        db.session.commit()
        print(f"评价创建完成（共{len(reviews)}条）")

        # 12. 前台业务统计（60天）
        receptionists = [s for s in staff_list if s.position == 'receptionist']
        receptionist_stats = []
        for staff in receptionists:
            for days_ago in range(60):
                stat_date = date.today() - timedelta(days=days_ago)
                receptionist_stats.append(ReceptionistStats(
                    staff_id=staff.id, stat_date=stat_date,
                    recharge_count=random.randint(1, 6),
                    recharge_amount=round(random.uniform(500, 8000), 2),
                    checkout_count=random.randint(2, 12),
                    checkout_amount=round(random.uniform(500, 10000), 2),
                    appointment_count=random.randint(3, 15)
                ))
        db.session.add_all(receptionist_stats)
        db.session.commit()
        print(f"前台统计创建完成（共{len(receptionist_stats)}条）")

        # 13. 系统配置
        configs = [
            StoreConfig(key='store_name', value='美容院管理系统', description='门店名称'),
            StoreConfig(key='store_address', value='北京市朝阳区XX路88号', description='门店地址'),
            StoreConfig(key='store_phone', value='010-88888888', description='门店电话'),
            StoreConfig(key='business_hours', value='09:00-19:00', description='营业时间'),
            StoreConfig(key='advance_days', value='7', description='可提前预约天数'),
            StoreConfig(key='cancel_hours', value='2', description='取消预约时限(小时)'),
            StoreConfig(key='slot_interval', value='60', description='预约时段间隔(分钟)'),
        ]
        db.session.add_all(configs)
        db.session.commit()

        # 14. 消息通知记录（第14张表）
        notifications = []
        notif_types = ['system', 'appointment', 'promotion']
        notif_titles = [
            '预约确认通知', '预约提醒', '会员升级通知', '优惠活动通知',
            '生日祝福', '积分变动通知', '服务评价邀请', '充值到账通知',
        ]
        for _ in range(200):
            days_ago = random.randint(0, 90)
            created = datetime.now() - timedelta(days=days_ago)
            notifications.append(Notification(
                user_id=random.choice(customers).id,
                title=random.choice(notif_titles),
                content=random.choice(['您的预约已确认，请按时到达', '会员等级已升级，享受更多折扣',
                    '本店推出新项目，欢迎体验', '祝您生日快乐，赠送专属优惠券',
                    '您的积分已更新', '感谢您的光临，请对服务进行评价']),
                type=random.choice(notif_types),
                is_read=random.random() > 0.3,
                created_at=created
            ))
        db.session.add_all(notifications)
        db.session.commit()
        print(f"通知记录创建完成（共{len(notifications)}条）")

        # 打印数据统计
        total_apts = len(appointments)
        total_cons = len(consumptions) + len(bulk_consumptions)
        total_perf = len(performances)
        total_rev = len(reviews)
        total_rec = len(recharges)
        total_notif = len(notifications)

        print("\n" + "=" * 55)
        print("  所有测试数据创建完成！")
        print("=" * 55)
        print(f"  数据表: 14张")
        print(f"  顾客: {len(customers)}个 | 员工: {len(staff_list)}个 | 店长: 1个")
        print(f"  预约: {total_apts}条 | 消费: {total_cons}条 | 充值: {total_rec}条")
        print(f"  业绩: {total_perf}条 | 评价: {total_rev}条 | 通知: {total_notif}条")
        print(f"  总数据量: {total_apts + total_cons + total_rec + total_perf + total_rev + len(receptionist_stats) + total_notif}条")
        print()
        print("  测试账号（密码均为 123456）:")
        print("  顾客: test1 / 13800138001")
        print("  美容师: beautician1 / 13900139001")
        print("  前台: receptionist1 / 13900139002")
        print("  店长: manager / 13900139000")
        print("=" * 55)


if __name__ == '__main__':
    init_data()
