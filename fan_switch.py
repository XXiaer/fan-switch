# -*- coding: utf-8 -*-
"""
fan-switch —— 机械革命 Umi Pro 3 (GM5TG0Y) 风扇强转托盘开关

原理（不碰 EC 寄存器，全部走厂商自己的通道）：
  1. 把 FanBoostEnable 写进 Creator Center 的 MainOption.json
  2. 重启 GCUBridge 服务 -> 它会重新拉起 GCUService -> 重新读取配置并下发给 EC

因为配置文件在 Program Files 下，必须有管理员权限才能写，
所以本程序启动时会自动申请提权（UAC 弹一次）。

用法：
    pythonw fan_switch.py            正常启动（自动提权）
    pythonw fan_switch.py --no-elevate   不提权启动（仅调试界面用）
    pythonw fan_switch.py --toggle       命令行切换一次后退出
    pythonw fan_switch.py --status       打印当前状态
"""

import ctypes
import json
import os
import sys
import time
import threading
import traceback
from ctypes import wintypes

# ---------------------------------------------------------------- 路径与常量

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_ON = os.path.join(APP_DIR, 'icons', 'fan_on.ico')
ICON_OFF = os.path.join(APP_DIR, 'icons', 'fan_off.ico')
LOG_PATH = os.path.join(APP_DIR, 'fan-switch.log')

CFG_PATH = (r'C:\Program Files\OEM\CreatorCenter\UniwillService'
            r'\MyControlCenter\UserPofiles\MainOption.json')
CC_DIR = r'C:\Program Files\OEM\CreatorCenter\UniwillService\MyControlCenter'
PROFILE_DIR = os.path.join(CC_DIR, 'UserPofiles')
FAN_DIR = os.path.join(CC_DIR, 'UserFanTables')
BACKUP_DIR = os.path.join(APP_DIR, 'curve-backup')
CC_EXE = r'C:\Program Files\OEM\CreatorCenter\Core\CreatorCenter.exe'
TRAY_EXE = r'C:\Program Files\OEM\CreatorCenter\Core\CreatorTray.exe'
SERVICE_NAME = 'GCUBridge'

MODE_INDEX_KEY = {1: 'OfficeProfileIndex', 2: 'GamingProfileIndex',
                  3: 'TurboProfileIndex'}
MODE_DEFAULT_TABLE = {1: 'DefaultFanTable_Office.json',
                      2: 'DefaultFanTable_Gaming.json',
                      3: 'DefaultFanTable_Turbo.json'}

# ---------------------------------------------------------------- 日志


def log(msg):
    try:
        line = '[%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg)
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass


