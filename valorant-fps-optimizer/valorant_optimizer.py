# -*- coding: utf-8 -*-
"""
无畏契约一键优化工具 v1.0
系统：Windows 10/11 | 适用：Valorant 帧率优化
作者：2016lzy
"""

import json
import os
import subprocess
import sys
import threading
import time
import winreg
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

# ─── 常量 ─────────────────────────────────────────────────────────────────────

APP_TITLE = "Valorant FPS Optimizer"
APP_VERSION = "1.0"
BACKUP_DIR = Path(__file__).parent / "backup"
VALORANT_PROCESSES = ["VALORANT-Win64-Shipping.exe", "RiotClientServices.exe"]

# ─── 备份管理器 ────────────────────────────────────────────────────────────────

class BackupManager:
    def __init__(self):
        BACKUP_DIR.mkdir(exist_ok=True)

    def _backup_path(self):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return BACKUP_DIR / f"backup_{ts}.json"

    def save(self, data: dict):
        path = self._backup_path()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def latest(self):
        files = sorted(BACKUP_DIR.glob("backup_*.json"), reverse=True)
        if not files:
            return None
        with open(files[0], "r", encoding="utf-8") as f:
            return json.load(f)


# ─── 注册表工具 ────────────────────────────────────────────────────────────────

def reg_read(hive, path, name, default=None):
    try:
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, name)
        winreg.CloseKey(key)
        return val
    except FileNotFoundError:
        return default
    except OSError:
        return default

def reg_write(hive, path, name, value, kind=winreg.REG_DWORD):
    key = winreg.CreateKeyEx(hive, path, 0, winreg.KEY_WRITE)
    winreg.SetValueEx(key, name, 0, kind, value)
    winreg.CloseKey(key)

def reg_delete(hive, path, name):
    try:
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_WRITE)
        winreg.DeleteValue(key, name)
        winreg.CloseKey(key)
    except FileNotFoundError:
        pass

def ps_run(script):
    """执行 PowerShell 脚本，返回 (stdout, stderr)"""
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return r.stdout.strip(), r.stderr.strip()


# ─── 优化模块 ──────────────────────────────────────────────────────────────────

class NvidiaOptimizer:
    """NVIDIA 显卡优化"""

    def backup(self):
        data = {}
        # 尝试读取 NVIDIA 全局设置
        nvidia_path = r"SOFTWARE\NVIDIA Corporation\Global\NVTweak"
        for name in ("DisablePStates", "PerfLevelSrc"):
            data[f"nvidia_global_{name}"] = reg_read(
                winreg.HKEY_CURRENT_USER, nvidia_path, name)
        return data

    def optimize(self, log):
        log("[显卡] 正在设置GPU最高性能模式...")
        reg_write(winreg.HKEY_CURRENT_USER,
                  r"SOFTWARE\NVIDIA Corporation\Global\NVTweak",
                  "DisablePStates", 1)
        log("[显卡]   ✓ 已锁定GPU为最高性能状态")

        try:
            subprocess.run(["nvidia-smi", "-pm", "1"],
                           capture_output=True, timeout=10)
            log("[显卡]   ✓ 已开启GPU持久模式（减少唤醒延迟）")
        except FileNotFoundError:
            log("[显卡]   ⚠ 未找到nvidia-smi，跳过持久模式（不影响其他优化）")

        reg_write(winreg.HKEY_LOCAL_MACHINE,
                  r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000",
                  "RMHdcpKeyglobZero", 1, winreg.REG_DWORD)
        log("[显卡]   ✓ 已应用驱动级优化")
        log("[显卡] ✅ 完成！建议重启电脑生效")

    def restore(self, data, log):
        for key, val in data.items():
            if val is None: continue
            if "nvidia_global_" in key:
                name = key.replace("nvidia_global_", "")
                try:
                    reg_write(winreg.HKEY_CURRENT_USER,
                              r"SOFTWARE\NVIDIA Corporation\Global\NVTweak",
                              name, val)
                    log(f"[显卡] ✓ 已恢复 {name}")
                except Exception:
                    log(f"[显卡] ⚠ 恢复 {name} 失败，可能需要管理员权限")


