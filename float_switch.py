# -*- coding: utf-8 -*-
"""
悬浮开关窗口（FloatSwitch）

一个常驻置顶的小圆角按钮，左键单击切换风扇强转，按住可拖动，右键出菜单。
因为本机任务栏是「左边缘竖排 + 自动隐藏」，托盘图标会被塞进溢出区，
所以这个悬浮按钮才是真正好用的入口。
"""

import ctypes
import json
import os
import time
from ctypes import wintypes

# ---------------------------------------------------------------- GDI/额外绑定

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
shell32 = ctypes.WinDLL('shell32', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)

WM_PAINT = 0x000F
WM_ERASEBKGND = 0x0014
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_NCHITTEST = 0x0084
MK_LBUTTON = 0x0001
HTCLIENT = 1

WS_POPUP = 0x80000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

LOGPIXELSX = 88
DI_NORMAL = 0x0003

SRCCOPY = 0x00CC0020


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [('hdc', wintypes.HDC),
                ('fErase', wintypes.BOOL),
                ('rcPaint', wintypes.RECT),
                ('fRestore', wintypes.BOOL),
                ('fIncUpdate', wintypes.BOOL),
                ('rgbReserved', ctypes.c_byte * 32)]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT),
                ('style', wintypes.UINT),
                ('lpfnWndProc', WNDPROC),
                ('cbClsExtra', ctypes.c_int),
                ('cbWndExtra', ctypes.c_int),
                ('hInstance', wintypes.HINSTANCE),
                ('hIcon', wintypes.HICON),
                ('hCursor', wintypes.HANDLE),
                ('hbrBackground', wintypes.HBRUSH),
                ('lpszMenuName', wintypes.LPCWSTR),
                ('lpszClassName', wintypes.LPCWSTR),
                ('hIconSm', wintypes.HICON)]


kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.DestroyWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                   wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]


gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.CreateSolidBrush.argtypes = [wintypes.DWORD]
gdi32.CreatePen.restype = wintypes.HPEN
gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetStockObject.restype = wintypes.HGDIOBJ
gdi32.GetStockObject.argtypes = [ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
gdi32.RoundRect.restype = wintypes.BOOL
gdi32.RoundRect.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int]
gdi32.GetDeviceCaps.restype = ctypes.c_int
gdi32.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.restype = ctypes.c_int
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.BeginPaint.restype = wintypes.HDC
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.FillRect.restype = ctypes.c_int
user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                            wintypes.HBRUSH]
user32.DrawIconEx.restype = wintypes.BOOL
user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                              wintypes.HICON, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT, wintypes.HBRUSH, wintypes.UINT]
user32.SetWindowRgn.restype = ctypes.c_int
user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
user32.GetClientRect.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetCapture.restype = wintypes.HWND
user32.SetCapture.argtypes = [wintypes.HWND]
user32.ReleaseCapture.restype = wintypes.BOOL
user32.ReleaseCapture.argtypes = []
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]
user32.InvalidateRect.restype = wintypes.BOOL
user32.InvalidateRect.argtypes = [wintypes.HWND, wintypes.LPVOID,
                                  wintypes.BOOL]
user32.GetMessageW.restype = ctypes.c_int
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                               wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]

# 颜色（BBGGRR）
COL_ON_BG = 0x26201C      # 略亮的墨色
COL_OFF_BG = 0x14100E
COL_ON_BORDER = 0x9A9A9A
COL_OFF_BORDER = 0x3A3A3A