# ---------------------------------------------------------------- Win32 绑定

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
shell32 = ctypes.WinDLL('shell32', use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_DONE = WM_APP + 2

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001
NIIF_WARNING = 0x00000002

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
SM_CXSMICON = 49

MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_CHECKED = 0x00000008
MF_GRAYED = 0x00000001
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080

CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001


class GUID(ctypes.Structure):
    _fields_ = [('Data1', wintypes.DWORD),
                ('Data2', wintypes.WORD),
                ('Data3', wintypes.WORD),
                ('Data4', ctypes.c_byte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ('cbSize', wintypes.DWORD),
        ('hWnd', wintypes.HWND),
        ('uID', wintypes.UINT),
        ('uFlags', wintypes.UINT),
        ('uCallbackMessage', wintypes.UINT),
        ('hIcon', wintypes.HICON),
        ('szTip', wintypes.WCHAR * 128),
        ('dwState', wintypes.DWORD),
        ('dwStateMask', wintypes.DWORD),
        ('szInfo', wintypes.WCHAR * 256),
        ('uVersion', wintypes.UINT),
        ('szInfoTitle', wintypes.WCHAR * 64),
        ('dwInfoFlags', wintypes.DWORD),
        ('guidItem', GUID),
        ('hBalloonIcon', wintypes.HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [('style', wintypes.UINT),
                ('lpfnWndProc', WNDPROC),
                ('cbClsExtra', ctypes.c_int),
                ('cbWndExtra', ctypes.c_int),
                ('hInstance', wintypes.HINSTANCE),
                ('hIcon', wintypes.HICON),
                ('hCursor', wintypes.HANDLE),
                ('hbrBackground', wintypes.HBRUSH),
                ('lpszMenuName', wintypes.LPCWSTR),
                ('lpszClassName', wintypes.LPCWSTR)]


class POINT(ctypes.Structure):
    _fields_ = [('x', wintypes.LONG), ('y', wintypes.LONG)]


class SERVICE_STATUS(ctypes.Structure):
    _fields_ = [('dwServiceType', wintypes.DWORD),
                ('dwCurrentState', wintypes.DWORD),
                ('dwControlsAccepted', wintypes.DWORD),
                ('dwWin32ExitCode', wintypes.DWORD),
                ('dwServiceSpecificExitCode', wintypes.DWORD),
                ('dwCheckPoint', wintypes.DWORD),
                ('dwWaitHint', wintypes.DWORD)]


user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                   wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR,
                              wintypes.UINT, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadCursorW.restype = wintypes.HANDLE
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.DestroyIcon.restype = wintypes.BOOL

# 句柄类返回值必须声明 restype，否则 64 位下会被截断成 32 位
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL,
                                  wintypes.LPCWSTR]
_MUTEX = None
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.CreatePopupMenu.argtypes = []
user32.DestroyMenu.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.AppendMenuW.restype = wintypes.BOOL
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT,
                                ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  wintypes.HWND, wintypes.LPVOID]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                wintypes.WPARAM, wintypes.LPARAM]
user32.DestroyWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.PostQuitMessage.restype = None
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]

shell32.Shell_NotifyIconW.restype = wintypes.BOOL


# ---------------------------------------------------------------- 配置读写

