# nm_qa.py — тестирование: ручная проверка ВСЕХ функций + автопрогон + отчёт
import json
import math
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from datetime import datetime

try:
    from nm_store import atomic_json, load_json
except Exception:
    def atomic_json(p, o):
        p = Path(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)

    def load_json(p, d):
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return d


# ══════════════════════ ЧЕК-ЛИСТ ВСЕХ ФУНКЦИЙ ══════════════════════
# (группа, функция, как проверить, метод для запуска или None, ожидание)
CHECKS = [
    ("Ввод", "Поле f(x)", "Введите x**2-4 и нажмите Enter", None, "График перестроился"),
    ("Ввод", "Живой ввод при наборе", "Меняйте формулу по буквам, не нажимая ВЫЧИСЛИТЬ", None, "Кривая обновляется через ~0.2 с"),
    ("Ввод", "Валидация ошибки", "Введите x** и оставьте", None, "Рамка красная, текст ошибки"),
    ("Ввод", "Научная нотация 1e-5", "Введите x*1e5-1, a=0, b=1 → ВЫЧИСЛИТЬ", None, "Корень 0.00001"),
    ("Ввод", "log10 не ломается", "Введите log10(x)-1, a=0.1, b=100", None, "Корень 10, без ошибки"),
    ("Ввод", "Неявное умножение 2x", "Введите 2x-6, a=0, b=10", None, "Корень 3"),
    ("Ввод", "Степень через ^", "Введите x^2-9, a=0, b=5", None, "Корень 3"),
    ("Ввод", "Уравнение lhs = rhs", "Введите x**2 = 16, a=0, b=6", None, "Корень 4"),
    ("Ввод", "Границы a и b", "Поменяйте a и b, нажмите Enter", None, "Диапазон пересчитан"),
    ("Ввод", "Точность σ", "Поставьте 1e-12 → ВЫЧИСЛИТЬ", None, "Больше итераций, точнее корень"),
    ("Ввод", "Клавиатура ⌨", "Нажмите кнопку ⌨ в панели", None, "Открылась экранная клавиатура"),
    ("Ввод", "В точке", "Кнопка «В точке», введите x=2", None, "Показаны f(x), f′, f″"),
    ("Ввод", "Параметры", "Кнопка «Параметры»", None, "Окно параметров открылось"),
    ("Ввод", "Пустое выражение", "Очистите поле f(x) → ВЫЧИСЛИТЬ", None, "Понятная ошибка, не падение"),

    ("Расчёт", "ВЫЧИСЛИТЬ", "x**3+3*x**2+2.5, a=-4, b=-2 → ВЫЧИСЛИТЬ", "solve", "Окно результатов, 6 вкладок"),
    ("Расчёт", "Вкладка Бисекция", "В результатах откройте «Бисекция»", None, "Таблица итераций не пустая"),
    ("Расчёт", "Вкладка Хорды", "Откройте «Хорды»", None, "Таблица итераций"),
    ("Расчёт", "Вкладка Ньютон", "Откройте «Ньютон»", None, "Таблица итераций"),
    ("Расчёт", "Вкладка Секущие", "Откройте «Секущие»", None, "Таблица итераций"),
    ("Расчёт", "Вкладка Брент", "Откройте «Брент»", None, "Таблица итераций"),
    ("Расчёт", "Вкладка МПИ", "Откройте «МПИ»", None, "Таблица итераций"),
    ("Расчёт", "График сходимости", "Вкладка «Сходимость»", None, "6 разных линий, не плоские"),
    ("Расчёт", "Все корни", "Вкладка «Все корни»", None, "Список корней на [a,b]"),
    ("Расчёт", "Интегралы", "Вкладка «Интегралы», n=1000", None, "5 значений квадратур"),
    ("Расчёт", "Бенчмарк", "Вкладка «Бенчмарк»", None, "Таблица времени по методам"),
    ("Расчёт", "Копировать таблицу", "В любой вкладке «Копировать TSV»", None, "Данные в буфере обмена"),
    ("Расчёт", "Диагностика", "Кнопка «Диагностика»", "diagnostics", "Отчёт: невязка, полюса, сходимость"),
    ("Расчёт", "Автоинтервал", "Кнопка «Интервал» (если есть)", "auto_interval", "Список интервалов со сменой знака"),
    ("Расчёт", "Полюс не корень", "1/x, a=-1, b=1 → ВЫЧИСЛИТЬ", None, "«Корень не подтверждён»"),
    ("Расчёт", "Корень 0.0 сохраняется", "x, a=-1, b=1 → ВЫЧИСЛИТЬ", None, "В истории 0.00000, не «—»"),
    ("Расчёт", "Кратный корень", "(x-2)**2, a=0, b=4", None, "Корень найден или помечен кратным"),
    ("Расчёт", "Три корня x³−3x", "x**3-3*x, a=-2, b=2", None, "Найден хотя бы один, остальные в «Все корни»"),
    ("Расчёт", "Нет корней x²+1", "x**2+1, a=-1, b=1", None, "«Корень не найден», без ложного ответа"),
    ("Расчёт", "Анимация метода", "Кнопка «Анимация»", "start_animation", "Шаги метода на графике"),
    ("Расчёт", "SymPy аналитика", "Кнопка «SymPy»", "solve_analytical", "Точные корни, производная, интеграл"),
    ("Расчёт", "Прогресс не залипает", "После расчёта посмотрите кнопку", None, "Кнопка снова активна"),

    ("График", "Зум колесом", "Покрутите колесо над графиком", None, "Масштаб меняется к курсору"),
    ("График", "Панорама ЛКМ", "Зажмите ЛКМ и потяните", None, "График смещается"),
    ("График", "Прицел при наведении", "Наведите мышь на кривую", None, "Точка + плашка с координатами"),
    ("График", "Двойной клик", "Двойной клик по графику", None, "Закреплённая точка с координатами"),
    ("График", "ПКМ меню", "Правая кнопка по графику", None, "Меню: вписать, сброс, центрировать"),
    ("График", "Сброс вида", "Кнопка «Сброс»", "reset_view", "Вид вернулся к интервалу"),
    ("График", "История видов ◀ ▶", "Нажмите ◀ затем ▶", None, "Вид переключается"),
    ("График", "Рельс: толщина", "Двигайте ползунок толщины", None, "Линия толще/тоньше сразу"),
    ("График", "Рельс: свечение", "Двигайте ползунок свечения", None, "Ореол меняется"),
    ("График", "Рельс: плотность", "Двигайте плотность выборки", None, "Гладкость кривой меняется"),
    ("График", "Рельс: заливка градиент", "Включите заливку, стиль градиент", None, "Плавная заливка без полос"),
    ("График", "Рельс: заливка плоская", "Стиль заливки → плоская", None, "Ровный тон под кривой"),
    ("График", "Рельс: сетка", "Выключите координатную сетку", None, "Сетка исчезла"),
    ("График", "Рельс: подписи осей", "Выключите подписи осей", None, "Числа на осях исчезли"),
    ("График", "Рельс: корни", "Выключите маркеры корней", None, "Зелёные маркеры исчезли"),
    ("График", "Рельс: экстремумы", "Выключите экстремумы", None, "Ромбы исчезли"),
    ("График", "Рельс: подсветка [a,b]", "Выключите подсветку интервала", None, "Фиолетовая полоса исчезла"),
    ("График", "Рельс: масштаб Y", "Смените «Весь вид» ↔ «Интервал»", None, "Диапазон Y меняется"),
    ("График", "Рельс: скорость анимации", "Двигайте ползунок шага", None, "Значение меняется"),
    ("График", "Рельс: прокрутка", "Прокрутите рельс колесом", None, "Список скроллится, свой скроллбар"),
    ("График", "Кнопка Вписать", "Рельс → ⤢ Вписать", None, "Кривая заполняет холст"),
    ("График", "Кнопки зума ±", "Рельс → − отдалить / + приблизить", None, "Масштаб меняется"),
    ("График", "Отдельное окно", "Кнопка «В окно» или Ctrl+G", "nm_toggle_window", "График в новом окне, Esc возвращает"),
    ("График", "Рельс в отдельном окне", "В окне графика двигайте ползунки", None, "Значения общие с панелью"),

    ("3D и поля", "Поверхность", "x**2+y**2-4 → «Поверхность»", "show_3d_graph", "Цветная 3D-поверхность"),
    ("3D и поля", "Вращение 3D", "В окне 3D потяните ЛКМ", None, "Поверхность вращается"),
    ("3D и поля", "Зум 3D", "Колесо в окне 3D", None, "Масштаб меняется"),
    ("3D и поля", "Контуры", "Та же формула → «Контуры»", "show_contour_plot", "Концентрические линии уровней"),
    ("3D и поля", "Векторы", "x**2+y**2 → «Векторы»", "show_vector_field", "Стрелки расходятся от центра"),
    ("3D и поля", "Выбор осей X/Y", "В окне 3D смените ось X", None, "Поверхность перестроилась"),
    ("3D и поля", "Параметры в 3D", "a*sin(x)+b*cos(y), двигайте a и b", None, "Форма меняется живо"),
    ("3D и поля", "Длинные имена в 3D", "alpha*x**2+beta*y**2", None, "Поля alpha, beta, поверхность строится"),
    ("3D и поля", "Одна переменная в 3D", "x**2-4 → «Поверхность»", None, "Понятное сообщение «нужны две переменные»"),

    ("Переменные", "Панель переменных", "Кнопка «Переменные»", "variables_panel", "Слайдеры для y, z, a, b"),
    ("Переменные", "Изменение параметра", "Двигайте слайдер параметра", None, "График перестраивается"),
    ("Переменные", "Все = 1", "В панели кнопка «⟲ Все = 1»", None, "Параметры сброшены"),
    ("Переменные", "Доп. формула с y", "«Формула» → x*y**2+1", "add_extra_equation", "Кривая добавилась, без NameError"),
    ("Переменные", "Доп. формула с alpha", "«Формула» → alpha*x+beta", None, "Поля alpha, beta в диалоге"),
    ("Переменные", "Управление формулами", "Кнопка «Управление»", "manage_extra_equations", "Список, скрыть/удалить"),
    ("Переменные", "Скрыть доп. формулу", "В управлении снимите видимость", None, "Кривая исчезла с графика"),
    ("Переменные", "Режим Несколько", "Переключите режим на «Несколько»", None, "Появились поля параметров"),

    ("Библиотека", "Сохранить формулу", "Кнопка 💾 (админ)", "save_to_library", "Формула в библиотеке"),
    ("Библиотека", "Загрузить из списка", "Выберите другую формулу в комбобоксе", None, "Поля и график обновились"),
    ("Библиотека", "Менеджер библиотеки", "Кнопка 📂", "open_library_manager", "Окно со списком, удаление"),
    ("Библиотека", "Удалить из библиотеки", "В менеджере удалите запись", None, "Запись исчезла"),
    ("Библиотека", "Импорт формул", "Кнопка «Импорт», выберите txt/json/csv", "import_formulas_from_file", "Формулы добавлены"),
    ("Библиотека", "История расчётов", "Кнопка 📜", "show_history", "Список, двойной клик повторяет"),
    ("Библиотека", "Случайная задача", "Меню Обучение → генератор", "generate_problem", "Новая задача подставлена"),
    ("Библиотека", "Примеры 3D в списке", "Раскройте список библиотеки", None, "Есть записи «3D: …»"),

    ("Защита", "Отмена Ctrl+Z", "Измените формулу, подождите 1.5 с, Ctrl+Z", "do_undo", "Вернулась прежняя формула"),
    ("Защита", "Повтор Ctrl+Y", "После отмены нажмите Ctrl+Y", "do_redo", "Правка вернулась"),
    ("Защита", "Откат одной правкой", "Наберите x**2-4 по буквам → Ctrl+Z один раз", None, "Откатилась вся правка, не буква"),
    ("Защита", "История действий", "Кнопка «История действий»", "undo_window", "Список с временем и метками"),
    ("Защита", "Точка восстановления", "В истории действий «📌 Точка»", None, "Снимок manual создан"),
    ("Защита", "Автосохранение", "Кнопка «Автосохранение»", "autosave_window", "Список снимков, интервал"),
    ("Защита", "Сохранить снимок сейчас", "В окне автосейва «Сохранить сейчас»", None, "Снимок manual в списке"),
    ("Защита", "Восстановить снимок", "Выберите снимок → «Восстановить»", None, "Состояние вернулось"),
    ("Защита", "Восстановление после сбоя", "Убейте процесс в Диспетчере, запустите снова", None, "Окно «Восстановление»"),
    ("Защита", "Чистый выход без recovery", "Закройте крестиком → запустите", None, "Восстановление НЕ предлагается"),
    ("Защита", "Вторая копия", "Не закрывая, запустите приложение ещё раз", None, "«Уже запущено», вторая закрылась"),
    ("Защита", "Атомарная запись", "Сохраните формулу, откройте папку данных", None, "Есть library.json и library.json.bak"),
    ("Защита", "Настройки сохраняются", "Смените тему → закройте → откройте", None, "Тема сохранилась"),
    ("Защита", "Сессия сохранить", "Ctrl+S", "save_session", "Файл .json создан"),
    ("Защита", "Сессия загрузить", "Ctrl+O", "load_session", "Состояние восстановлено"),
    ("Защита", "Индикатор автосейва", "Посмотрите статус-бар справа", None, "Плашка автосохранения видна"),

    ("Достижения", "Окно достижений", "Кнопка «Достижения»", "show_achievements", "Список 30 штук, категории"),
    ("Достижения", "Прокрутка достижений", "Покрутите колесо в окне достижений", None, "Список скроллится"),
    ("Достижения", "Скролл после закрытия", "Закройте достижения, крутите колесо на графике", None, "Зум работает, ошибок нет"),
    ("Достижения", "Новое достижение", "Решите первое уравнение", None, "Уведомление о достижении"),
    ("Достижения", "Статистика", "Меню Профиль → статистика", "show_stats", "Счётчики решений и времени"),
    ("Достижения", "Статистика не ×6", "Решите одно уравнение, посмотрите счётчик", None, "+1, а не +6"),

    ("Расширенные", "Окно расширенных", "Кнопка «Расширенные методы»", "show_extended", "Окно с 5 вкладками"),
    ("Расширенные", "СЛАУ Гаусс", "Вкладка СЛАУ → метод Гаусс → Решить", None, "Вектор x, невязка ~1e-16"),
    ("Расширенные", "СЛАУ Якоби", "Тот же лист, метод Якоби", None, "Решение + итерации"),
    ("Расширенные", "СЛАУ Зейдель", "Метод Зейдель", None, "Решение + итерации"),
    ("Расширенные", "СЛАУ Прогонка", "Метод Прогонка", None, "Решение трёхдиагональной"),
    ("Расширенные", "Определитель и невязка", "В СЛАУ посмотрите det и невязку", None, "Числа выведены"),
    ("Расширенные", "Интерполяция Лагранж", "Лист Интерполяция → Лагранж", None, "Кривая через все точки"),
    ("Расширенные", "Кубический сплайн", "Метод сплайн", None, "Гладкая кривая"),
    ("Расширенные", "МНК линейный", "Метод МНК линейный", None, "Прямая по точкам"),
    ("Расширенные", "МНК полином", "Метод МНК полином, степень 2", None, "Парабола по точкам"),
    ("Расширенные", "ОДУ Эйлер", "Лист ОДУ, x-y, метод Эйлер", None, "Таблица x/y и кривая"),
    ("Расширенные", "ОДУ РК4", "Метод Рунге-Кутта 4", None, "Гладкая кривая, без unpack-ошибки"),
    ("Расширенные", "Оптимизация", "Лист Оптимизация, (x-2)**2+1", None, "x_min=2, f_min=1"),
    ("Расширенные", "FFT спектр", "Лист FFT, N=256 → Спектр", None, "Пики на k=5 и k=13"),
    ("Расширенные", "FFT только степени 2", "В FFT раскройте список N", None, "Только 64/128/256/512/…"),

    ("Экспорт", "CSV", "В результатах → CSV", None, "Файл создан, открывается в Excel"),
    ("Экспорт", "JSON", "В результатах → JSON", None, "Файл создан, валидный JSON"),
    ("Экспорт", "HTML", "В результатах → HTML", None, "Открывается в браузере, таблицы видны"),
    ("Экспорт", "Markdown", "В результатах → MD", None, "Таблицы в markdown"),
    ("Экспорт", "LaTeX", "В результатах → LaTeX", None, "Файл .tex создан"),
    ("Экспорт", "PDF", "В результатах → PDF", None, "PDF открывается, кириллица не квадратами"),
    ("Экспорт", "Excel", "В результатах → Excel", None, "Листы по методам"),
    ("Экспорт", "PNG графика", "Кнопка PNG", None, "Картинка с кривой и корнями"),
    ("Экспорт", "SVG графика", "Кнопка SVG", None, "Файл .svg создан"),
    ("Экспорт", "Корень 0.0 в отчётах", "x на [-1,1] → экспорт CSV", None, "В файле 0.00000, не «—»"),

    ("Интерфейс", "Смена темы", "Кнопка «Тема» несколько раз", "toggle_theme", "Цвета меняются, текст читаем"),
    ("Интерфейс", "Тема и график", "После смены темы посмотрите график", None, "Рельс и кривая перекрашены"),
    ("Интерфейс", "Тема и доступность", "Смените тему гостем", None, "Блокировка кнопок сохранилась"),
    ("Интерфейс", "Полный экран F11", "Нажмите F11, затем Esc", "toggle_fullscreen", "Развернулось и вернулось"),
    ("Интерфейс", "F5 пересчёт", "Нажмите F5", None, "Расчёт запустился"),
    ("Интерфейс", "F1 справка", "Нажмите F1", "show_help", "Окно справки"),
    ("Интерфейс", "Справочник формул", "Обучение → справочник", "show_reference", "Список формул"),
    ("Интерфейс", "Словарь", "Обучение → словарь", "show_glossary", "Термины с определениями"),
    ("Интерфейс", "Учебник", "Обучение → учебник", "show_tutorial", "Главы с навигацией"),
    ("Интерфейс", "Панель не обрезается", "Сузьте окно до минимума", None, "Кнопки переносятся, не режутся"),
    ("Интерфейс", "Подсказка графика", "Посмотрите над графиком", None, "Подсказка не заслоняет кнопки"),
    ("Интерфейс", "Закрытие без traceback", "Закройте приложение крестиком", None, "Консоль чистая"),

    ("Доступ", "Вход при старте", "Закройте и запустите приложение", None, "Окно входа, не вылетает"),
    ("Доступ", "Первый запуск", "Удалите users.json, запустите", None, "Создание администратора"),
    ("Доступ", "Гость: расчёт", "Войдите гостем → ВЫЧИСЛИТЬ", None, "Расчёт работает"),
    ("Доступ", "Гость: библиотека закрыта", "Гостем нажмите 💾", None, "«Нет прав», кнопка серая"),
    ("Доступ", "Гость: график и 3D", "Гостем откройте Поверхность", None, "Работает"),
    ("Доступ", "Гость: откат работает", "Гостем Ctrl+Z", None, "Откат работает"),
    ("Доступ", "Гость: автосейв работает", "Гостем откройте Автосохранение", None, "Окно открывается"),
    ("Доступ", "Админ: полный доступ", "Войдите админом → 💾", None, "Сохранение работает"),
    ("Доступ", "Кнопка Гость", "Нажмите «👁 Гость»", None, "Роль сменилась сразу"),
    ("Доступ", "Кнопка Администратор", "Нажмите «🔓 Администратор»", None, "Запрос пароля"),
    ("Доступ", "Меню роли", "Кнопка роли → меню", None, "Только Гость и Администратор"),
    ("Доступ", "Просмотр кода", "Кнопка «Исходный код»", "view_source", "Файлы, нумерация, поиск; не редактируется"),
    ("Доступ", "Поиск по коду", "В просмотре кода введите слово → 🔎", None, "Совпадения подсвечены"),
    ("Доступ", "Админ-панель", "Кнопка «Администрирование» (админ)", "admin_panel", "Пользователи, аудит, безопасность"),
    ("Доступ", "Создать пользователя", "В админ-панели ➕ Добавить", None, "Пользователь создан"),
    ("Доступ", "Сменить роль", "В админ-панели 🔁 Роль", None, "Роль изменена"),
    ("Доступ", "Сбросить пароль", "В админ-панели 🔑 Пароль", None, "Пароль изменён"),
    ("Доступ", "Удалить пользователя", "В админ-панели 🗑 Удалить", None, "Пользователь удалён"),
    ("Доступ", "Последнего админа нельзя", "Попробуйте удалить единственного админа", None, "Отказ с пояснением"),
    ("Доступ", "Целостность аудита", "В админ-панели → Аудит → Проверить", None, "«Цепочка целостна»"),
    ("Доступ", "Блокировка входа", "5 раз неверный пароль", None, "«Подождите 60 с»"),
    ("Доступ", "Тестирование", "Кнопка «Тестирование» или Ctrl+T", "open_tester", "Это окно открылось"),
]

