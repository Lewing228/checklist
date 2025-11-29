import asyncio
import calendar
import locale
import logging
import os
import re
import time
from collections import deque
from datetime import timedelta, datetime, time as time2

import openpyxl
import pytz
from aiogram import Router, types
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.workbook import Workbook

from data import places, bot, zone_details, create_subzone_buttons, \
    subzone_place_main, places_id
from modules.functions.additional_functions import extract_text_from_message, \
    create_task_buttons_close, load_user_data, get_admins, save_task_to_db, create_connection
from modules.open.open_restaurant import change_task
from modules.table_view.view_func import set_borders, set_cell_size_according_to_content

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

locale.setlocale(locale.LC_TIME, 'ru_RU')
router = Router()


def create_backup(file_path):
    """Создает резервную копию файла перед изменением"""
    try:
        if os.path.exists(file_path):
            backup_path = f"{file_path}.backup"
            import shutil
            shutil.copy2(file_path, backup_path)
            logger.info(f"Создана резервная копия: {backup_path}")
            # Отправляем уведомление о создании резервной копии
            return backup_path
    except Exception as e:
        logger.error(f"Ошибка при создании резервной копии {file_path}: {e}")
        # Отправляем уведомление об ошибке создания резервной копии
        asyncio.create_task(bot.send_message(461493836,
                                             f'❌ Ошибка при создании резервной копии\nФайл: {os.path.basename(file_path)}\nОшибка: {e}'))
    return None


@router.message(Command('close'))
async def close_restaurant(message: types.Message):
    if message.chat.id < 0:
        return
    kb = [[InlineKeyboardButton(
        text='Да',
        callback_data="close_yes"
    )], [InlineKeyboardButton(
        text='Нет',
        callback_data="close_no"
    )]]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
    await message.answer(
        'Ты точно закрываешь смену?',
        reply_markup=keyboard)


@router.callback_query(lambda c: c.data == 'close_no')
@load_user_data
async def close_restaurant_no(query: CallbackQuery, user_data):
    user_data['close'] = False
    user_data['task_queue'] = []
    user_data['current_task'] = None
    await query.message.edit_text('Если ты смену еще не закрываешь, то не нужно вызывать эту команду!')
    await query.answer()


@router.callback_query(lambda c: c.data == 'close_yes')
@load_user_data
async def close_restaurant_yes(query: CallbackQuery, user_data):
    user_data['work_shift'] = False
    zone_names = {
        'zal': 'Зал',
        'bar': 'Бар',
        'kitchen': 'Кухня',
        'menedjer': 'Менеджер',
        'ceh': 'Цех',
        'smoke': 'Кальянная',
        'karaoke': 'Караоке',
        'Le Dome': 'Le Dome',
        'Пекатория': 'Пекатория'
    }
    restaurant = user_data.get('place', '')

    # Ищем доступные зоны для ресторана пользователя
    available_zones = []
    for zone_name, details in zone_details.items():
        if restaurant in details:
            available_zones.append(zone_name)

    # Создаем клавиатуру
    kb = [[InlineKeyboardButton(
        text=zone_names.get(zone_name, zone_name),  # Используем русское название
        callback_data=zone_name  # callback_data остается неизменным
    )] for zone_name in available_zones]

    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

    await query.message.edit_text(
        'Отлично, ты начал(-а) закрытие ресторана\n\n'
        '‼️На это тебе даётся 3 часа. Если ты не успел(-а) выполнить, то задание считается невыполненным.\n\n'
        'Выбери зону замывки',
        reply_markup=keyboard
    )

    user_data['close'] = True
    timezone = pytz.timezone('Asia/Almaty')
    now = datetime.now(timezone)

    if now.time() < time2(6, 0, 0):
        date_obj = now - timedelta(days=1)
    else:
        date_obj = now

    user_data['date'] = date_obj.strftime('%d.%m')
    user_data['time'] = time.time() + 7200

    if not isinstance(user_data.get('task_queue'), deque):
        user_data['task_queue'] = deque()

    await query.answer()


@router.callback_query(lambda c: c.data == 'close_restaurant_done')
@load_user_data
async def close_restaurant_done(query: CallbackQuery, user_data):
    user_data['close'] = False
    await query.message.edit_text('✅ Отлично, ты завершил замывку!')

    await query.answer()


@router.callback_query(lambda c: c.data in zone_details.keys())
@load_user_data
async def close_restaurant_zone(query: CallbackQuery, user_data):
    if not user_data['close']:
        await query.message.delete()
        return
    # place = user_data['place']
    selected_zone = query.data
    for zone in zone_details.keys():
        user_data[zone] = (query.data == zone)
    # kb = [[InlineKeyboardButton(
    #     text='1 этаж/зона',
    #     callback_data="floor1"
    # )], [InlineKeyboardButton(
    #     text='0 этаж/зона',
    #     callback_data="floor0"
    # )]]
    # keyboard_floor = InlineKeyboardMarkup(inline_keyboard=kb)
    # if (place == "Pasta la vista (Гагарина-Утепова)" or place == 'Камчатка') and selected_zone == "kitchen":
    #     await query.message.edit_text(f"Ты выбрал зону '{selected_zone}'. Теперь выбери этаж/зону':",
    #                                   reply_markup=keyboard_floor)
    #     return

    subzones = zone_details[selected_zone]['subzones']
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=create_subzone_buttons(subzones, user_data['place'], subzone_place_main))
    await query.message.edit_text(f"Ты выбрал зону '{selected_zone}'. Теперь выбери подзону:", reply_markup=keyboard)

    await query.answer()


# @router.callback_query(lambda c: c.data in ["floor1", "floor0"])
# @load_user_data
# async def select_floor(query: CallbackQuery, user_data):
#     place = user_data['place']
#     selected_floor = query.data
#     if selected_floor == 'floor1':
#         subzone_place_main = {
#             'Pasta la vista (Гагарина-Утепова)': ["Су шеф -Раздача 1 зона -этаж",
#                                                   "ХЦ 1 зона-этаж)", "Гор Ц 1 зона-этаж", "Ст.Пиццы 1 зона-этаж",
#                                                   "Ст.Паста 1 зона-этаж"],
#             'Камчатка': ["Су шеф -Раздача 1 зона -этаж", "ХЦ 1 зона-этаж)", "Гор Ц 1 зона-этаж"]
#         }
#         # Выбор подзон в зависимости от выбранного этажа
#         subzones = zone_details['kitchen']['subzones']
#         keyboard = InlineKeyboardMarkup(
#             inline_keyboard=create_subzone_buttons(subzones, place, subzone_place_main))
#         await query.message.edit_text(f"Ты выбрал(-а) 1 этаж/зона. Теперь выбери подзону:", reply_markup=keyboard)
#     elif selected_floor == 'floor0':
#         subzone_place_main = {
#             'Pasta la vista (Гагарина-Утепова)': ["Су шеф -Раздача 0 зона -этаж", "Заготовочная", "Ст. Мясная",
#                                                   "Гор Ц 0 зона-этаж", "Конд ночная смена", "Ст.Пиццы 0 зона-этаж",
#                                                   "Ст.Паста 0 зона-этаж", "Мойка Кухни"],
#             'Камчатка': ["Су шеф -Раздача 0 зона -этаж", "ХЦ 0 зона-этаж)", "Гор Ц 0 зона-этаж", "Конд ночная смена",
#                          "ст.Суши-Рыбная ст", "Ст. Мясная", "Мойка КУХНИ 0 зона этаж"]
#         }
#
#         # Выбор подзон в зависимости от выбранного этажа
#         subzones = zone_details['kitchen']['subzones']
#         keyboard = InlineKeyboardMarkup(
#             inline_keyboard=create_subzone_buttons(subzones, place, subzone_place_main))
#         await query.message.edit_text(f"Ты выбрал(-а) 0 этаж/зона. Теперь выбери подзону:", reply_markup=keyboard)
#     await query.answer()