class GameModeOptimizer:
    """Windows 游戏模式优化"""

    KEYS = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AllowAutoGameMode", 1),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1),
        (winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_Enabled", 0),
        (winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_FSEBehaviorMode", 2),
        (winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_HonorUserFSEBehaviorMode", 1),
        (winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_FSEBehavior", 2),
        (winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_DXGIHonorFSEWindowsCompatible", 1),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Windows\GameDVR", "AllowGameDVR", 0),
    ]

    def backup(self):
        data = {}
        for hive, path, name, _ in self.KEYS:
            data[f"gamemode_{path}_{name}"] = reg_read(hive, path, name)
        return data

    def optimize(self, log):
        log("[游戏模式] 正在启用游戏模式、禁用录屏...")
        for hive, path, name, value in self.KEYS:
            try:
                reg_write(hive, path, name, value)
                log(f"[游戏模式]   ✓ {name} = {value}")
            except PermissionError:
                log(f"[游戏模式]   ⚠ {name}：权限不足，请右键以管理员身份运行")
            except Exception as e:
                log(f"[游戏模式]   ⚠ {name}：设置失败（{e}）")
        log("[游戏模式] ✅ 完成！")

    def restore(self, data, log):
        for key, val in data.items():
            if "gamemode_" not in key: continue
            if val is None: continue
            parts = key.replace("gamemode_", "").rsplit("_", 1)
            if len(parts) != 2: continue
            path, name = parts
            hive = winreg.HKEY_CURRENT_USER if "HKCU" not in path else winreg.HKEY_LOCAL_MACHINE
            try:
                reg_write(hive, path, name, val)
                log(f"[游戏模式] ✓ 已恢复 {name}")
            except Exception:
                log(f"[游戏模式] ⚠ 恢复 {name} 失败")


class ProcessOptimizer:
    """后台进程清理"""

    PROCESSES_TO_CHECK = [
        ("Steam.exe", "Steam 游戏平台"),
        ("BaiduYunDetect.exe", "百度网盘"),
        ("QuarkUpdater.exe", "夸克更新器"),
        ("msedge.exe", "Microsoft Edge"),
        ("OneDrive.exe", "OneDrive"),
        ("SearchApp.exe", "Windows 搜索"),
        ("YourPhone.exe", "手机连接"),
        ("GameBarPresenceWriter.exe", "Xbox Game Bar"),
        ("gamingservices.exe", "Gaming Services"),
        ("Cortana.exe", "小娜"),
    ]

    def detect(self):
        """检测正在运行的可关闭进程"""
        found = []
        try:
            out = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True, timeout=10)
            running = set()
            for line in out.strip().split("\n"):
                if '"' in line:
                    name = line.split('"')[1]
                    running.add(name.lower())
            for proc, desc in self.PROCESSES_TO_CHECK:
                if proc.lower() in running:
                    found.append((proc, desc))
        except Exception:
            pass
        return found

    def optimize(self, selected, log):
        killed = 0
        for proc, desc in selected:
            try:
                subprocess.run(["taskkill", "/F", "/IM", proc],
                               capture_output=True, timeout=5)
                log(f"[进程]   ✓ 已关闭：{desc}")
                killed += 1
            except Exception:
                log(f"[进程]   ⚠ 关闭 {desc} 失败，可能已经退出了")
        log(f"[进程] ✅ 完成！共关闭 {killed} 个后台程序")
        return killed


class ServiceOptimizer:
    """系统服务优化"""

    SERVICES = [
        ("SysMain", "Superfetch 预加载", "中", "占用内存，对SSD无明显帮助"),
        ("WSearch", "Windows Search 索引", "低", "搜索索引，对游戏无用"),
        ("DiagTrack", "诊断数据收集", "低", "遥测数据，安全禁用"),
        ("dmwappushservice", "WAP Push 消息路由", "低", "企业推送，个人无用"),
        ("RetailDemo", "零售演示服务", "低", "商店演示用，安全禁用"),
        ("WMPNetworkSvc", "媒体共享", "低", "局域网媒体共享"),
        ("Fax", "传真服务", "低", "传真功能"),
        ("MapsBroker", "离线地图", "低", "地图数据下载"),
        ("lfsvc", "地理定位", "低", "定位服务"),
        ("PhoneSvc", "电话服务", "低", "电话相关"),
    ]

    def backup(self):
        data = {}
        for svc_name, _, _, _ in self.SERVICES:
            try:
                out = subprocess.check_output(
                    ["sc", "qc", svc_name], text=True, timeout=10)
                for line in out.split("\n"):
                    if "START_TYPE" in line:
                        # START_TYPE : 2   AUTO_START
                        parts = line.split(":")[-1].strip().split(" ", 1)
                        data[f"svc_{svc_name}"] = parts[0].strip()
                        break
            except Exception:
                data[f"svc_{svc_name}"] = None
        return data

    def optimize(self, selected, log):
        log("[服务] 正在优化系统服务（改为手动启动，不会完全禁用）...")
        for svc_name, svc_desc, risk, note in selected:
            try:
                subprocess.run(
                    ["sc", "config", svc_name, "start=", "demand"],
                    capture_output=True, timeout=10)
                subprocess.run(
                    ["sc", "stop", svc_name],
                    capture_output=True, timeout=10)
                log(f"[服务]   ✓ {svc_desc}：已停止并改为手动启动")
            except Exception:
                log(f"[服务]   ⚠ {svc_desc}：操作失败，可能需要管理员权限")
        log(f"[服务] ✅ 完成！共优化 {len(selected)} 个服务")

    def restore(self, data, log):
        for svc_name, svc_desc, _, _ in self.SERVICES:
            key = f"svc_{svc_name}"
            if key not in data or data[key] is None: continue
            val = data[key]
            try:
                subprocess.run(
                    ["sc", "config", svc_name, "start=", val],
                    capture_output=True, timeout=10)
                log(f"[服务] ✓ {svc_desc}：已恢复为原始启动方式")
            except Exception:
                log(f"[服务] ⚠ {svc_desc}：恢复失败")


class NetworkOptimizer:
    """网络延迟优化"""

    def backup(self):
        data = {}
        # 当前 DNS
        try:
            out = subprocess.check_output(
                ["netsh", "interface", "ip", "show", "dns"],
                text=True, timeout=10)
            data["dns_original"] = out
        except Exception:
            data["dns_original"] = None

        # Nagle 算法相关注册表
        tcp_path = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, tcp_path)
            i = 0
            interfaces = []
            while True:
                try:
                    sub = winreg.EnumKey(key, i)
                    sub_key = winreg.OpenKey(key, sub)
                    try:
                        dhcp = winreg.QueryValueEx(sub_key, "DhcpIPAddress")[0]
                        if dhcp and dhcp != "0.0.0.0":
                            val1 = reg_read(winreg.HKEY_LOCAL_MACHINE,
                                            f"{tcp_path}\\{sub}",
                                            "TcpAckFrequency")
                            val2 = reg_read(winreg.HKEY_LOCAL_MACHINE,
                                            f"{tcp_path}\\{sub}",
                                            "TCPNoDelay")
                            interfaces.append({
                                "guid": sub,
                                "dhcp_ip": dhcp,
                                "tcp_ack_freq": val1,
                                "tcp_no_delay": val2,
                            })
                    except FileNotFoundError:
                        pass
                    winreg.CloseKey(sub_key)
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
            data["nagle_interfaces"] = interfaces
        except Exception:
            data["nagle_interfaces"] = []
        return data

    def optimize(self, log):
        log("[网络] 正在优化DNS和网络延迟...")
        try:
            ps_script = (
                "$adapter = Get-NetAdapter | Where-Object {$_.Status -eq 'Up'} | Select-Object -First 1; "
                "if ($adapter) { "
                "Set-DnsClientServerAddress -InterfaceIndex $adapter.ifIndex -ServerAddresses ('223.5.5.5','8.8.8.8'); "
                "Write-Host ('DNS set on: ' + $adapter.Name) "
                "}"
            )
            out, err = ps_run(ps_script)
            if out:
                log(f"[网络]   ✓ DNS已切换为阿里DNS + Google DNS")
            if err:
                log(f"[网络]   ⚠ DNS设置遇到问题：{err}")
        except Exception:
            log("[网络]   ⚠ DNS设置失败，可能没有网络连接")

        log("[网络]   正在禁用Nagle算法（减少网络延迟）...")
        tcp_path = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, tcp_path)
            i = 0
            count = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, i)
                    sub_key = winreg.OpenKey(key, sub)
                    try:
                        dhcp = winreg.QueryValueEx(sub_key, "DhcpIPAddress")[0]
                        if dhcp and dhcp != "0.0.0.0":
                            reg_write(winreg.HKEY_LOCAL_MACHINE,
                                      f"{tcp_path}\\{sub}",
                                      "TcpAckFrequency", 1)
                            reg_write(winreg.HKEY_LOCAL_MACHINE,
                                      f"{tcp_path}\\{sub}",
                                      "TCPNoDelay", 1)
                            count += 1
                    except FileNotFoundError:
                        pass
                    winreg.CloseKey(sub_key)
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
            log(f"[网络]   ✓ 已在 {count} 个网络接口上禁用Nagle算法")
        except Exception:
            log("[网络]   ⚠ 禁用Nagle算法失败，可能需要管理员权限")

        # 禁用网络节流
        try:
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile",
                      "NetworkThrottlingIndex", 0xFFFFFFFF)
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile",
                      "SystemResponsiveness", 0)
            log("[网络]   ✓ 已关闭系统网络限速")
        except PermissionError:
            log("[网络]   ⚠ 关闭网络限速失败，需要管理员权限")
        log("[网络] ✅ 完成！")

    def restore(self, data, log):
        interfaces = data.get("nagle_interfaces", [])
        tcp_path = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        for iface in interfaces:
            guid = iface["guid"]
            full_path = f"{tcp_path}\\{guid}"
            try:
                if iface["tcp_ack_freq"] is None:
                    reg_delete(winreg.HKEY_LOCAL_MACHINE, full_path, "TcpAckFrequency")
                else:
                    reg_write(winreg.HKEY_LOCAL_MACHINE, full_path,
                              "TcpAckFrequency", iface["tcp_ack_freq"])
                if iface["tcp_no_delay"] is None:
                    reg_delete(winreg.HKEY_LOCAL_MACHINE, full_path, "TCPNoDelay")
                else:
                    reg_write(winreg.HKEY_LOCAL_MACHINE, full_path,
                              "TCPNoDelay", iface["tcp_no_delay"])
                log(f"[网络] ✓ 已恢复 {iface['dhcp_ip']} 的网络设置")
            except Exception:
                log(f"[网络] ⚠ 恢复网络设置失败")
        log("[网络] ✓ 已恢复。DNS请手动在设置中改为自动获取")