def read_state():
    """返回当前 FanBoostEnable（1=开，0=关）。读不到返回 None"""
    try:
        with open(CFG_PATH, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
        return int(data.get('FanBoostEnable', 0))
    except Exception as e:
        log('读取配置失败: %r' % (e,))
        return None


def write_state(value):
    """把 FanBoostEnable 写进厂商配置。保留其它字段原样"""
    with open(CFG_PATH, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)
    data['FanBoostEnable'] = int(value)
    payload = json.dumps(data, ensure_ascii=False, indent=2)

    tmp = CFG_PATH + '.fan_switch.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(payload)
        os.replace(tmp, CFG_PATH)
    except PermissionError:
        # 该目录不允许新建文件时，退回直接覆盖原文件
        log('无法创建临时文件，改为直接覆盖')
        try:
            os.chmod(CFG_PATH, 0o666)
        except Exception:
            pass
        with open(CFG_PATH, 'w', encoding='utf-8') as f:
            f.write(payload)
    log('配置已写入 FanBoostEnable=%d' % value)


# ---------------------------------------------------------------- 风扇曲线

def _read_json(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def _write_json(path, data):
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path + '.fan_switch.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(payload)
        os.replace(tmp, path)
    except PermissionError:
        try:
            os.chmod(path, 0o666)
        except Exception:
            pass
        with open(path, 'w', encoding='utf-8') as f:
            f.write(payload)


def active_fan_table():
    """返回 (模式号, 档位号, 曲线表名, 表文件路径)"""
    main = _read_json(CFG_PATH)
    mode = int(main.get('OperatingMode', 2))
    key = MODE_INDEX_KEY.get(mode, 'GamingProfileIndex')
    idx = int(main.get(key, 0))
    prof_path = os.path.join(PROFILE_DIR,
                             'Mode%d_Profile%d.json' % (mode, idx + 1))
    prof = _read_json(prof_path)
    table = (prof.get('FAN') or {}).get('TableName') or ''
    if not table:
        raise OSError('配置里没有风扇表名：%s' % prof_path)
    return mode, idx + 1, table, os.path.join(FAN_DIR, table + '.json')


def backup_curve(path):
    """第一次改之前把原曲线存一份，方便回滚"""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        dst = os.path.join(BACKUP_DIR, os.path.basename(path))
        if not os.path.exists(dst):
            with open(path, 'rb') as src:
                blob = src.read()
            with open(dst, 'wb') as out:
                out.write(blob)
            log('曲线已备份 -> %s' % dst)
    except Exception as e:
        log('备份曲线失败: %r' % (e,))


def set_curve_duty(path, duty):
    """把曲线表所有点的占空比改成 duty"""
    data = _read_json(path)
    changed = 0
    for key in ('CPU', 'GPU'):
        for pt in data.get(key, []):
            if isinstance(pt, dict) and 'Duty' in pt and pt['Duty'] != duty:
                pt['Duty'] = duty
                changed += 1
    _write_json(path, data)
    return changed


def apply_max_curve(do_restart=True):
    """当前曲线拉到 100%，等于风扇永远全速"""
    mode, idx, table, path = active_fan_table()
    if not os.path.exists(path):
        raise OSError('找不到曲线表：%s' % path)
    backup_curve(path)
    n = set_curve_duty(path, 100)
    log('曲线 %s 已全部改为 100%%，改动 %d 个点' % (table, n))
    if do_restart:
        restart_service()
    return '曲线 %s 拉到 100%%（%d 个点）' % (table, n)


def restore_default_curve(do_restart=True):
    """用出厂曲线覆盖当前曲线表"""
    mode, idx, table, path = active_fan_table()
    default_name = MODE_DEFAULT_TABLE.get(mode, 'DefaultFanTable_Gaming.json')
    src = os.path.join(FAN_DIR, default_name)
    if not os.path.exists(src):
        raise OSError('找不到出厂曲线：%s' % src)
    _write_json(path, _read_json(src))
    log('已用 %s 覆盖 %s' % (default_name, table))
    if do_restart:
        restart_service()
    return '曲线 %s 已恢复出厂值' % table


def apply_full_boost(on, verbose=False):
    """一个开关同时走两条通道，只要有一条生效风扇就会变。

    on=True : FanBoostEnable=1 + 曲线拉到 100%
    on=False: FanBoostEnable=0 + 曲线恢复出厂
    只重启一次服务，两条通道一起生效。
    """
    notes = []

    def say(msg):
        notes.append(msg)
        if verbose:
            print('    ' + msg)

    write_state(1 if on else 0)
    say('FanBoostEnable=%d' % (1 if on else 0))

    try:
        say(apply_max_curve(do_restart=False) if on
            else restore_default_curve(do_restart=False))
    except Exception as e:
        say('曲线未改动（%s）' % e)
        log('曲线操作失败: %r' % (e,))

    restart_service()
    say('服务已重启')
    return notes


# ---------------------------------------------------------------- 服务控制

SC_MANAGER_CONNECT = 0x0001
SERVICE_QUERY_STATUS = 0x0004
SERVICE_START = 0x0010
SERVICE_STOP = 0x0020
SERVICE_CONTROL_STOP = 0x00000001
SERVICE_STOPPED = 0x00000001
SERVICE_START_PENDING = 0x00000002
SERVICE_STOP_PENDING = 0x00000003
SERVICE_RUNNING = 0x00000004
SC_STATUS_PROCESS_INFO = 0

advapi32.OpenSCManagerW.restype = wintypes.HANDLE
advapi32.OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR,
                                    wintypes.DWORD]
advapi32.OpenServiceW.restype = wintypes.HANDLE
advapi32.OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR,
                                  wintypes.DWORD]
advapi32.ControlService.restype = wintypes.BOOL
advapi32.ControlService.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                    ctypes.POINTER(SERVICE_STATUS)]
advapi32.StartServiceW.restype = wintypes.BOOL
advapi32.StartServiceW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                   ctypes.POINTER(wintypes.LPWSTR)]
# 这一行之前漏了 argtypes，导致 64 位句柄塞不进去、抛 OverflowError
advapi32.QueryServiceStatusEx.restype = wintypes.BOOL
advapi32.QueryServiceStatusEx.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                          wintypes.LPVOID, wintypes.DWORD,
                                          ctypes.POINTER(wintypes.DWORD)]
