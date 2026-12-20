from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from ..database import get_db
from ..models import User, Bot, Payment, Subscription, ChatMessage
import os

router = APIRouter()


@router.get("/api/v1/dashboard/stats")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    """آمار کلی برای داشبورد"""
    
    # تعداد کاربران
    total_users = db.query(func.count(User.id)).scalar() or 0
    
    # تعداد ربات‌ها
    total_bots = db.query(func.count(Bot.id)).scalar() or 0
    
    # تعداد اشتراک‌های فعال
    now = datetime.utcnow()
    active_subscriptions = db.query(func.count(Subscription.id)).filter(
        Subscription.plan != "free",
        Subscription.expires_at > now
    ).scalar() or 0
    
    # تعداد پیام‌های امروز
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    messages_today = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.created_at >= today_start
    ).scalar() or 0
    
    # تعداد کل پیام‌ها
    total_messages = db.query(func.count(ChatMessage.id)).scalar() or 0
    
    # درآمد (ستاره‌های تلگرام)
    # در آینده می‌توانیم جدول درآمد جداگانه بسازیم
    premium_subs = db.query(func.count(Subscription.id)).filter(
        Subscription.plan == "premium"
    ).scalar() or 0
    
    vip_subs = db.query(func.count(Subscription.id)).filter(
        Subscription.plan == "vip"
    ).scalar() or 0
    
    estimated_revenue = (premium_subs * 50) + (vip_subs * 150)
    
    return {
        "total_users": total_users,
        "total_bots": total_bots,
        "active_subscriptions": active_subscriptions,
        "messages_today": messages_today,
        "total_messages": total_messages,
        "premium_subscriptions": premium_subs,
        "vip_subscriptions": vip_subs,
        "estimated_revenue_stars": estimated_revenue,
        "estimated_revenue_usd": round(estimated_revenue * 0.02, 2)  # تقریبی
    }


@router.get("/api/v1/dashboard/recent-messages")
async def get_recent_messages(db: Session = Depends(get_db)):
    """آخرین پیام‌های کاربران"""
    messages = db.query(ChatMessage).order_by(
        ChatMessage.created_at.desc()
    ).limit(20).all()
    
    return [
        {
            "id": msg.id,
            "chat_id": msg.chat_id,
            "role": msg.role,
            "content": msg.content[:100] + "..." if len(msg.content) > 100 else msg.content,
            "created_at": msg.created_at.isoformat() if msg.created_at else None
        }
        for msg in messages
    ]


@router.get("/api/v1/dashboard/subscriptions")
async def get_all_subscriptions(db: Session = Depends(get_db)):
    """لیست تمام اشتراک‌ها"""
    subscriptions = db.query(Subscription).order_by(
        Subscription.created_at.desc()
    ).limit(50).all()
    
    return [
        {
            "id": sub.id,
            "chat_id": sub.chat_id,
            "plan": sub.plan,
            "search_quota": sub.search_quota,
            "vision_quota": sub.vision_quota,
            "expires_at": sub.expires_at.isoformat() if sub.expires_at else None,
            "created_at": sub.created_at.isoformat() if sub.created_at else None
        }
        for sub in subscriptions
    ]