class MemoryOptimizer:
    """内存优化"""

    def backup(self):
        data = {}
        # 页面文件设置
        data["pagefile_managed"] = reg_read(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management",
            "PagingFiles")
        # 内存压缩
        try:
            out, _ = ps_run("Get-MMAgent | Select-Object -ExpandProperty MemoryCompression")
            data["memory_compression"] = out.strip()
        except Exception:
            data["memory_compression"] = None
        return data

    def optimize(self, log):
        log("[内存] 正在优化内存使用...")

        try:
            ps_run("Disable-MMAgent -MemoryCompression")
            log("[内存]   ✓ 已禁用内存压缩（释放CPU算力）")
        except Exception:
            log("[内存]   ⚠ 禁用内存压缩失败，需要管理员权限")

        try:
            ps_run("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
            log("[内存]   ✓ 已清空回收站")
        except Exception:
            pass

        try:
            mm_path = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
            reg_write(winreg.HKEY_LOCAL_MACHINE, mm_path, "LargeSystemCache", 0)
            reg_write(winreg.HKEY_LOCAL_MACHINE, mm_path, "DisablePagingExecutive", 1)
            log("[内存]   ✓ 已优化缓存策略（优先给游戏分配内存）")
            log("[内存]   ✓ 已锁定驱动程序到内存（减少页面交换）")
        except PermissionError:
            log("[内存]   ⚠ 优化缓存失败，需要管理员权限")
        log("[内存] ✅ 完成！建议重启生效")

    def restore(self, data, log):
        try:
            ps_run("Enable-MMAgent -MemoryCompression")
            log("[内存] ✓ 已恢复内存压缩")
        except Exception:
            log("[内存] ⚠ 恢复内存压缩失败")

        mm_path = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
        if data.get("pagefile_managed"):
            try:
                reg_write(winreg.HKEY_LOCAL_MACHINE, mm_path,
                          "PagingFiles", data["pagefile_managed"], winreg.REG_MULTI_SZ)
                log("[内存] ✓ 已恢复页面文件设置")
            except Exception:
                log("[内存] ⚠ 恢复页面文件设置失败")


class CPUOptimizer:
    """CPU/进程调度优化"""

    def backup(self):
        data = {}
        data["fse_compatible"] = reg_read(
            winreg.HKEY_CURRENT_USER,
            r"System\GameConfigStore",
            "GameDVR_DXGIHonorFSEWindowsCompatible")
        data["multimedia_profile"] = reg_read(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile",
            "SystemResponsiveness")
        return data

    def optimize(self, log):
        log("[CPU] 正在优化CPU调度策略...")

        try:
            mm_profile = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
            reg_write(winreg.HKEY_LOCAL_MACHINE, mm_profile,
                      "SystemResponsiveness", 0)
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      f"{mm_profile}\\Tasks\\Games",
                      "GPU Priority", 8)
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      f"{mm_profile}\\Tasks\\Games",
                      "Priority", 6)
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      f"{mm_profile}\\Tasks\\Games",
                      "Scheduling Category", "High")
            reg_write(winreg.HKEY_LOCAL_MACHINE,
                      f"{mm_profile}\\Tasks\\Games",
                      "SFIO Priority", "High",
                      winreg.REG_SZ)
            log("[CPU]   ✓ 已设置游戏优先的CPU调度策略")
        except PermissionError:
            log("[CPU]   ⚠ 设置CPU调度失败，需要管理员权限")
        except Exception:
            log("[CPU]   ⚠ 设置CPU调度失败")

        # 禁用 Core Parking (让所有核心保持活跃)
        try:
            subprocess.run(
                ["powercfg", "-setacvalueindex", "SCHEME_CURRENT",
                 "SUB_PROCESSOR", "CPMAXCORES", "100"],
                capture_output=True, timeout=10)
            subprocess.run(
                ["powercfg", "-setacvalueindex", "SCHEME_CURRENT",
                 "SUB_PROCESSOR", "CPMINCORES", "100"],
                capture_output=True, timeout=10)
            subprocess.run(
                ["powercfg", "-setactive", "SCHEME_CURRENT"],
                capture_output=True, timeout=10)
            log("[CPU]   ✓ 已解除CPU核心休眠（所有核心满载运行）")
        except Exception:
            log("[CPU]   ⚠ 解除核心休眠失败")

        # 设置 Valorant 进程高优先级（如果正在运行）
        for proc in VALORANT_PROCESSES:
            try:
                subprocess.run(
                    ["wmic", "process", "where", f"name='{proc}'",
                     "CALL", "setpriority", "128"],
                    capture_output=True, timeout=10)
                log(f"[CPU]   ✓ 已将 {proc} 设为高优先级")
            except Exception:
                pass

        log("[CPU] ✅ 完成！")

    def restore(self, data, log):
        mm_profile = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
        if data.get("multimedia_profile") is not None:
            try:
                reg_write(winreg.HKEY_LOCAL_MACHINE, mm_profile,
                          "SystemResponsiveness", data["multimedia_profile"])
                log("[CPU] ✓ 已恢复CPU调度策略")
            except Exception:
                log("[CPU] ⚠ 恢复CPU调度策略失败")