advapi32.CloseServiceHandle.restype = wintypes.BOOL
advapi32.CloseServiceHandle.argtypes = [wintypes.HANDLE]


def _svc_state(hsvc):
    buf = (wintypes.BYTE * 64)()
    need = wintypes.DWORD(0)
    ok = advapi32.QueryServiceStatusEx(hsvc, SC_STATUS_PROCESS_INFO,
                                       ctypes.byref(buf),
                                       ctypes.sizeof(buf),
                                       ctypes.byref(need))
    if not ok:
        return -1
    st = ctypes.cast(ctypes.byref(buf),
                     ctypes.POINTER(SERVICE_STATUS)).contents
    return st.dwCurrentState


def _open_service(access):
    scm = advapi32.OpenSCManagerW(None, None, SC_MANAGER_CONNECT)
    if not scm:
        raise OSError('OpenSCManager 失败: %d' % ctypes.get_last_error())
    hsvc = advapi32.OpenServiceW(scm, SERVICE_NAME, access)
    if not hsvc:
        err = ctypes.get_last_error()
        advapi32.CloseServiceHandle(scm)
        raise OSError('OpenService 失败: %d（多半是没提权）' % err)
    return scm, hsvc


def _wait_state(hsvc, want, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.15)
        if _svc_state(hsvc) == want:
            return True
    return False


def service_state():
    """查询服务状态码；查不到返回 -1"""
    try:
        scm, hsvc = _open_service(SERVICE_QUERY_STATUS)
    except Exception as e:
        log('查询服务状态失败: %r' % (e,))
        return -1
    try:
        return _svc_state(hsvc)
    finally:
        advapi32.CloseServiceHandle(hsvc)
        advapi32.CloseServiceHandle(scm)


def start_service(timeout=25.0):
    """只启动，不停。已经在跑就立刻返回"""
    scm, hsvc = _open_service(SERVICE_START | SERVICE_QUERY_STATUS)
    try:
        if _svc_state(hsvc) == SERVICE_RUNNING:
            log('%s 已在运行' % SERVICE_NAME)
            return True
        if not advapi32.StartServiceW(hsvc, 0, None):
            err = ctypes.get_last_error()
            if err != 1056:          # 1056 = 已经在运行
                raise OSError('StartService 失败: %d' % err)
        if _wait_state(hsvc, SERVICE_RUNNING, timeout):
            log('%s 已启动' % SERVICE_NAME)
            return True
        raise OSError('服务启动超时')
    finally:
        advapi32.CloseServiceHandle(hsvc)
        advapi32.CloseServiceHandle(scm)


def restart_service(timeout=25.0):
    """停止并启动 GCUBridge；它会重新拉起 GCUService 并重读配置。

    注意：不管中间哪一步出问题，都要走到「尝试启动」那一步。
    否则服务停在 Stopped，机器就没有风扇曲线管理了。
    """
    scm, hsvc = _open_service(
        SERVICE_STOP | SERVICE_START | SERVICE_QUERY_STATUS)
    try:
        cur = _svc_state(hsvc)
        log('服务当前状态码 = %d' % cur)

        if cur == SERVICE_RUNNING:
            st = SERVICE_STATUS()
            if advapi32.ControlService(hsvc, SERVICE_CONTROL_STOP,
                                       ctypes.byref(st)):
                log('已请求停止 %s' % SERVICE_NAME)
                if not _wait_state(hsvc, SERVICE_STOPPED, timeout):
                    log('等待停止超时，仍然尝试启动')
            else:
                log('ControlService 失败 err=%d，仍然尝试启动'
                    % ctypes.get_last_error())

        if not advapi32.StartServiceW(hsvc, 0, None):
            err = ctypes.get_last_error()
            if err != 1056:
                raise OSError('StartService 失败: %d' % err)
        if not _wait_state(hsvc, SERVICE_RUNNING, timeout):
            raise OSError('服务启动超时（当前状态 %d）' % _svc_state(hsvc))
        log('%s 已启动' % SERVICE_NAME)
        return True
    finally:
        advapi32.CloseServiceHandle(hsvc)
        advapi32.CloseServiceHandle(scm)