AUTO_TASKS = [
    ("x**2 - 4", 0, 3, 1e-9, 2.0),
    ("x**2 - 2", 0, 2, 1e-10, math.sqrt(2)),
    ("x**3 - x - 2", 1, 2, 1e-10, 1.5213797068045676),
    ("cos(x) - x", 0, 1.5, 1e-10, 0.7390851332151607),
    ("exp(x) - 3*x", 0, 1, 1e-10, 0.6190612867359450),
    ("log(x) + x", 0.2, 2, 1e-10, 0.5671432904097839),
    ("sin(x)", 2, 4, 1e-10, math.pi),
    ("x*1e5 - 1", 0, 1, 1e-12, 1e-5),
    ("log10(x) - 1", 0.1, 100, 1e-9, 10.0),
    ("2x - 6", 0, 10, 1e-9, 3.0),
    ("x^2 - 9", 0, 5, 1e-9, 3.0),
    ("x", -1, 1, 1e-9, 0.0),
    ("sqrt(x) - 2", 0, 9, 1e-9, 4.0),
    ("tan(x) - 1", 0, 1, 1e-10, math.pi / 4),
]
MKEYS = ["bisection", "chord", "newton", "secant", "brent", "mpi"]
MRU = {"bisection": "Бисекция", "chord": "Хорды", "newton": "Ньютон",
       "secant": "Секущие", "brent": "Брент", "mpi": "МПИ"}