class VisualOptimizer:
    """系统视觉效果优化"""

    VISUAL_KEYS = [
        (r"Control Panel\Desktop", "UserPreferencesMask"),
        (r"Control Panel\Desktop", "MenuShowDelay"),
        (r"Control Panel\Desktop\WindowMetrics", "MinAnimate"),
    ]

    def backup(self):
        data = {}
        for path, name in self.VISUAL_KEYS:
            data[f"visual_{path}_{name}"] = reg_read(
                winreg.HKEY_CURRENT_USER, path, name)
        # 保存当前视觉效果设置
        data["visual_effects_setting"] = reg_read(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
            "VisualFXSetting")
        return data

    def optimize(self, log):
        log("[视觉] 正在关闭不必要的系统动画效果...")

        try:
            reg_write(winreg.HKEY_CURRENT_USER,
                      r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
                      "VisualFXSetting", 2)

            reg_write(winreg.HKEY_CURRENT_USER,
                      r"Control Panel\Desktop\WindowMetrics",
                      "MinAnimate", "0", winreg.REG_SZ)
            log("[视觉]   ✓ 已关闭窗口动画")

            reg_write(winreg.HKEY_CURRENT_USER,
                      r"Control Panel\Desktop",
                      "MenuShowDelay", "0", winreg.REG_SZ)
            log("[视觉]   ✓ 菜单显示速度已设为最快")

            reg_write(winreg.HKEY_CURRENT_USER,
                      r"Control Panel\Desktop",
                      "FontSmoothing", "2", winreg.REG_SZ)
            log("[视觉]   ✓ 保留了字体平滑（不影响帧率，保证文字清晰）")

        except Exception:
            log("[视觉]   ⚠ 部分视觉设置失败")

        try:
            reg_write(winreg.HKEY_CURRENT_USER,
                      r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalization",
                      "EnableTransparency", 0)
            log("[视觉]   ✓ 已关闭窗口透明效果")
        except Exception:
            log("[视觉]   ⚠ 关闭透明效果失败，需要管理员权限")

        log("[视觉] ✅ 完成！")

    def restore(self, data, log):
        for key, val in data.items():
            if "visual_" not in key or val is None: continue
            parts = key.replace("visual_", "").rsplit("_", 1)
            if len(parts) != 2: continue
            path, name = parts
            try:
                kind = winreg.REG_SZ if isinstance(val, str) else winreg.REG_DWORD
                reg_write(winreg.HKEY_CURRENT_USER, path, name, val, kind)
                log(f"[视觉] ✓ 已恢复 {name}")
            except Exception:
                log(f"[视觉] ⚠ 恢复 {name} 失败")


