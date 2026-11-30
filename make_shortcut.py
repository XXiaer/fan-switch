# -*- coding: utf-8 -*-
"""在桌面创建「风扇全速」快捷方式"""
import os
import sys

import win32com.client

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
SCRIPT = os.path.join(APP_DIR, 'fan_switch.py')
ICON = os.path.join(APP_DIR, 'icons', 'fan_on.ico')

shell = win32com.client.Dispatch('WScript.Shell')
desktop = shell.SpecialFolders('Desktop')
print('桌面目录:', desktop)

name = '风扇全速.lnk'
path = os.path.join(desktop, name)
if os.path.exists(path):
    os.remove(path)
    print('已删除旧的同名快捷方式')

lnk = shell.CreateShortCut(path)
lnk.TargetPath = PY
lnk.Arguments = '"%s" --toggle' % SCRIPT
lnk.WorkingDirectory = APP_DIR
lnk.IconLocation = ICON + ',0'
lnk.Description = '一键切换风扇全速（需管理员权限，会弹 UAC）'
lnk.WindowStyle = 1          # 普通窗口，能看到进度
lnk.Save()

print('已创建:', path)
print('  目标:', lnk.TargetPath)
print('  参数:', lnk.Arguments)
print('  图标:', lnk.IconLocation)
print('  存在:', os.path.exists(path), os.path.getsize(path), 'bytes')