def ensure_service_running():
    """启动时自检：服务没跑就拉起来，修掉上次异常退出留下的坑"""
    if not is_admin():
        return
    try:
        st = service_state()
        if st == SERVICE_RUNNING:
            return
        log('启动自检：服务状态=%d，尝试拉起' % st)
        start_service()
    except Exception as e:
        log('启动自检拉起服务失败: %r' % (e,))


def creator_tray_running():
    import subprocess
    try:
        o = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq CreatorTray.exe'],
                           capture_output=True, timeout=8)
        txt = o.stdout.decode('gbk', 'ignore')
        return 'CreatorTray.exe' in txt
    except Exception:
        return False


def restart_creator_tray():
    """服务重启后，托盘小程序可能掉线，重启一次让它重连"""
    import subprocess
    try:
        time.sleep(1.0)          # 等服务把 EC 指令下发完再动托盘
        if creator_tray_running():
            subprocess.run(['taskkill', '/F', '/IM', 'CreatorTray.exe'],
                           capture_output=True, timeout=8)
            time.sleep(0.5)
        subprocess.Popen([TRAY_EXE], cwd=os.path.dirname(TRAY_EXE))
        log('已重启 CreatorTray')
    except Exception as e:
        log('重启 CreatorTray 失败: %r' % (e,))


# ---------------------------------------------------------------- 核心动作

def apply_state(value, do_restart=True):
    """写入配置并让服务生效。返回 (ok, message)"""
    write_state(value)
    if do_restart:
        try:
            restart_service()
        except Exception as e:
            # 重启链路任何一步炸了，都要保证服务最终是活的
            log('重启服务失败: %r，改为直接启动' % (e,))
            start_service()
        restart_creator_tray()
    got = read_state()
    if got != int(value):
        return False, '配置写入后复核不一致（读到 %r）' % (got,)
    if service_state() != SERVICE_RUNNING:
        return False, '配置已写入，但服务没在运行'
    return True, ('风扇强转已开启' if value else '风扇强转已关闭')


# ---------------------------------------------------------------- 托盘本体

def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate(console=False):
    """以管理员身份重启自己。console=True 时保留控制台窗口便于看进度"""
    exe = sys.executable
    if not console:
        pw = os.path.join(os.path.dirname(exe), 'pythonw.exe')
        if os.path.exists(pw):
            exe = pw
    script = os.path.abspath(__file__)
    params = '"%s" --elevated' % script
    r = shell32.ShellExecuteW(None, 'runas', exe, params, APP_DIR, 1)
    if r <= 32:
        return False
    return True


