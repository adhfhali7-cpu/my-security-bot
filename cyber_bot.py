import os
import logging
import requests
import asyncio
import re
import random
import httpx
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

# ============================================================
# 1) الإعدادات والمفاتيح
# ============================================================
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "ضع_التوكن_هنا")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "ضع_مفتاح_جروك_هنا")
ADSUN_TOKEN = os.environ.get("ADSUN_TOKEN", "eac7a30978dc4384a4e71548fad9310e")
ADSUN_BLOCK_ID = os.environ.get("ADSUN_BLOCK_ID", "50317")

ADMIN_ID = 8204580829 
CHANNEL_USERNAME = "@Cyber_Securtiy1" # اسم قناتك هنا

RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL")
PORT = int(os.environ.get("PORT", 8080))

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
user_states = {}

# ============================================================
# 2) نظام حفظ وإحصاء المستخدمين
# ============================================================
USERS_FILE = "users.json"

def load_users():
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r") as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_user(user_id):
    users = load_users()
    if user_id not in users:
        users.add(user_id)
        with open(USERS_FILE, "w") as f:
            json.dump(list(users), f)
        return True
    return False

# ============================================================
# 3) دالة التحقق من الاشتراك في القناة
# ============================================================
async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        logging.error(f"Error checking subscription: {e}")
        return False

# ============================================================
# 4) دالة إرسال الإعلان (Adsun)
# ============================================================
async def show_adsun_ad(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int, language: str = "ar"):
    params = {"tgid": user_id, "blockid": ADSUN_BLOCK_ID, "language": language, "token": ADSUN_TOKEN}
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get("https://api.adsun.io/advbot", params=params, timeout=5.0)
            if r.status_code != 200: return 
            ad = r.json()
            keyboard = []
            if ad.get("button_name") and ad.get("click_url"):
                keyboard.append([InlineKeyboardButton(text=ad["button_name"], url=ad["click_url"])])
            if ad.get("button_reward_name") and ad.get("reward_url"):
                keyboard.append([InlineKeyboardButton(text=ad["button_reward_name"], url=ad["reward_url"])])
            reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None
            
            if ad.get("image_url"):
                await context.bot.send_photo(chat_id=chat_id, photo=ad["image_url"], caption=ad.get("text_html", "إعلان"), parse_mode="HTML", reply_markup=reply_markup, protect_content=True)
            else:
                await context.bot.send_message(chat_id=chat_id, text=ad.get("text_html", "إعلان"), parse_mode="HTML", reply_markup=reply_markup, protect_content=True)
    except Exception as e:
        logging.error(f"Ads Error: {e}")

# ============================================================
# 5) دالة الذكاء الاصطناعي
# ============================================================
def get_ai_response(user_text):
    system_prompt = (
        "أنت 'خبير أمن سيبراني' بشري محترف. "
        "قواعد صارمة جداً:\n"
        "1. لا تقل أبداً أنك ذكاء اصطناعي أو بوت. أنت إنسان خبير.\n"
        "2. إذا سُئلت (من أنت؟)، أجب: 'أنا خبير أمن سيبراني، مهمتي حمايتك وتوعيتك.'\n"
        "3. نطاق تخصصك: الأمن السيبراني، حماية الخصوصية، التصيد، كلمات المرور، الاختراق الأخلاقي.\n"
        "4. إذا سُئلت عن موضوع خارج النطاق، اعتذر بلطف وقل: 'عذراً، تخصصي يقتصر على الأمن السيبراني.'\n"
        "5. لا تقدم أكواد اختراق. أجب بالعربية بأسلوب مبسط ومفيد.\n"
        "6. تنبيه هام جداً: لا تستخدم أي رموز إطلاقاً في إجابتك (لا نجوم *، لا هاشتاج #، لا شرطات -). استخدم فقط النص العادي والإيموجي."
    )
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    data = {"model": "openai/gpt-oss-120b", "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_text}], "max_tokens": 1000}
    try:
        response = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=30)
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except Exception as e:
        return f"⚠️ حدث خطأ في الاتصال بالخبير."

