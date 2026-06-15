import os
import sqlite3
from threading import Thread
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler

# ==========================================
# 1. Render එකට ඕන Dummy Web Server එක
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "✅ Bot is running 24/7 on Render!"

def run_web():
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)

# ==========================================
# 2. Database එක හදාගැනීම
# ==========================================
def init_db():
    conn = sqlite3.connect('automation.db', check_same_thread=False)
    cursor = conn.cursor()
    
    # Pages Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pages (
            page_id TEXT PRIMARY KEY,
            page_name TEXT,
            niche TEXT,
            access_token TEXT
        )
    ''')
    
    # Videos Table (Pending Queue)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS videos (
            video_id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id TEXT,
            page_id TEXT,
            status TEXT DEFAULT 'Pending'
        )
    ''')
    conn.commit()
    conn.close()

# ==========================================
# 3. Telegram Bot Commands සහ Functions
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 ආයුබෝවන් මචං! මම ඔයාගේ Facebook Reels Automation Bot.\n\n"
        "🛠️ කමාන්ඩ්ස්:\n"
        "1. අලුත් පේජ් ඇඩ් කරන්න: /addpage\n"
        "2. තියෙන පේජ් බලන්න: /viewpages\n\n"
        "දැන්ම වීඩියෝ එකක් එවලා පෝස්ට් කරන්න ලෑස්ති කරන්න පුළුවන්!"
    )

async def add_page_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📝 අලුත් පේජ් එකක් ඇඩ් කරන්න මෙන්න මේ විදිහට මැසේජ් එකක් එවන්න:\n\n"
        "PageID , PageName , Niche , FacebookToken\n\n"
        "(උදා: 1029384, Travel LK, Travel, EAACEd...)"
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if "," in text:
        try:
            p_id, p_name, p_niche, p_token = [x.strip() for x in text.split(",")]
            
            conn = sqlite3.connect('automation.db')
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO pages VALUES (?, ?, ?, ?)", (p_id, p_name, p_niche, p_token))
            conn.commit()
            conn.close()
            
            await update.message.reply_text(f"✅ '{p_name}' පේජ් එක සාර්ථකව සිස්ටම් එකට ඇඩ් කරා!")
        except Exception as e:
            await update.message.reply_text("❌ විස්තර දාපු විදිහ වැරදියි වගේ. කෝමා දාලා හරියට වෙන් කරලා එවන්න.")

async def view_pages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect('automation.db')
    cursor = conn.cursor()
    cursor.execute("SELECT page_name, niche FROM pages")
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        await update.message.reply_text("📭 දැනට එක පේජ් එකක්වත් ඇඩ් කරලා නෑ. /addpage ගිහින් ඇඩ් කරන්න.")
        return
        
    msg = "📋 දැනට සිස්ටම් එකේ තියෙන පේජ්:\n\n"
    for row in rows:
        msg += f"🔹 {row[0]} ({row[1]} Niche)\n"
    await update.message.reply_text(msg)

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect('automation.db')
    cursor = conn.cursor()
    cursor.execute("SELECT page_id, page_name FROM pages")
    pages = cursor.fetchall()
    conn.close()

    if not pages:
        await update.message.reply_text("⚠️ ඉස්සෙල්ලා /addpage ගිහින් එක පේජ් එකක් හරි ඇඩ් කරලා ඉන්න මචං!")
        return

    # වීඩියෝ එකේ File ID එක තාවකාලිකව සේව් කරගන්නවා
    video_file_id = update.message.video.file_id
    context.user_data['temp_video'] = video_file_id

    # පේජ් ලිස්ට් එකෙන් Buttons හදනවා
    keyboard = []
    for page_id, page_name in pages:
        keyboard.append([InlineKeyboardButton(page_name, callback_data=f"page_{page_id}")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🎥 වීඩියෝ එක ලැබුණා! දැන් මේක පෝස්ට් කරන්න ඕන පේජ් එක සිලෙක්ට් කරන්න:", reply_markup=reply_markup)

async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    if data.startswith("page_"):
        page_id = data.split("_")[1]
        video_id = context.user_data.get('temp_video')
        
        if video_id:
            conn = sqlite3.connect('automation.db')
            cursor = conn.cursor()
            cursor.execute("INSERT INTO videos (file_id, page_id) VALUES (?, ?)", (video_id, page_id))
            conn.commit()
            conn.close()
            
            await query.edit_message_text(text="✅ නියමයි! වීඩියෝ එක අදාළ පේජ් එකේ පෝලිමට (Queue) එකතු කළා.")
        else:
            await query.edit_message_text(text="❌ අවුලක් වුණා. ආයෙත් වීඩියෝ එක එවන්න.")

# ==========================================
# 4. Main Function එක (Web Server + Bot රන් කිරීම)
# ==========================================
def main():
    # Database එක ලෑස්ති කරනවා
    init_db()
    
    # Dummy Web Server එක වෙනම Thread එකකින් රන් කරනවා
    t = Thread(target=run_web)
    t.daemon = True
    t.start()
    
    # Environment Variable එකෙන් Token එක ගන්නවා
    TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')
    if not TOKEN:
        print("⚠️ ERROR: TELEGRAM_BOT_TOKEN එක දීලා නෑ!")
        return

    # Bot එක රන් කරනවා
    bot_app = Application.builder().token(TOKEN).build()
    
    bot_app.add_handler(CommandHandler("start", start))
    bot_app.add_handler(CommandHandler("addpage", add_page_command))
    bot_app.add_handler(CommandHandler("viewpages", view_pages))
    bot_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    bot_app.add_handler(MessageHandler(filters.VIDEO, handle_video))
    bot_app.add_handler(CallbackQueryHandler(button_click))
    
    print("🤖 Bot එක සාර්ථකව රන් වෙනවා...")
    bot_app.run_polling()

if __name__ == '__main__':
    main()