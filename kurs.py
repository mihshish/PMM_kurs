import customtkinter as ctk
import sqlite3
import csv
from datetime import datetime, date, timedelta
import calendar
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
from tkinter import messagebox, filedialog
import os 

# === НАСТРОЙКИ ВНЕШНЕГО ВИДА ===
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

CARD_COLOR = "#2b2b2b"
TEXT_WHITE = "#ffffff"
TEXT_GRAY = "#aaaaaa"
FIRE_COLOR = "#ff9800"
MONEY_COLOR = "#4caf50" 

RU_MONTHS = {
    1: "Январь", 2: "Февраль", 3: "Март", 4: "Апрель", 5: "Май", 6: "Июнь",
    7: "Июль", 8: "Август", 9: "Сентябрь", 10: "Октябрь", 11: "Ноябрь", 12: "Декабрь"
}
RU_MONTHS_GEN = {
    1: "Января", 2: "Февраля", 3: "Марта", 4: "Апреля", 5: "Мая", 6: "Июня",
    7: "Июля", 8: "Августа", 9: "Сентября", 10: "Октября", 11: "Ноября", 12: "Декабря"
}

plt.style.use('dark_background')
plt.rcParams.update({
    "axes.facecolor": "#2b2b2b",
    "figure.facecolor": "#2b2b2b",
    "axes.edgecolor": "#2b2b2b",
    "grid.color": "#404040",
    "text.color": TEXT_WHITE,
    "axes.labelcolor": TEXT_GRAY,
    "xtick.color": TEXT_GRAY,
    "ytick.color": TEXT_GRAY,
    "font.family": "Arial"
})