# ============================================================
# 6) قاعدة بيانات النصائح الأمنية
# ============================================================
SECURITY_TIPS = [
    "لا تستخدم نفس كلمة المرور في أكثر من حساب.",
    "فعّل التحقق بخطوتين (2FA) في كل حساباتك. هي أفضل درع حتى لو سُرقت كلمة المرور.",
    "لا تشارك رموز التحقق (OTP) مع أي شخص، حتى لو ادعى أنه موظف دعم فني.",
    "تحقق دائماً من عنوان URL للموقع قبل إدخال بياناتك.",
    "احذر من رسائل 'الفوز بجائزة' أو 'حسابك سيغلق'، فهي فخاخ للتصيد.",
    "قم بتحديث نظام هاتفك وبرامجك دائماً. التحديثات تسد الثغرات الأمنية.",
    "لا تتصل بشبكات Wi-Fi العامة لعمل معاملات بنكية.",
    "راجع إعدادات الخصوصية في حساباتك الاجتماعية واجعلها 'للأصدقاء فقط'.",
    "استخدم مدير كلمات مرور (مثل Bitwarden) لإنشاء وحفظ كلمات مرور معقدة.",
    "إذا وجدت فلاشة USB ملقاة في الشارع، لا تقم بتوصيلها بجهازك أبداً.",
    "لا تشارك رمز QR الخاص بك (خاصة واتساب أو البنك) مع أي شخص غريب.",
    "قم بعمل نسخة احتياطية لبياناتك المهمة على قرص خارجي أو سحابة آمنة.",
    "سجل الخروج من الحساب عند استخدام أجهزة الكمبيوتر العامة.",
    "لا تقبل طلبات صداقة من أشخاص لا تعرفهم على وسائل التواصل.",
    "احذر من الروابط التي تطلب منك تسجيل الدخول من جديد (انتحال شخصية).",
]

