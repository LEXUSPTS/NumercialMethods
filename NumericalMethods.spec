# NumericalMethods.spec — PyInstaller, автосгенерировано nm_release.py
# -*- mode: python ; coding: utf-8 -*-
block_cipher = None

datas = [
    ("nm_version.json", "."),
    ("README.md", "."),
]
hiddenimports = ['nm_doc', 'nm_i_excel', 'nm_i_compare', 'nm_i_convert', 'nm_i_word', 'nm_i_pdf', 'nm_i_proj', 'nm_i_import', 'nm_i_hub', 'nm_linalg', 'nm_steps', 'nm_graph', 'nm_iface', 'nm_variants', 'nm_methods', 'nm_ui', 'nm_tester', 'nm_unify', 'nm_gauss_excel', 'nm_excel_all']

a = Analysis(
    ["numerical_methods.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter.test", "test", "unittest"],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
    name="NumericalMethods",
    debug=False, strip=False, upx=True,
    console=False, icon="assets/icon.ico",
    version=None,
)