class Database:
    def __init__(self, db_name="smoking_app.db"):
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.create_tables()
        self.check_and_update_schema()

    def create_tables(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS cigarette_types (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price_per_pack REAL,
                count_in_pack INTEGER DEFAULT 20,
                nicotine_per_item REAL,
                is_active INTEGER DEFAULT 1
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                type_id INTEGER,
                FOREIGN KEY (type_id) REFERENCES cigarette_types(id)
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                target_amount REAL,
                start_date TEXT NOT NULL,
                status INTEGER DEFAULT 0
            )
        ''')
        self.conn.commit()

    def check_and_update_schema(self):
        try:
            self.cursor.execute("SELECT is_active FROM cigarette_types LIMIT 1")
        except sqlite3.OperationalError:
            self.cursor.execute("ALTER TABLE cigarette_types ADD COLUMN is_active INTEGER DEFAULT 1")
            self.conn.commit()

    # --- Methods for Types & Logs ---
    def add_type(self, name, price, nicotine):
        self.cursor.execute('INSERT INTO cigarette_types (name, price_per_pack, nicotine_per_item, is_active) VALUES (?, ?, ?, 1)', 
                            (name, price, nicotine))
        self.conn.commit()

    def soft_delete_type(self, type_id):
        self.cursor.execute('UPDATE cigarette_types SET is_active = 0 WHERE id = ?', (type_id,))
        self.conn.commit()

    def get_active_types(self):
        self.cursor.execute('SELECT * FROM cigarette_types WHERE is_active = 1')
        return self.cursor.fetchall()

    def add_log_bulk(self, type_id, date_str, count):
        data = [(date_str, type_id) for _ in range(count)]
        self.cursor.executemany('INSERT INTO logs (date, type_id) VALUES (?, ?)', data)
        self.conn.commit()

    def delete_log_bulk(self, date_str, type_id, count):
        self.cursor.execute('''
            DELETE FROM logs 
            WHERE id IN (
                SELECT id FROM logs 
                WHERE date = ? AND type_id = ? 
                ORDER BY id DESC 
                LIMIT ?
            )
        ''', (date_str, type_id, count))
        self.conn.commit()

    def get_logs_for_month(self, year, month):
        month_str = f"{year}-{month:02d}"
        self.cursor.execute('''
            SELECT date, COUNT(*) 
            FROM logs 
            WHERE date LIKE ? 
            GROUP BY date
        ''', (f'{month_str}%',))
        return dict(self.cursor.fetchall())

    def get_count_for_date(self, date_str):
        self.cursor.execute('SELECT COUNT(*) FROM logs WHERE date = ?', (date_str,))
        return self.cursor.fetchone()[0]

    def get_daily_breakdown(self, date_str):
        self.cursor.execute('''
            SELECT t.name, COUNT(l.id)
            FROM logs l
            JOIN cigarette_types t ON l.type_id = t.id
            WHERE l.date = ?
            GROUP BY t.name
        ''', (date_str,))
        return self.cursor.fetchall()

    # --- Methods for Stats ---
    def get_current_month_aggregates(self):
        now = datetime.now()
        month_str = now.strftime("%Y-%m")
        self.cursor.execute('''
            SELECT COUNT(*), SUM(t.price_per_pack * 1.0 / t.count_in_pack), SUM(t.nicotine_per_item)
            FROM logs l
            JOIN cigarette_types t ON l.type_id = t.id
            WHERE l.date LIKE ?
        ''', (f'{month_str}%',))
        res = self.cursor.fetchone()
        return tuple(x if x else 0 for x in res)

    def get_monthly_history(self):
        self.cursor.execute('''
            SELECT strftime('%Y-%m', l.date) as month, 
                   COUNT(*), 
                   SUM(t.price_per_pack * 1.0 / t.count_in_pack), 
                   SUM(t.nicotine_per_item)
            FROM logs l
            JOIN cigarette_types t ON l.type_id = t.id
            GROUP BY month
            ORDER BY month ASC
            LIMIT 6
        ''')
        return self.cursor.fetchall()

    def get_data_for_analysis(self, days_back=30):
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
        self.cursor.execute('''
            SELECT date, COUNT(*) 
            FROM logs 
            WHERE date >= ?
            GROUP BY date
        ''', (start_date,))
        return dict(self.cursor.fetchall())

    def get_first_log_date(self):
        self.cursor.execute('SELECT MIN(date) FROM logs')
        res = self.cursor.fetchone()
        return res[0] if res and res[0] else None

    def get_export_data(self):
        self.cursor.execute('''
            SELECT l.date, COUNT(l.id), SUM(t.price_per_pack * 1.0 / t.count_in_pack)
            FROM logs l
            JOIN cigarette_types t ON l.type_id = t.id
            GROUP BY l.date
            ORDER BY l.date DESC
        ''')
        return self.cursor.fetchall()

    def get_stability_streak(self):
        today = datetime.now().date()
        raw_data = self.get_data_for_analysis(days_back=60) 
        streak = 0
        for i in range(60):
            current_date = today - timedelta(days=i)
            prev_date = today - timedelta(days=i+1)
            cur_str = current_date.strftime("%Y-%m-%d")
            prev_str = prev_date.strftime("%Y-%m-%d")
            count_cur = raw_data.get(cur_str, 0)
            count_prev = raw_data.get(prev_str, 0)
            if count_cur <= count_prev: streak += 1
            else: break
        return streak

    def get_streak_data_points(self, streak_days):
        if streak_days < 2: streak_days = 7 
        today = datetime.now().date()
        days, counts = [], []
        raw_data = self.get_data_for_analysis(days_back=streak_days + 2)
        for i in range(streak_days - 1, -1, -1):
            d = today - timedelta(days=i)
            d_str = d.strftime("%Y-%m-%d")
            days.append(d.strftime("%d.%m"))
            counts.append(raw_data.get(d_str, 0))
        return days, counts

    # --- GOALS LOGIC ---
    def get_active_goal(self):
        self.cursor.execute('SELECT * FROM goals WHERE status = 0 LIMIT 1')
        return self.cursor.fetchone()

    def get_completed_goals(self):
        self.cursor.execute('SELECT * FROM goals WHERE status = 1 ORDER BY id DESC')
        return self.cursor.fetchall()

    def set_active_goal(self, name, target, start_date):
        self.cursor.execute('DELETE FROM goals WHERE status = 0') 
        self.cursor.execute('INSERT INTO goals (name, target_amount, start_date, status) VALUES (?, ?, ?, 0)',
                            (name, target, start_date))
        self.conn.commit()

    def complete_goal(self, goal_id):
        self.cursor.execute('UPDATE goals SET status = 1 WHERE id = ?', (goal_id,))
        self.conn.commit()
    
    def delete_goal(self, goal_id):
        self.cursor.execute('DELETE FROM goals WHERE id = ?', (goal_id,))
        self.conn.commit()

    def calculate_savings(self, start_date_str):
        try:
            start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        except:
            return 0.0

        today = datetime.now().date()
        if start_date > today: return 0.0

        baseline_start = start_date - timedelta(days=7)
        self.cursor.execute('''
            SELECT date, COUNT(*) FROM logs 
            WHERE date >= ? AND date < ? 
            GROUP BY date
        ''', (baseline_start.strftime("%Y-%m-%d"), start_date_str))
        pre_logs = dict(self.cursor.fetchall())
        
        total_pre = 0
        for i in range(7):
            d_str = (baseline_start + timedelta(days=i)).strftime("%Y-%m-%d")
            total_pre += pre_logs.get(d_str, 0)
        
        baseline_avg = int(total_pre / 7) 
        
        if baseline_avg == 0: return 0.0

        total_saved_money = 0.0
        
        self.cursor.execute('SELECT AVG(price_per_pack * 1.0 / count_in_pack) FROM cigarette_types WHERE is_active=1')
        res = self.cursor.fetchone()
        fallback_price = res[0] if res and res[0] else 0.0

        days_count = (today - start_date).days + 1
        
        for i in range(days_count):
            curr_d = start_date + timedelta(days=i)
            curr_d_str = curr_d.strftime("%Y-%m-%d")
            
            actual = self.get_count_for_date(curr_d_str)
            
            if actual < baseline_avg:
                saved_cig_count = baseline_avg - actual 
                
                if actual > 0:
                    self.cursor.execute('''
                        SELECT t.price_per_pack, t.count_in_pack
                        FROM logs l
                        JOIN cigarette_types t ON l.type_id = t.id
                        WHERE l.date = ?
                        GROUP BY t.id
                        ORDER BY COUNT(*) DESC
                        LIMIT 1
                    ''', (curr_d_str,))
                    p_res = self.cursor.fetchone()
                    price_per_item = (p_res[0] / p_res[1]) if p_res else fallback_price
                else:
                    price_per_item = fallback_price
                
                total_saved_money += saved_cig_count * price_per_item
                
        return total_saved_money

db = Database()

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("QuitSmoke Assistant")
        self.geometry("1200x850")
        
        if os.path.exists("icon.ico"):
            try:
                self.iconbitmap("icon.ico")
            except Exception:
                pass 
        
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Меню
        self.navigation_frame = ctk.CTkFrame(self, corner_radius=0, width=250)
        self.navigation_frame.grid(row=0, column=0, sticky="nsew")
        self.navigation_frame.grid_rowconfigure(7, weight=1)

        self.logo_label = ctk.CTkLabel(self.navigation_frame, text="ПБНЗ", 
                                     font=ctk.CTkFont(family="Arial", size=24, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=40)

        self.create_nav_button("Главная", 1, "home")
        self.create_nav_button("Статистика", 2, "stats")
        self.create_nav_button("План бросания", 3, "plan")
        self.create_nav_button("Цели", 4, "goals")
        self.create_nav_button("Настройки", 5, "settings") 

        # Основная область
        self.main_container = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_container.grid(row=0, column=1, sticky="nsew")
        self.main_container.grid_rowconfigure(0, weight=1)
        self.main_container.grid_columnconfigure(0, weight=1)

        self.frames = {
            "home": HomeFrame(self.main_container),
            "stats": StatsFrame(self.main_container),
            "plan": PlanFrame(self.main_container),
            "goals": GoalsFrame(self.main_container),
            "settings": SettingsFrame(self.main_container)
        }
        self.select_frame("home")

    def create_nav_button(self, text, row, name):
        btn = ctk.CTkButton(self.navigation_frame, corner_radius=10, height=45, border_spacing=10, 
                            text=text, font=ctk.CTkFont(size=14, weight="bold"),
                            fg_color="transparent", text_color=("gray10", "gray90"), 
                            hover_color=("gray70", "gray30"), anchor="w",
                            command=lambda: self.select_frame(name))
        btn.grid(row=row, column=0, sticky="ew", padx=15, pady=5)

    def select_frame(self, name):
        for frame in self.frames.values(): frame.grid_forget()
        self.frames[name].grid(row=0, column=0, sticky="nsew")
        
        if name == "home": self.frames[name].update_view()
        elif name == "stats": self.frames[name].update_stats()
        elif name == "plan": self.frames[name].calculate_plan()
        elif name == "goals": self.frames[name].update_view()
        elif name == "settings": self.frames[name].refresh_list()

# === ГЛАВНАЯ ===
class HomeFrame(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.current_streak = 0
        self.top_area = ctk.CTkFrame(self, fg_color="transparent")
        self.top_area.grid(row=0, column=0, sticky="nsew", padx=20, pady=(20, 10))
        self.top_area.grid_columnconfigure(0, weight=3) 
        self.top_area.grid_columnconfigure(1, weight=1)

        # ЛЕВАЯ КАРТОЧКА
        self.dash_card = ctk.CTkFrame(self.top_area, fg_color=CARD_COLOR, corner_radius=15)
        self.dash_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.date_label = ctk.CTkLabel(self.dash_card, text="", font=("Arial", 20, "bold"), text_color=TEXT_GRAY)
        self.date_label.pack(pady=(15, 0))
        self.counter_label = ctk.CTkLabel(self.dash_card, text="0", font=("Arial", 56, "bold"), text_color="#ef5350")
        self.counter_label.pack(pady=(0, 5))
        self.details_label = ctk.CTkLabel(self.dash_card, text="", font=("Arial", 12), text_color=TEXT_GRAY)
        self.details_label.pack(pady=(0, 10))
        self.ctrl_frame = ctk.CTkFrame(self.dash_card, fg_color="transparent")
        self.ctrl_frame.pack(pady=(0, 15))
        self.cig_combobox = ctk.CTkComboBox(self.ctrl_frame, width=200, height=35, font=("Arial", 14), values=["Нет марок"])
        self.cig_combobox.grid(row=0, column=0, columnspan=4, pady=(0, 10))
        ctk.CTkButton(self.ctrl_frame, text="-", width=45, height=35, fg_color="#d32f2f", hover_color="#b71c1c", command=self.remove_cigarettes).grid(row=1, column=0, padx=5)
        self.amount_entry = ctk.CTkEntry(self.ctrl_frame, width=50, justify="center")
        self.amount_entry.insert(0, "1")
        self.amount_entry.grid(row=1, column=1, padx=5)
        ctk.CTkButton(self.ctrl_frame, text="+", width=45, height=35, fg_color="#43a047", hover_color="#2e7d32", command=self.add_cigarettes).grid(row=1, column=2, padx=5)

        # ПРАВАЯ КАРТОЧКА
        self.streak_btn_frame = ctk.CTkFrame(self.top_area, fg_color=CARD_COLOR, corner_radius=15)
        self.streak_btn_frame.grid(row=0, column=1, sticky="nsew")
        self.streak_btn_frame.bind("<Button-1>", lambda e: self.show_streak_graph())
        self.fire_label = ctk.CTkLabel(self.streak_btn_frame, text="🔥", font=("Arial", 60))
        self.fire_label.pack(expand=True, pady=(20, 0))
        self.fire_label.bind("<Button-1>", lambda e: self.show_streak_graph())
        self.streak_val_label = ctk.CTkLabel(self.streak_btn_frame, text="0", font=("Arial", 32, "bold"), text_color=FIRE_COLOR)
        self.streak_val_label.pack(pady=(0, 0))
        self.streak_val_label.bind("<Button-1>", lambda e: self.show_streak_graph())
        self.streak_text_label = ctk.CTkLabel(self.streak_btn_frame, text="Дни стабильности", font=("Arial", 12), text_color=TEXT_GRAY)
        self.streak_text_label.pack(pady=(0, 20))
        self.streak_text_label.bind("<Button-1>", lambda e: self.show_streak_graph())

        # КАЛЕНДАРЬ
        self.cal_card = ctk.CTkFrame(self, fg_color=CARD_COLOR, corner_radius=15)
        self.cal_card.grid(row=1, column=0, sticky="nsew", padx=20, pady=(10, 20))
        self.cal_head = ctk.CTkFrame(self.cal_card, fg_color="transparent")
        self.cal_head.pack(fill="x", pady=10, padx=10)
        ctk.CTkButton(self.cal_head, text="<", width=40, command=lambda: self.change_month(-1)).pack(side="left")
        self.month_label = ctk.CTkLabel(self.cal_head, text="Месяц", font=("Arial", 18, "bold"))
        self.month_label.pack(side="left", expand=True)
        ctk.CTkButton(self.cal_head, text=">", width=40, command=lambda: self.change_month(1)).pack(side="right")
        self.days_frame = ctk.CTkFrame(self.cal_card, fg_color="transparent")
        self.days_frame.pack(anchor="center", expand=True, padx=15, pady=(0, 10))

        self.selected_date = datetime.now().date()
        self.view_date = datetime.now()

    def update_view(self):
        types = db.get_active_types()
        if types:
            self.cig_types_map = {t[1]: t[0] for t in types}
            current_val = self.cig_combobox.get()
            if current_val not in self.cig_types_map: self.cig_combobox.set(list(self.cig_types_map.keys())[0])
            self.cig_combobox.configure(values=list(self.cig_types_map.keys()))
        else:
            self.cig_types_map = {}
            self.cig_combobox.configure(values=["Сначала добавьте марку"])
            self.cig_combobox.set("Сначала добавьте марку")
        self.update_info()
        self.render_calendar()

    def update_info(self):
        d = self.selected_date
        month_name = RU_MONTHS_GEN.get(d.month, "")
        date_str = f"{d.day} {month_name} {d.year}"
        
        if self.selected_date == datetime.now().date(): date_str += " (Сегодня)"
        self.date_label.configure(text=date_str)
        date_sql = self.selected_date.strftime("%Y-%m-%d")
        count = db.get_count_for_date(date_sql)
        self.counter_label.configure(text=str(count))
        self.current_streak = db.get_stability_streak()
        self.streak_val_label.configure(text=f"{self.current_streak}")
        details = db.get_daily_breakdown(date_sql)
        if details:
            text = " | ".join([f"{r[0]}: {r[1]}" for r in details])
            self.details_label.configure(text=text)
        else:
            self.details_label.configure(text="Записей нет")

    def show_streak_graph(self):
        top = ctk.CTkToplevel(self)
        top.title("Статистика стабильности")
        top.geometry("600x400")
        top.grab_set() 
        x_days, y_counts = db.get_streak_data_points(self.current_streak)
        fig = Figure(figsize=(6, 4), dpi=100)
        ax = fig.add_subplot(111)
        ax.fill_between(x_days, y_counts, color=FIRE_COLOR, alpha=0.3)
        ax.plot(x_days, y_counts, color=FIRE_COLOR, marker='o', linewidth=2)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_visible(False)
        ax.spines['bottom'].set_color('#505050')
        ax.tick_params(colors=TEXT_GRAY)
        canvas = FigureCanvasTkAgg(fig, master=top)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def select_date(self, y, m, d):
        new_date = date(y, m, d)
        if new_date > datetime.now().date(): return 
        self.selected_date = new_date
        self.update_view()

    def add_cigarettes(self):
        try:
            n = int(self.amount_entry.get())
            if n < 0:
                messagebox.showwarning("Ошибка", "Количество не может быть отрицательным")
                return
            if n == 0: return
            
            name = self.cig_combobox.get()
            if name in self.cig_types_map:
                db.add_log_bulk(self.cig_types_map[name], self.selected_date.strftime("%Y-%m-%d"), n)
                self.update_view()
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректное число")

    def remove_cigarettes(self):
        try:
            n = int(self.amount_entry.get())
            if n < 0:
                messagebox.showwarning("Ошибка", "Количество не может быть отрицательным")
                return
            if n == 0: return
            
            name = self.cig_combobox.get()
            if name in self.cig_types_map:
                db.delete_log_bulk(self.selected_date.strftime("%Y-%m-%d"), self.cig_types_map[name], n)
                self.update_view()
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректное число")

    def change_month(self, delta):
        m = self.view_date.month + delta
        y = self.view_date.year
        if m < 1: m=12; y-=1
        elif m > 12: m=1; y+=1
        self.view_date = self.view_date.replace(year=y, month=m, day=1)
        self.render_calendar()

    def render_calendar(self):
        for w in self.days_frame.winfo_children(): w.destroy()
        y, m = self.view_date.year, self.view_date.month
        self.month_label.configure(text=f"{RU_MONTHS[m]} {y}")
        logs = db.get_logs_for_month(y, m)
        cal = calendar.monthcalendar(y, m)
        days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
        for i, d in enumerate(days): ctk.CTkLabel(self.days_frame, text=d, text_color=TEXT_GRAY).grid(row=0, column=i, pady=2)
        for r, week in enumerate(cal):
            for c, day in enumerate(week):
                if day != 0:
                    dt = date(y, m, day)
                    cnt = logs.get(dt.strftime("%Y-%m-%d"), 0)
                    bg = "transparent"
                    if cnt > 0: bg = "#4e342e"
                    if cnt > 10: bg = "#c62828"
                    if cnt > 20: bg = "#880e4f"
                    border_c, border_w = "#404040", 1
                    if dt == self.selected_date: border_c, border_w = "#fdd835", 2
                    elif dt == datetime.now().date(): border_c, border_w = TEXT_WHITE, 1
                    btn_text = f"{day}\n({cnt})" if cnt > 0 else f"{day}"
                    state = "normal" if dt <= datetime.now().date() else "disabled"
                    btn = ctk.CTkButton(self.days_frame, text=btn_text, width=60, height=60, fg_color=bg, 
                                        border_width=border_w, border_color=border_c,
                                        state=state, command=lambda y=y, m=m, d=day: self.select_date(y, m, d))
                    btn.grid(row=r+1, column=c, padx=3, pady=3)

class StatsFrame(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=20, pady=20)
        ctk.CTkLabel(self.scroll, text="Сводка за текущий месяц", font=("Arial", 20, "bold"), anchor="w").pack(fill="x", pady=(0, 15))
        self.metrics_grid = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.metrics_grid.pack(fill="x", pady=10)
        self.metrics_grid.grid_columnconfigure((0,1,2), weight=1)
        self.card_count = self.create_card(self.metrics_grid, 0, "Сигареты", "0", "#5c6bc0")
        self.card_money = self.create_card(self.metrics_grid, 1, "Потрачено", "0 ₽", "#ef5350")
        self.card_nicotine = self.create_card(self.metrics_grid, 2, "Никотин", "0 мг", "#66bb6a")
        ctk.CTkLabel(self.scroll, text="Динамика (последние 6 месяцев)", font=("Arial", 20, "bold"), anchor="w").pack(fill="x", pady=(30, 15))
        self.charts_box = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.charts_box.pack(fill="x")

    def create_card(self, parent, col, title, value, color):
        card = ctk.CTkFrame(parent, fg_color=CARD_COLOR, corner_radius=15)
        card.grid(row=0, column=col, padx=10, sticky="ew")
        ctk.CTkLabel(card, text=title, font=("Arial", 14), text_color=TEXT_GRAY).pack(pady=(15, 5))
        lbl = ctk.CTkLabel(card, text=value, font=("Arial", 26, "bold"), text_color=color)
        lbl.pack(pady=(0, 15))
        card.value_label = lbl 
        return card

    def update_stats(self):
        c, m, n = db.get_current_month_aggregates()
        self.card_count.value_label.configure(text=f"{c}")
        self.card_money.value_label.configure(text=f"{m:.2f} ₽")
        self.card_nicotine.value_label.configure(text=f"{n:.1f} мг")
        for w in self.charts_box.winfo_children(): w.destroy()
        hist = db.get_monthly_history()
        if not hist:
            ctk.CTkLabel(self.charts_box, text="Недостаточно данных").pack()
            return
        months = [h[0] for h in hist]
        self.draw_chart(months, [h[1] for h in hist], "Количество", "#5c6bc0")
        self.draw_chart(months, [h[2] for h in hist], "Расходы (руб)", "#ef5350")
        self.draw_chart(months, [h[3] for h in hist], "Никотин (мг)", "#66bb6a")

    def draw_chart(self, x, y, title, color):
        frame = ctk.CTkFrame(self.charts_box, fg_color=CARD_COLOR, corner_radius=15)
        frame.pack(fill="x", pady=10)
        fig = Figure(figsize=(7, 3), dpi=100)
        ax = fig.add_subplot(111)
        bars = ax.bar(x, y, color=color, alpha=0.7, width=0.5)
        ax.bar_label(bars, fmt='%.0f', label_type='center', color='white')
        ax.set_title(title, color='white', pad=10, fontsize=10)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_visible(False)
        ax.spines['bottom'].set_color('#505050')
        ax.tick_params(colors=TEXT_GRAY, labelsize=8)
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, pady=10, padx=10)

class PlanFrame(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        self.level_card = ctk.CTkFrame(self.scroll, fg_color="#1f2529", corner_radius=15, border_width=1, border_color="#ffd700")
        self.level_card.pack(fill="x", pady=10)
        self.lvl_title = ctk.CTkLabel(self.level_card, text="Анализ уровня...", font=("Arial", 22, "bold"), text_color="#ffd700")
        self.lvl_title.pack(pady=(20, 5))
        self.lvl_desc = ctk.CTkLabel(self.level_card, text="...", font=("Arial", 14), text_color=TEXT_GRAY)
        self.lvl_desc.pack(pady=(0, 20))

        self.trend_card = ctk.CTkFrame(self.scroll, fg_color=CARD_COLOR, corner_radius=15)
        self.trend_card.pack(fill="x", pady=10)
        self.trend_label_title = ctk.CTkLabel(self.trend_card, text="Динамика (Эта неделя vs Прошлая)", font=("Arial", 14, "bold"), text_color=TEXT_GRAY)
        self.trend_label_title.pack(pady=(15,5))
        self.trend_val = ctk.CTkLabel(self.trend_card, text="...", font=("Arial", 16))
        self.trend_val.pack(pady=(0, 15))

        self.goal_card = ctk.CTkFrame(self.scroll, fg_color=CARD_COLOR, corner_radius=15)
        self.goal_card.pack(fill="x", pady=10)
        ctk.CTkLabel(self.goal_card, text="ЦЕЛЬ НА СЕГОДНЯ", font=("Arial", 18, "bold")).pack(pady=(20, 10))
        self.goal_text = ctk.CTkLabel(self.goal_card, text="...", font=("Arial", 16))
        self.goal_text.pack(pady=5)
        self.progress = ctk.CTkProgressBar(self.goal_card, width=400, height=20)
        self.progress.pack(pady=15)
        self.status_text = ctk.CTkLabel(self.goal_card, text="", text_color=TEXT_GRAY)
        self.status_text.pack(pady=(0, 20))

    def calculate_plan(self):
        first_date_str = db.get_first_log_date()
        today = datetime.now().date()
        today_str = today.strftime("%Y-%m-%d")
        data_all = db.get_data_for_analysis(days_back=60)
        cur_today_count = data_all.get(today_str, 0)
        if not first_date_str:
            self.set_calibration_mode(cur_today_count)
            return

        weekday = today.weekday()
        start_curr_week = today - timedelta(days=weekday)
        start_prev_week = start_curr_week - timedelta(days=7)
        prev_week_sum = sum(data_all.get((start_prev_week + timedelta(days=i)).strftime("%Y-%m-%d"), 0) for i in range(7))
        avg_prev_week = prev_week_sum / 7.0
        days_passed = weekday 
        curr_week_sum = sum(data_all.get((start_curr_week + timedelta(days=i)).strftime("%Y-%m-%d"), 0) for i in range(days_passed))
        if days_passed > 0:
            avg_curr_week = curr_week_sum / days_passed
            if avg_prev_week > 0:
                diff = ((avg_curr_week - avg_prev_week) / avg_prev_week) * 100
                if diff < -3: txt, col = f"📉 Снижение на {abs(diff):.1f}% (Отлично!)", "#66bb6a"
                elif diff > 3: txt, col = f"📈 Рост на {diff:.1f}% (Внимание!)", "#ef5350"
                else: txt, col = "Потребление стабильно", TEXT_GRAY
            else: txt, col = "Нет данных за прошлую неделю", TEXT_GRAY
        else: txt, col = "Начало новой недели...", TEXT_GRAY
        self.trend_val.configure(text=txt, text_color=col)

        last_7_days = [(today - timedelta(days=i+1)).strftime("%Y-%m-%d") for i in range(7)]
        rolling_sum = sum(data_all.get(d, 0) for d in last_7_days)
        first_date = datetime.strptime(first_date_str, "%Y-%m-%d").date()
        days_active = (today - first_date).days
        divisor = min(days_active, 7)
        avg_for_level = rolling_sum / divisor if divisor > 0 else cur_today_count

        if avg_for_level > 20: lvl, desc, limit = "Heavy Smoker", "Высокая зависимость.", max(15, int(avg_for_level * 0.95))
        elif avg_for_level > 10: lvl, desc, limit = "Осознанный", "Процесс под контролем.", max(8, int(avg_for_level * 0.9))
        elif avg_for_level > 0: lvl, desc, limit = "Финишная прямая", "Осталось немного!", max(0, int(avg_for_level - 1))
        else: lvl, desc, limit = "СВОБОДА", "Отличный результат!", 0
        if days_active < 3: lvl, desc, limit = "Калибровка", "Собираем данные...", 999
        self.lvl_title.configure(text=f"Уровень: {lvl}")
        self.lvl_desc.configure(text=desc)
        self.update_progress_ui(limit, cur_today_count)

    def set_calibration_mode(self, cur_today):
        self.lvl_title.configure(text="Уровень: Старт")
        self.lvl_desc.configure(text="Добро пожаловать!")
        self.trend_label_title.configure(text="Динамика")
        self.trend_val.configure(text="Нет данных", text_color=TEXT_GRAY)
        self.update_progress_ui(999, cur_today)

    def update_progress_ui(self, limit, current):
        if limit == 999:
            self.goal_text.configure(text=f"Выкурено: {current} | Сбор статистики")
            self.progress.set(0)
            self.status_text.configure(text="")
        else:
            rem = max(0, limit - current)
            self.goal_text.configure(text=f"Лимит: {limit} | Выкурено: {current} | Осталось: {rem}")
            if current >= limit and limit > 0:
                self.progress.set(0); self.progress.configure(progress_color="#d32f2f"); self.status_text.configure(text="Лимит исчерпан")
            elif limit == 0:
                 self.progress.set(1 if current == 0 else 0); self.progress.configure(progress_color="#43a047" if current==0 else "#d32f2f"); self.status_text.configure(text="Не курить!")
            else:
                ratio = (limit - current) / limit
                self.progress.set(ratio); col = "#43a047" if ratio > 0.4 else "#fdd835"; self.progress.configure(progress_color=col); self.status_text.configure(text="Запас прочности на сегодня")

# === РАЗДЕЛ: ЦЕЛИ ===
class GoalsFrame(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Активная цель
        self.active_goal_card = ctk.CTkFrame(self.scroll, fg_color=CARD_COLOR, corner_radius=15)
        self.active_goal_card.pack(fill="x", pady=10)
        
        self.goal_title = ctk.CTkLabel(self.active_goal_card, text="Нет активной цели", font=("Arial", 22, "bold"))
        self.goal_title.pack(pady=(20, 5))
        
        self.saved_label = ctk.CTkLabel(self.active_goal_card, text="0 ₽", font=("Arial", 48, "bold"), text_color=MONEY_COLOR)
        self.saved_label.pack(pady=10)
        
        self.target_label = ctk.CTkLabel(self.active_goal_card, text="из 0 ₽", font=("Arial", 14), text_color=TEXT_GRAY)
        self.target_label.pack(pady=(0, 10))
        
        self.progress = ctk.CTkProgressBar(self.active_goal_card, width=400, height=25, progress_color=MONEY_COLOR)
        self.progress.pack(pady=15)
        self.progress.set(0)

        self.btn_manage = ctk.CTkButton(self.active_goal_card, text="Добавить / Изменить цель", 
                                        fg_color="#303f9f", hover_color="#1a237e",
                                        command=self.open_goal_dialog)
        self.btn_manage.pack(pady=(10, 20))
        
        self.congrats_label = ctk.CTkLabel(self.active_goal_card, text="", font=("Arial", 16, "bold"), text_color="#ffd700")
        self.congrats_label.pack(pady=(0, 10))

        # История
        ctk.CTkLabel(self.scroll, text="История достижений", font=("Arial", 18, "bold"), anchor="w").pack(fill="x", pady=(30, 10))
        self.history_box = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.history_box.pack(fill="x")

    def update_view(self):
        goal = db.get_active_goal() 
        
        if goal:
            gid, name, target, start, _ = goal
            self.goal_title.configure(text=name)
            self.target_label.configure(text=f"из {int(target)} ₽")
            self.btn_manage.configure(text="Изменить цель")
            
            saved = db.calculate_savings(start)
            self.saved_label.configure(text=f"{saved:.2f} ₽")
            
            ratio = saved / target if target > 0 else 0
            self.progress.set(min(ratio, 1.0))
            
            if saved >= target:
                self.congrats_label.configure(text="🎉 ЦЕЛЬ ДОСТИГНУТА! ПОЗДРАВЛЯЕМ! 🎉")
                if not hasattr(self, 'finish_btn'):
                    self.finish_btn = ctk.CTkButton(self.active_goal_card, text="Завершить", 
                                                  fg_color=MONEY_COLOR, hover_color="#2e7d32",
                                                  command=lambda: self.finish_goal(gid))
                    self.finish_btn.pack(pady=(0, 20))
            else:
                self.congrats_label.configure(text="")
                if hasattr(self, 'finish_btn'):
                    self.finish_btn.destroy()
                    del self.finish_btn
        else:
            self.goal_title.configure(text="Установите материальную цель")
            self.saved_label.configure(text="0 ₽")
            self.target_label.configure(text="--")
            self.progress.set(0)
            self.btn_manage.configure(text="Создать цель")
            self.congrats_label.configure(text="")
            if hasattr(self, 'finish_btn'): self.finish_btn.destroy(); del self.finish_btn

        self.update_history()

    def finish_goal(self, gid):
        db.complete_goal(gid)
        self.update_view()

    def update_history(self):
        for w in self.history_box.winfo_children(): w.destroy()
        completed = db.get_completed_goals()
        
        if not completed:
            ctk.CTkLabel(self.history_box, text="Нет завершенных целей", text_color=TEXT_GRAY).pack()
            return
            
        for g in completed:
            row = ctk.CTkFrame(self.history_box, fg_color=CARD_COLOR, corner_radius=10)
            row.pack(fill="x", pady=5)
            
            ctk.CTkLabel(row, text=g[1], font=("Arial", 14, "bold")).pack(side="left", padx=15, pady=15)
            ctk.CTkLabel(row, text=f"{int(g[2])} ₽", text_color=MONEY_COLOR, font=("Arial", 14, "bold")).pack(side="left", padx=10)
            ctk.CTkLabel(row, text=f"Начало: {g[3]}", text_color=TEXT_GRAY, font=("Arial", 12)).pack(side="left", padx=10)
            
            ctk.CTkButton(row, text="✕", width=30, height=30, fg_color="#d32f2f", hover_color="#b71c1c",
                          command=lambda gid=g[0]: self.delete_history_item(gid)).pack(side="right", padx=10)

    def delete_history_item(self, gid):
        if messagebox.askyesno("Удалить", "Удалить запись из истории?"):
            db.delete_goal(gid)
            self.update_history()

    def open_goal_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Настройка цели")
        dialog.geometry("400x350")
        dialog.grab_set()
        
        ctk.CTkLabel(dialog, text="Название цели").pack(pady=(20,5))
        entry_name = ctk.CTkEntry(dialog, width=250)
        entry_name.pack()
        
        ctk.CTkLabel(dialog, text="Сумма (руб)").pack(pady=(10,5))
        entry_cost = ctk.CTkEntry(dialog, width=250)
        entry_cost.pack()
        
        ctk.CTkLabel(dialog, text="Дата начала (ГГГГ-ММ-ДД)").pack(pady=(10,5))
        entry_date = ctk.CTkEntry(dialog, width=250)
        entry_date.insert(0, datetime.now().strftime("%Y-%m-%d"))
        entry_date.pack()

        def submit():
            try:
                name = entry_name.get()
                cost = float(entry_cost.get())
                d_str = entry_date.get()
                
                if cost < 0:
                    messagebox.showwarning("Ошибка", "Сумма не может быть отрицательной")
                    return

                goal_date = datetime.strptime(d_str, "%Y-%m-%d").date()
                if goal_date > datetime.now().date():
                    messagebox.showwarning("Ошибка", "Дата начала не может быть в будущем")
                    return
                
                if not name: 
                    raise ValueError
                
                db.set_active_goal(name, cost, d_str)
                self.update_view()
                dialog.destroy()
            except:
                messagebox.showerror("Ошибка", "Проверьте формат данных")

        ctk.CTkButton(dialog, text="Сохранить", command=submit).pack(pady=30)


class SettingsFrame(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0, fg_color="transparent")
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        add_card = ctk.CTkFrame(self.scroll, fg_color=CARD_COLOR, corner_radius=15)
        add_card.pack(fill="x", pady=10)
        ctk.CTkLabel(add_card, text="Добавить марку", font=("Arial", 18, "bold")).pack(pady=15)
        self.name_entry = ctk.CTkEntry(add_card, placeholder_text="Название", width=300, height=35)
        self.name_entry.pack(pady=5)
        self.price_entry = ctk.CTkEntry(add_card, placeholder_text="Цена пачки (руб)", width=300, height=35)
        self.price_entry.pack(pady=5)
        self.nicotine_entry = ctk.CTkEntry(add_card, placeholder_text="Никотин (мг/сиг)", width=300, height=35)
        self.nicotine_entry.pack(pady=5)
        ctk.CTkButton(add_card, text="Сохранить", height=40, width=200, command=self.save).pack(pady=20)
        
        ctk.CTkLabel(self.scroll, text="Активные марки", font=("Arial", 18, "bold"), anchor="w").pack(fill="x", pady=(20, 10))
        self.list_box = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.list_box.pack(fill="x", pady=(0, 20))
        
        exp_card = ctk.CTkFrame(self.scroll, fg_color=CARD_COLOR, corner_radius=15)
        exp_card.pack(fill="x", pady=10)
        ctk.CTkLabel(exp_card, text="Экспорт", font=("Arial", 18, "bold")).pack(pady=(15, 10)) 
        ctk.CTkButton(exp_card, text="Экспорт статистики (CSV)", height=40, width=200, 
                      fg_color="#ff9800", text_color="black", hover_color="#f57c00",
                      command=self.export_csv).pack(pady=20)

    def save(self):
        try:
            n = self.name_entry.get()
            p = float(self.price_entry.get())
            nic = float(self.nicotine_entry.get())

            if p < 0 or nic < 0:
                messagebox.showwarning("Ошибка", "Значения не могут быть отрицательными")
                return

            if n:
                db.add_type(n, p, nic)
                self.name_entry.delete(0, "end")
                self.price_entry.delete(0, "end")
                self.nicotine_entry.delete(0, "end")
                self.refresh_list()
            else:
                messagebox.showwarning("Ошибка", "Введите название")
        except:
            messagebox.showerror("Ошибка", "Проверьте данные")

    def refresh_list(self):
        for w in self.list_box.winfo_children(): w.destroy()
        types = db.get_active_types()
        if not types: ctk.CTkLabel(self.list_box, text="Нет добавленных марок").pack()
        for t in types:
            row = ctk.CTkFrame(self.list_box, fg_color=CARD_COLOR, corner_radius=10)
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=t[1], font=("Arial", 14, "bold")).pack(side="left", padx=15, pady=10)
            ctk.CTkLabel(row, text=f"{t[2]}₽ | {t[4]}мг", text_color=TEXT_GRAY).pack(side="left", padx=10)
            ctk.CTkButton(row, text="✕", width=30, height=30, fg_color="#d32f2f", hover_color="#b71c1c",
                          command=lambda tid=t[0]: self.delete(tid)).pack(side="right", padx=10)

    def delete(self, tid):
        if messagebox.askyesno("Удалить?", "Скрыть марку?"):
            db.soft_delete_type(tid); self.refresh_list()

    def export_csv(self):
        data = db.get_export_data()
        if not data: messagebox.showinfo("Инфо", "Нет данных для экспорта"); return
        filename = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV file", "*.csv")])
        if filename:
            try:
                with open(filename, mode='w', newline='', encoding='utf-8') as file:
                    writer = csv.writer(file, delimiter=';')
                    writer.writerow(["Дата", "Кол-во сигарет", "Потрачено (руб)"])
                    for row in data:
                        money = row[2] if row[2] else 0
                        writer.writerow([row[0], row[1], f"{money:.2f}"])
                messagebox.showinfo("Успех", "Данные успешно экспортированы!")
            except Exception as e: messagebox.showerror("Ошибка", f"Не удалось сохранить файл:\n{e}")

if __name__ == "__main__":
    app = App()
    app.mainloop()