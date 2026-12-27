import io
import os
import re

from PyInstaller.utils.hooks import collect_all











_src = io.open("gui_qt.py", encoding="utf-8").read()
_m = re.search(r'APP_VERSION\s*=\s*"v([\d.]+)"', _src)
_ver = _m.group(1) if _m else "0.0.0"
_p = [int(x) for x in (_ver.split(".") + ["0", "0", "0"])[:4]]

_VI = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=(%(a)d, %(b)d, %(c)d, %(d)d),
    prodvers=(%(a)d, %(b)d, %(c)d, %(d)d),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          u'080404b0',
          [StringStruct(u'CompanyName', u'sw-control'),
           StringStruct(u'FileDescription', u'运动世界校园 · 桌面管理工具'),
           StringStruct(u'FileVersion', u'%(ver)s'),
           StringStruct(u'InternalName', u'sw-control'),
           StringStruct(u'LegalCopyright', u'仅供学习研究，严禁倒卖'),
           StringStruct(u'OriginalFilename', u'sw-control.exe'),
           StringStruct(u'ProductName', u'sw-control'),
           StringStruct(u'ProductVersion', u'%(ver)s')])
      ]),
    VarFileInfo([VarStruct(u'Translation', [2052, 1200])])
  ]
)
""" % {"a": _p[0], "b": _p[1], "c": _p[2], "d": _p[3], "ver": _ver}
_vi_path = "_versioninfo.txt"     
try:
    io.open(_vi_path, "w", encoding="utf-8", newline="").write(_VI)
except Exception:
    _vi_path = None

datas = [('web', 'web'), ('auto_login.py', '.'), ('devices_pool.json', '.'),
         ('icon.png', '.'), ('icon.ico', '.')]
binaries = []
hiddenimports = ['isvalidpoint', 'PIL', 'numpy',

                 'cities_cn',



                 'audit',


                 'swaudit',


                 'swledger',


                 'swarea',



                 'pace_units',




                 'android_screens']




for _pkg in ('PIL', 'numpy'):
    _d, _b, _h = collect_all(_pkg)
    datas += _d; binaries += _b; hiddenimports += _h
tmp_ret = collect_all('rungen')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['gui_qt.py'],
    pathex=['generator'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],




    excludes=['pytest', '_pytest', 'iniconfig', 'pluggy'],
    noarchive=False,
    optimize=0,
)

















_PRUNE_DEEP = False
_KEEP_LOCALES = {'zh-CN.pak', 'zh-TW.pak', 'en-US.pak'}
_DEEP_PREFIXES = (
    'PySide6/Qt63D', 'PySide6/Qt6Quick3D', 'PySide6/Qt6Charts',
    'PySide6/Qt6DataVisualization', 'PySide6/Qt6Graphs',
    'PySide6/Qt6Multimedia', 'PySide6/Qt6SpatialAudio',
    'PySide6/Qt6TextToSpeech', 'PySide6/Qt6VirtualKeyboard',
    'PySide6/Qt6Sensors', 'PySide6/Qt6SerialPort',
    'PySide6/Qt6RemoteObjects', 'PySide6/Qt6Scxml',
    'PySide6/Qt6StateMachine', 'PySide6/Qt6Pdf', 'PySide6/Qt6WebView',
    'PySide6/qml/Qt3D', 'PySide6/qml/QtQuick3D', 'PySide6/qml/QtCharts',
    'PySide6/qml/QtGraphs', 'PySide6/qml/QtMultimedia', 'PySide6/qml/QtSensors',
    'PySide6/qml/QtRemoteObjects', 'PySide6/qml/QtScxml',
    'PySide6/qml/QtStateMachine', 'PySide6/qml/QtTextToSpeech',
)


def _qt_entry_keep(entry):
    dest = str(entry[0]).replace('\\', '/')
    name = dest.rsplit('/', 1)[-1]

    if dest.startswith('PySide6/resources/') and '.debug.' in name:
        return False

    if dest.startswith('PySide6/translations/qtwebengine_locales/'):
        return name in _KEEP_LOCALES

    if dest.startswith('PySide6/translations/'):
        return name.endswith('_zh_CN.qm')
    if _PRUNE_DEEP and dest.startswith(_DEEP_PREFIXES):
        return False
    return True


_before = len(a.datas) + len(a.binaries)
a.datas = [e for e in a.datas if _qt_entry_keep(e)]
a.binaries = [e for e in a.binaries if _qt_entry_keep(e)]
print('[prune] 依赖裁剪：跳过 %d 个用不到的文件'
      % (_before - len(a.datas) - len(a.binaries)))

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='sw-control',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,



    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',
    version=_vi_path,          
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,                 
    upx_exclude=[],
    name='sw-control',
)