@router.callback_query(lambda c: any(c.data == sz for zone in zone_details.values() for sz in zone.get('subzones', [])))
@load_user_data
async def handle_subzone_selection(query: CallbackQuery, user_data):
    if not user_data['close']:
        await query.message.delete()
        return
    subzone = query.data
    user_data['subzone'] = subzone
    place = user_data['place']
    if "заготовочная" in subzone.lower() or subzone == 'конд дневная смена' or 'летник' in subzone.lower() or 'ночная' in subzone or place == 'Tangiers Lounge':
        kb = [
            [InlineKeyboardButton(text="Зона открыта", callback_data="zone_open")],
            [InlineKeyboardButton(text="Зона закрыта", callback_data="zone_closed")]
        ]
        markup = InlineKeyboardMarkup(inline_keyboard=kb)
        await query.message.answer(f'Вы выбрали зону <b><u>{subzone}</u></b>\nПожалуйста, выберите состояние зоны:',
                                   reply_markup=markup, parse_mode='HTML')
        return
    else:
        zone_file = None
        # Find which zone this subzone belongs to and get the file
        for zone, details in zone_details.items():
            if subzone in details.get('subzones', []) and user_data[zone] == 1:
                zone_file = details.get(place)
                break
        wb = openpyxl.load_workbook(zone_file)
        sheet = wb[subzone]
        user_data['task_queue'] = deque()
        for row in sheet.iter_rows(min_row=3, values_only=True):
            if row[1] is None:
                continue
            task, description, count_task = row[1], row[3], row[4]
            user_data['task_queue'].append((task, description, count_task))
        keyboard_tasks = create_task_buttons_close(user_data['task_queue'])
        markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
        await query.message.edit_text('Были добавлены новые задания', reply_markup=markup)

        # Further processing can be done here
        await query.answer()


@router.callback_query(lambda c: c.data.startswith('zone_open'))
@load_user_data
async def zone_open(query: CallbackQuery, user_data):
    subzone = user_data['subzone']
    zone_file = None
    place = user_data['place']

    # Find which zone this subzone belongs to and get the file
    for zone, details in zone_details.items():
        if subzone in details.get('subzones', []):
            zone_file = details.get(place)
            break
    wb = openpyxl.load_workbook(zone_file)
    sheet = wb[subzone]
    user_data['task_queue'] = deque()
    for row in sheet.iter_rows(min_row=3, values_only=True):
        if row[1] is None:
            continue
        task, description, count_task = row[1], row[3], row[4]
        user_data['task_queue'].append((task, description, count_task))
    keyboard_tasks = create_task_buttons_close(user_data['task_queue'])
    markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
    await query.message.edit_text('Были добавлены новые задания', reply_markup=markup)

    # Further processing can be done here
    await query.answer()


@router.callback_query(lambda c: c.data.startswith('zone_closed'))
@load_user_data
async def zone_closed(query: CallbackQuery, user_data):
    subzone = user_data['subzone']
    timezone = pytz.timezone('Asia/Almaty')

    # Get the current datetime in the specified timezone
    now = datetime.now(timezone)

    # Adjust the date if the current time is before 6:00 AM
    if now.time() < time2(6, 0):
        date_obj = now - timedelta(days=1)
    else:
        date_obj = now

    # Format the adjusted date and current time
    formatted_date = date_obj.strftime('%d.%m')
    place = user_data['place']
    if "заготовочная" in subzone.lower() or subzone == 'конд дневная смена' or 'летник' in subzone.lower() or 'ночная' in subzone or place == 'Tangiers Lounge':
        await query.message.edit_text(f"Ты пометил(-а), что {user_data['subzone']} закрыта")
        if user_data['close']:
            zones = ['zal', 'bar', 'kitchen', 'ceh', 'smoke', 'karaoke', 'Le Dome', 'Пекатория']
            selected_zone = None
            for zone in zones:
                if user_data.get(zone):
                    selected_zone = zone
                    break
            caption = ('---------------------------------------------------------------------\n'
                       f'<b>{user_data["place"]}</b>\n'
                       f'{user_data["name"]}\n'
                       f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                       f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                       f'<b>Дата:</b> {formatted_date}\n\n'
                       f'<b>ЗАДАНИЯ НЕ АКТУАЛЬНЫ</b>\n'
                       f'<b>Причина:</b> СТАНЦИЯ ЗАКРЫТА\n\n'
                       f'---------------------------------------------------------------------')
            kb = [[InlineKeyboardButton(text='✅ Принято!', callback_data=f"confirm_zone_close_{user_data['subzone']}")],
                  [InlineKeyboardButton(text='❌ Не принято!', callback_data="cancel_task_close")]]
            keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
            if selected_zone == 'ceh':
                task_message = await bot.send_message(-4690041420, caption, parse_mode='HTML',
                                                      reply_markup=keyboard)
                save_task_to_db(
                    user_id=query.message.from_user.id,
                    user_name=query.message.from_user.full_name,
                    task_text=f"Зона {selected_zone} ({user_data['subzone']}) Закрыта",
                    group_id=-4690041420,
                    message_id=task_message.message_id
                )
            else:
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_message(id, caption, parse_mode='HTML', reply_markup=keyboard)
                        save_task_to_db(
                            user_id=query.message.from_user.id,
                            user_name=query.message.from_user.full_name,
                            task_text=f"Зона {selected_zone} ({user_data["subzone"]}) Закрыта",
                            group_id=id,
                            message_id=task_message.message_id
                        )
            subzones = zone_details[selected_zone]['subzones']
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=create_subzone_buttons(subzones, user_data['place'], subzone_place_main))
            await query.message.edit_text(f"Выбери другую подзону:", reply_markup=keyboard)
    else:
        await query.message.answer(f"Зону {subzone}, нельзя так закрывать")
        await query.message.delete()


@router.callback_query(lambda c: c.data.startswith('task_close_'))
@load_user_data
async def complete_task(query: CallbackQuery, user_data):
    if not user_data['task_queue']:
        await query.message.delete()
        return
    selected_task = query.data.split('_')[2]

    found = False
    kb = [[InlineKeyboardButton(
        text='Да',
        callback_data=f"yes_task_close_{selected_task}"
    )], [InlineKeyboardButton(
        text='Нет',
        callback_data=f"no_task"
    )]
    ]
    timezone = pytz.timezone('Asia/Almaty')
    now = datetime.now(timezone)

    if now.time() < time2(6, 0, 0):
        date_obj = now - timedelta(days=1)
    else:
        date_obj = now

    user_data['date'] = date_obj.strftime('%d.%m')
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

    for subtask in user_data['task_queue']:
        main_task = subtask[0]  # Описание задачи
        if main_task.startswith(selected_task):
            await query.message.answer(f'Ты хочешь выполнить задание <b>"{main_task}"</b> ?', parse_mode='HTML',
                                       reply_markup=keyboard)

            found = True
            break
        if found:
            break
    if not found:
        await query.message.delete()


@router.callback_query(lambda c: c.data.startswith('yes_task_close_'))
@load_user_data
async def yes_task(query: CallbackQuery, user_data):
    selected_task = query.data.split('_')[3]
    for subtask in user_data['task_queue']:
        main_task = subtask[0]
        description = subtask[1]
        count_task = subtask[2]
        if main_task.startswith(selected_task):
            kb = [[InlineKeyboardButton(
                text='Не актуально!',
                callback_data=f"no_actual_close"
            )]]
            timezone = pytz.timezone('Asia/Almaty')
            now = datetime.now(timezone)

            if now.time() < time2(6, 0, 0):
                date_obj = now - timedelta(days=1)
            else:
                date_obj = now

            user_data['date'] = date_obj.strftime('%d.%m')
            keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
            user_data['current_task'] = main_task
            await query.message.edit_text(f'Отлично, давай выполним задание {main_task}\n\n'
                                          f'Тебе нужно сделать {description}\n\n'
                                          f'Количество фото: <b><u>{count_task}</u></b>', parse_mode='HTML',
                                          reply_markup=keyboard)

            break


reasons = [
    'Нет поломок',
    'Банкет',
    'Нет такой станции',
    'Не выданы хоз товары',
    '1 этаж не работает',
    'Балкон не работает',
    'Нет персонала',
    'Не день ген. уборки'
]