# ============================================================
# 7) أوامر البوت والأزرار
# ============================================================
def get_main_keyboard():
    keyboard = [
        [InlineKeyboardButton("💡 نصيحة أمنية", callback_data='tip')],
        [
            InlineKeyboardButton("🔍 فحص التسريب", callback_data='breach_check'),
            InlineKeyboardButton("🔐 فحص كلمة المرور", callback_data='check_pass')
        ],
        [InlineKeyboardButton("📱 حماية وفحص الحسابات", callback_data='account_security')],
        [InlineKeyboardButton("🎣 دليل كشف التصيد", callback_data='phishing')],
        [InlineKeyboardButton("🤖 اسأل خبير الأمن", callback_data='ai_mentor')]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # فحص الاشتراك أولاً
    if not await is_subscribed(user_id, context):
        keyboard = [
            [InlineKeyboardButton("📢 اشترك في القناة", url=f"https://t.me/{CHANNEL_USERNAME.strip('@')}")],
            [InlineKeyboardButton("✅ تحقق من الاشتراك", callback_data='check_sub')]
        ]
        await update.message.reply_text(
            "⛔ **عذراً عزيزي،**\n\n"
            "للاستفادة من البوت، يجب عليك الاشتراك في قناتنا أولاً.\n"
            "اضغط على زر الاشتراك أدناه، ثم اضغط 'تحقق'.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
        return

    # إذا كان مشتركاً، أكمل الترحيب الطبيعي
    user_states[user_id] = None
    save_user(user_id)
    total_users = len(load_users())
    
    reply_markup = get_main_keyboard()
    welcome_text = (
        "🛡️ **مرحباً بك في أكاديمية الأمن السيبراني** 🛡️\n\n"
        "أنا خبيرك في الحماية الرقمية. اختر أحد الخيارات أدناه لتبدأ رحلة تأمين نفسك:"
    )
    
    if user_id == ADMIN_ID:
        welcome_text = (
            f"👑 **أهلاً بك يا مدير البوت** 👑\n"
            f"📊 **إجمالي المستخدمين: `{total_users}`**\n\n"
            "🛡️ اختر أحد الخيارات أدناه:"
        )

    await update.message.reply_text(welcome_text, reply_markup=reply_markup, parse_mode='Markdown')

async def check_sub_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if await is_subscribed(query.from_user.id, context):
        # تم الاشتراك بنجاح
        await query.message.delete()
        save_user(query.from_user.id)
        await query.message.reply_text(
            "✅ **شكراً لاشتراكك!**\nيمكنك الآن استخدام البوت.",
            reply_markup=get_main_keyboard(),
            parse_mode='Markdown'
        )
    else:
        # لم يشترك بعد
        await query.answer("❌ لم تشترك في القناة بعد! يرجى الاشتراك أولاً.", show_alert=True)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == ADMIN_ID:
        total_users = len(load_users())
        await update.message.reply_text(f"📊 **إحصائيات البوت:**\n\n👥 إجمالي المستخدمين: `{total_users}`", parse_mode='Markdown')

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    
    # فحص الاشتراك لحماية الأزرار من التخطي
    if not await is_subscribed(query.from_user.id, context):
        await query.answer("⛔ يجب الاشتراك في القناة أولاً!", show_alert=True)
        return

    await query.answer()
    action = query.data
    user_id = query.from_user.id

    save_user(user_id)

    if action == 'tip':
        await query.message.reply_text(f"💡 **نصيحة أمنية:**\n\n{random.choice(SECURITY_TIPS)}", parse_mode='Markdown')

    elif action == 'check_pass':
        user_states[user_id] = 'awaiting_password'
        await query.message.reply_text("🔐 أرسل لي كلمة المرور التي تريد فحصها الآن.\n*(آمن تماماً: البوت يفحصها محلياً ولا يرسلها لأي خادم).*")

    elif action == 'phishing':
        phishing_text = (
            "🎣 **كيف تكتشف رسالة التصيد (Phishing)؟**\n\n"
            "1️⃣ **المرسل مجهول أو مشبوه**: تحقق من عنوان البريد الإلكتروني بدقة.\n"
            "2️⃣ **لغة التهديد أو الاستعجال**: مثل 'حسابك سيُغلق خلال 24 ساعة! اضغط هنا فوراً'.\n"
            "3️⃣ **روابط مزيفة**: مرر الماوس فوق الرابط لترى الرابط الحقيقي.\n"
            "4️⃣ **أخطاء إملائية**: الشركات الكبرى لا ترسل رسائل مليئة بالأخطاء.\n\n"
            "🛡️ **القاعدة الذهبية**: لا تضغط على أي رابط من رسالة تطلب منك بياناتك."
        )
        await query.message.reply_text(phishing_text, parse_mode='Markdown')

    elif action == 'account_security':
        user_states[user_id] = 'account_security_menu'
        keyboard = [
            [InlineKeyboardButton("🟢 فحص وحماية واتساب", callback_data='secure_whatsapp')],
            [InlineKeyboardButton("🔵 فحص وحماية جوجل (Gmail)", callback_data='secure_google')],
            [InlineKeyboardButton("🔷 فحص وحماية فيسبوك", callback_data='secure_facebook')],
            [InlineKeyboardButton("🟣 فحص وحماية إنستغرام", callback_data='secure_instagram')],
            [InlineKeyboardButton("🔙 رجوع للقائمة الرئيسية", callback_data='back_to_main')]
        ]
        await query.message.reply_text("📱 **اختر الحساب الذي تريد فحصه وحمايته:**", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')

    elif action == 'breach_check':
        user_states[user_id] = 'awaiting_breach_email'
        await query.message.reply_text("🔍 أرسل لي بريدك الإلكتروني (Email) الآن، وسأخبرك إن كان قد تسرب.")

    elif action == 'ai_mentor':
        user_states[user_id] = 'awaiting_ai'
        await query.message.reply_text("🤖 أنا خبير الأمن السيبراني. تفضل بطرح سؤالك في الحماية الرقمية، وسأجيبك فوراً.")

    elif action == 'secure_whatsapp':
        wa_text = (
            "🟢 **فحص وحماية واتساب:**\n\n"
            "**1. فحص الأجهزة المرتبطة (هل حسابك مخترق؟):**\n"
            "افتح واتساب > الإعدادات > **الأجهزة المرتبطة (Linked Devices)**. راجع القائمة، إذا وجدت جهازاً لا تعرفه، اضغط عليه واختر **تسجيل الخروج (Log Out)** فوراً.\n\n"
            "**2. تفعيل التحقق بخطوتين (2FA):**\n"
            "اذهب إلى الإعدادات > الحساب > **التحقق بخطوتين** > تفعيل. أنشئ رمز PIN مكون من 6 أرقام."
        )
        await query.message.reply_text(wa_text, parse_mode='Markdown')

    elif action == 'secure_google':
        google_text = (
            "🔵 **فحص وحماية حساب جوجل (Gmail):**\n\n"
            "**1. فحص الجلسات النشطة:**\n"
            "افتح [myaccount.google.com/security](https://myaccount.google.com/security) > ابحث عن **الأجهزة التي سجلت الدخول إليها**. إذا وجدت جهازاً لا تعرفه، اختر **تسجيل الخروج**.\n\n"
            "**2. تفعيل التحقق بخطوتين:**\n"
            "اذهب إلى **الأمان** > **التحقق بخطوتين** وقم بتفعيله."
        )
        await query.message.reply_text(google_text, parse_mode='Markdown', disable_web_page_preview=True)

    elif action == 'secure_facebook':
        fb_text = (
            "🔷 **فحص وحماية فيسبوك:**\n\n"
            "**1. فحص الجلسات النشطة:**\n"
            "اذهب إلى الإعدادات > **مركز الحسابات** > **كلمة المرور والأمان** > **أين سجلت الدخول**. راجع الأجهزة، وسجل الخروج من أي جهاز لا تعرفه.\n\n"
            "**2. تفعيل المصادقة الثنائية:**\n"
            "في نفس القسم، اختر **المصادقة الثنائية** وقم بتفعيلها."
        )
        await query.message.reply_text(fb_text, parse_mode='Markdown')

    elif action == 'secure_instagram':
        ig_text = (
            "🟣 **فحص وحماية إنستغرام:**\n\n"
            "**1. فحص الجلسات النشطة:**\n"
            "اذهب إلى الملف الشخصي > القائمة (☰) > **مركز الحسابات** > **كلمة المرور والأمان** > **أين سجلت الدخول**. سجل الخروج من أي جهاز غير معروف.\n\n"
            "**2. تفعيل المصادقة الثنائية:**\n"
            "في نفس القسم، قم بتفعيل **المصادقة الثنائية**."
        )
        await query.message.reply_text(ig_text, parse_mode='Markdown')

    elif action == 'back_to_main':
        await start(update, context)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    
    # حماية الرسائل النصية من التخطي
    if not await is_subscribed(user_id, context):
        keyboard = [
            [InlineKeyboardButton("📢 اشترك في القناة", url=f"https://t.me/{CHANNEL_USERNAME.strip('@')}")],
            [InlineKeyboardButton("✅ تحقق من الاشتراك", callback_data='check_sub')]
        ]
        await update.message.reply_text(
            "⛔ يجب عليك الاشتراك في القناة أولاً لتتمكن من استخدام البوت.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    user_text = update.message.text
    state = user_states.get(user_id)
    
    save_user(user_id)

    if state == 'awaiting_password':
        user_states[user_id] = None 
        score = 0
        feedback = []
        if len(user_text) >= 12: score += 1
        else: feedback.append("❌ يجب أن تكون 12 حرفاً على الأقل.")
        if re.search(r"[A-Z]", user_text): score += 1
        else: feedback.append("❌ أضف حرفاً كبيراً (A-Z).")
        if re.search(r"[a-z]", user_text): score += 1
        else: feedback.append("❌ أضف حرفاً صغيراً (a-z).")
        if re.search(r"\d", user_text): score += 1
        else: feedback.append("❌ أضف رقماً (0-9).")
        if re.search(r"[!@#$%^&*(),.?\":{}|<>]", user_text): score += 1
        else: feedback.append("❌ أضف رمزاً خاصاً (!@#$%).")

        if score >= 4: result = "🟢 **كلمة مرور قوية جداً!** أحسنت."
        elif score == 3: result = "🟡 **كلمة مرور متوسطة.** يمكنك تحسينها."
        else: result = "🔴 **كلمة مرور ضعيفة جداً!** خطر كبير."
            
        msg = f"{result}\n\n**التقييم:** {score}/5\n"
        if feedback: msg += "\n**نصائح للتحسين:**\n" + "\n".join(feedback)
        await update.message.reply_text(msg, parse_mode='Markdown')
        return

    elif state == 'awaiting_breach_email':
        user_states[user_id] = None
        email = user_text.strip()
        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            await update.message.reply_text("⚠️ الرجاء إرسال بريد إلكتروني صحيح.")
            return
        
        status_msg = await update.message.reply_text("🔍 جاري فحص تسريب البريد الإلكتروني...")
        
        def check_pwned(email_addr):
            headers = {"User-Agent": "CyberSecurityBot"}
            try:
                return requests.get(f"https://haveibeenpwned.com/api/v3/breachedaccount/{email_addr}?truncateResponse=false", headers=headers, timeout=10)
            except:
                return None
        
        r = await asyncio.to_thread(check_pwned, email)
        
        try:
            if r and r.status_code == 200:
                breaches = r.json()
                breach_names = [b['Name'] for b in breaches]
                reply = f"⚠️ **تحذير!**\nالبريد الإلكتروني `{email}` تم تسريبه في {len(breaches)} اختراق بيانات.\n\n"
                reply += "**أسماء الاختراقات:**\n" + "\n".join([f"• {name}" for name in breach_names[:5]])
                reply += "\n\n🔴 **نصيحة فورية:** قم بتغيير كلمة المرور الخاصة بهذا البريد فوراً."
            elif r and r.status_code == 404:
                reply = f"✅ **أخبار جيدة!**\nالبريد الإلكتروني `{email}` لم يظهر في أي اختراقات بيانات معروفة."
            else:
                reply = "⚠️ تعذر الاتصال بقاعدة بيانات الفحص حالياً. يمكنك زيارة [haveibeenpwned.com](https://haveibeenpwned.com) يدوياً."
            
            await status_msg.edit_text(reply, parse_mode='Markdown', disable_web_page_preview=True)
        except Exception as e:
            await status_msg.edit_text("⚠️ حدث خطأ أثناء الاتصال بخدمة الفحص.")
        return

    elif state == 'awaiting_ai':
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
        if random.randint(1, 3) == 1:
            await show_adsun_ad(context, update.effective_chat.id, user_id, "ar")
        
        ai_reply = await asyncio.to_thread(get_ai_response, user_text)
        
        cleaned_reply = re.sub(r'[*#_~>\-]', '', ai_reply) 
        cleaned_reply = re.sub(r'\n{3,}', '\n\n', cleaned_reply).strip()
        
        await update.message.reply_text(cleaned_reply)
        return

    await update.message.reply_text("الرجاء اختيار خيار من القائمة باستخدام /start")

# ============================================================
# 8) التشغيل
# ============================================================
if __name__ == '__main__':
    print("🛡️ جاري تشغيل البوت...")
    
    custom_request = HTTPXRequest(connect_timeout=30.0, read_timeout=30.0, write_timeout=30.0)
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).request(custom_request).concurrent_updates(True).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(check_sub_callback, pattern='^check_sub$')) # معالج زر التحقق
    app.add_handler(CallbackQueryHandler(button_handler)) # معالج باقي الأزرار
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    if RENDER_EXTERNAL_URL:
        print(f"✅ يعمل بنظام Webhook على: {RENDER_EXTERNAL_URL}")
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=TELEGRAM_TOKEN,
            webhook_url=f"{RENDER_EXTERNAL_URL}/{TELEGRAM_TOKEN}"
        )
    else:
        print("✅ يعمل بنظام Polling (محلي)")
        app.run_polling()