def _ref(rgb):
    # RGB -> COLORREF(BGR)
    r, g, b = (rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF
    return r | (g << 8) | (b << 16)


class FloatSwitch(object):
    """置顶悬浮按钮"""

    def __init__(self, app, size_px=None):
        self.app = app                      # FanSwitch 实例，共享状态
        self.hwnd = None
        self._proc_ref = None
        self.dragging = False
        self.drag_start = (0, 0)
        self.win_start = (0, 0)
        self.moved = 0
        self.pos_file = os.path.join(app_dir(), 'fan-switch.json')

        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, LOGPIXELSX) or 96
        user32.ReleaseDC(None, hdc)
        self.scale = dpi / 96.0

        self.size = size_px or int(round(52 * self.scale))
        self.icon_size = int(round(30 * self.scale))
        self.radius = int(round(14 * self.scale))
        self._create()

    # ---- 创建
    def _create(self):
        hinst = kernel32.GetModuleHandleW(None)
        cls = 'FanSwitchFloatWnd'
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        self._proc_ref = WNDPROC(self._wndproc)
        wc.lpfnWndProc = self._proc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_wchar_p(32512))
        user32.RegisterClassExW(ctypes.byref(wc))

        x, y = self._load_pos()
        self.hwnd = user32.CreateWindowExW(
            WS_EX_TOOLWINDOW | WS_EX_TOPMOST,
            cls, 'fan-switch', WS_POPUP,
            x, y, self.size, self.size,
            None, None, hinst, None)
        if not self.hwnd:
            raise OSError('悬浮窗创建失败: %d' % ctypes.get_last_error())

        rgn = gdi32.CreateRoundRectRgn(0, 0, self.size + 1, self.size + 1,
                                       self.radius * 2, self.radius * 2)
        user32.SetWindowRgn(self.hwnd, rgn, True)
        user32.ShowWindow(self.hwnd, 4)   # SW_SHOWNOACTIVATE
        return self.hwnd

    # ---- 位置记忆
    def _load_pos(self):
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        default = (sw - self.size - int(18 * self.scale),
                   sh - self.size - int(110 * self.scale))
        try:
            with open(self.pos_file, 'r', encoding='utf-8') as f:
                d = json.load(f)
            x, y = int(d['float_x']), int(d['float_y'])
            if -self.size < x < sw and -self.size < y < sh:
                return x, y
        except Exception:
            pass
        return default

    def _save_pos(self, x, y):
        d = {}
        try:
            if os.path.exists(self.pos_file):
                with open(self.pos_file, 'r', encoding='utf-8') as f:
                    d = json.load(f)
        except Exception:
            d = {}
        d['float_x'], d['float_y'] = int(x), int(y)
        try:
            with open(self.pos_file, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---- 绘制
    def _paint(self):
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(self.hwnd, ctypes.byref(ps))
        on = bool(self.app.state)
        bg = _ref(0x202026 if on else 0x14141A)
        bd = _ref(0x6E6E78 if on else 0x33333A)

        bg_brush = gdi32.CreateSolidBrush(bg)
        rc = wintypes.RECT(0, 0, self.size, self.size)
        user32.FillRect(hdc, ctypes.byref(rc), bg_brush)
        gdi32.DeleteObject(bg_brush)

        pen = gdi32.CreatePen(0, max(1, int(round(self.scale))), bd)
        old = gdi32.SelectObject(hdc, pen)
        null_brush = gdi32.GetStockObject(5)      # NULL_BRUSH
        oldb = gdi32.SelectObject(hdc, null_brush)
        gdi32.RoundRect(hdc, 1, 1, self.size - 1, self.size - 1,
                        self.radius * 2, self.radius * 2)
        gdi32.SelectObject(hdc, oldb)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(pen)

        hicon = self.app.hicon_on if on else self.app.hicon_off
        off = (self.size - self.icon_size) // 2
        user32.DrawIconEx(hdc, off, off, hicon, self.icon_size,
                          self.icon_size, 0, None, DI_NORMAL)
        user32.EndPaint(self.hwnd, ctypes.byref(ps))

    # ---- 消息
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_PAINT:
                self._paint()
                return 0
            if msg == WM_ERASEBKGND:
                return 1
            if msg == WM_LBUTTONDOWN:
                self.dragging = True
                self.moved = 0
                pt = lparam
                cx = ctypes.c_short(pt & 0xFFFF).value
                cy = ctypes.c_short((pt >> 16) & 0xFFFF).value
                self.drag_start = (cx, cy)
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                self.win_start = (r.left, r.top)
                user32.SetCapture(hwnd)
                return 0
            if msg == WM_MOUSEMOVE and self.dragging:
                pt = lparam
                cx = ctypes.c_short(pt & 0xFFFF).value
                cy = ctypes.c_short((pt >> 16) & 0xFFFF).value
                dx = cx - self.drag_start[0]
                dy = cy - self.drag_start[1]
                self.moved = max(self.moved, abs(dx) + abs(dy))
                if self.moved > int(4 * self.scale):
                    user32.SetWindowPos(
                        hwnd, None,
                        self.win_start[0] + dx, self.win_start[1] + dy,
                        0, 0, 0x0001 | 0x0004)   # NOSIZE|NOZORDER
                return 0
            if msg == WM_LBUTTONUP:
                if self.dragging:
                    self.dragging = False
                    user32.ReleaseCapture()
                    r = wintypes.RECT()
                    user32.GetWindowRect(hwnd, ctypes.byref(r))
                    if self.moved > int(4 * self.scale):
                        self._save_pos(r.left, r.top)
                    else:
                        self.app.do_toggle()
                return 0
            if msg == WM_RBUTTONUP:
                self.app.show_menu(hwnd)
                return 0
        except Exception:
            self.app.log_exc('悬浮窗消息异常')
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def invalidate(self):
        if self.hwnd:
            user32.InvalidateRect(self.hwnd, None, True)


def app_dir():
    return os.path.dirname(os.path.abspath(__file__))