@router.callback_query(lambda c: c.data.startswith('no_actual_close'))
@load_user_data
async def no_actual(query: CallbackQuery, user_data):
    if user_data['current_task'] is None:
        await query.message.delete()
        return

    # Создание клавиатуры для выбора причины
    kb = [[InlineKeyboardButton(text=reason, callback_data=f"reason_close_{i}")] for i, reason in enumerate(reasons)]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

    await query.message.edit_text("Выбери причину неактуальности задания:", reply_markup=keyboard)


@router.callback_query(lambda c: c.data.startswith('reason_close_'))
@load_user_data
async def select_reason(query: CallbackQuery, user_data):
    try:
        reason_index = int(query.data.split('_')[-1])
        reason = reasons[reason_index]
        timezone = pytz.timezone('Asia/Almaty')

        # Get the current datetime in the specified timezone
        now = datetime.now(timezone)
        # Adjust the date if the current time is before 6:00 AM
        if now.time() < time2(6, 0):
            date_obj = now - timedelta(days=1)
        else:
            date_obj = now

        # Format the adjusted date and current time
        formatted_date = date_obj.strftime('%d.%m')

        if user_data['current_task'] is None:
            await query.message.delete()
            return

        if type(user_data["current_task"]) == str:
            current_task = user_data["current_task"]
        elif type(user_data["current_task"]) == tuple:
            current_task = user_data["current_task"][0]

        await query.message.edit_text(f'Отлично, ты выполнил задание: {current_task}\nПричина неактуальности: {reason}')

        if user_data['close']:
            zones = ['zal', 'bar', 'kitchen', 'ceh', 'smoke', 'karaoke', 'Le Dome', 'Пекатория', 'menedjer']
            selected_zone = None
            for zone in zones:
                if user_data.get(zone):
                    selected_zone = zone
                    break

            caption = ('---------------------------------------------------------------------\n'
                       f'<b>{user_data["place"]}</b>\n'
                       f'{user_data["name"]}\n'
                       f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                       f'<b>Выполнил задание:</b> {current_task}\n'
                       f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                       f'<b>Дата:</b> {formatted_date}\n\n'
                       f'<b>ЗАДАНИЕ НЕ АКТУАЛЬНО</b>\n'
                       f'<b>Причина:</b> {reason}\n\n'
                       f'---------------------------------------------------------------------')
            kb = [[InlineKeyboardButton(text='✅ Принято!', callback_data="confirm_task_close")],
                  [InlineKeyboardButton(text='❌ Не принято!', callback_data="cancel_task_close")]]
            keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
            if selected_zone == 'ceh':
                task_message = await bot.send_message(-4690041420, caption, parse_mode='HTML',
                                                      reply_markup=keyboard)
                save_task_to_db(
                    user_id=user_data['user_id'],
                    user_name=query.message.from_user.full_name,
                    task_text=current_task,
                    group_id=-4690041420,
                    message_id=task_message.message_id
                )
            else:
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_message(id, caption, parse_mode='HTML', reply_markup=keyboard)
                        save_task_to_db(
                            user_id=user_data['user_id'],
                            user_name=query.message.from_user.full_name,
                            task_text=current_task,
                            group_id=id,
                            message_id=task_message.message_id
                        )

        if user_data.get('task_queue'):
            await change_task(user_data)
    except:
        pass


def generate_weekly_report_close(workbook):
    sheet = workbook.create_sheet(title='Сводная закрытие')
    sheet.cell(row=1, column=3, value='1 - 14.').alignment = Alignment(horizontal='center',
                                                                       vertical='center',
                                                                       wrap_text=True)
    sheet.cell(row=1, column=9, value='15 - 28.').alignment = Alignment(horizontal='center',
                                                                        vertical='center',
                                                                        wrap_text=True)
    sheet.cell(row=1, column=15, value='29 - (30-31).').alignment = Alignment(horizontal='center',
                                                                              vertical='center',
                                                                              wrap_text=True)
    sheet.cell(row=2, column=3, value='Кухня').alignment = Alignment(horizontal='center',
                                                                     vertical='center',
                                                                     wrap_text=True)
    sheet.cell(row=2, column=4, value='Цех').alignment = Alignment(horizontal='center',
                                                                   vertical='center',
                                                                   wrap_text=True)
    sheet.cell(row=2, column=5, value='Бар').alignment = Alignment(horizontal='center',
                                                                   vertical='center',
                                                                   wrap_text=True)
    sheet.cell(row=2, column=6, value='Зал').alignment = Alignment(horizontal='center',
                                                                   vertical='center',
                                                                   wrap_text=True)
    sheet.cell(row=2, column=7, value='Кальянная').alignment = Alignment(horizontal='center',
                                                                         vertical='center',
                                                                         wrap_text=True)
    sheet.cell(row=2, column=8, value='Караоке').alignment = Alignment(horizontal='center',
                                                                       vertical='center',
                                                                       wrap_text=True)
    sheet.cell(row=2, column=9, value='Кухня').alignment = Alignment(horizontal='center',
                                                                     vertical='center',
                                                                     wrap_text=True)
    sheet.cell(row=2, column=10, value='Цех').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=11, value='Бар').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=12, value='Зал').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=13, value='Кальянная').alignment = Alignment(horizontal='center',
                                                                          vertical='center',
                                                                          wrap_text=True)
    sheet.cell(row=2, column=14, value='Караоке').alignment = Alignment(horizontal='center',
                                                                        vertical='center',
                                                                        wrap_text=True)
    sheet.cell(row=2, column=15, value='Кухня').alignment = Alignment(horizontal='center',
                                                                      vertical='center',
                                                                      wrap_text=True)
    sheet.cell(row=2, column=16, value='Цех').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=17, value='Бар').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=18, value='Зал').alignment = Alignment(horizontal='center',
                                                                    vertical='center',
                                                                    wrap_text=True)
    sheet.cell(row=2, column=19, value='Кальянная').alignment = Alignment(horizontal='center',
                                                                          vertical='center',
                                                                          wrap_text=True)
    sheet.cell(row=2, column=20, value='Караоке').alignment = Alignment(horizontal='center',
                                                                        vertical='center',
                                                                        wrap_text=True)
    sheet.cell(row=1, column=21, value='Ежемесячно чек лист закрытия %').alignment = Alignment(horizontal='center',
                                                                                               vertical='center',
                                                                                               wrap_text=True)
    sheet.cell(row=1, column=22,
               value='Шкала 1-74% - Провал Штраф 30 000тг\nШкала 75-89% - Проходной\nШкала 90-100% премия').alignment = Alignment(
        horizontal='center', vertical='center',
        wrap_text=True)
    # Добавление информации о каждом ресторане
    current_row = 3  # начало с третьей строки
    current_date = datetime.now().replace(day=1)  # Start from the first day of the month
    days_in_month = (current_date.replace(month=current_date.month % 12 + 1, day=1) - timedelta(days=1)).day
    zone = ['Кухня', 'Цех', 'Бар', 'Зал', 'Кальянная', 'Караоке']
    zone_col = 22
    date_col = 23
    for i in range(days_in_month):
        date_cell = sheet.cell(row=1, column=date_col, value=current_date.strftime('%d.%m'))
        date_cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        set_borders(date_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)
        for j in zone:
            zone_col += 1
            sheet.cell(row=2, column=zone_col, value=j)
        date_col += 6
        current_date += timedelta(days=1)

    for place in places:
        # Записываем название ресторана
        sheet.cell(row=current_row, column=2, value=place).alignment = Alignment(wrap_text=True)
        sheet.cell(row=current_row, column=1, value=current_row - 2).alignment = Alignment(wrap_text=True)
        current_row += 1
    sheet.column_dimensions['G'].width = 15
    sheet.column_dimensions['M'].width = 15
    sheet.column_dimensions['S'].width = 15
    sheet.column_dimensions['B'].width = 30
    sheet.column_dimensions['U'].width = 20
    sheet.column_dimensions['V'].width = 20
    for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, min_col=1, max_col=sheet.max_column):
        for cell in row:
            cell.border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'),
                                 bottom=Side(style='thin'))
            cell.font = Font(name='Times New Roman', size=12)
    for i in range(23, 210, 6):
        sheet.merge_cells(start_row=1, start_column=i, end_row=1, end_column=i + 5)
    for i in range(23, 210, 6):
        sheet.merge_cells(start_row=13, start_column=i, end_row=13, end_column=i + 5)
    for i in range(23, 210, 6):
        sheet.merge_cells(start_row=14, start_column=i, end_row=14, end_column=i + 5)
    sheet.freeze_panes = sheet.cell(row=2, column=3)
    sheet.merge_cells(start_row=1, start_column=3, end_row=1, end_column=8)
    sheet.merge_cells(start_row=1, start_column=9, end_row=1, end_column=14)
    sheet.merge_cells(start_row=1, start_column=15, end_row=1, end_column=20)
    sheet.merge_cells(start_row=13, start_column=3, end_row=13, end_column=8)
    sheet.merge_cells(start_row=13, start_column=9, end_row=13, end_column=14)
    sheet.merge_cells(start_row=13, start_column=15, end_row=13, end_column=20)
    sheet.merge_cells(start_row=14, start_column=3, end_row=14, end_column=8)
    sheet.merge_cells(start_row=14, start_column=9, end_row=14, end_column=14)
    sheet.merge_cells(start_row=14, start_column=15, end_row=14, end_column=20)