class FanSwitch(object):
    def __init__(self, use_float=True):
        self.hwnd = None
        self.hicon_on = None
        self.hicon_off = None
        self.busy = False
        self.float = None
        self.use_float = use_float
        self.state = read_state() or 0
        self._wndproc_ref = None
        self.taskbar_created = user32.RegisterWindowMessageW('TaskbarCreated')
        self._build_window()

    # ---- 窗口
    def _build_window(self):
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = 'FanSwitchTrayWnd'
        wc = WNDCLASSW()
        wc.style = CS_HREDRAW | CS_VREDRAW
        self._wndproc_ref = WNDPROC(self._wndproc)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_wchar_p(32512))
        wc.lpszClassName = cls_name
        user32.RegisterClassW(ctypes.byref(wc))

        self.hwnd = user32.CreateWindowExW(
            0, cls_name, 'fan-switch', 0, 0, 0, 0, 0,
            None, None, hinst, None)
        if not self.hwnd:
            raise OSError('创建窗口失败: %d' % ctypes.get_last_error())

        cxy = user32.GetSystemMetrics(SM_CXSMICON) or 16
        self.hicon_on = user32.LoadImageW(None, ICON_ON, IMAGE_ICON,
                                          cxy, cxy, LR_LOADFROMFILE)
        self.hicon_off = user32.LoadImageW(None, ICON_OFF, IMAGE_ICON,
                                           cxy, cxy, LR_LOADFROMFILE)
        if not self.hicon_on or not self.hicon_off:
            raise OSError('图标加载失败，检查 icons 目录')

        if self.use_float:
            try:
                sys.path.insert(0, APP_DIR)
                from float_switch import FloatSwitch
                self.float = FloatSwitch(self)
                log('悬浮按钮已创建 %s' % (self.float.hwnd,))
            except Exception:
                self.float = None
                self.log_exc('悬浮按钮创建失败，退回仅托盘模式')

    # ---- 托盘图标
    def _nid(self, flags, tip='', info='', title='', level=NIIF_INFO):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = WM_TRAY
        if flags & NIF_ICON:
            nid.hIcon = self.hicon_on if self.state else self.hicon_off
        if flags & NIF_TIP:
            nid.szTip = (tip or self._tip_text())[:127]
        if flags & NIF_INFO:
            nid.szInfo = info[:255]
            nid.szInfoTitle = (title or '风扇开关')[:63]
            nid.dwInfoFlags = level
        return nid

    def _tip_text(self):
        if self.busy:
            return '风扇强转：正在设置…'
        return '风扇强转：%s（左键点击切换）' % ('已开启' if self.state else '已关闭')

    def add_icon(self):
        nid = self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
        ok = shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        log('添加托盘图标 ok=%s' % bool(ok))
        return bool(ok)

    def refresh_icon(self, info=None, level=NIIF_INFO, title=None):
        flags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        if info:
            flags |= NIF_INFO
        nid = self._nid(flags, info=info or '', title=title or '',
                        level=level)
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def refresh_all(self, info=None, level=NIIF_INFO, title=None):
        """托盘图标 + 悬浮按钮一起刷新"""
        self.refresh_icon(info, level, title)
        if self.float is not None:
            try:
                self.float.invalidate()
            except Exception:
                pass

    def log_exc(self, label):
        log('%s:\n%s' % (label, traceback.format_exc()))

    def remove_icon(self):
        nid = self._nid(0)
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    # ---- 菜单
    def show_menu(self, owner=None):
        owner = owner or self.hwnd
        hmenu = user32.CreatePopupMenu()
        dis = MF_GRAYED if self.busy else 0
        if not is_admin():
            user32.AppendMenuW(hmenu, MF_STRING | MF_GRAYED, 100,
                               '需要管理员权限（右键 -> 以管理员身份运行）')
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        label = '关闭风扇强转' if self.state else '开启风扇强转'
        user32.AppendMenuW(hmenu, MF_STRING | dis, 1, label)
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING | dis, 2, '风扇全速（曲线拉到 100%）')
        user32.AppendMenuW(hmenu, MF_STRING | dis, 3, '恢复出厂曲线')
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, 4, '打开 CREATOR CENTER')
        user32.AppendMenuW(hmenu, MF_STRING, 5, '重新读取状态')
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, 9, '退出')

        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        # 关键：菜单前必须抢前台，否则点别处菜单不消失
        user32.SetForegroundWindow(owner)
        cmd = user32.TrackPopupMenu(
            hmenu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
            pt.x, pt.y, 0, owner, None)
        user32.PostMessageW(owner, 0x0000, 0, 0)  # WM_NULL
        user32.DestroyMenu(hmenu)

        # 菜单动作在这里统一分发，两个入口（托盘/悬浮）行为一致
        if cmd == 1:
            self.do_toggle()
        elif cmd == 2:
            self.do_action('max')
        elif cmd == 3:
            self.do_action('restore')
        elif cmd == 4:
            if os.path.exists(CC_EXE):
                os.startfile(CC_EXE)
        elif cmd == 5:
            self.do_refresh()
        elif cmd == 9:
            user32.DestroyWindow(owner)
        return cmd

    # ---- 动作
    def do_toggle(self):
        if self.busy:
            return
        if not is_admin():
            log('点击被拒：当前不是管理员')
            self.refresh_all('没有管理员权限，写不了配置文件。请右键用管理员身份运行。',
                             NIIF_WARNING)
            return
        target = 0 if self.state else 1
        self.busy = True
        self.refresh_all()
        threading.Thread(target=self._worker, args=(target,), daemon=True).start()

    def do_action(self, kind):
        """kind: 'max' 曲线拉满 / 'restore' 恢复出厂曲线"""
        if self.busy:
            return
        if not is_admin():
            self.refresh_all('没有管理员权限，操作被拒。', NIIF_WARNING)
            return
        self.busy = True
        self.refresh_all()
        threading.Thread(target=self._action_worker, args=(kind,),
                         daemon=True).start()

    def _action_worker(self, kind):
        ok, msg = False, ''
        try:
            msg = apply_max_curve() if kind == 'max' else restore_default_curve()
            ok = True
        except Exception as e:
            msg = str(e)
            log('动作 %s 失败: %r\n%s' % (kind, e, traceback.format_exc()))
        self.busy = False
        if ok:
            self.refresh_all(msg, NIIF_INFO)
        else:
            ensure_service_running()      # 别让服务停在停止态
            self.refresh_all('没成功：%s' % msg, NIIF_WARNING)
        log('动作 %s 结果 ok=%s msg=%s' % (kind, ok, msg))

    def _worker(self, target):
        ok, msg = False, ''
        try:
            ok, msg = apply_state(target)
        except Exception as e:
            msg = str(e)
            log('切换失败: %r\n%s' % (e, traceback.format_exc()))
        self.busy = False
        if ok:
            self.state = target
            self.refresh_all(msg, NIIF_INFO)
        else:
            cur = read_state()
            if cur is not None:
                self.state = cur
            ensure_service_running()      # 兜底：无论如何别把服务留在停止态
            self.refresh_all('没成功：%s' % msg, NIIF_WARNING)
        log('切换结果 ok=%s msg=%s state=%s' % (ok, msg, self.state))

    def do_refresh(self):
        s = read_state()
        if s is None:
            self.refresh_all('读不到配置文件', NIIF_WARNING)
            return
        self.state = s
        self.refresh_icon()

    # ---- 消息处理
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                low = lparam & 0xFFFF
                if low == WM_LBUTTONUP:
                    self.do_toggle()
                    return 0
                if low == WM_RBUTTONUP:
                    self.show_menu(hwnd)
                    return 0
            if msg == WM_DESTROY:
                self.remove_icon()
                user32.PostQuitMessage(0)
                return 0
            if msg and msg == self.taskbar_created:
                self.add_icon()
                return 0
        except Exception:
            log('窗口过程异常:\n%s' % traceback.format_exc())
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        self.add_icon()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        log('退出')