@router.get("/", response_class=HTMLResponse)
async def dashboard_home():
    """صفحه‌ی اصلی داشبورد"""
    html_content = """
<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>KAVIAN BOTFORGE - داشبورد مدیریت</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        }
        
        body {
            background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
            min-height: 100vh;
            color: #fff;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }
        
        .header {
            text-align: center;
            padding: 30px 0;
            background: rgba(255, 255, 255, 0.05);
            border-radius: 20px;
            margin-bottom: 30px;
            backdrop-filter: blur(10px);
        }
        
        .header h1 {
            font-size: 2.5em;
            background: linear-gradient(90deg, #00d2ff, #3a7bd5);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 10px;
        }
        
        .header p {
            color: #aaa;
            font-size: 1.1em;
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        
        .stat-card {
            background: rgba(255, 255, 255, 0.08);
            border-radius: 15px;
            padding: 25px;
            text-align: center;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            transition: transform 0.3s ease;
        }
        
        .stat-card:hover {
            transform: translateY(-5px);
            background: rgba(255, 255, 255, 0.12);
        }
        
        .stat-card .icon {
            font-size: 2.5em;
            margin-bottom: 10px;
        }
        
        .stat-card .value {
            font-size: 2em;
            font-weight: bold;
            color: #00d2ff;
        }
        
        .stat-card .label {
            color: #aaa;
            margin-top: 5px;
        }
        
        .section {
            background: rgba(255, 255, 255, 0.05);
            border-radius: 15px;
            padding: 25px;
            margin-bottom: 20px;
            backdrop-filter: blur(10px);
        }
        
        .section h2 {
            margin-bottom: 20px;
            color: #00d2ff;
        }
        
        table {
            width: 100%;
            border-collapse: collapse;
        }
        
        th, td {
            padding: 12px;
            text-align: right;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        th {
            color: #00d2ff;
            font-weight: bold;
        }
        
        .badge {
            padding: 5px 12px;
            border-radius: 20px;
            font-size: 0.85em;
        }
        
        .badge-free { background: rgba(255, 255, 255, 0.1); }
        .badge-premium { background: rgba(0, 210, 255, 0.2); color: #00d2ff; }
        .badge-vip { background: rgba(255, 215, 0, 0.2); color: #ffd700; }
        
        .refresh-btn {
            background: linear-gradient(90deg, #00d2ff, #3a7bd5);
            border: none;
            color: white;
            padding: 12px 30px;
            border-radius: 25px;
            font-size: 1em;
            cursor: pointer;
            transition: opacity 0.3s;
        }
        
        .refresh-btn:hover {
            opacity: 0.8;
        }
        
        .loading {
            text-align: center;
            padding: 50px;
            color: #aaa;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🚀 KAVIAN BOTFORGE</h1>
            <p>داشبورد مدیریت ربات‌های هوشمند</p>
        </div>
        
        <div class="stats-grid" id="statsGrid">
            <div class="stat-card">
                <div class="icon">👥</div>
                <div class="value" id="totalUsers">-</div>
                <div class="label">کاربران کل</div>
            </div>
            <div class="stat-card">
                <div class="icon">🤖</div>
                <div class="value" id="totalBots">-</div>
                <div class="label">ربات‌های ساخته شده</div>
            </div>
            <div class="stat-card">
                <div class="icon">💎</div>
                <div class="value" id="activeSubs">-</div>
                <div class="label">اشتراک‌های فعال</div>
            </div>
            <div class="stat-card">
                <div class="icon">💬</div>
                <div class="value" id="messagesToday">-</div>
                <div class="label">پیام‌های امروز</div>
            </div>
            <div class="stat-card">
                <div class="icon">⭐</div>
                <div class="value" id="totalStars">-</div>
                <div class="label">ستاره‌های دریافتی</div>
            </div>
            <div class="stat-card">
                <div class="icon">💵</div>
                <div class="value" id="totalUsd">-</div>
                <div class="label">درآمد تقریبی (دلار)</div>
            </div>
        </div>
        
        <div class="section">
            <h2>📋 آخرین پیام‌های کاربران</h2>
            <table>
                <thead>
                    <tr>
                        <th>نقش</th>
                        <th>پیام</th>
                        <th>زمان</th>
                    </tr>
                </thead>
                <tbody id="recentMessages">
                    <tr><td colspan="3" class="loading">در حال بارگذاری...</td></tr>
                </tbody>
            </table>
        </div>
        
        <div class="section">
            <h2>💳 اشتراک‌های کاربران</h2>
            <table>
                <thead>
                    <tr>
                        <th>شناسه کاربر</th>
                        <th>پلن</th>
                        <th>جستجو/روز</th>
                        <th>عکس/روز</th>
                        <th>انقضا</th>
                    </tr>
                </thead>
                <tbody id="subscriptions">
                    <tr><td colspan="5" class="loading">در حال بارگذاری...</td></tr>
                </tbody>
            </table>
        </div>
        
        <div style="text-align: center; margin-top: 30px;">
            <button class="refresh-btn" onclick="loadDashboard()">🔄 به‌روزرسانی</button>
        </div>
    </div>

    <script>
        async function loadDashboard() {
            try {
                // Load stats
                const statsRes = await fetch('/api/v1/dashboard/stats');
                const stats = await statsRes.json();
                
                document.getElementById('totalUsers').textContent = stats.total_users;
                document.getElementById('totalBots').textContent = stats.total_bots;
                document.getElementById('activeSubs').textContent = stats.active_subscriptions;
                document.getElementById('messagesToday').textContent = stats.messages_today;
                document.getElementById('totalStars').textContent = stats.estimated_revenue_stars + ' ⭐';
                document.getElementById('totalUsd').textContent = '$' + stats.estimated_revenue_usd;
                
                // Load recent messages
                const messagesRes = await fetch('/api/v1/dashboard/recent-messages');
                const messages = await messagesRes.json();
                
                const messagesHtml = messages.map(msg => `
                    <tr>
                        <td>${msg.role === 'user' ? '👤 کاربر' : '🤖 ربات'}</td>
                        <td>${msg.content}</td>
                        <td>${msg.created_at ? new Date(msg.created_at).toLocaleString('fa-IR') : '-'}</td>
                    </tr>
                `).join('');
                
                document.getElementById('recentMessages').innerHTML = messagesHtml || '<tr><td colspan="3">پیامی یافت نشد</td></tr>';
                
                // Load subscriptions
                const subsRes = await fetch('/api/v1/dashboard/subscriptions');
                const subs = await subsRes.json();
                
                const subsHtml = subs.map(sub => `
                    <tr>
                        <td>${sub.chat_id}</td>
                        <td><span class="badge badge-${sub.plan}">${sub.plan.toUpperCase()}</span></td>
                        <td>${sub.search_quota}</td>
                        <td>${sub.vision_quota}</td>
                        <td>${sub.expires_at ? new Date(sub.expires_at).toLocaleDateString('fa-IR') : '-'}</td>
                    </tr>
                `).join('');
                
                document.getElementById('subscriptions').innerHTML = subsHtml || '<tr><td colspan="5">اشتراکی یافت نشد</td></tr>';
                
            } catch (error) {
                console.error('Error loading dashboard:', error);
            }
        }
        
        // Load on page load
        loadDashboard();
        
        // Auto refresh every 30 seconds
        setInterval(loadDashboard, 30000);
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html_content)
