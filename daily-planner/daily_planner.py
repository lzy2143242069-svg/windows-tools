# -*- coding: utf-8 -*-
"""
Daily Planner — 课表 + 任务 + 记事本
作者：2016lzy
"""

import json
import os
import threading
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import customtkinter as ctk
from tkinter import messagebox

# ─── 路径 & 常量 ──────────────────────────────────────────────────────────────

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
TASKS_FILE   = DATA_DIR / "tasks.json"
NOTES_FILE   = DATA_DIR / "notes.json"
SCHEDULE_FILE = DATA_DIR / "schedule.json"

DAYS   = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
SLOTS  = ["1-2节", "3-4节", "5-6节", "7-8节", "9-10节"]
TAGS   = ["学习", "生活", "工作", "灵感", "运动", "其他"]
PRIORITIES = ["重要", "普通", "低"]

# ─── 浅色ins风配色 ─────────────────────────────────────────────────────────────

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

C = {
    "bg":       "#fdf6f0",      # 暖奶油底
    "bg2":      "#f8ece3",      # 稍深的渐变底
    "card":     "#fff9f5",      # 带暖粉调的卡片（不是纯白）
    "card2":    "#fef0e8",      # 稍深的卡片
    "nav":      "#f7e8df",      # 导航栏暖粉
    "sidebar":  "#f5efe8",
    "primary":  "#e8836b",      # 珊瑚橘
    "primary_h":"#d4715a",
    "accent":   "#7eb8a3",      # 薄荷绿
    "accent_h": "#6aa38e",
    "tag":      {"学习":"#fce4ec","生活":"#e3f2fd","工作":"#e8f5e9",
                 "灵感":"#fff8e1","运动":"#f3e5f5","其他":"#eceff1"},
    "tag_txt":  {"学习":"#c62828","生活":"#1565c0","工作":"#2e7d32",
                 "灵感":"#f57f17","运动":"#7b1fa2","其他":"#546e7a"},
    "priority": {"重要":"#ef4444","普通":"#eab308","低":"#94a3b8"},
    "txt":      "#3d2c22",      # 深棕正文
    "txt2":     "#8d7b70",      # 暖灰辅助
    "txt3":     "#b8a99e",      # 更浅的暖灰
    "border":   "#e8ddd5",      # 暖边框
    "done":     "#22c55e",
    "input_bg": "#fef5ee",      # 输入框底色（不是纯白）
    "schedule": ["#fce4ec","#e3f2fd","#e8f5e9","#fff8e1","#f3e5f5",
                 "#e0f2f1","#fff3e0"],
}

WEEKDAY_CN = ["周一","周二","周三","周四","周五","周六","周日"]

# ─── 数据层 ────────────────────────────────────────────────────────────────────

def load_json(path, default):
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ─── API 层 ────────────────────────────────────────────────────────────────────

FALLBACK_QUOTES = [
    "生活不止眼前的苟且，还有诗和远方的田野",
    "种一棵树最好的时间是十年前，其次是现在",
    "保持热爱，奔赴山海",
    "你现在的努力，是为了以后有更多的选择",
    "所有的光鲜亮丽，背后都有不为人知的付出",
    "把每一天当成最后一天来过，有一天你会发现你是对的",
    "不要等待机会，而要创造机会",
    "成功的秘诀在于坚持自己的目标和信念",
]

FALLBACK_ENG = [
    ("The best way to predict the future is to create it.", "预测未来最好的方式就是去创造它"),
    ("Keep going, the best things come when you least expect them.", "坚持下去，最好的总在不经意间"),
    ("Every moment is a fresh beginning.", "每一刻都是崭新的开始"),
]