# ---------------------------------------------------------------- 入口

def cli_status():
    s = read_state()
    if s is None:
        print('读不到配置：%s' % CFG_PATH)
        return 2
    print('FanBoostEnable = %d（%s）' % (s, '已开启' if s else '已关闭'))
    print('管理员权限：%s' % ('是' if is_admin() else '否'))
    return 0


def cli_toggle():
    """桌面快捷方式调的就是这个：一个开关，两条通道一起走"""
    if not is_admin():
        print('需要管理员权限才能改配置并重启服务。')
        return 1
    cur = read_state()
    if cur is None:
        print('读不到配置：%s' % CFG_PATH)
        return 2
    target = 0 if cur else 1
    action = '开启' if target else '关闭'

    print('风扇全速：正在%s…' % action)
    print('  [1/3] 写配置 + 改曲线')
    try:
        notes = apply_full_boost(target, verbose=True)
    except Exception as e:
        print('  [失败] %s' % e)
        log('一键切换失败: %r\n%s' % (e, traceback.format_exc()))
        try:
            ensure_service_running()
            print('  已尝试把服务拉回运行状态')
        except Exception:
            pass
        return 3
    print('  [2/3] 服务已重启')
    st = service_state()
    now = read_state()
    print('  [3/3] 复核：FanBoostEnable=%s，服务状态码=%d（4=运行中）'
          % (now, st))
    print()
    if st == SERVICE_RUNNING and now == target:
        print('完成。风扇现在应该%s全速。' % ('进入' if target else '退出'))
        return 0
    print('配置写了但状态不对，看 fan-switch.log')
    return 4