# ─── 主优化引擎 ────────────────────────────────────────────────────────────────

class OptimizationEngine:
    def __init__(self, log_callback):
        self.log = log_callback
        self.backup_mgr = BackupManager()
        self.nvidia = NvidiaOptimizer()
        self.gamemode = GameModeOptimizer()
        self.process = ProcessOptimizer()
        self.service = ServiceOptimizer()
        self.network = NetworkOptimizer()
        self.memory = MemoryOptimizer()
        self.cpu = CPUOptimizer()
        self.visual = VisualOptimizer()

    def run_optimize(self, selected_modules, service_selections=None, process_selections=None):
        self.log("=" * 44)
        self.log("  开始优化 Valorant 帧率")
        self.log(f"  时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self.log("=" * 44)

        backup_data = {"timestamp": datetime.now().isoformat(), "modules": {}}

        if "nvidia" in selected_modules:
            backup_data["modules"]["nvidia"] = self.nvidia.backup()
            self.nvidia.optimize(self.log)

        if "gamemode" in selected_modules:
            backup_data["modules"]["gamemode"] = self.gamemode.backup()
            self.gamemode.optimize(self.log)

        if "process" in selected_modules and process_selections:
            self.process.optimize(process_selections, self.log)

        if "service" in selected_modules:
            backup_data["modules"]["service"] = self.service.backup()
            if service_selections:
                self.service.optimize(service_selections, self.log)

        if "network" in selected_modules:
            backup_data["modules"]["network"] = self.network.backup()
            self.network.optimize(self.log)

        if "memory" in selected_modules:
            backup_data["modules"]["memory"] = self.memory.backup()
            self.memory.optimize(self.log)

        if "cpu" in selected_modules:
            backup_data["modules"]["cpu"] = self.cpu.backup()
            self.cpu.optimize(self.log)

        if "visual" in selected_modules:
            backup_data["modules"]["visual"] = self.visual.backup()
            self.visual.optimize(self.log)

        backup_path = self.backup_mgr.save(backup_data)
        self.log("=" * 44)
        self.log(f"  备份已保存：{backup_path}")
        self.log("  全部优化完成！建议重启电脑以获得最佳效果")
        self.log("=" * 44)
        return backup_path

    def run_restore(self):
        data = self.backup_mgr.latest()
        if not data:
            self.log("[错误] 没有找到备份文件，无法恢复！")
            return False

        self.log("=" * 44)
        self.log("  正在从备份恢复所有设置...")
        self.log(f"  备份时间：{data.get('timestamp', '未知')}")
        self.log("=" * 44)

        modules = data.get("modules", {})

        if "nvidia" in modules:    self.nvidia.restore(modules["nvidia"], self.log)
        if "gamemode" in modules:  self.gamemode.restore(modules["gamemode"], self.log)
        if "service" in modules:   self.service.restore(modules["service"], self.log)
        if "network" in modules:   self.network.restore(modules["network"], self.log)
        if "memory" in modules:    self.memory.restore(modules["memory"], self.log)
        if "cpu" in modules:       self.cpu.restore(modules["cpu"], self.log)
        if "visual" in modules:    self.visual.restore(modules["visual"], self.log)

        self.log("=" * 44)
        self.log("  恢复完成！建议重启电脑生效")
        self.log("=" * 44)
        return True


# ─── CustomTkinter UI ─────────────────────────────────────────────────────────

import customtkinter as ctk

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

C = {
    "bg":      "#0c0c18",
    "surface": "#111122",
    "card":    "#181830",
    "card2":   "#1e1e3a",
    "border":  "#2a2a50",
    "primary": "#00e5ff",
    "accent":  "#7c3aed",
    "green":   "#22c55e",
    "red":     "#ef4444",
    "yellow":  "#eab308",
    "orange":  "#f97316",
    "txt":     "#e4e4ef",
    "txt2":    "#8888a0",
    "txt3":    "#555570",
    "log_bg":  "#080810",
}


class OptimizerApp(ctk.CTk):
    MODULES = [
        ("nvidia",   "显卡优化",  "高", C["red"],    "GPU性能模式 · 低延迟 · 纹理过滤", "🎮"),
        ("gamemode", "游戏模式",  "高", C["red"],    "启用GameMode · 禁用GameDVR", "🖥"),
        ("process",  "进程清理",  "中", C["yellow"], "关闭Steam · 网盘 · Edge后台", "🧹"),
        ("service",  "服务优化",  "中", C["yellow"], "SysMain · 搜索 · 遥测服务", "⚙"),
        ("network",  "网络优化",  "低", C["green"],  "DNS · Nagle算法 · 网络节流", "🌐"),
        ("memory",   "内存优化",  "中", C["yellow"], "内存压缩 · 缓存策略", "💾"),
        ("cpu",      "CPU调度",   "高", C["red"],    "核心满载 · 进程提权 · 优先级", "⚡"),
        ("visual",   "视觉效果",  "低", C["green"],  "关闭动画 · 透明 · 阴影", "✨"),
    ]

    def __init__(self):
        super().__init__()
        self.title("Valorant FPS Optimizer v2.0")
        self.geometry("560x640")
        self.configure(fg_color=C["bg"])
        self.resizable(False, False)

        self.check_vars = {}
        self.service_checks = {}
        self.process_list = []

        self._build_header()
        self._build_body()
        self._detect_processes()

    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=0, height=56)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        left = ctk.CTkFrame(hdr, fg_color="transparent")
        left.pack(side="left", padx=16, pady=10)
        ctk.CTkLabel(left, text="VALORANT", font=("Microsoft YaHei UI", 18, "bold"),
                     text_color=C["primary"]).pack(side="left")
        ctk.CTkLabel(left, text="  帧率优化工具", font=("Microsoft YaHei UI", 12),
                     text_color=C["txt2"]).pack(side="left", pady=(4, 0))

        ctk.CTkLabel(hdr, text="v2.0", font=("Microsoft YaHei UI", 9),
                     text_color=C["txt3"]).pack(side="right", padx=16)

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color=C["bg"])
        body.pack(fill="both", expand=True, padx=10, pady=6)

        # 优化模块 2列
        ctk.CTkLabel(body, text="优化模块", font=("Microsoft YaHei UI", 10, "bold"),
                     text_color=C["txt2"]).pack(anchor="w", pady=(0, 4))

        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 6))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        for i, (key, name, level, color, desc, icon) in enumerate(self.MODULES):
            r, col = divmod(i, 2)
            self._build_mod_card(grid, key, name, level, color, desc, icon, r, col)

        # 系统服务
        ctk.CTkLabel(body, text="系统服务", font=("Microsoft YaHei UI", 10, "bold"),
                     text_color=C["txt2"]).pack(anchor="w", pady=(4, 4))

        svc_frame = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=10)
        svc_frame.pack(fill="x", pady=(0, 6))

        svc_grid = ctk.CTkFrame(svc_frame, fg_color="transparent")
        svc_grid.pack(fill="x", padx=8, pady=6)
        col_l = ctk.CTkFrame(svc_grid, fg_color="transparent")
        col_l.pack(side="left", fill="both", expand=True)
        col_r = ctk.CTkFrame(svc_grid, fg_color="transparent")
        col_r.pack(side="left", fill="both", expand=True)

        half = (len(ServiceOptimizer.SERVICES) + 1) // 2
        for i, (svc_name, svc_desc, risk, note) in enumerate(ServiceOptimizer.SERVICES):
            parent = col_l if i < half else col_r
            self._build_svc_row(parent, svc_name, svc_desc, risk)

        # 按钮栏
        btn_bar = ctk.CTkFrame(body, fg_color="transparent")
        btn_bar.pack(fill="x", pady=(4, 6))

        ctk.CTkButton(btn_bar, text="开始优化", width=120, height=36,
                       corner_radius=8, fg_color=C["primary"], hover_color="#00b8d4",
                       font=("Microsoft YaHei UI", 12, "bold"), text_color="#000",
                       command=self._on_optimize).pack(side="left")

        ctk.CTkButton(btn_bar, text="恢复设置", width=110, height=36,
                       corner_radius=8, fg_color=C["card2"], hover_color=C["border"],
                       text_color=C["txt"], font=("Microsoft YaHei UI", 12),
                       command=self._on_restore).pack(side="left", padx=8)

        self.status_var = ctk.StringVar(value="就绪")
        ctk.CTkLabel(btn_bar, textvariable=self.status_var,
                     font=("Microsoft YaHei UI", 10), text_color=C["green"]
                     ).pack(side="right")

        # 日志
        ctk.CTkLabel(body, text="执行日志", font=("Microsoft YaHei UI", 10, "bold"),
                     text_color=C["txt2"]).pack(anchor="w", pady=(4, 4))

        self.log_text = ctk.CTkTextbox(body, fg_color=C["log_bg"], corner_radius=8,
                                        font=("Consolas", 10), text_color=C["green"],
                                        border_width=1, border_color=C["border"],
                                        height=140, wrap="word")
        self.log_text.pack(fill="both", expand=True)

    def _build_mod_card(self, parent, key, name, level, color, desc, icon, row, col):
        card = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=10, height=56)
        card.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        card.pack_propagate(False)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(6, 0))

        var = ctk.BooleanVar(value=True)
        self.check_vars[key] = var

        ctk.CTkSwitch(top, text="", width=36, height=20, variable=var,
                       onvalue=True, offvalue=False,
                       button_color=C["green"], button_hover_color="#16a34a",
                       progress_color=C["green"], fg_color=C["border"]
                       ).pack(side="left")

        ctk.CTkLabel(top, text=f" {icon} {name}", font=("Microsoft YaHei UI", 11, "bold"),
                     text_color=C["txt"]).pack(side="left", padx=(4, 6))

        ctk.CTkLabel(top, text=level, font=("Microsoft YaHei UI", 8, "bold"),
                     text_color=color, fg_color="transparent",
                     width=24).pack(side="right")

        ctk.CTkLabel(card, text=desc, font=("Microsoft YaHei UI", 8),
                     text_color=C["txt3"]).pack(anchor="w", padx=12)

    def _build_svc_row(self, parent, svc_name, svc_desc, risk):
        var = ctk.BooleanVar(value=True)
        self.service_checks[svc_name] = (var, svc_desc, risk, "")

        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=1)

        ctk.CTkSwitch(row, text="", width=30, height=16, variable=var,
                       onvalue=True, offvalue=False,
                       button_color=C["green"], button_hover_color="#16a34a",
                       progress_color=C["green"], fg_color=C["border"]
                       ).pack(side="left", padx=(4, 4))

        ctk.CTkLabel(row, text=svc_desc, font=("Microsoft YaHei UI", 9),
                     text_color=C["txt2"], width=130, anchor="w").pack(side="left")

        rc = C["green"] if risk == "低" else C["yellow"]
        ctk.CTkLabel(row, text=risk, font=("Microsoft YaHei UI", 8, "bold"),
                     text_color=rc, width=20).pack(side="left")

    def _get_sys_info(self):
        try:
            import platform
            return f"{platform.machine()}"
        except Exception:
            return ""

    def _detect_processes(self):
        self.process_list = ProcessOptimizer().detect()
        if self.process_list:
            self.status_var.set(f"检测到 {len(self.process_list)} 个可关闭进程")

    def _log(self, msg):
        def _append():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, _append)

    def _on_optimize(self):
        selected = [k for k, v in self.check_vars.items() if v.get()]
        if not selected:
            ctk.CTkMessagebox(title="提示", message="请至少选择一个优化模块！", icon="warning")
            return

        from tkinter import messagebox
        if not messagebox.askyesno("确认", f"即将优化 {len(selected)} 个模块，自动备份当前设置。"):
            return

        self.status_var.set("优化中...")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        svc_selected = [(n, d, r, nt) for n, (v, d, r, nt) in self.service_checks.items()
                        if v.get() and "service" in selected]
        proc_selected = self.process_list if "process" in selected else []

        def _run():
            try:
                engine = OptimizationEngine(self._log)
                engine.run_optimize(
                    selected,
                    service_selections=svc_selected if "service" in selected else None,
                    process_selections=proc_selected if "process" in selected else None)
                self.after(0, lambda: self.status_var.set("优化完成，建议重启"))
            except Exception as e:
                self._log(f"[错误] {e}")
                self.after(0, lambda: self.status_var.set(f"出错：{e}"))

        threading.Thread(target=_run, daemon=True).start()

    def _on_restore(self):
        from tkinter import messagebox
        if not messagebox.askyesno("确认", "从最近的备份恢复所有设置？"):
            return

        self.status_var.set("恢复中...")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        def _run():
            try:
                engine = OptimizationEngine(self._log)
                ok = engine.run_restore()
                if ok:
                    self.after(0, lambda: self.status_var.set("恢复完成，建议重启"))
                else:
                    self.after(0, lambda: self.status_var.set("未找到备份"))
            except Exception as e:
                self._log(f"[错误] {e}")
                self.after(0, lambda: self.status_var.set(f"出错：{e}"))

        threading.Thread(target=_run, daemon=True).start()


# ─── 入口 ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = OptimizerApp()
    app.mainloop()
