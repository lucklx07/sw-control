from PyInstaller.utils.hooks import collect_all

datas = [('web', 'web'), ('auto_login.py', '.'), ('devices_pool.json', '.'),
         ('icon.png', '.'), ('icon.ico', '.')]
binaries = []
hiddenimports = ['isvalidpoint', 'PIL', 'numpy', 'cities_cn',
                 'audit',           
                 'swledger',        
                 'swaudit',         

                 'pace_units',      
                 'swarea',          
                 'android_screens'] 




for _pkg in ('PIL', 'numpy'):
    _d, _b, _h = collect_all(_pkg)
    datas += _d; binaries += _b; hiddenimports += _h
tmp_ret = collect_all('rungen')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]


a = Analysis(
    ['swcli.py'],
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
pyz = PYZ(a.pure)


exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='sw-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',
)