def fetch_quote():
    """从一言API获取随机名言，失败用兜底"""
    try:
        req = urllib.request.Request(
            "https://v1.hitokoto.cn/?c=d&c=h&c=i&c=k&encode=json",
            headers={"User-Agent": "DailyPlanner/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode())
            text = data.get("hitokoto", "")
            source = data.get("from", "")
            if source:
                return '“' + text + '” —— ' + source
            return '“' + text + '”'
    except Exception:
        import random
        return '"' + random.choice(FALLBACK_QUOTES) + '"'

def fetch_daily_eng():
    """从金山词霸获取每日英语（英文+中文翻译）"""
    try:
        req = urllib.request.Request(
            "https://open.iciba.com/dsapi/",
            headers={"User-Agent": "DailyPlanner/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode())
            en = data.get("content", "")
            cn = data.get("note", "")
            pic = data.get("picture2", "")
            return en, cn, pic
    except Exception:
        import random
        item = random.choice(FALLBACK_ENG)
        return item[0], item[1], ""

# ─── GUI ───────────────────────────────────────────────────────────────────────

class DailyPlanner(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Daily Planner")
        self.geometry("680x620")
        self.configure(fg_color=C["bg"])
        self.resizable(False, False)

        self.tasks = load_json(TASKS_FILE, [])
        self.notes = load_json(NOTES_FILE, [])
        self.schedule = load_json(SCHEDULE_FILE, {})
        self.current_note_idx = None

        self._build_nav()
        self._build_pages()
        self._show_page(0)
        self._start_clock()
        self._load_external()

    # ── 导航栏 ──

    def _build_nav(self):
        nav = ctk.CTkFrame(self, fg_color=C["nav"], corner_radius=0, height=44)
        nav.pack(fill="x")
        nav.pack_propagate(False)

        self.nav_btns = []
        tabs = ["今日面板", "课表", "记事本"]
        for i, tab in enumerate(tabs):
            btn = ctk.CTkButton(nav, text=tab, width=100, height=36,
                                corner_radius=8, fg_color="transparent",
                                hover_color=C["sidebar"],
                                text_color=C["txt2"],
                                font=("Microsoft YaHei UI", 11),
                                command=lambda idx=i: self._show_page(idx))
            btn.pack(side="left", padx=4, pady=4)
            self.nav_btns.append(btn)

        # 时钟
        self.clock_lbl = ctk.CTkLabel(nav, text="",
                                       font=("Consolas", 12), text_color=C["primary"])
        self.clock_lbl.pack(side="right", padx=16)

    def _show_page(self, idx):
        for i, btn in enumerate(self.nav_btns):
            if i == idx:
                btn.configure(fg_color=C["primary"], text_color="white")
            else:
                btn.configure(fg_color="transparent", text_color=C["txt2"])
        for i, page in enumerate(self.pages):
            if i == idx:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        if idx == 0:
            self._refresh_dashboard()
        elif idx == 1:
            self._refresh_schedule()
        elif idx == 2:
            self._refresh_notes()

    # ── 构建3个页面 ──

    def _build_pages(self):
        self.pages = [ctk.CTkFrame(self, fg_color=C["bg"]) for _ in range(3)]
        self._build_dashboard(self.pages[0])
        self._build_schedule(self.pages[1])
        self._build_notes(self.pages[2])

    # ── 时钟 ──

    def _start_clock(self):
        def _tick():
            now = datetime.now()
            weekday = WEEKDAY_CN[now.weekday()]
            self.clock_lbl.configure(
                text=f"{now.month}/{now.day} {weekday}  {now.strftime('%H:%M:%S')}")
            self.after(1000, _tick)
        _tick()

    # ── 外部数据 ──

    def _load_external(self):
        def _fetch():
            quote = fetch_quote()
            en, cn, pic = fetch_daily_eng()
            self.after(0, lambda: self._set_quote(quote))
            self.after(0, lambda: self._set_daily_eng(en, cn))
        threading.Thread(target=_fetch, daemon=True).start()

    # ══════════════════════════════════════════════════════════════════════════
    #  Tab 1: 今日面板
    # ══════════════════════════════════════════════════════════════════════════

    def _build_dashboard(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=C["bg"], corner_radius=0,
                                         scrollbar_button_color=C["border"])
        scroll.pack(fill="both", expand=True)

        # 日期
        now = datetime.now()
        weekday = WEEKDAY_CN[now.weekday()]
        date_lbl = ctk.CTkLabel(scroll,
                                 text=f"{now.month}月{now.day}日  {weekday}",
                                 font=("Microsoft YaHei UI", 22, "bold"),
                                 text_color=C["txt"])
        date_lbl.pack(anchor="w", padx=16, pady=(12, 4))

        # 名言卡片
        quote_card = ctk.CTkFrame(scroll, fg_color=C["card2"], corner_radius=12)
        quote_card.pack(fill="x", padx=16, pady=6)
        self.quote_lbl = ctk.CTkLabel(quote_card, text="正在加载名言...",
                                       font=("Microsoft YaHei UI", 12),
                                       text_color=C["txt2"], wraplength=600,
                                       justify="left")
        self.quote_lbl.pack(padx=16, pady=12, anchor="w")

        # 每日英语卡片
        eng_card = ctk.CTkFrame(scroll, fg_color=C["card2"], corner_radius=12)
        eng_card.pack(fill="x", padx=16, pady=6)

        ctk.CTkLabel(eng_card, text="每日英语",
                     font=("Microsoft YaHei UI", 13, "bold"),
                     text_color=C["accent"]).pack(anchor="w", padx=16, pady=(12,4))

        self.eng_en_lbl = ctk.CTkLabel(eng_card, text="Loading...",
                                        font=("Microsoft YaHei UI", 12, "italic"),
                                        text_color=C["txt"], wraplength=580, justify="left")
        self.eng_en_lbl.pack(anchor="w", padx=16, pady=(0,2))

        self.eng_cn_lbl = ctk.CTkLabel(eng_card, text="",
                                        font=("Microsoft YaHei UI", 11),
                                        text_color=C["txt2"], wraplength=580, justify="left")
        self.eng_cn_lbl.pack(anchor="w", padx=16, pady=(0,12))

        # 今日任务
        task_header = ctk.CTkFrame(scroll, fg_color="transparent")
        task_header.pack(fill="x", padx=16, pady=(12,4))

        ctk.CTkLabel(task_header, text="今日任务",
                     font=("Microsoft YaHei UI", 13, "bold"),
                     text_color=C["txt"]).pack(side="left")

        ctk.CTkButton(task_header, text="+ 添加", width=60, height=28,
                       corner_radius=6, fg_color=C["primary"], hover_color=C["primary_h"],
                       font=("Microsoft YaHei UI", 10), text_color="white",
                       command=self._add_task_dialog).pack(side="right")

        self.task_frame = ctk.CTkFrame(scroll, fg_color=C["card2"], corner_radius=12)
        self.task_frame.pack(fill="x", padx=16, pady=(0,12))

        self._refresh_tasks()

    def _set_quote(self, text):
        self.quote_lbl.configure(text=text)

    def _set_daily_eng(self, en, cn):
        self.eng_en_lbl.configure(text=en)
        self.eng_cn_lbl.configure(text=cn)

    def _refresh_tasks(self):
        for w in self.task_frame.winfo_children():
            w.destroy()

        today = datetime.now().strftime("%Y-%m-%d")
        today_tasks = [t for t in self.tasks if t.get("date") == today]

        if not today_tasks:
            ctk.CTkLabel(self.task_frame, text="今天还没有任务，点击 + 添加",
                         font=("Microsoft YaHei UI", 11),
                         text_color=C["txt3"]).pack(padx=16, pady=16)
            return

        for i, task in enumerate(today_tasks):
            self._build_task_row(self.task_frame, task, i)

    def _build_task_row(self, parent, task, idx):
        row = ctk.CTkFrame(parent, fg_color="transparent", height=36)
        row.pack(fill="x", padx=8, pady=2)
        row.pack_propagate(False)

        done = task.get("done", False)

        # 勾选框
        var = ctk.BooleanVar(value=done)
        cb = ctk.CTkCheckBox(row, text="", variable=var, width=24, height=24,
                              fg_color=C["border"], hover_color=C["done"],
                              border_color=C["border"],
                              command=lambda t=task, v=var: self._toggle_task(t, v))
        cb.pack(side="left", padx=(8, 4))
        if done:
            cb.select()

        # 任务名
        name = task.get("name", "")
        txt_color = C["txt3"] if done else C["txt"]
        font_style = ("Microsoft YaHei UI", 11) if not done else ("Microsoft YaHei UI", 11, "overstrike")
        ctk.CTkLabel(row, text=name, font=font_style,
                     text_color=txt_color, width=200, anchor="w").pack(side="left", padx=4)

        # 分类标签
        tag = task.get("tag", "其他")
        tag_color = C["tag"].get(tag, "#cccccc")
        tag_txt = C["tag_txt"].get(tag, "#555555")
        ctk.CTkLabel(row, text=f" {tag} ", font=("Microsoft YaHei UI", 9),
                     text_color=tag_txt, fg_color=tag_color,
                     corner_radius=4).pack(side="left", padx=4)

        # 优先级
        pri = task.get("priority", "普通")
        pri_color = C["priority"].get(pri, "#94a3b8")
        ctk.CTkLabel(row, text=pri, font=("Microsoft YaHei UI", 9, "bold"),
                     text_color=pri_color).pack(side="left", padx=4)

        # 删除按钮
        ctk.CTkButton(row, text="×", width=24, height=24, corner_radius=4,
                       fg_color="transparent", hover_color="#fee2e2",
                       text_color=C["txt3"], font=("Microsoft YaHei UI", 12),
                       command=lambda t=task: self._delete_task(t)).pack(side="right", padx=4)

    def _toggle_task(self, task, var):
        task["done"] = var.get()
        save_json(TASKS_FILE, self.tasks)
        self._refresh_tasks()

    def _delete_task(self, task):
        self.tasks.remove(task)
        save_json(TASKS_FILE, self.tasks)
        self._refresh_tasks()

    def _add_task_dialog(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("添加任务")
        dlg.geometry("340x280")
        dlg.configure(fg_color=C["bg"])
        dlg.transient(self)
        dlg.grab_set()

        ctk.CTkLabel(dlg, text="添加新任务", font=("Microsoft YaHei UI", 14, "bold"),
                     text_color=C["txt"]).pack(pady=(16,8))

        name_entry = ctk.CTkEntry(dlg, placeholder_text="任务名称",
                                   fg_color=C["input_bg"],
                                   width=280, corner_radius=8,
                                   border_color=C["border"])
        name_entry.pack(pady=4)
        name_entry.focus()

        tag_var = ctk.StringVar(value="学习")
        ctk.CTkOptionMenu(dlg, variable=tag_var, values=TAGS, width=280,
                           fg_color=C["card"], button_color=C["primary"],
                           button_hover_color=C["primary_h"]).pack(pady=4)

        pri_var = ctk.StringVar(value="普通")
        ctk.CTkOptionMenu(dlg, variable=pri_var, values=PRIORITIES, width=280,
                           fg_color=C["card"], button_color=C["accent"],
                           button_hover_color=C["accent_h"]).pack(pady=4)

        def _ok():
            name = name_entry.get().strip()
            if not name:
                return
            self.tasks.append({
                "name": name,
                "date": datetime.now().strftime("%Y-%m-%d"),
                "tag": tag_var.get(),
                "priority": pri_var.get(),
                "done": False,
            })
            save_json(TASKS_FILE, self.tasks)
            self._refresh_tasks()
            dlg.destroy()

        ctk.CTkButton(dlg, text="确认添加", fg_color=C["primary"],
                       hover_color=C["primary_h"], text_color="white",
                       corner_radius=8, command=_ok).pack(pady=12)

    def _refresh_dashboard(self):
        self._refresh_tasks()

    # ══════════════════════════════════════════════════════════════════════════
    #  Tab 2: 课表
    # ══════════════════════════════════════════════════════════════════════════

    def _build_schedule(self, parent):
        ctk.CTkLabel(parent, text="本周课表",
                     font=("Microsoft YaHei UI", 16, "bold"),
                     text_color=C["txt"]).pack(anchor="w", padx=16, pady=(12,8))

        grid_frame = ctk.CTkFrame(parent, fg_color="transparent")
        grid_frame.pack(fill="both", expand=True, padx=16, pady=(0,12))

        self.sched_cells = {}
        for col_idx, day in enumerate(DAYS):
            grid_frame.columnconfigure(col_idx + 1, weight=1)

        # 表头
        ctk.CTkLabel(grid_frame, text="", width=50).grid(row=0, column=0)
        for col_idx, day in enumerate(DAYS):
            lbl = ctk.CTkLabel(grid_frame, text=day, width=72,
                                font=("Microsoft YaHei UI", 10, "bold"),
                                text_color=C["primary"], fg_color=C["card"],
                                corner_radius=6)
            lbl.grid(row=0, column=col_idx + 1, padx=2, pady=2, sticky="nsew")

        # 时间行
        for row_idx, slot in enumerate(SLOTS):
            ctk.CTkLabel(grid_frame, text=slot, width=50,
                         font=("Microsoft YaHei UI", 9),
                         text_color=C["txt2"]).grid(row=row_idx + 1, column=0,
                                                     padx=2, pady=2, sticky="e")

            for col_idx, day in enumerate(DAYS):
                key = f"{day}_{slot}"
                content = self.schedule.get(key, "")
                color_idx = col_idx % len(C["schedule"])
                bg = C["schedule"][color_idx] if content else C["card"]

                cell = ctk.CTkButton(grid_frame, text=content if content else "",
                                      width=72, height=36, corner_radius=6,
                                      fg_color=bg, hover_color=C["sidebar"],
                                      text_color=C["txt"],
                                      font=("Microsoft YaHei UI", 9),
                                      command=lambda k=key: self._edit_cell(k))
                cell.grid(row=row_idx + 1, column=col_idx + 1, padx=2, pady=2,
                          sticky="nsew")
                self.sched_cells[key] = cell

    def _edit_cell(self, key):
        dlg = ctk.CTkToplevel(self)
        dlg.title("编辑课程")
        dlg.geometry("280x150")
        dlg.configure(fg_color=C["bg"])
        dlg.transient(self)
        dlg.grab_set()

        current = self.schedule.get(key, "")
        ctk.CTkLabel(dlg, text=f"编辑：{key.replace('_', ' ')}",
                     font=("Microsoft YaHei UI", 12, "bold"),
                     text_color=C["txt"]).pack(pady=(12,4))

        entry = ctk.CTkEntry(dlg, width=240, corner_radius=8,
                              fg_color=C["input_bg"],
                              border_color=C["border"])
        entry.pack(pady=4)
        entry.insert(0, current)
        entry.focus()
        entry.select_range(0, "end")

        btn_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_frame.pack(pady=8)

        def _save():
            val = entry.get().strip()
            if val:
                self.schedule[key] = val
            elif key in self.schedule:
                del self.schedule[key]
            save_json(SCHEDULE_FILE, self.schedule)
            self._refresh_schedule()
            dlg.destroy()

        ctk.CTkButton(btn_frame, text="保存", fg_color=C["primary"],
                       hover_color=C["primary_h"], text_color="white",
                       width=80, corner_radius=6, command=_save).pack(side="left", padx=4)
        ctk.CTkButton(btn_frame, text="清空", fg_color=C["border"],
                       hover_color=C["txt3"], text_color=C["txt"],
                       width=80, corner_radius=6,
                       command=lambda: (entry.delete(0,"end"), _save())).pack(side="left", padx=4)

    def _refresh_schedule(self):
        for key, cell in self.sched_cells.items():
            content = self.schedule.get(key, "")
            cell.configure(text=content if content else "")

    # ══════════════════════════════════════════════════════════════════════════
    #  Tab 3: 记事本
    # ══════════════════════════════════════════════════════════════════════════

    def _build_notes(self, parent):
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(12,4))

        ctk.CTkLabel(header, text="记事本",
                     font=("Microsoft YaHei UI", 16, "bold"),
                     text_color=C["txt"]).pack(side="left")

        self.search_var = ctk.StringVar()
        search = ctk.CTkEntry(header, placeholder_text="搜索笔记...",
                               width=180, height=30, corner_radius=8,
                               fg_color=C["input_bg"], border_color=C["border"],
                               textvariable=self.search_var)
        search.pack(side="right")
        self.search_var.trace_add("write", lambda *_: self._refresh_notes())

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(0,12))

        # 左侧分类
        left = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=10, width=100)
        left.pack(side="left", fill="y", padx=(0,8))
        left.pack_propagate(False)

        self.tag_filter = ctk.StringVar(value="全部")
        for tag in ["全部"] + TAGS:
            btn = ctk.CTkButton(left, text=tag, width=90, height=28, corner_radius=6,
                                 fg_color="transparent", hover_color=C["sidebar"],
                                 text_color=C["txt2"],
                                 font=("Microsoft YaHei UI", 10),
                                 command=lambda t=tag: self._filter_notes(t))
            btn.pack(padx=4, pady=2)

        ctk.CTkButton(left, text="+ 新建", width=90, height=28, corner_radius=6,
                       fg_color=C["primary"], hover_color=C["primary_h"],
                       text_color="white", font=("Microsoft YaHei UI", 10),
                       command=self._new_note).pack(padx=4, pady=(8,4))

        # 右侧列表+编辑
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)

        # 笔记列表
        self.note_list = ctk.CTkScrollableFrame(right, fg_color=C["card"],
                                                  corner_radius=10, height=200,
                                                  scrollbar_button_color=C["border"])
        self.note_list.pack(fill="both", expand=True)

        # 编辑区
        edit_frame = ctk.CTkFrame(right, fg_color=C["card"], corner_radius=10)
        edit_frame.pack(fill="x", pady=(8,0))

        self.note_title = ctk.CTkEntry(edit_frame, placeholder_text="标题",
                                        fg_color=C["input_bg"],
                                        corner_radius=6, border_color=C["border"])
        self.note_title.pack(fill="x", padx=8, pady=(8,4))

        tag_row = ctk.CTkFrame(edit_frame, fg_color="transparent")
        tag_row.pack(fill="x", padx=8)
        self.note_tag_var = ctk.StringVar(value="学习")
        ctk.CTkOptionMenu(tag_row, variable=self.note_tag_var, values=TAGS,
                           width=100, fg_color=C["sidebar"],
                           button_color=C["primary"]).pack(side="left")

        ctk.CTkButton(tag_row, text="保存", width=60, height=28, corner_radius=6,
                       fg_color=C["accent"], hover_color=C["accent_h"],
                       text_color="white", font=("Microsoft YaHei UI", 10),
                       command=self._save_note).pack(side="right")

        ctk.CTkButton(tag_row, text="删除", width=50, height=28, corner_radius=6,
                       fg_color="#fee2e2", hover_color="#fecaca",
                       text_color="#ef4444", font=("Microsoft YaHei UI", 10),
                       command=self._delete_note).pack(side="right", padx=4)

        self.note_content = ctk.CTkTextbox(edit_frame, height=120, corner_radius=6,
                                            fg_color=C["input_bg"], border_width=1,
                                            border_color=C["border"],
                                            font=("Microsoft YaHei UI", 11),
                                            text_color=C["txt"])
        self.note_content.pack(fill="x", padx=8, pady=(4,8))

        self._refresh_notes()

    def _filter_notes(self, tag):
        self.tag_filter.set(tag)
        self._refresh_notes()

    def _refresh_notes(self):
        for w in self.note_list.winfo_children():
            w.destroy()

        search = self.search_var.get().lower() if hasattr(self, 'search_var') else ""
        tag = self.tag_filter.get() if hasattr(self, 'tag_filter') else "全部"

        filtered = []
        for i, note in enumerate(self.notes):
            if tag != "全部" and note.get("tag") != tag:
                continue
            if search and search not in note.get("title","").lower() and \
               search not in note.get("content","").lower():
                continue
            filtered.append((i, note))

        if not filtered:
            ctk.CTkLabel(self.note_list, text="没有笔记",
                         font=("Microsoft YaHei UI", 11),
                         text_color=C["txt3"]).pack(padx=16, pady=16)
            return

        for idx, note in reversed(filtered):
            row = ctk.CTkFrame(self.note_list, fg_color="transparent",
                                cursor="hand2", height=40)
            row.pack(fill="x", padx=4, pady=2)
            row.pack_propagate(False)

            tag = note.get("tag", "其他")
            tag_color = C["tag"].get(tag, "#cccccc")

            ctk.CTkLabel(row, text="", width=4, fg_color=tag_color,
                         corner_radius=2).pack(side="left", padx=(4,8), fill="y")

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True)

            title = note.get("title", "无标题")
            ctk.CTkLabel(info, text=title, font=("Microsoft YaHei UI", 11, "bold"),
                         text_color=C["txt"], anchor="w").pack(anchor="w")

            time_str = note.get("time", "")
            ctk.CTkLabel(info, text=f"{tag} · {time_str}",
                         font=("Microsoft YaHei UI", 9),
                         text_color=C["txt3"], anchor="w").pack(anchor="w")

            row.bind("<Button-1>", lambda e, i=idx: self._load_note(i))
            for child in row.winfo_children():
                child.bind("<Button-1>", lambda e, i=idx: self._load_note(i))

    def _load_note(self, idx):
        if idx >= len(self.notes):
            return
        self.current_note_idx = idx
        note = self.notes[idx]
        self.note_title.delete(0, "end")
        self.note_title.insert(0, note.get("title", ""))
        self.note_tag_var.set(note.get("tag", "学习"))
        self.note_content.delete("1.0", "end")
        self.note_content.insert("1.0", note.get("content", ""))

    def _new_note(self):
        note = {
            "title": "新笔记",
            "content": "",
            "tag": self.tag_filter.get() if self.tag_filter.get() != "全部" else "学习",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.notes.insert(0, note)
        save_json(NOTES_FILE, self.notes)
        self.current_note_idx = 0
        self._refresh_notes()
        self._load_note(0)

    def _save_note(self):
        if self.current_note_idx is None or self.current_note_idx >= len(self.notes):
            messagebox.showinfo("提示", "请先选择或新建一个笔记")
            return
        note = self.notes[self.current_note_idx]
        note["title"] = self.note_title.get().strip() or "无标题"
        note["tag"] = self.note_tag_var.get()
        note["content"] = self.note_content.get("1.0", "end").strip()
        note["time"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        save_json(NOTES_FILE, self.notes)
        self._refresh_notes()

    def _delete_note(self):
        if self.current_note_idx is None or self.current_note_idx >= len(self.notes):
            return
        if not messagebox.askyesno("确认", "删除这条笔记？"):
            return
        self.notes.pop(self.current_note_idx)
        save_json(NOTES_FILE, self.notes)
        self.current_note_idx = None
        self.note_title.delete(0, "end")
        self.note_content.delete("1.0", "end")
        self._refresh_notes()


# ─── 入口 ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = DailyPlanner()
    app.mainloop()