def days_checklist_close(file_path):
    # Создайте и сохраните данные в одном Excel-файле с разными листами
    temp_file_path = file_path
    # Создаем рабочую книгу
    workbook = Workbook()

    # Удаляем первый лист "Sheet"
    default_sheet = workbook.active
    workbook.remove(default_sheet)
    generate_weekly_report_close(workbook)
    for place in places:
        # Оставляем только один цикл по файлам мест
        for zone in zone_details.keys():
            if (place == "Six coffee+wine" and (
                    zone == "smoke" or zone == 'karaoke' or zone == "Le Dome" or zone == "Пекатория") or place == "Six coffee+wine (Богенбай батыра)" and (
                    zone == "smoke" or zone == 'karaoke' or zone == "Le Dome" or zone == "Пекатория") or
                    place == "Renee Cafe" and (
                            zone == "smoke" or zone == 'karaoke' or zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Ля Дом" and (
                            zone == 'karaoke' or zone == "bar" or zone == 'smoke' or zone == "zal" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Пекатория (Гагарина)" and (
                            zone == "kitchen" or zone == 'karaoke' or zone == "bar" or zone == "zal" or zone == 'smoke' or zone == "Le Dome" or zone == 'ceh') or
                    place == "Pasta la vista (Богенбай батыра)" and (
                            zone == 'karaoke' or zone == 'smoke' or zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Pasta la vista (Толе Би)" and (
                            zone == 'karaoke' or zone == 'smoke' or zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Pasta la vista (Гагарина-Утепова)" and (
                            zone == 'karaoke' or zone == 'smoke' or zone == "Le Dome" or zone == "Пекатория") or
                    place == "Tangiers Lounge" and (
                            zone == "Le Dome" or zone == "Пекатория" or zone == 'karaoke' or zone == 'ceh') or
                    place == "OLOVO (Пожарского)" and (
                            zone == 'karaoke' or zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "OLOVO (Достык)" and (
                            zone == 'karaoke' or zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Караоке Камчатка" and (zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or
                    place == "Камчатка" and (
                            zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh') or place == "Акку" and (
                            zone == "Le Dome" or zone == "Пекатория" or zone == 'ceh' or zone == 'karaoke')):
                continue
            if place not in zone_details[zone]:
                continue
            file_path = zone_details[zone][place]
            wb = openpyxl.load_workbook(file_path)
            worksheet = workbook.create_sheet(title=f'{zone} {place[:23]}')
            # Добавляем даты для всего месяца в первый столбец
            current_date = datetime.now().replace(day=1)  # Start from the first day of the month
            days_in_month = (current_date.replace(month=current_date.month % 12 + 1, day=1) - timedelta(days=1)).day
            for i in range(days_in_month):
                date_cell = worksheet.cell(row=1, column=i + 3, value=current_date.strftime('%d.%m'))
                day_name_cell = worksheet.cell(row=2, column=i + 3, value=current_date.strftime('%a'))
                set_borders(date_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)
                set_borders(day_name_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)
                current_date += timedelta(days=1)

            tasks = []
            row_task = 3
            for sheet_main in wb.worksheets:
                if sheet_main.title not in subzone_place_main[place]:
                    continue
                for row_index, row in enumerate(
                        filter(lambda x: any(x), sheet_main.iter_rows(min_row=3, values_only=True)),
                        start=3):
                    task = row[1]
                    tasks.append(task)
                    task_cell = worksheet.cell(row=row_task, column=2, value=task[:100])
                    set_borders(task_cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)
                    row_task += 1
            worksheet.merge_cells(start_row=1, start_column=1, end_row=2, end_column=1)
            worksheet.merge_cells(start_row=1, start_column=2, end_row=2, end_column=2)
            worksheet.merge_cells(start_row=len(tasks) + 3, start_column=1, end_row=len(tasks) + 3, end_column=2)
            for i in range(len(tasks)):
                number_cell = worksheet.cell(row=i + 3, column=1, value=i + 1)
                set_borders(number_cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)

            header_number_cell = worksheet.cell(row=1, column=1, value="№")
            header_task_cell = worksheet.cell(row=1, column=2, value="Задачи")
            header_task_cell.value = f'=HYPERLINK("#\'Сводная закрытие\'!A1", "Задачи")'
            set_borders(header_number_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)
            set_borders(header_task_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)

            total_cell = worksheet.cell(row=len(tasks) + 3, column=1, value='Итого % по дням:')
            for row in worksheet.iter_cols(min_col=3, max_col=days_in_month + 2, min_row=len(tasks) + 3,
                                           max_row=len(tasks) + 3):
                for cell in row:
                    cell.fill = PatternFill(start_color="B7E1CD", end_color="B7E1CD", fill_type="solid")
            set_borders(total_cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)

            # Apply borders for all cells in the worksheet
            for row in worksheet.iter_rows(min_row=1, max_row=len(tasks) + 3, min_col=1, max_col=days_in_month + 2):
                for cell in row:
                    set_borders(cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)

            for row in worksheet.iter_rows(min_row=1, max_row=len(tasks) + 3, min_col=1, max_col=days_in_month + 2):
                for cell in row:
                    if cell.column != 2:
                        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                        cell.font = Font(name='Times New Roman', size=14)
                        worksheet.row_dimensions[cell.row].height = 25  # Increase the row height
                    if cell.column == 2:
                        cell.alignment = Alignment(vertical='center', wrap_text=True)
                        cell.font = Font(name='Times New Roman', size=13)
                        worksheet.row_dimensions[cell.row].height = 25  # Increase the row height
                    if cell.column == 1 and cell.row == 1:
                        cell.alignment = Alignment(horizontal='center', wrap_text=True)
                        worksheet.row_dimensions[cell.row].height = 25  # Increase the row height
                    if cell.column == 2 and cell.row == 1:
                        cell.alignment = Alignment(horizontal='center', wrap_text=True)
                        cell.font = Font(name='Times New Roman', size=14)
                        worksheet.row_dimensions[cell.row].height = 25  # Increase the row height

            for row in worksheet.iter_rows(min_row=1, max_row=1, max_col=2):
                for cell in row:
                    cell.font = Font(name='Times New Roman', size=14, bold=True)

            for row in worksheet.iter_rows(min_row=2, max_row=2, min_col=1, max_col=days_in_month + 2):
                for cell in row:
                    cell.font = Font(name='Times New Roman', size=14, bold=True)

            for col in worksheet.iter_cols(min_row=1, max_row=len(tasks) + 3, min_col=1, max_col=1):
                for cell in col:
                    cell.font = Font(name='Times New Roman', size=14, bold=True)

            for row_index in range(3, len(tasks) + 3):
                if row_index % 2 != 0:
                    for col_index in range(3, days_in_month + 3):
                        cell = worksheet.cell(row=row_index, column=col_index)
                        cell.fill = PatternFill(start_color="F3F3F3", end_color="F3F3F3", fill_type="solid")
            set_cell_size_according_to_content(worksheet)
            worksheet.freeze_panes = worksheet.cell(row=2, column=3)
    # Сохраняем созданный файл
    workbook.save(temp_file_path)


@router.callback_query(lambda c: c.data == 'cancel_task_close')
async def cancel_task(query: CallbackQuery):
    admins = await get_admins()
    try:
        if query.from_user.id in admins:
            if query.message.caption is not None:
                caption_text = query.message.caption
            else:
                caption_text = query.message.text
            if query.message.caption:
                await query.message.edit_caption(caption=f'{caption_text}\n НЕ ПРИНЯТО ❌')
            else:
                await query.message.edit_text(text=f'{caption_text}\n НЕ ПРИНЯТО ❌')
            task_id = query.message.message_id

            # Поиск задания в базе данных
            connection = create_connection()
            with connection.cursor() as cursor:
                sql_select = '''
                        SELECT user_id, task_text, group_id FROM tasks WHERE message_id = %s AND group_id = %s
                    '''
                cursor.execute(sql_select, (task_id, query.message.chat.id))
                result = cursor.fetchone()
                if result:
                    user_id, task_text, group_id = result
                    # Формируем ссылку на сообщение в группе
                    link_group_id = str(group_id)[4:] if str(group_id).startswith('-100') else str(group_id)
                    remark_link = f"https://t.me/c/{link_group_id}/{query.message.message_id}"

                    # Отправляем сообщение пользователю с ссылкой на замечание
                    await bot.send_message(
                        user_id,
                        f"🔔 *Администратор не принял ваше задание!*\n\n"
                        f"📋 *Ваше задание:* _{task_text}_\n\n"
                        f"👉 [Посмотреть замечание в группе]({remark_link})",
                        parse_mode='Markdown',
                        disable_web_page_preview=True
                    )

                    await bot.send_message(
                        461493836,
                        f"🔔 *Администратор не принял ваше задание!*\n\n"
                        f"📋 *Ваше задание:* _{task_text}_\n\n"
                        f"👉 [Посмотреть замечание в группе]({remark_link})",
                        parse_mode='Markdown',
                        disable_web_page_preview=True
                    )
        else:
            await query.answer('У тебя нет доступа к этой кнопки!')
    except:
        pass


# Объявляем глобальную блокировку для управления доступом к файлу
file_lock = asyncio.Lock()


@router.callback_query(lambda c: c.data == 'confirm_task_close')
async def cancel_task_close(query: CallbackQuery):
    try:
        async with file_lock:
            admins = await get_admins()
            if query.from_user.id in admins:
                if query.message.caption is not None:
                    caption_text = query.message.caption
                else:
                    caption_text = query.message.text

                task_text, date_text, place_text, zone_text, message_link, time_text = extract_text_from_message(
                    caption_text, query.message)
                if zone_text == 'menedjer':
                    zone_text = 'zal'
                timezone = pytz.timezone('Asia/Almaty')
                now = datetime.now(timezone)
                if now.time() < time2(6, 0):
                    current_datetime = now - timedelta(days=1)
                else:
                    current_datetime = now

                pattern = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
                match = pattern.match(date_text)
                if match:
                    year, month, day = match.groups()
                    date_text = f"{day}.{month}"
                    message_year = int(year)
                else:
                    message_year = now.year

                message_datetime_str = f"{date_text}.{message_year} {time_text}"
                message_datetime = datetime.strptime(message_datetime_str, "%d.%m.%Y %H:%M:%S")
                message_datetime = timezone.localize(message_datetime)
                message_datetime += timedelta(days=1)

                time_difference = current_datetime - message_datetime

                if time_difference > timedelta(days=1):
                    if query.message.caption:
                        await query.message.edit_caption(caption=f'{caption_text}\n НЕ ПРИНЯТО ❌')
                    else:
                        await query.message.edit_text(text=f'{caption_text}\n НЕ ПРИНЯТО ❌')
                    await query.answer('Прошло уже больше 24 часов, задание засчитывается автоматически не принятым!!')
                else:
                    date_obj = datetime.strptime(date_text, "%d.%m")
                    months_genitive = [
                        "", "января", "февраля", "марта", "апреля", "мая", "июня",
                        "июля", "августа", "сентября", "октября", "ноября", "декабря"
                    ]
                    month_name = months_genitive[date_obj.month]
                    year = message_year
                    file_path = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                    # Проверяем старый формат файла (без года)
                    old_file_path = f'Закрытие {month_name} итоговый отчет.xlsx'
                    if not os.path.isfile(file_path) and os.path.isfile(old_file_path):
                        # Переименовываем старый файл в новый формат
                        import shutil
                        shutil.move(old_file_path, file_path)
                        logger.info(f"Переименован файл {old_file_path} в {file_path}")
                    
                    if not os.path.isfile(file_path):
                        logger.info(f"Файл {file_path} не существует, создаем новый")
                        days_checklist_close(file_path)
                        
                        # Проверяем, что файл действительно создался
                        if not os.path.isfile(file_path):
                            error_msg = f"Файл {file_path} не был создан функцией days_checklist_close"
                            logger.error(error_msg)
                            await bot.send_message(461493836, f'❌ {error_msg}')
                            return
                        
                        # Проверяем размер файла
                        file_size = os.path.getsize(file_path)
                        if file_size == 0:
                            error_msg = f"Файл {file_path} пустой (0 байт)"
                            logger.error(error_msg)
                            await bot.send_message(461493836, f'❌ {error_msg}')
                            return
                        
                        logger.info(f"Файл {file_path} успешно создан, размер: {file_size} байт")
                    else:
                        # Создаем резервную копию существующего файла
                        create_backup(file_path)
                    
                    try:
                        logger.info(f"Попытка открыть файл {file_path}")
                        workbook = openpyxl.load_workbook(file_path)
                        logger.info(f"Файл {file_path} успешно открыт")
                    except Exception as e:
                        file_exists = os.path.isfile(file_path)
                        file_size = os.path.getsize(file_path) if file_exists else 0
                        logger.error(f"Ошибка при открытии файла {file_path}: {e}\nФайл существует: {file_exists}\nРазмер: {file_size} байт")
                        await bot.send_message(461493836,
                                               f'❌ Ошибка при открытии файла отчета: {file_path}\n'
                                               f'Файл существует: {file_exists}\n'
                                               f'Размер: {file_size} байт\n'
                                               f'Ошибка: {e}')
                        return
                    sheet = workbook[f'{zone_text} {place_text[:23]}']
                    # Находим столбец с заданиями
                    tasks_column_values = [cell[0] for cell in sheet.iter_rows(min_row=2, min_col=2, values_only=True)
                                           if
                                           cell[0] is not None]
                    task_index = None
                    for i, task_value in enumerate(tasks_column_values):
                        if task_value.strip()[:90] == task_text[:90].strip():
                            task_index = i + 2
                    if task_index is not None:
                        current_date = date_text

                        # Теперь находим индекс строки с датой
                        date_index = None
                        for i, date_value in enumerate(sheet['1'][1:], start=1):
                            if date_value.value == current_date:
                                date_index = i + 1
                                break
                        cell = sheet.cell(column=date_index, row=task_index + 1)
                        if cell.value is not None:
                            current_count = cell.value
                            match_first = re.match(r'=HYPERLINK\("(.*)","(.*)"\)', current_count)
                            url_first, cell_value_first = match_first.groups()
                            new_count = int(cell_value_first) + 1
                        else:
                            new_count = 1
                        cell.value = f'=HYPERLINK("{message_link}","{new_count}")'
                        i = 0
                        for row in range(3, len(tasks_column_values) + 3):
                            cell_value_text = sheet.cell(column=date_index, row=row).value
                            if cell_value_text is not None:
                                match = re.match(r'=HYPERLINK\("(.*)","(.*)"\)', cell_value_text)
                                url, cell_value = match.groups()
                                if cell_value is not None:
                                    i += int(cell_value)
                        percent = (i / (sheet.max_row - 3) * 100)
                        sheet.cell(column=date_index, row=len(tasks_column_values) + 3,
                                   value=f'{percent:.2f}%')
                        percent_cell = sheet.cell(row=len(tasks_column_values) + 3, column=date_index)

                        # Проверка, если значение процента меньше 100
                        if float(percent_cell.value.rstrip('%')) < 100:
                            percent_cell.font = Font(name='Times New Roman', size=14, color='FF3300')
                        else:
                            percent_cell.font = Font(name='Times New Roman', size=14, color='000000')

                            # Получаем текущую дату
                        current_date = datetime.now()

                        # Определяем начало текущего месяца
                        start_date = datetime(current_date.year, int(date_text.split('.')[1]), 1)

                        # Вычисляем количество дней в месяце
                        _, last_day_of_month = calendar.monthrange(current_date.year, int(date_text.split('.')[1]))

                        # Определяем конец текущего месяца
                        end_date = start_date + timedelta(days=last_day_of_month - 1)

                        # Список для хранения периодов по 7 дней
                        periods = []

                        # Делаем цикл по периодам
                        while start_date <= end_date:
                            # Определяем конец текущего периода
                            period_end_date = start_date + timedelta(days=13)

                            # Если конец текущего периода больше конца месяца, обрезаем его
                            if period_end_date > end_date:
                                period_end_date = end_date

                            # Добавляем текущий период в список
                            periods.append((start_date, period_end_date))

                            # Переходим к следующему периоду
                            start_date = period_end_date + timedelta(days=1)
                        sheet_total = workbook['Сводная закрытие']
                        restaurant_name = place_text
                        # Находим соответствующую строку в сводной таблице
                        row_index = 0
                        for row in sheet_total.iter_rows(min_row=3, max_row=sheet_total.max_row, min_col=2, max_col=2):
                            if row[0].value is None:
                                continue
                            if row[0].value[:31] == restaurant_name[:31]:
                                row_index = row[0].row
                                break
                        weekly_average = []
                        # Проходим по периодам
                        column_index = 3
                        if zone_text == 'zal':
                            column_index = 6
                        elif zone_text == 'kitchen':
                            column_index = 3
                        elif zone_text == 'ceh':
                            column_index = 4
                        elif zone_text == 'bar':
                            column_index = 5
                        elif zone_text == 'Le Dome':
                            column_index = 3
                        elif zone_text == 'smoke':
                            column_index = 7
                        elif zone_text == 'karaoke':
                            column_index = 8
                        for period in periods:
                            # Получаем индексы дат за текущий период
                            date_range = [(period[0] + timedelta(days=i)).strftime('%d.%m') for i in range(14) if
                                          period[0] + timedelta(days=i) <= period[1]]
                            # Преобразуем кортеж sheet['1'] в список
                            header_row = list(sheet['1'])
                            header_row_values = [value.value for value in header_row]
                            # Получаем индексы дат за текущий период
                            date_indices = [header_row_values.index(date) + 1 for date in date_range if
                                            date in header_row_values]
                            # Проверяем, есть ли все необходимые данные за текущий период
                            total = sum(
                                float(sheet.cell(row=sheet.max_row, column=date_total).value.rstrip('%')) for date_total
                                in
                                date_indices
                                if
                                sheet.cell(row=sheet.max_row, column=date_total).value is not None)
                            # Вычисляем среднее значение и записываем в сводную таблицу
                            average_percent = round(total / len(date_indices), 2)
                            weekly_average.append(average_percent)

                            sheet_total.cell(row=row_index, column=column_index, value=f'{average_percent:.2f}%')
                            column_index += 6
                            # Теперь находим индекс строки с датой
                        date_index = None
                        current_date_user = date_text
                        for i, date_value in enumerate(sheet_total['1'][1:], start=1):
                            if date_value.value == current_date_user:
                                date_index = i + 1
                                break
                        if zone_text == 'zal':
                            date_index += 3
                        elif zone_text == 'bar':
                            date_index += 2
                        elif zone_text == 'ceh':
                            date_index += 1
                        elif zone_text == 'smoke':
                            date_index += 4
                        elif zone_text == 'karaoke':
                            date_index += 5
                        date_cell = sheet_total.cell(row=row_index, column=date_index)
                        if zone_text == 'zal':
                            date_index -= 3
                        elif zone_text == 'bar':
                            date_index -= 2
                        elif zone_text == 'ceh':
                            date_index -= 1
                        elif zone_text == 'smoke':
                            date_index -= 4
                        elif zone_text == 'karaoke':
                            date_index -= 5
                        for col in sheet.iter_cols(min_row=1, max_row=1, min_col=1, max_col=sheet.max_column):
                            for cell in col:
                                if cell.value == date_text:
                                    sheet_name = f"'{zone_text} {place_text[:23]}'"
                                    date_cell.value = f'=HYPERLINK("#{sheet_name}!{cell.column_letter}2","{percent:.2f}%")'
                                    break

                                break
                        month_total = []
                        for col_index, col in enumerate(
                                sheet_total.iter_cols(min_row=row_index, max_row=row_index, min_col=3, max_col=20),
                                start=3):
                            # Проверяем, соответствует ли индекс столбца или строки индексу зоны
                            if col_index in [8, 14, 20] and row_index in [3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15,
                                                                          16] or \
                                    col_index in [4, 10, 16] and row_index in [3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
                                                                               16] or \
                                    col_index in [7, 13, 19] and row_index in [3, 4, 5, 8, 9, 11, 13, 14, 15, 16] or \
                                    col_index in [6, 12, 18] and row_index in [13, 14, 11] or \
                                    col_index in [3, 9, 15] and row_index in [11] or \
                                    col_index in [5, 11, 17] and row_index in [13, 14, 11]:
                                continue
                            for cell in col:
                                if cell.value is None:
                                    month_total.append(0)
                                else:
                                    month_total.append(float(cell.value.rstrip('%')))
                        sheet_total.cell(row=row_index, column=21, value=f'{sum(month_total) / len(month_total):.2f}%')
                        if sum(month_total) / len(month_total) <= 80:
                            sheet_total.cell(row=row_index, column=22, value=f'Не проходной').font = Font(
                                name='Times New Roman',
                                size=14,
                                color='FF0606')
                        else:
                            sheet_total.cell(row=row_index, column=22, value=f'Проходной').font = Font(
                                name='Times New Roman',
                                size=14,
                                color='19FF06')
                        for col in sheet_total.iter_cols(min_row=row_index, max_row=row_index, min_col=3, max_col=20):
                            for cell in col:
                                cell.font = Font(name='Times New Roman', size=12, bold=True)
                                cell.alignment = Alignment(vertical='center', horizontal='center', wrap_text=True)
                    try:
                        workbook.save(file_path)

                        # Проверяем, нужно ли редактировать сообщение
                        new_caption = f'{caption_text}\n ПРИНЯТО ✅'
                        new_text = f'{caption_text}\n ПРИНЯТО ✅'

                        try:
                            if query.message.caption:
                                # Проверяем, изменилось ли содержимое
                                if query.message.caption != new_caption:
                                    await query.message.edit_caption(caption=new_caption)
                                else:
                                    # Если содержимое не изменилось, просто отвечаем
                                    await query.answer('Задание принято!')
                            else:
                                # Проверяем, изменилось ли содержимое
                                if query.message.text != new_text:
                                    await query.message.edit_text(text=new_text)
                                else:
                                    # Если содержимое не изменилось, просто отвечаем
                                    await query.answer('Задание принято!')
                        except Exception as edit_error:
                            # Если не удалось отредактировать, просто отвечаем
                            logger.warning(f"Не удалось отредактировать сообщение: {edit_error}")
                            await query.answer('Задание принято!')

                    except Exception as e:
                        logger.error(f"Ошибка при сохранении файла {file_path}: {e}")
                        await bot.send_message(461493836,
                                               f'❌ Ошибка при сохранении файла отчета\nФайл: {file_path}\nОшибка: {e}')
                        return
            else:
                await query.answer('У тебя нет доступа к этой кнопке!')
    except Exception as e:
        import traceback
        # Получаем информацию о строке где произошла ошибка
        tb = traceback.extract_tb(e.__traceback__)
        last_traceback = tb[-1]
        line_number = last_traceback.lineno
        filename = last_traceback.filename
        
        logger.error(f"Ошибка в функции confirm_task_close на строке {line_number}: {e}")
        await bot.send_message(461493836, 
                               f'❌ Общая ошибка в функции confirm_task_close\n'
                               f'Файл: {filename}\n'
                               f'Строка: {line_number}\n'
                               f'Ошибка: {e}')
    finally:
        # Закрываем файл если он был открыт
        if workbook is not None:
            try:
                workbook.close()
            except:
                pass


@router.callback_query(lambda c: c.data.startswith('confirm_zone_close'))
async def cancel_task_close(query: CallbackQuery):
    admins = await get_admins()
    try:
        async with file_lock:
            if query.from_user.id in admins:
                if query.message.caption is not None:
                    caption_text = query.message.caption
                else:
                    caption_text = query.message.text
                zone = query.data.split('confirm_zone_close_')[1]
                task_text, date_text, place_text, zone_text, message_link, time_text = extract_text_from_message(
                    caption_text,
                    query.message)
                if zone_text == 'menedjer':
                    zone_text = 'zal'
                timezone = pytz.timezone('Asia/Almaty')
                now = datetime.now(timezone)

                # Корректируем текущую дату
                if now.time() < time2(6, 0):
                    current_datetime = now - timedelta(days=1)
                else:
                    current_datetime = now

                # Обработка date_text
                pattern = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
                match = pattern.match(date_text)
                if match:
                    year, month, day = match.groups()
                    date_text = f"{day}.{month}"
                    message_year = int(year)
                else:
                    message_year = now.year

                # Создаем datetime для сообщения
                message_datetime_str = f"{date_text}.{message_year} {time_text}"
                message_datetime = datetime.strptime(message_datetime_str, "%d.%m.%Y %H:%M:%S")
                message_datetime = timezone.localize(message_datetime)
                message_datetime += timedelta(days=1)
                # Вычисляем разницу во времени
                time_difference = current_datetime - message_datetime

                # Проверка, прошло ли уже более 24 часов
                if time_difference > timedelta(days=1):
                    if time_difference > timedelta(days=1):
                        new_caption = f'{caption_text}\n НЕ ПРИНЯТО ❌'
                        new_text = f'{caption_text}\n НЕ ПРИНЯТО ❌'
                        if query.message.caption:
                            if query.message.caption != new_caption:
                                await query.message.edit_caption(caption=new_caption)
                        else:
                            if query.message.text != new_text:
                                await query.message.edit_text(text=new_text)
                        await query.answer(
                            'Прошло уже больше 24 часов, задание зисчитывается автоматически не принятым!!')
                else:
                    date_obj = datetime.strptime(date_text, "%d.%m")
                    months_genitive = [
                        "", "января", "февраля", "марта", "апреля", "мая", "июня",
                        "июля", "августа", "сентября", "октября", "ноября", "декабря"
                    ]
                    month_name = months_genitive[date_obj.month]
                    year = message_year
                    file_path = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                    # Проверяем старый формат файла (без года)
                    old_file_path = f'Закрытие {month_name} итоговый отчет.xlsx'
                    if not os.path.isfile(file_path) and os.path.isfile(old_file_path):
                        # Переименовываем старый файл в новый формат
                        import shutil
                        shutil.move(old_file_path, file_path)
                        logger.info(f"Переименован файл {old_file_path} в {file_path}")
                    
                    if not os.path.isfile(file_path):
                        logger.info(f"Файл {file_path} не существует, создаем новый")
                        days_checklist_close(file_path)
                        
                        # Проверяем, что файл действительно создался
                        if not os.path.isfile(file_path):
                            error_msg = f"Файл {file_path} не был создан функцией days_checklist_close"
                            logger.error(error_msg)
                            await bot.send_message(461493836, f'❌ {error_msg}')
                            return
                        
                        # Проверяем размер файла
                        file_size = os.path.getsize(file_path)
                        if file_size == 0:
                            error_msg = f"Файл {file_path} пустой (0 байт)"
                            logger.error(error_msg)
                            await bot.send_message(461493836, f'❌ {error_msg}')
                            return
                        
                        logger.info(f"Файл {file_path} успешно создан, размер: {file_size} байт")
                    else:
                        # Создаем резервную копию существующего файла
                        create_backup(file_path)
                    
                    try:
                        logger.info(f"Попытка открыть файл {file_path}")
                        workbook = openpyxl.load_workbook(file_path)
                        logger.info(f"Файл {file_path} успешно открыт")
                    except Exception as e:
                        file_exists = os.path.isfile(file_path)
                        file_size = os.path.getsize(file_path) if file_exists else 0
                        logger.error(f"Ошибка при открытии файла {file_path}: {e}\n ЗОНА\nФайл существует: {file_exists}\nРазмер: {file_size} байт")
                        await bot.send_message(461493836,
                                               f'❌ Ошибка при открытии файла отчета: {file_path}\n'
                                               f'Файл существует: {file_exists}\n'
                                               f'Размер: {file_size} байт\n'
                                               f'Ошибка: {e}\n ЗОНА')
                        return
                    sheet = workbook[f'{zone_text} {place_text[:23]}']
                    # Находим столбец с заданиями
                    tasks_column_values = [cell[0] for cell in sheet.iter_rows(min_row=2, min_col=2, values_only=True)
                                           if
                                           cell[0] is not None]
                    for i, task_value in enumerate(tasks_column_values):
                        if zone in task_value.strip()[:100]:
                            task_index = i + 2
                        else:
                            continue
                        if task_index is not None:
                            current_date = date_text

                            # Теперь находим индекс строки с датой
                            date_index = None
                            for i, date_value in enumerate(sheet['1'][1:], start=1):
                                if date_value.value == current_date:
                                    date_index = i + 1
                                    break
                            cell = sheet.cell(column=date_index, row=task_index + 1)
                            if cell.value is not None:
                                current_count = cell.value
                                match_first = re.match(r'=HYPERLINK\("(.*)","(.*)"\)', current_count)
                                url_first, cell_value_first = match_first.groups()
                                new_count = int(cell_value_first) + 1
                            else:
                                new_count = 1
                            cell.value = f'=HYPERLINK("{message_link}","{new_count}")'
                            i = 0
                            for row in range(3, len(tasks_column_values) + 3):
                                cell_value_text = sheet.cell(column=date_index, row=row).value
                                if cell_value_text is not None:
                                    match = re.match(r'=HYPERLINK\("(.*)","(.*)"\)', cell_value_text)
                                    url, cell_value = match.groups()
                                    if cell_value is not None:
                                        i += int(cell_value)
                            percent = (i / (sheet.max_row - 3) * 100)
                            sheet.cell(column=date_index, row=len(tasks_column_values) + 3,
                                       value=f'{percent:.2f}%')
                            percent_cell = sheet.cell(row=len(tasks_column_values) + 3, column=date_index)
                            # Проверка, если значение процента меньше 100
                            if float(percent_cell.value.rstrip('%')) < 100:
                                percent_cell.font = Font(name='Times New Roman', size=14, color='FF3300')
                            else:
                                percent_cell.font = Font(name='Times New Roman', size=14, color='000000')

                                # Получаем текущую дату
                            current_date = datetime.now()

                            # Определяем начало текущего месяца
                            start_date = datetime(current_date.year, int(date_text.split('.')[1]), 1)

                            # Вычисляем количество дней в месяце
                            _, last_day_of_month = calendar.monthrange(current_date.year, int(date_text.split('.')[1]))

                            # Определяем конец текущего месяца
                            end_date = start_date + timedelta(days=last_day_of_month - 1)

                            # Список для хранения периодов по 7 дней
                            periods = []

                            # Делаем цикл по периодам
                            while start_date <= end_date:
                                # Определяем конец текущего периода
                                period_end_date = start_date + timedelta(days=13)

                                # Если конец текущего периода больше конца месяца, обрезаем его
                                if period_end_date > end_date:
                                    period_end_date = end_date

                                # Добавляем текущий период в список
                                periods.append((start_date, period_end_date))

                                # Переходим к следующему периоду
                                start_date = period_end_date + timedelta(days=1)
                            sheet_total = workbook['Сводная закрытие']
                            restaurant_name = place_text
                            # Находим соответствующую строку в сводной таблице
                            row_index = 0
                            for row in sheet_total.iter_rows(min_row=3, max_row=sheet_total.max_row, min_col=2,
                                                             max_col=2):
                                if row[0].value is None:
                                    continue
                                if row[0].value[:31] == restaurant_name[:31]:
                                    row_index = row[0].row
                                    break
                            weekly_average = []
                            # Проходим по периодам
                            column_index = 3
                            if zone_text == 'zal':
                                column_index = 6
                            elif zone_text == 'kitchen':
                                column_index = 3
                            elif zone_text == 'ceh':
                                column_index = 4
                            elif zone_text == 'bar':
                                column_index = 5
                            elif zone_text == 'Le Dome':
                                column_index = 3
                            elif zone_text == 'smoke':
                                column_index = 7
                            elif zone_text == 'karaoke':
                                column_index = 8
                            for period in periods:
                                # Получаем индексы дат за текущий период
                                date_range = [(period[0] + timedelta(days=i)).strftime('%d.%m') for i in range(14) if
                                              period[0] + timedelta(days=i) <= period[1]]
                                # Преобразуем кортеж sheet['1'] в список
                                header_row = list(sheet['1'])
                                header_row_values = [value.value for value in header_row]
                                # Получаем индексы дат за текущий период
                                date_indices = [header_row_values.index(date) + 1 for date in date_range if
                                                date in header_row_values]
                                # Проверяем, есть ли все необходимые данные за текущий период
                                total = sum(
                                    float(sheet.cell(row=sheet.max_row, column=date_total).value.rstrip('%')) for
                                    date_total
                                    in
                                    date_indices
                                    if
                                    sheet.cell(row=sheet.max_row, column=date_total).value is not None)
                                # Вычисляем среднее значение и записываем в сводную таблицу
                                average_percent = round(total / len(date_indices), 2)
                                weekly_average.append(average_percent)

                                # Записываем результаты в соответствующую строку сводной таблицы
                                sheet_total.cell(row=row_index, column=column_index, value=f'{average_percent:.2f}%')
                                column_index += 6
                                # Теперь находим индекс строки с датой
                            date_index = None
                            current_date_user = date_text
                            for i, date_value in enumerate(sheet_total['1'][1:], start=1):
                                if date_value.value == current_date_user:
                                    date_index = i + 1
                                    break
                            if zone_text == 'zal':
                                date_index += 3
                            elif zone_text == 'bar':
                                date_index += 2
                            elif zone_text == 'ceh':
                                date_index += 1
                            elif zone_text == 'smoke':
                                date_index += 4
                            elif zone_text == 'karaoke':
                                date_index += 5
                            date_cell = sheet_total.cell(row=row_index, column=date_index)
                            if zone_text == 'zal':
                                date_index -= 3
                            elif zone_text == 'bar':
                                date_index -= 2
                            elif zone_text == 'ceh':
                                date_index -= 1
                            elif zone_text == 'smoke':
                                date_index -= 4
                            elif zone_text == 'karaoke':
                                date_index -= 5

                            for col in sheet.iter_cols(min_row=1, max_row=1, min_col=1, max_col=sheet.max_column):
                                for cell in col:
                                    if cell.value == date_text:
                                        sheet_name = f"'{zone_text} {place_text[:23]}'"
                                        date_cell.value = f'=HYPERLINK("#{sheet_name}!{cell.column_letter}2","{percent:.2f}%")'
                                        break

                                    break

                            month_total = []
                            for col_index, col in enumerate(
                                    sheet_total.iter_cols(min_row=row_index, max_row=row_index, min_col=3, max_col=20),
                                    start=3):
                                # Проверяем, соответствует ли индекс столбца или строки индексу зоны
                                if col_index in [8, 14, 20] and row_index in [3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15,
                                                                              16] or \
                                        col_index in [4, 10, 16] and row_index in [3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14,
                                                                                   15, 16] or \
                                        col_index in [7, 13, 19] and row_index in [3, 4, 5, 8, 9, 11, 13, 14, 15, 16] or \
                                        col_index in [6, 12, 18] and row_index in [13, 14, 11] or \
                                        col_index in [3, 9, 15] and row_index in [11] or \
                                        col_index in [5, 11, 17] and row_index in [13, 14, 11]:
                                    continue
                                for cell in col:
                                    if cell.value is None:
                                        month_total.append(0)
                                    else:
                                        month_total.append(float(cell.value.rstrip('%')))
                            sheet_total.cell(row=row_index, column=21,
                                             value=f'{sum(month_total) / len(month_total):.2f}%')
                            if sum(month_total) / len(month_total) <= 80:
                                sheet_total.cell(row=row_index, column=22, value=f'Не проходной').font = Font(
                                    name='Times New Roman',
                                    size=14,
                                    color='FF0606')
                            else:
                                sheet_total.cell(row=row_index, column=22, value=f'Проходной').font = Font(
                                    name='Times New Roman',
                                    size=14,
                                    color='19FF06')
                            for col in sheet_total.iter_cols(min_row=row_index, max_row=row_index, min_col=3,
                                                             max_col=17):
                                for cell in col:
                                    cell.font = Font(name='Times New Roman', size=12, bold=True)
                                    cell.alignment = Alignment(vertical='center', horizontal='center', wrap_text=True)
                            try:
                                workbook.save(file_path)

                                # Проверяем, нужно ли редактировать сообщение
                                new_caption = f'{caption_text}\n ПРИНЯТО ✅'
                                new_text = f'{caption_text}\n ПРИНЯТО ✅'

                                try:
                                    if query.message.caption:
                                        # Проверяем, изменилось ли содержимое
                                        if query.message.caption != new_caption:
                                            await query.message.edit_caption(caption=new_caption)
                                        else:
                                            # Если содержимое не изменилось, просто отвечаем
                                            await query.answer('Задание принято!')
                                    else:
                                        # Проверяем, изменилось ли содержимое
                                        if query.message.text != new_text:
                                            await query.message.edit_text(text=new_text)
                                        else:
                                            # Если содержимое не изменилось, просто отвечаем
                                            await query.answer('Задание принято!')
                                except Exception as edit_error:
                                    # Если не удалось отредактировать, просто отвечаем
                                    logger.warning(f"Не удалось отредактировать сообщение: {edit_error}")
                                    await query.answer('Задание принято!')

                            except Exception as e:
                                logger.error(f"Ошибка при сохранении файла {file_path}: {e}")
                                await bot.send_message(461493836,
                                                       f'❌ Ошибка при сохранении файла отчета\nФайл: {file_path}\nОшибка: {e}')
                                return
            else:
                await query.answer('У тебя нет доступа к этой кнопки!')
    except Exception as e:
        import traceback
        # Получаем информацию о строке где произошла ошибка
        tb = traceback.extract_tb(e.__traceback__)
        last_traceback = tb[-1]
        line_number = last_traceback.lineno
        filename = last_traceback.filename
        
        logger.error(f"Ошибка в функции confirm_zone_close на строке {line_number}: {e}")
        await bot.send_message(461493836, 
                               f'❌ Общая ошибка в функции confirm_zone_close\n'
                               f'Файл: {filename}\n'
                               f'Строка: {line_number}\n'
                               f'Ошибка: {e}')
    finally:
        # Закрываем файл если он был открыт
        if workbook is not None:
            try:
                workbook.close()
            except:
                pass