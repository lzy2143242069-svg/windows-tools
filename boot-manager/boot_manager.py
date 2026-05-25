# -*- coding: utf-8 -*-
"""
开机启动项管理器 v2.0 — CustomTkinter 版
功能：扫描/禁用/启用 启动项，加速开机
作者：2016lzy
"""

import json
import subprocess
import winreg
from pathlib import Path

import customtkinter as ctk
from tkinter import messagebox

# ─── 常量 ─────────────────────────────────────────────────────────────────────

APP_TITLE = "Boot Manager"
APP_VERSION = "2.0"
DATA_FILE = Path(__file__).parent / "startup_data.json"

# ─── 主题设置 ──────────────────────────────────────────────────────────────────

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# 自定义颜色
C = {
    "bg":       "#0c0c18",
    "card":     "#181830",
    "card2":    "#1e1e3a",
    "border":   "#2a2a50",
    "primary":  "#00e5ff",
    "green":    "#22c55e",
    "red":      "#ef4444",
    "yellow":   "#eab308",
    "orange":   "#f97316",
    "txt":      "#e4e4ef",
    "txt2":     "#8888a0",
    "txt3":     "#555570",
}


# ─── 启动项扫描器 ─────────────────────────────────────────────────────────────

class StartupScanner:
    RUN_ACTIVE   = [(winreg.HKEY_CURRENT_USER,  r"Software\Microsoft\Windows\CurrentVersion\Run"),
                    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run")]
    RUN_DISABLED = [(winreg.HKEY_CURRENT_USER,  r"Software\Microsoft\Windows\CurrentVersion\Run-"),
                    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run-")]

    KNOWN = {
        "steam":          {"name": "Steam 游戏平台",   "mem": 85,  "level": "disable"},
        "baiduyundetect": {"name": "百度网盘",         "mem": 32,  "level": "disable"},
        "quarkupdater":   {"name": "夸克更新器",       "mem": 8,   "level": "disable"},
        "microsoftedgeautolaunch": {"name": "Edge 浏览器", "mem": 50, "level": "disable"},
        "synapse3":       {"name": "Razer Synapse",    "mem": 45,  "level": "delay"},
        "securityhealth": {"name": "Windows 安全中心", "mem": 15,  "level": "keep"},
        "rtkauduservice": {"name": "Realtek 音频",     "mem": 10,  "level": "keep"},
        "ace-tray":       {"name": "反作弊专家",       "mem": 20,  "level": "keep"},
        "nexus":          {"name": "Nexus 桌面美化",   "mem": 30,  "level": "disable"},
        "onedrivesetup":  {"name": "OneDrive",         "mem": 40,  "level": "disable"},
    }

    def scan(self):
        items = []
        seen = set()
        for hive, path in self.RUN_ACTIVE:
            for item in self._read_reg(hive, path, enabled=True):
                key = item["name"].lower()
                if key not in seen:
                    seen.add(key)
                    items.append(item)
        for hive, path in self.RUN_DISABLED:
            for item in self._read_reg(hive, path, enabled=False):
                key = item["name"].lower()
                if key not in seen:
                    seen.add(key)
                    items.append(item)
        return items

    def _read_reg(self, hive, path, enabled):
        items = []
        try:
            key = winreg.OpenKey(hive, path)
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)
                    info = self._lookup(name)
                    hive_str = "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM"
                    items.append({
                        "name": name, "display": info["name"],
                        "command": value, "hive": hive, "hive_str": hive_str,
                        "path": path, "enabled": enabled,
                        "mem_est": info["mem"], "level": info["level"],
                    })
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except FileNotFoundError:
            pass
        return items

    def _lookup(self, name):
        key = name.lower().replace(" ", "").replace("-", "").replace("_", "")
        for k, v in self.KNOWN.items():
            if k in key:
                return v
        return {"name": name, "mem": 15, "level": "unknown"}


# ─── 启动项管理器 ──────────────────────────────────────────────────────────────

class StartupManager:
    def __init__(self):
        self.backup_file = DATA_FILE

    def _load_backup(self):
        if self.backup_file.exists():
            with open(self.backup_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save_backup(self, data):
        with open(self.backup_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _get_run_paths(self, hive):
        if hive == winreg.HKEY_CURRENT_USER:
            return (r"Software\Microsoft\Windows\CurrentVersion\Run",
                    r"Software\Microsoft\Windows\CurrentVersion\Run-")
        else:
            return (r"Software\Microsoft\Windows\CurrentVersion\Run",
                    r"Software\Microsoft\Windows\CurrentVersion\Run-")

    def disable(self, item):
        backup = self._load_backup()
        name, hive = item["name"], item["hive"]
        active_path, disabled_path = self._get_run_paths(hive)
        try:
            key = winreg.OpenKey(hive, active_path, 0, winreg.KEY_READ)
            val, vtype = winreg.QueryValueEx(key, name)
            winreg.CloseKey(key)
            backup[name] = {"value": val, "vtype": vtype,
                            "hive": "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM"}
            self._save_backup(backup)
            src = winreg.OpenKey(hive, active_path, 0, winreg.KEY_WRITE)
            winreg.DeleteValue(src, name)
            winreg.CloseKey(src)
            dst = winreg.CreateKeyEx(hive, disabled_path, 0, winreg.KEY_WRITE)
            winreg.SetValueEx(dst, name, 0, vtype, val)
            winreg.CloseKey(dst)
            return True
        except Exception:
            return False

    def enable(self, item):
        name, hive = item["name"], item["hive"]
        active_path, disabled_path = self._get_run_paths(hive)
        try:
            src_key = winreg.OpenKey(hive, disabled_path, 0, winreg.KEY_READ)
            val, vtype = winreg.QueryValueEx(src_key, name)
            winreg.CloseKey(src_key)
            src_key = winreg.OpenKey(hive, disabled_path, 0, winreg.KEY_WRITE)
            winreg.DeleteValue(src_key, name)
            winreg.CloseKey(src_key)
            dst = winreg.CreateKeyEx(hive, active_path, 0, winreg.KEY_WRITE)
            winreg.SetValueEx(dst, name, 0, vtype, val)
            winreg.CloseKey(dst)
            return True
        except FileNotFoundError:
            backup = self._load_backup()
            if name in backup:
                try:
                    info = backup[name]
                    dst = winreg.CreateKeyEx(hive, active_path, 0, winreg.KEY_WRITE)
                    winreg.SetValueEx(dst, name, 0, info.get("vtype", winreg.REG_SZ), info["value"])
                    winreg.CloseKey(dst)
                    return True
                except Exception:
                    pass
            return False
        except Exception:
            return False


# ─── GUI ───────────────────────────────────────────────────────────────────────

class BootManagerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} v{APP_VERSION}")
        self.geometry("520x580")
        self.configure(fg_color=C["bg"])
        self.resizable(False, False)

        self.scanner = StartupScanner()
        self.manager = StartupManager()
        self.items = []
        self.rows = []

        self._build_header()
        self._build_body()
        self._scan()

    # ── Header ──

    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0, height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        left = ctk.CTkFrame(hdr, fg_color="transparent")
        left.pack(side="left", padx=16, pady=12)

        ctk.CTkLabel(left, text="BOOT", font=("Microsoft YaHei UI", 20, "bold"),
                     text_color=C["primary"]).pack(side="left")
        ctk.CTkLabel(left, text="  启动项管理", font=("Microsoft YaHei UI", 14),
                     text_color=C["txt2"]).pack(side="left", pady=(4, 0))

        right = ctk.CTkFrame(hdr, fg_color="transparent")
        right.pack(side="right", padx=16)
        self.status_lbl = ctk.CTkLabel(right, text="", font=("Microsoft YaHei UI", 11),
                                        text_color=C["txt2"])
        self.status_lbl.pack()

    # ── Body ──

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color=C["bg"])
        body.pack(fill="both", expand=True, padx=12, pady=8)

        # 状态条
        self.stat_bar = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=10, height=36)
        self.stat_bar.pack(fill="x", pady=(0, 8))
        self.stat_bar.pack_propagate(False)
        self.stat_lbl = ctk.CTkLabel(self.stat_bar, text="正在扫描...",
                                      font=("Microsoft YaHei UI", 11), text_color=C["txt2"])
        self.stat_lbl.pack(side="left", padx=12)
        self.mem_lbl = ctk.CTkLabel(self.stat_bar, text="",
                                     font=("Microsoft YaHei UI", 11), text_color=C["orange"])
        self.mem_lbl.pack(side="right", padx=12)

        # 列表
        self.list_frame = ctk.CTkScrollableFrame(body, fg_color=C["bg"],
                                                   corner_radius=0,
                                                   scrollbar_button_color=C["border"],
                                                   scrollbar_button_hover_color=C["txt3"])
        self.list_frame.pack(fill="both", expand=True, pady=(0, 8))

        # 按钮栏
        btn_bar = ctk.CTkFrame(body, fg_color="transparent")
        btn_bar.pack(fill="x", pady=(0, 8))

        ctk.CTkButton(btn_bar, text="一键优化", width=100, height=34,
                       corner_radius=8, fg_color=C["primary"], hover_color="#00b8d4",
                       font=("Microsoft YaHei UI", 11, "bold"),
                       command=self._auto_optimize).pack(side="left")

        ctk.CTkButton(btn_bar, text="全部禁用", width=90, height=34,
                       corner_radius=8, fg_color=C["card2"], hover_color=C["border"],
                       text_color=C["txt"],
                       font=("Microsoft YaHei UI", 11),
                       command=self._disable_all).pack(side="left", padx=6)

        ctk.CTkButton(btn_bar, text="全部恢复", width=90, height=34,
                       corner_radius=8, fg_color=C["card2"], hover_color=C["border"],
                       text_color=C["txt"],
                       font=("Microsoft YaHei UI", 11),
                       command=self._enable_all).pack(side="left")

        ctk.CTkButton(btn_bar, text="刷新", width=60, height=34,
                       corner_radius=8, fg_color=C["card2"], hover_color=C["border"],
                       text_color=C["txt2"],
                       font=("Microsoft YaHei UI", 11),
                       command=self._scan).pack(side="right")

        # 说明
        help_card = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=8)
        help_card.pack(fill="x")
        ctk.CTkLabel(help_card,
                      text="绿色 = 开机启动  |  灰色 = 已禁用  |  禁用不会删除程序，只是开机时不启动",
                      font=("Microsoft YaHei UI", 10), text_color=C["txt3"],
                      wraplength=480).pack(padx=12, pady=8, anchor="w")

    # ── 扫描 ──

    def _scan(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.rows.clear()

        self.items = self.scanner.scan()
        enabled = sum(1 for i in self.items if i["enabled"])
        total_mem = sum(i["mem_est"] for i in self.items if i["enabled"])

        self.stat_lbl.configure(text=f"共 {len(self.items)} 项，{enabled} 个启用")
        self.mem_lbl.configure(text=f"预计占用 {total_mem}MB 内存")

        if not self.items:
            ctk.CTkLabel(self.list_frame, text="没有找到启动项",
                          font=("Microsoft YaHei UI", 12), text_color=C["txt3"]).pack(pady=30)
            return

        for item in self.items:
            self._build_row(item)

    def _build_row(self, item):
        row = ctk.CTkFrame(self.list_frame, fg_color=C["card"], corner_radius=8, height=44)
        row.pack(fill="x", pady=2)
        row.pack_propagate(False)

        # 开关
        switch = ctk.CTkSwitch(row, text="", width=40, height=22,
                                onvalue=True, offvalue=False,
                                button_color=C["green"] if item["enabled"] else C["border"],
                                button_hover_color=C["green"],
                                progress_color=C["green"],
                                fg_color=C["border"],
                                command=lambda i=item, s=None: self._on_switch(i))
        switch.pack(side="left", padx=(12, 8), pady=10)
        if item["enabled"]:
            switch.select()
        else:
            switch.deselect()
        # 保存引用以便后续读取状态
        item["_switch"] = switch

        # 名称
        ctk.CTkLabel(row, text=item["display"], width=160, anchor="w",
                      font=("Microsoft YaHei UI", 12), text_color=C["txt"]
                      ).pack(side="left", padx=(4, 0))

        # 内存
        ctk.CTkLabel(row, text=f"{item['mem_est']}MB", width=50,
                      font=("Consolas", 10), text_color=C["txt3"]
                      ).pack(side="left")

        # 状态标签
        level_map = {
            "keep":    ("保留", C["green"]),
            "disable": ("建议禁用", C["red"]),
            "delay":   ("建议延迟", C["yellow"]),
            "unknown": ("未知", C["txt3"]),
        }
        lbl_text, lbl_color = level_map.get(item["level"], ("未知", C["txt3"]))
        tag = ctk.CTkLabel(row, text=lbl_text, width=60,
                            font=("Microsoft YaHei UI", 9, "bold"),
                            text_color=lbl_color, fg_color="transparent")
        tag.pack(side="right", padx=12)

        self.rows.append((switch, item))

    def _on_switch(self, item):
        switch = item.get("_switch")
        if not switch:
            return
        is_on = switch.get()
        if is_on and not item["enabled"]:
            self.manager.enable(item)
            item["enabled"] = True
        elif not is_on and item["enabled"]:
            self.manager.disable(item)
            item["enabled"] = False
        # 更新内存显示
        total_mem = sum(i["mem_est"] for i in self.items if i["enabled"])
        self.mem_lbl.configure(text=f"预计占用 {total_mem}MB 内存")

    def _auto_optimize(self):
        changed = []
        for item in self.items:
            if item["level"] == "disable" and item["enabled"]:
                self.manager.disable(item)
                item["enabled"] = False
                switch = item.get("_switch")
                if switch:
                    switch.deselect()
                changed.append(item["display"])
        total_mem = sum(i["mem_est"] for i in self.items if i["enabled"])
        self.mem_lbl.configure(text=f"预计占用 {total_mem}MB 内存")
        enabled = sum(1 for i in self.items if i["enabled"])
        self.stat_lbl.configure(text=f"共 {len(self.items)} 项，{enabled} 个启用")
        if changed:
            messagebox.showinfo("一键优化",
                                f"已禁用 {len(changed)} 个启动项：\n\n" +
                                "\n".join(f"  · {n}" for n in changed) +
                                "\n\n建议重启电脑生效")
        else:
            messagebox.showinfo("一键优化", "当前已是最佳状态！")

    def _disable_all(self):
        if not messagebox.askyesno("确认", "禁用所有启动项？\n系统关键项也会被禁用。"):
            return
        for item in self.items:
            if item["enabled"]:
                self.manager.disable(item)
                item["enabled"] = False
                switch = item.get("_switch")
                if switch:
                    switch.deselect()
        self.mem_lbl.configure(text="预计占用 0MB 内存")
        self.stat_lbl.configure(text=f"共 {len(self.items)} 项，0 个启用")

    def _enable_all(self):
        for item in self.items:
            if not item["enabled"]:
                self.manager.enable(item)
                item["enabled"] = True
                switch = item.get("_switch")
                if switch:
                    switch.select()
        total_mem = sum(i["mem_est"] for i in self.items if i["enabled"])
        self.mem_lbl.configure(text=f"预计占用 {total_mem}MB 内存")
        self.stat_lbl.configure(text=f"共 {len(self.items)} 项，{len(self.items)} 个启用")


# ─── 入口 ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = BootManagerApp()
    app.mainloop()