def cli_apply():
    """不改值，只把当前配置重新灌一遍。用于修服务停掉的情况"""
    if not is_admin():
        print('需要管理员权限。')
        return 1
    cur = read_state()
    if cur is None:
        print('读不到配置')
        return 2
    print('当前配置 FanBoostEnable=%d，重新下发…' % cur)
    ok, msg = apply_state(cur)
    st = service_state()
    print(('成功：' if ok else '失败：') + msg)
    print('服务状态码 = %d（4 = 运行中）' % st)
    return 0 if ok else 3


def acquire_single_instance():
    """防止重复启动导致多个悬浮按钮叠在一起"""
    global _MUTEX
    try:
        _MUTEX = kernel32.CreateMutexW(None, False, 'Local\\FanSwitchSingleton')
        if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
            return False
    except Exception:
        return True
    return True


def cli_curve(kind):
    if not is_admin():
        print('需要管理员权限。')
        return 1
    try:
        print('当前曲线表：', active_fan_table()[2])
        msg = apply_max_curve() if kind == 'max' else restore_default_curve()
        print('成功：' + msg)
        print('服务状态码 =', service_state(), '（4 = 运行中）')
        return 0
    except Exception as e:
        print('失败：', e)
        return 3


def main():
    argv = sys.argv[1:]
    if '--status' in argv:
        return cli_status()
    if '--apply' in argv:
        return cli_apply()
    if '--max' in argv:
        return cli_curve('max')
    if '--restore-curve' in argv:
        return cli_curve('restore')

    # 只有显式 --gui 才起界面（托盘 + 悬浮按钮）。
    # 默认行为就是「切换一次然后退出」，供桌面快捷方式调用。
    if '--gui' not in argv:
        if not is_admin() and '--no-elevate' not in argv:
            log('CLI 未提权，尝试提权重启')
            print('正在申请管理员权限，请在弹窗里点「是」…')
            if elevate(console=True):
                return 0
            print('提权被拒绝，无法改配置。')
            return 1
        rc = cli_toggle()
        if '--no-pause' not in argv:
            try:
                print()
                input('按回车键关闭…')
            except Exception:
                pass
        return rc

    # ---- GUI 模式 ----
    # 必须先声明 DPI 感知，否则窗口会被系统按 96DPI 虚拟化拉伸、边缘发虚
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    if not acquire_single_instance():
        log('已有实例在运行，本次启动退出')
        if '--no-elevate' not in argv:      # 调试模式不弹窗，便于脚本化测试
            try:
                user32.MessageBoxW(None, '风扇开关已经在运行了。\n'
                                         '看屏幕右下角的小按钮。',
                                   'fan-switch', 0x40)
            except Exception:
                pass
        return 0

    elevated = '--elevated' in argv
    if not elevated and '--no-elevate' not in argv and not is_admin():
        log('未提权，尝试提权重启')
        if elevate():
            return 0
        log('提权被拒绝，降级为无权限模式')

    log('启动 GUI (admin=%s)' % is_admin())
    ensure_service_running()
    use_float = '--tray-only' not in argv
    app = FanSwitch(use_float=use_float)
    app.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
