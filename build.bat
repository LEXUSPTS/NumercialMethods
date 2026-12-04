@echo off
REM build.bat — автосгенерировано nm_release.py
setlocal
echo === 1/5 зависимости ===
pip install pyinstaller openpyxl reportlab python-docx sympy numpy
echo === 2/5 тесты ===
python nm_release.py --selftest || goto :fail
echo === 3/5 линт ===
python nm_release.py --lint
echo === 4/5 сборка exe ===
pyinstaller NumericalMethods.spec || goto :fail
echo === 5/5 манифест и dist ===
python nm_release.py --manifest
python nm_release.py --dist
echo ГОТОВО. Installer: ISCC.exe installer.iss
exit /b 0
:fail
echo ОШИБКА СБОРКИ
exit /b 1