def _pal(app):
    dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
    if dark:
        return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                    muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                    warn="#FBBF24", accent="#60A5FA", entry="#232739", none="#6B7280")
    return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                warn="#B45309", accent="#2563EB", entry="#FFFFFF", none="#9CA3AF")


def _mix(a, b, t):
    def rgb(h):
        h = str(h).lstrip("#")
        if len(h) != 6:
            return (150, 150, 150)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    t = max(0.0, min(1.0, t))
    ra, ga, ba = rgb(a)
    rb, gb, bb = rgb(b)
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (f(ra + (rb - ra) * t),
                             f(ga + (gb - ga) * t),
                             f(ba + (bb - ba) * t))


def _norm(res):
    if res is None:
        return None, [], None
    if isinstance(res, (tuple, list)):
        r = res[0] if res else None
        h = res[1] if len(res) > 1 and isinstance(res[1], (list, tuple)) else []
        i = res[2] if len(res) > 2 and isinstance(res[2], dict) else None
        return r, list(h), i
    return res, [], None


def _sv(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


def _engine(app):
    eng = {}
    for k, m in (("bisection", "bisection"), ("chord", "chord_method"),
                 ("newton", "newton_method"), ("secant", "secant_method")):
        fn = getattr(app, m, None)
        if callable(fn):
            eng[k] = fn
    try:
        import methods_extra as mx
        for k, n in (("brent", "brent_method"), ("mpi", "simple_iteration")):
            fn = getattr(mx, n, None)
            if callable(fn):
                eng[k] = fn
    except Exception:
        pass
    try:
        import nm_core as core
        for k in MKEYS:
            if k not in eng:
                fn = getattr(core, "m_" + k, None)
                if callable(fn):
                    eng[k] = fn
    except Exception:
        pass
    return eng


def _fmt(v):
    if v is None:
        return "—"
    try:
        v = float(v)
    except Exception:
        return str(v)
    if not math.isfinite(v):
        return "nan"
    if v == 0:
        return "0"
    if abs(v) >= 1e6 or abs(v) < 1e-4:
        return "%.3e" % v
    return ("%.10f" % v).rstrip("0").rstrip(".")


class QAWindow(tk.Toplevel):
    def __init__(self, app, data_dir, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = _pal(app)
        self.file = Path(data_dir) / "qa_checklist.json"
        saved = load_json(self.file, {})
        self.state = saved if isinstance(saved, dict) else {}
        self.auto = []
        self._busy = False
        self._cancel = False

        self.title("🧪 Тестирование — отметьте, что работает")
        self.geometry("1320x880")
        self.minsize(1040, 660)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass

        self._styles()
        self._banner()
        self._tabs()
        self._footer()
        self._fill_checks()
        self._refresh_counts()
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ─────────── стили ttk: правильные имена классов ───────────
    def _styles(self):
        P = self.P
        st = ttk.Style(self)
        try:
            st.theme_use("clam")  # clam уважает цвета; vista их игнорирует
        except Exception:
            pass
        st.configure("QA.Treeview", background=P["panel"], fieldbackground=P["panel"],
                     foreground=P["text"], rowheight=25, borderwidth=0, relief="flat",
                     font=("Segoe UI", 9))
        st.configure("QA.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", borderwidth=0, padding=6)
        st.map("QA.Treeview", background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")])
        st.map("QA.Treeview.Heading",
               background=[("active", _mix(P["head"], "#FFFFFF", .15))])
        st.configure("QA.TNotebook", background=P["bg"], borderwidth=0,
                     tabmargins=[2, 4, 2, 0])
        st.configure("QA.TNotebook.Tab", background=P["panel"], foreground=P["muted"],
                     padding=[16, 8], font=("Segoe UI", 9, "bold"), borderwidth=0)
        st.map("QA.TNotebook.Tab",
               background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")],
               expand=[("selected", [1, 1, 1, 0])])
        st.configure("QA.Horizontal.TProgressbar", troughcolor=P["panel"],
                     background=P["ok"], bordercolor=P["line"],
                     lightcolor=P["ok"], darkcolor=P["ok"], thickness=10)
        st.configure("QA.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                     foreground=P["text"], arrowcolor=P["accent"],
                     bordercolor=P["line"], lightcolor=P["entry"], darkcolor=P["entry"])
        st.map("QA.TCombobox", fieldbackground=[("readonly", P["entry"])],
               foreground=[("readonly", P["text"])])
        st.configure("QA.Vertical.TScrollbar", troughcolor=P["panel"], background=P["line"],
                     bordercolor=P["panel"], relief="flat", arrowsize=14,
                     lightcolor=P["line"], darkcolor=P["line"])
        st.map("QA.Vertical.TScrollbar", background=[("active", P["accent"])])
        st.configure("QA.Horizontal.TScrollbar", troughcolor=P["panel"], background=P["line"],
                     bordercolor=P["panel"], relief="flat", arrowsize=14,
                     lightcolor=P["line"], darkcolor=P["line"])
        st.map("QA.Horizontal.TScrollbar", background=[("active", P["accent"])])

    def _btn(self, parent, text, cmd, tone="ghost", big=False):
        P = self.P
        bg = {"main": P["accent"], "ok": P["ok"], "bad": P["bad"],
              "warn": P["warn"], "none": P["none"]}.get(tone, P["panel"])
        fg = "#FFFFFF" if tone != "ghost" else P["text"]
        b = tk.Label(parent, text=text, bg=bg, fg=fg, cursor="hand2",
                     font=("Segoe UI", 10 if big else 9, "bold"),
                     padx=14 if big else 11, pady=9 if big else 7,
                     highlightthickness=1, highlightbackground=P["line"])
        b.bind("<Enter>", lambda e: b.configure(bg=_mix(bg, P["text"], .15)))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ─────────── инструкция ───────────
    def _banner(self):
        P = self.P
        role = "Гость"
        try:
            a = getattr(self.app, "auth", None)
            if a and a.is_admin():
                role = "Администратор"
        except Exception:
            pass
        bar = tk.Frame(self, bg=P["head"])
        bar.pack(fill="x")
        tk.Label(bar, text="🧪  ТЕСТИРОВАНИЕ ФУНКЦИОНАЛЬНОСТИ", bg=P["head"],
                 fg="#FFFFFF", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=18, pady=(12, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 10), justify="left",
                 text=("Роль: %s.  Задача: пройти КАЖДУЮ строку списка, нажать «▶ Открыть», "
                       "проверить поведение и отметить «Работает» или «Не работает».\n"
                       "Отметки сохраняются автоматически. В конце — «Экспорт отчёта». "
                       "Непроверенных строк остаться не должно." % role)
                 ).pack(anchor="w", padx=18, pady=(0, 12))
        strip = tk.Frame(self, bg=P["panel"])
        strip.pack(fill="x")
        self.counts = tk.Label(strip, text="", bg=P["panel"], fg=P["text"],
                               font=("Consolas", 10, "bold"))
        self.counts.pack(side="left", padx=18, pady=8)
        self._btn(strip, "✕ Закрыть", self._close).pack(side="right", padx=10, pady=6)
        self._btn(strip, "📤 Экспорт отчёта", self.export, "main").pack(side="right", padx=4, pady=6)
        self._btn(strip, "↺ Сбросить отметки", self.reset_marks, "warn").pack(side="right", padx=4, pady=6)
        tk.Frame(self, bg=P["line"], height=1).pack(fill="x")

    def _tabs(self):
        P = self.P
        self.nb = ttk.Notebook(self, style="QA.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        self.t_man = tk.Frame(self.nb, bg=P["bg"])
        self.t_auto = tk.Frame(self.nb, bg=P["bg"])
        self.t_rep = tk.Frame(self.nb, bg=P["bg"])
        self.nb.add(self.t_man, text="📋 Ручная проверка — обязательно")
        self.nb.add(self.t_auto, text="🤖 Автопрогон математики")
        self.nb.add(self.t_rep, text="📄 Отчёт")
        self._build_manual()
        self._build_auto()
        self._build_report()

    def _footer(self):
        P = self.P
        f = tk.Frame(self, bg=P["panel"], height=36)
        f.pack(fill="x", side="bottom")
        f.pack_propagate(False)
        self.status = tk.Label(f, text="Готов", bg=P["panel"], fg=P["muted"],
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", padx=16, fill="x", expand=True)
        self.pb = ttk.Progressbar(f, style="QA.Horizontal.TProgressbar",
                                  maximum=100, length=280)
        self.pb.pack(side="right", padx=14, pady=9)

    # ─────────── ручная проверка ───────────
    def _build_manual(self):
        P = self.P
        top = tk.Frame(self.t_man, bg=P["bg"])
        top.pack(fill="x", pady=(6, 6))
        tk.Label(top, text="Фильтр:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(4, 6))
        self.flt = tk.StringVar(value="Все")
        cb = ttk.Combobox(top, textvariable=self.flt, state="readonly", width=24,
                          style="QA.TCombobox",
                          values=["Все", "Только непроверенные", "Только «Не работает»",
                                  "Только «Работает»"])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._fill_checks())
        tk.Label(top, text="Группа:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(14, 6))
        self.grp = tk.StringVar(value="Все")
        groups = ["Все"] + sorted({c[0] for c in CHECKS})
        cb2 = ttk.Combobox(top, textvariable=self.grp, state="readonly", width=18,
                           style="QA.TCombobox", values=groups)
        cb2.pack(side="left")
        cb2.bind("<<ComboboxSelected>>", lambda e: self._fill_checks())
        self._btn(top, "⏭ Следующая непроверенная", self.next_unchecked, "main").pack(side="right", padx=4)

        body = tk.Frame(self.t_man, bg=P["bg"])
        body.pack(fill="both", expand=True)

        wrap = tk.Frame(body, bg=P["line"])
        inner = tk.Frame(wrap, bg=P["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        cols = ("n", "grp", "name", "st", "note")
        self.tv = ttk.Treeview(inner, columns=cols, show="headings", style="QA.Treeview")
        for c, h, w, anc in (("n", "№", 44, "e"), ("grp", "Группа", 100, "w"),
                             ("name", "Функция", 210, "w"), ("st", "Статус", 110, "center"),
                             ("note", "Комментарий", 190, "w")):
            self.tv.heading(c, text=h)
            self.tv.column(c, width=w, anchor=anc)
        vs = ttk.Scrollbar(inner, orient="vertical", style="QA.Vertical.TScrollbar", command=self.tv.yview)
        hs = ttk.Scrollbar(inner, orient="horizontal", style="QA.Horizontal.TScrollbar", command=self.tv.xview)
        self.tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("ok", foreground=P["ok"])
        self.tv.tag_configure("bad", foreground=P["bad"], font=("Segoe UI", 9, "bold"))
        self.tv.tag_configure("none", foreground=P["none"])
        self.tv.tag_configure("odd", background=_mix(P["panel"], P["bg"], .55))
        self.tv.bind("<<TreeviewSelect>>", self._load_item)
        self.tv.bind("<Double-1>", lambda e: self.open_func())

        ed = tk.Frame(body, bg=P["panel"], width=352,
                      highlightthickness=1, highlightbackground=P["line"])
        ed.pack(side="right", fill="y")
        ed.pack_propagate(False)
        wrap.pack(side="left", fill="both", expand=True, padx=(0, 8))
        tk.Label(ed, text="КАК ПРОВЕРИТЬ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        self.d_name = tk.Label(ed, text="— выберите строку —", bg=P["panel"], fg=P["text"],
                               font=("Segoe UI", 11, "bold"), wraplength=312, justify="left")
        self.d_name.pack(anchor="w", padx=14)
        self.d_steps = tk.Label(ed, text="", bg=P["panel"], fg=P["text"],
                                font=("Segoe UI", 9), wraplength=312, justify="left")
        self.d_steps.pack(anchor="w", padx=14, pady=(8, 4))
        tk.Label(ed, text="ОЖИДАЕТСЯ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=14, pady=(8, 2))
        self.d_exp = tk.Label(ed, text="", bg=P["panel"], fg=P["muted"],
                              font=("Segoe UI", 9), wraplength=312, justify="left")
        self.d_exp.pack(anchor="w", padx=14)
        self._btn(ed, "▶ Открыть функцию", self.open_func, "main", True).pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(ed, text="РЕЗУЛЬТАТ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(4, 4))
        row = tk.Frame(ed, bg=P["panel"])
        row.pack(fill="x", padx=14)
        self._btn(row, "✅ Работает", lambda: self.mark("ok"), "ok", True).pack(fill="x", pady=3)
        self._btn(row, "❌ Не работает", lambda: self.mark("bad"), "bad", True).pack(fill="x", pady=3)
        self._btn(row, "⚪ Не проверено", lambda: self.mark("none"), "none").pack(fill="x", pady=3)
        tk.Label(ed, text="КОММЕНТАРИЙ (что именно не так)", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=14, pady=(10, 3))
        self.note = tk.Text(ed, height=5, bg=P["entry"], fg=P["text"],
                            font=("Consolas", 9), relief="flat", wrap="word",
                            insertbackground=P["accent"],
                            highlightthickness=1, highlightbackground=P["line"])
        self.note.pack(fill="x", padx=14)
        self._btn(ed, "💾 Сохранить комментарий", self.save_note).pack(fill="x", padx=14, pady=(6, 12))

    def _key(self, i):
        return "%s|%s" % (CHECKS[i][0], CHECKS[i][1])

    def _visible(self):
        f, g = self.flt.get(), self.grp.get()
        out = []
        for i, c in enumerate(CHECKS):
            st = self.state.get(self._key(i), {}).get("st", "none")
            if g != "Все" and c[0] != g:
                continue
            if f == "Только непроверенные" and st != "none":
                continue
            if f == "Только «Не работает»" and st != "bad":
                continue
            if f == "Только «Работает»" and st != "ok":
                continue
            out.append(i)
        return out

    def _fill_checks(self, keep=None):
        self.tv.delete(*self.tv.get_children())
        lbl = {"ok": "✅ Работает", "bad": "❌ Не работает", "none": "⚪ Не проверено"}
        for k, i in enumerate(self._visible()):
            c = CHECKS[i]
            rec = self.state.get(self._key(i), {})
            st = rec.get("st", "none")
            self.tv.insert("", "end", iid=str(i),
                           values=(i + 1, c[0], c[1], lbl.get(st, lbl["none"]),
                                   rec.get("note", "")[:60]),
                           tags=(st, "odd" if k % 2 else ""))
        if keep is not None and self.tv.exists(str(keep)):
            self.tv.selection_set(str(keep))
            self.tv.see(str(keep))

    def _load_item(self, _=None):
        s = self.tv.selection()
        if not s:
            return
        i = int(s[0])
        c = CHECKS[i]
        self.d_name.config(text="%d. %s" % (i + 1, c[1]))
        self.d_steps.config(text=c[2])
        self.d_exp.config(text=c[4])
        self.note.delete("1.0", "end")
        self.note.insert("1.0", self.state.get(self._key(i), {}).get("note", ""))

    def _cur(self):
        s = self.tv.selection()
        try:
            return int(s[0]) if s else None
        except Exception:
            return None

    def mark(self, st):
        i = self._cur()
        if i is None:
            messagebox.showinfo("Выбор", "Выберите строку в списке", parent=self)
            return
        rec = self.state.setdefault(self._key(i), {})
        rec["st"] = st
        rec["ts"] = datetime.now().isoformat(timespec="seconds")
        rec["note"] = self.note.get("1.0", "end").strip()
        self._save()
        self._fill_checks(keep=i)
        self._refresh_counts()
        self.status.config(text="Отмечено: %s — %s" % (CHECKS[i][1], st))
        if st != "none":
            self.next_unchecked(auto=True)

    def save_note(self):
        i = self._cur()
        if i is None:
            return
        rec = self.state.setdefault(self._key(i), {})
        rec["note"] = self.note.get("1.0", "end").strip()
        self._save()
        self._fill_checks(keep=i)
        self.status.config(text="Комментарий сохранён")

    def next_unchecked(self, auto=False):
        vis = self._visible()
        cur = self._cur()
        pool = vis if vis else list(range(len(CHECKS)))
        if not pool:
            return
        start = (pool.index(cur) + 1) if (cur in pool) else 0
        for k in range(len(pool)):
            i = pool[(start + k) % len(pool)]
            if self.state.get(self._key(i), {}).get("st", "none") == "none":
                self.tv.selection_set(str(i))
                self.tv.see(str(i))
                self._load_item()
                return
        if not auto:
            messagebox.showinfo("Готово", "Непроверенных строк не осталось.", parent=self)

    def open_func(self):
        i = self._cur()
        if i is None:
            return
        m = CHECKS[i][3]
        if not m:
            messagebox.showinfo("Вручную",
                                "Эту проверку нельзя открыть кнопкой.\n\n%s" % CHECKS[i][2],
                                parent=self)
            return
        fn = getattr(self.app, m, None)
        if not callable(fn):
            messagebox.showwarning("Нет функции",
                                   "Метод «%s» не установлен.\nОтметьте «Не работает»." % m,
                                   parent=self)
            return
        try:
            fn()
            self.status.config(text="Запущено: %s" % m)
        except Exception as ex:
            messagebox.showerror("Ошибка запуска", "%s\n\n%s" % (m, ex), parent=self)
            self.note.delete("1.0", "end")
            self.note.insert("1.0", "Исключение: %s" % ex)

    def reset_marks(self):
        if messagebox.askyesno("Сброс", "Сбросить все отметки и комментарии?", parent=self):
            self.state = {}
            self._save()
            self._fill_checks()
            self._refresh_counts()

    def _save(self):
        try:
            atomic_json(self.file, self.state)
        except Exception as ex:
            self.status.config(text="⚠ не сохранено: %s" % ex)

    def _refresh_counts(self):
        ok = bad = none = 0
        for i in range(len(CHECKS)):
            st = self.state.get(self._key(i), {}).get("st", "none")
            if st == "ok":
                ok += 1
            elif st == "bad":
                bad += 1
            else:
                none += 1
        total = len(CHECKS)
        done = ok + bad
        self.counts.config(
            text="Проверено %d из %d   ·   ✅ работает %d   ·   ❌ не работает %d   ·   ⚪ осталось %d"
                 % (done, total, ok, bad, none))
        try:
            self.pb["value"] = done * 100.0 / max(1, total)
        except Exception:
            pass
        self._write_report()

    # ─────────── автопрогон ───────────
    def _build_auto(self):
        P = self.P
        top = tk.Frame(self.t_auto, bg=P["bg"])
        top.pack(fill="x", pady=(6, 6))
        self._btn(top, "▶ Прогнать 14 задач × 6 методов", self.run_auto, "ok").pack(side="left", padx=4)
        self._btn(top, "⏹ Стоп", self._stop, "bad").pack(side="left", padx=4)
        self.auto_sum = tk.Label(top, text="", bg=P["bg"], fg=P["muted"], font=("Consolas", 9))
        self.auto_sum.pack(side="left", padx=14)
        wrap = tk.Frame(self.t_auto, bg=P["line"])
        wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=P["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        cols = ("task", "m", "root", "exp", "res", "it", "ms", "ok", "why")
        self.tva = ttk.Treeview(inner, columns=cols, show="headings", style="QA.Treeview")
        for c, h, w in zip(cols, ("Задача", "Метод", "Корень", "Ожидался", "|f(root)|",
                                  "Итер.", "мс", "Итог", "Причина"),
                           (230, 90, 150, 150, 110, 60, 70, 70, 250)):
            self.tva.heading(c, text=h)
            self.tva.column(c, width=w, anchor="w" if c in ("task", "why") else "e")
        vs = ttk.Scrollbar(inner, orient="vertical", command=self.tva.yview)
        hs = ttk.Scrollbar(inner, orient="horizontal", command=self.tva.xview)
        self.tva.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.tva.pack(fill="both", expand=True)
        self.tva.tag_configure("ok", foreground=P["ok"])
        self.tva.tag_configure("bad", foreground=P["bad"], font=("Segoe UI", 9, "bold"))

    def _stop(self):
        self._cancel = True
        self.status.config(text="Остановлено пользователем")

    def run_auto(self):
        if self._busy:
            return
        self._busy = True
        self._cancel = False
        self.auto = []
        self.tva.delete(*self.tva.get_children())
        eng = _engine(self.app)
        if not eng:
            self._busy = False
            messagebox.showerror("Нет методов", "Не найден ни один численный метод.", parent=self)
            return
        total = max(1, len(AUTO_TASKS) * len(eng))
        done = [0]
        self.pb["value"] = 0
        self.status.config(text="Автопрогон…")

        def work():
            for src, a, b, sig, want in AUTO_TASKS:
                if self._cancel:
                    break
                try:
                    fp, vs = self.app.parse_equation(src)
                    mv = dict(getattr(self.app, "multi_vars", {}) or {})
                    for v in vs:
                        if v != "x":
                            mv.setdefault(v, 1.0)

                    def f(x, fp=fp, mv=mv):
                        e = dict(mv)
                        e["x"] = x
                        return fp(e)
                except Exception as ex:
                    for k in eng:
                        self._push_auto(src, k, None, want, None, 0, 0.0, False,
                                        "парсер: %s" % str(ex)[:70])
                        done[0] += 1
                    continue
                for k, fn in eng.items():
                    if self._cancel:
                        break
                    t0 = time.perf_counter()
                    try:
                        r, h, info = _norm(fn(f, a, b, sig))
                        err = None
                    except Exception as ex:
                        r, h, info, err = None, [], None, str(ex)[:70]
                    ms = (time.perf_counter() - t0) * 1000
                    res = _sv(f, r) if r is not None else math.nan
                    if err:
                        ok, why = False, "исключение: " + err
                    elif r is None:
                        ok, why = False, (info or {}).get("reason", "корень не найден")
                    else:
                        d = abs(r - want)
                        ok = d <= max(sig * 100, 1e-6)
                        why = "|Δ| = %s" % _fmt(d)
                    self._push_auto(src, k, r, want, res, len(h), ms, ok, why)
                    done[0] += 1
                    try:
                        self.app.root.after(0, lambda v=done[0] * 100.0 / total:
                                            self.pb.configure(value=v))
                    except Exception:
                        pass
            try:
                self.app.root.after(0, self._auto_done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _push_auto(self, task, k, r, want, res, it, ms, ok, why):
        rec = dict(task=task, m=MRU.get(k, k), root=_fmt(r), exp=_fmt(want),
                   res=_fmt(abs(res) if res is not None and math.isfinite(res) else None),
                   it=it, ms="%.1f" % ms, ok=bool(ok), why=why)
        self.auto.append(rec)

        def add():
            try:
                if self.tva.winfo_exists():
                    self.tva.insert("", "end",
                                    values=(rec["task"], rec["m"], rec["root"], rec["exp"],
                                            rec["res"], rec["it"], rec["ms"],
                                            "✅" if ok else "❌", rec["why"]),
                                    tags=("ok" if ok else "bad",))
            except Exception:
                pass
        try:
            self.app.root.after(0, add)
        except Exception:
            pass

    def _auto_done(self):
        self._busy = False
        try:
            self.pb["value"] = 100
        except Exception:
            pass
        ok = sum(1 for r in self.auto if r["ok"])
        self.auto_sum.config(text="пройдено %d · ошибок %d · всего %d"
                                  % (ok, len(self.auto) - ok, len(self.auto)))
        self.status.config(text="Автопрогон завершён")
        self._write_report()

    # ─────────── отчёт ───────────
    def _build_report(self):
        P = self.P
        top = tk.Frame(self.t_rep, bg=P["bg"])
        top.pack(fill="x", pady=(6, 6))
        self._btn(top, "📋 Копировать", self._copy, "main").pack(side="left", padx=4)
        self._btn(top, "📤 Сохранить…", self.export).pack(side="left", padx=4)
        wrap = tk.Frame(self.t_rep, bg=P["line"])
        wrap.pack(fill="both", expand=True)
        self.rep = tk.Text(wrap, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                           wrap="none", padx=12, pady=10, relief="flat")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.rep.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.rep.xview)
        self.rep.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.rep.pack(fill="both", expand=True, padx=1, pady=1)

    def _report_text(self):
        role = "Гость"
        try:
            a = getattr(self.app, "auth", None)
            if a and a.is_admin():
                role = "Администратор"
        except Exception:
            pass
        ok = bad = none = 0
        lines = []
        for i, c in enumerate(CHECKS):
            rec = self.state.get(self._key(i), {})
            st = rec.get("st", "none")
            if st == "ok":
                ok += 1
            elif st == "bad":
                bad += 1
            else:
                none += 1
            mark = {"ok": "РАБОТАЕТ", "bad": "НЕ РАБОТАЕТ", "none": "НЕ ПРОВЕРЕНО"}[st]
            lines.append("%-4d %-14s %-32s %-14s %s"
                         % (i + 1, c[0], c[1][:32], mark, rec.get("note", "")))
        L = ["ОТЧЁТ ТЕСТИРОВАНИЯ · %s · роль: %s"
             % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), role),
             "=" * 116,
             "Проверено %d из %d · работает %d · не работает %d · не проверено %d"
             % (ok + bad, len(CHECKS), ok, bad, none), "",
             "%-4s %-14s %-32s %-14s %s" % ("№", "Группа", "Функция", "Статус", "Комментарий"),
             "-" * 116] + lines
        if none:
            L += ["", "⚠ НЕ ПРОВЕРЕНО %d функций — тестирование не завершено:" % none]
            for i, c in enumerate(CHECKS):
                if self.state.get(self._key(i), {}).get("st", "none") == "none":
                    L.append("   %d. %s / %s" % (i + 1, c[0], c[1]))
        if bad:
            L += ["", "❌ СПИСОК НЕРАБОТАЮЩИХ:"]
            for i, c in enumerate(CHECKS):
                rec = self.state.get(self._key(i), {})
                if rec.get("st") == "bad":
                    L.append("   %d. %s — %s"
                             % (i + 1, c[1], rec.get("note", "") or "без комментария"))
        if self.auto:
            aok = sum(1 for r in self.auto if r["ok"])
            L += ["", "=" * 116, "АВТОПРОГОН: пройдено %d из %d" % (aok, len(self.auto)), "",
                  "%-24s %-10s %16s %16s %12s %6s  %s"
                  % ("Задача", "Метод", "Корень", "Ожидался", "|f(root)|", "Итог", "Причина"),
                  "-" * 116]
            for r in self.auto:
                L.append("%-24s %-10s %16s %16s %12s %6s  %s"
                         % (r["task"][:24], r["m"], r["root"], r["exp"], r["res"],
                            "OK" if r["ok"] else "FAIL", r["why"]))
        return "\n".join(L)

    def _write_report(self):
        try:
            if not self.rep.winfo_exists():
                return
            self.rep.delete("1.0", "end")
            self.rep.insert("1.0", self._report_text())
        except Exception:
            pass

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self._report_text())
        self.status.config(text="Отчёт скопирован")

    def export(self):
        self._write_report()
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                          filetypes=[("Текст", "*.txt"), ("CSV", "*.csv"),
                                                     ("Markdown", "*.md"), ("JSON", "*.json")])
        if not fp:
            return
        ext = fp.lower().rsplit(".", 1)[-1]
        try:
            if ext == "json":
                atomic_json(fp, {"ts": datetime.now().isoformat(timespec="seconds"),
                                 "checks": [{"n": i + 1, "group": c[0], "name": c[1],
                                             "status": self.state.get(self._key(i), {}).get("st", "none"),
                                             "note": self.state.get(self._key(i), {}).get("note", "")}
                                            for i, c in enumerate(CHECKS)],
                                 "auto": self.auto})
            elif ext == "csv":
                import csv
                with open(fp, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    w.writerow(["№", "Группа", "Функция", "Как проверить", "Статус", "Комментарий"])
                    for i, c in enumerate(CHECKS):
                        rec = self.state.get(self._key(i), {})
                        w.writerow([i + 1, c[0], c[1], c[2],
                                    {"ok": "Работает", "bad": "Не работает"}.get(rec.get("st"), "Не проверено"),
                                    rec.get("note", "")])
                    if self.auto:
                        w.writerow([])
                        w.writerow(["Задача", "Метод", "Корень", "Ожидался", "Невязка", "Итог", "Причина"])
                        for r in self.auto:
                            w.writerow([r["task"], r["m"], r["root"], r["exp"], r["res"],
                                        "OK" if r["ok"] else "FAIL", r["why"]])
            elif ext == "md":
                done = sum(1 for i in range(len(CHECKS))
                           if self.state.get(self._key(i), {}).get("st", "none") != "none")
                L = ["# Отчёт тестирования", "",
                     "Проверено: %d / %d" % (done, len(CHECKS)), "",
                     "| № | Группа | Функция | Статус | Комментарий |",
                     "|---|---|---|---|---|"]
                for i, c in enumerate(CHECKS):
                    rec = self.state.get(self._key(i), {})
                    st = {"ok": "✅ Работает", "bad": "❌ Не работает"}.get(rec.get("st"), "⚪ Не проверено")
                    L.append("| %d | %s | %s | %s | %s |"
                             % (i + 1, c[0], c[1], st, rec.get("note", "")))
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(L))
            else:
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write(self._report_text())
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def _close(self):
        self._cancel = True
        self._save()
        try:
            self.app._qa_win = None
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


def install(cls, *args, **kwargs):
    import os, sys
    data_dir = None
    for a in args:
        if isinstance(a, (str, os.PathLike)):
            data_dir = str(a)
    if data_dir is None:
        m = sys.modules.get("__main__")
        data_dir = getattr(m, "DATA_DIR", None) or os.path.join(
            os.path.expanduser("~"), "NumericalMethods")
    """Работает при любом вызове: install(cls) / (cls, DATA_DIR) / (cls, DATA_DIR, icon)."""
    data_dir = None
    icon = None
    for a in args:
        if isinstance(a, (str, Path)):
            data_dir = a
        elif callable(a):
            icon = a
    data_dir = kwargs.get("data_dir", data_dir)
    icon = kwargs.get("icon", icon)
    if data_dir is None:
        m = sys.modules.get("__main__")
        data_dir = getattr(m, "DATA_DIR", None) or os.path.join(
            os.path.expanduser("~"), "NumericalMethods")
    data_dir = str(data_dir)

    def open_tester(self):
        w = getattr(self, "_qa_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift()
                    w.focus_set()
                    return
            except Exception:
                pass
        try:
            self._qa_win = QAWindow(self, data_dir, icon)
        except Exception as ex:
            messagebox.showerror("Тестирование", "Не удалось открыть окно:\n%s" % ex)
    cls.open_tester = open_tester
    cls.open_qa = open_tester

    _orig_init = cls.__init__

    def __init__(self, root):
        self._qa_win = None
        _orig_init(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            tk.Button(inner, text="🧪 Тестирование", command=self.open_tester,
                      bg="#EDE9FE", fg="#5B21B6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="отметьте «работает / не работает» по каждой функции",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-t>", lambda e: self.open_tester())
        except Exception:
            pass
        if hasattr(self, "_nm_toolbar_rebuild"):
            try:
                self._nm_toolbar_rebuild()
            except Exception:
                pass
        if hasattr(self, "apply_role"):
            try:
                self.apply_role()
            except Exception:
                pass
    cls.__init__ = __init__
    return cls