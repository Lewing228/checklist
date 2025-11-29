import asyncio
import calendar
import json
import locale
import os
import time
import urllib.parse
from collections import deque
from datetime import datetime, timedelta, time as time2
from aiogram import types
import datetime as date
import openpyxl
import pymysql
from aiogram import Router
from aiogram.types import InlineKeyboardMarkup, CallbackQuery
import traceback
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import datetime as dt

from google.oauth2 import service_account
from pymysql.cursors import DictCursor

from data import bot, places_id, places, zone_details
from modules.functions.additional_functions import create_task_buttons, \
    get_user_data_from_db, load_user_data, update_tasks, update_user_data_in_db, create_connection
import logging

logging.basicConfig(level=logging.WARNING)
months_genitive = {
    1: 'января', 2: 'февраля', 3: 'марта', 4: 'апреля',
    5: 'мая', 6: 'июня', 7: 'июля', 8: 'августа',
    9: 'сентября', 10: 'октября', 11: 'ноября', 12: 'декабря'
}
locale.setlocale(locale.LC_TIME, 'ru_RU')
router = Router()
sent_notifications_lock = asyncio.Lock()


async def process_data_and_send(workbook_open, workbook_close):
    # Инициализация переменной для результатов
    results = []
    current_date = date.datetime.now() - timedelta(days=2)
    formated_date = current_date.strftime("%d.%m")
    # Обработка данных по открытию
    for place in places:
        message_text = (f"\n{place}\n\n"
                        f"Дата: {formated_date}\n\n")
        sheet_place_open = workbook_open[place[:31]]
        date_index_open = None
        # Поиск индекса даты для открытия
        for i, date_value in enumerate(sheet_place_open['1'][1:], start=2):
            if date_value.value == formated_date:
                date_index_open = i
                break

        if date_index_open:
            date_cell_open = sheet_place_open.cell(row=sheet_place_open.max_row, column=date_index_open)
            date_cell_open_value = date_cell_open.value if date_cell_open.value else "0"
            message_text += f"Открытие = {date_cell_open_value}\n"
        else:
            message_text += "Открытие = 0\n"

        # Обработка данных по закрытию
        message_text += "Закрытие:\n"
        for zone in zone_details.keys():
            try:
                sheet_name = f'{zone} {place[:23]}'
                sheet_place_close = workbook_close[sheet_name]
                date_index_close = None

                # Поиск индекса даты для закрытия
                for i, date_value in enumerate(sheet_place_close['1'][1:], start=2):
                    if date_value.value == formated_date:
                        date_index_close = i
                        break

                if date_index_close:
                    date_cell_close = sheet_place_close.cell(row=sheet_place_close.max_row, column=date_index_close)
                    date_cell_close_value = date_cell_close.value if date_cell_close.value else "0"
                else:
                    date_cell_close_value = "0"

                message_text += f"{zone} = {date_cell_close_value}\n"
            except:
                continue

        # Добавление результатов в список
        results.append(message_text + "___________________________________\n")

    # Отправка результатов
    total_message = ''.join(text for text in results)
    for id in places_id.values():
        await bot.send_message(id, total_message)
        await bot.send_message(id,
                               'https://drive.google.com/drive/u/0/folders/1Y_jCBcra0-xSZUnwRR5Zs-l-p9_iwMqw?ths=true')
        await asyncio.sleep(1)


# Google Drive API setup
SERVICE_ACCOUNT_FILE = 'checklists-428313-ea86e1758106.json'
GOOGLE_DRIVE_FOLDER_ID = '1Y_jCBcra0-xSZUnwRR5Zs-l-p9_iwMqw'


def authenticate_drive():
    credentials = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE,
        scopes=['https://www.googleapis.com/auth/drive.file', 'https://www.googleapis.com/auth/spreadsheets']
    )
    return build('drive', 'v3', credentials=credentials), build('sheets', 'v4', credentials=credentials)


def find_file_in_drive(drive_service, file_name, folder_id):
    query = f"name='{file_name}' and '{folder_id}' in parents and trashed=false"
    response = drive_service.files().list(
        q=query,
        spaces='drive',
        fields='files(id, name)',
        pageSize=1
    ).execute()
    files = response.get('files', [])
    return files[0] if files else None


def strip_extension(file_name):
    return os.path.splitext(file_name)[0]


def upload_to_drive(file_path: str, file_name: str):
    try:
        drive_service, sheets_service = authenticate_drive()

        # Убираем расширение из имени файла
        base_name = strip_extension(file_name)

        # Поиск существующего файла по базовому имени в указанной папке
        existing_file = find_file_in_drive(drive_service, base_name, GOOGLE_DRIVE_FOLDER_ID)
        if existing_file:
            # Удаляем существующий файл
            drive_service.files().delete(fileId=existing_file['id']).execute()
            print(f"Deleted existing file: {existing_file['name']} (ID: {existing_file['id']})")
        else:
            print("Uploading new file.")

        file_metadata = {
            'name': base_name,  # Используем базовое имя без расширения
            'parents': [GOOGLE_DRIVE_FOLDER_ID],
            'mimeType': 'application/vnd.google-apps.spreadsheet'  # Конвертируем в формат Google Sheets
        }
        media = MediaFileUpload(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            resumable=False
        )

        file = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()

        print(f"File successfully uploaded with ID: {file.get('id')}")
        return file.get('id')
    except Exception as e:
        print(f"An error occurred: {e}")
        return None


async def check_employee():
    try:
        async with sent_notifications_lock:
            current_date = datetime.now() - timedelta(days=1)
            month_name = months_genitive[current_date.month]
            year = current_date.year
            
            # Проверяем и переименовываем старые файлы
            file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
            old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
            if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                import shutil
                shutil.move(old_file_path_open, file_path_open)
            
            file_path_close = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
            old_file_path_close = f'Закрытие {month_name} итоговый отчет.xlsx'
            if not os.path.isfile(file_path_close) and os.path.isfile(old_file_path_close):
                import shutil
                shutil.move(old_file_path_close, file_path_close)
            
            upload_to_drive(file_path_open, file_path_open)
            upload_to_drive(file_path_close, file_path_close)

        connection = create_connection()
        try:
            with connection.cursor() as cursor:
                sql = """
                UPDATE user_data
                SET work_shift = %s, task_queue = %s, current_task = %s, `close` = %s;
                """
                cursor.execute(sql, (False, '[]', None, False))
                connection.commit()
        finally:
            connection.close()
    except Exception as e:
        print(e)


@router.callback_query(lambda c: c.data == 'yes')
@load_user_data
async def work_shift_yes(query: CallbackQuery, user_data):
    if user_data:
        if user_data['close_only']:
            await query.message.answer(
                'У тебя включена опция only_close, если ты будешь открывать смену, то пропиши команду /only_close и выбери "Нет", чтобы тебе приходили задания по открытию (если к этому времени задания должны были появиться, но у тебя была эта опция включена, то выключи эту опцию и жди следующие задания по времени уже)')
            user_data['date'] = datetime.now().strftime('%d.%m')
        else:
            user_data['work_shift'] = True
            user_data['close'] = False
            user_data['date'] = datetime.now().strftime('%d.%m')
            if not user_data['task_queue']:
                await query.message.answer('Сегодня тебе будут приходить задания, ожидай')
            else:
                keyboard_tasks = create_task_buttons(user_data['task_queue'])
                markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                await query.message.answer('Отлично, ты открыл смену')
                await query.message.answer('Вот список заданий, который уже надо начать выполнять!',
                                           reply_markup=markup)
        await query.answer()


@router.callback_query(lambda c: c.data == 'no')
@load_user_data
async def work_shift_no(query: CallbackQuery, user_data):
    user_data['work_shift'] = False
    await query.message.answer('Сегодня я тебя не побеспокою')
    await query.answer()


def parse_time_intervals(time_str):
    # Функция для разбора строк временных интервалов
    intervals = time_str.split('),')
    parsed_intervals = []
    for interval in intervals:
        start_str, end_str = interval.replace('(', '').replace(')', '').split(',')
        start_time = datetime.strptime(start_str.strip(), '%H:%M:%S').time()
        end_time = datetime.strptime(end_str.strip(), '%H:%M:%S').time()
        parsed_intervals.append((start_time, end_time))
    return parsed_intervals


def get_users_with_place(place):
    connection = pymysql.connect(host='91.186.199.107',
                                 user='danilka',
                                 password='12345',
                                 database='users',
                                 cursorclass=DictCursor)  # Используем DictCursor
    try:
        with connection.cursor() as cursor:
            sql = "SELECT user_id FROM user_data WHERE place = %s"
            cursor.execute(sql, (place,))
            result = cursor.fetchall()
            return [row['user_id'] for row in result]
    finally:
        connection.close()


async def check_tasks_schedule(place, sender):
    try:
        selected_file = places.get(place)
        place_id = places_id.get(place)
        wb = openpyxl.load_workbook(selected_file)
        sheet = wb.active
        current_datetime = datetime.now() + timedelta(hours=2)

        # Убираем секунды и микросекунды
        current_time = current_datetime.time().replace(second=0, microsecond=0)
        # Создаем словарь для хранения заданий по времени
        if current_time == time2(6, 0):
            if sender == 0:
                await check_employee()
        if current_time == time2(6, 5):
            if sender == 0:
                current_date = datetime.now() - timedelta(days=2)
                month_name = months_genitive[current_date.month]
                year = current_date.year
                
                # Проверяем и переименовываем старые файлы
                file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                    import shutil
                    shutil.move(old_file_path_open, file_path_open)
                
                file_path_close = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_close = f'Закрытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_close) and os.path.isfile(old_file_path_close):
                    import shutil
                    shutil.move(old_file_path_close, file_path_close)
                
                workbook_open = openpyxl.load_workbook(file_path_open)
                workbook_close = openpyxl.load_workbook(file_path_close)
                await process_data_and_send(workbook_open, workbook_close)
        users_with_place = get_users_with_place(place)
        for user_id in users_with_place:
            user_data = get_user_data_from_db(user_id)
            if user_data['close']:
                task_received_time = user_data['time']
                elapsed_time = time.time() + 7200 - task_received_time
                if elapsed_time >= 10800:
                    await bot.send_message(user_id,
                                           f"Время для замывки закончилось, то что ты не успел выполнить, будет считаться не выполненным ")
                    user_data['current_task'] = None
                    user_data['time'] = time.time() + 7200
                    user_data['task_queue'].clear()
                    user_data['close'] = False
                    update_user_data_in_db(user_id, user_data)

            to_remove = []
            if not user_data['close']:
                for i, task in enumerate(user_data['task_queue']):
                    if datetime.strptime(task[2], '%H.%M').time() < current_datetime.time():
                        to_remove.append(i)
                        for place, id in places_id.items():
                            if place == user_data['place']:
                                if user_data['work_shift'] or user_data['ceh_main']:
                                    tasks_message = '\n\n'.join(
                                        [f'* {task[0]}' for task in user_data['task_queue'][i][0]])
                                    await bot.send_message(id,
                                                           f'<b>{user_data["name"]} не выполнил(-а) следующие задания:</b>\n\n{tasks_message}',
                                                           parse_mode='HTML')
                                for index in sorted(to_remove, reverse=True):
                                    del user_data['task_queue'][index]
                                    user_data['current_task'] = None
                                    update_user_data_in_db(user_id, user_data)
                                    break
                                break

                        keyboard_tasks = create_task_buttons(user_data['task_queue'])
                        markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                        if user_data['work_shift'] or user_data['ceh_main']:
                            user_data['ceh_main'] = False
                            update_user_data_in_db(user_id, user_data)
                            if not user_data['task_queue']:
                                await bot.send_message(user_id, f"Ты не выполнил задания \n\n{tasks_message}\n\n\n",
                                                       reply_markup=markup)
                            else:
                                await bot.send_message(user_id,
                                                       f"Ты не выполнил задания \n\n{tasks_message}\n\n\n<b>Вот задания, которые осталось выполнить тебе</b>",
                                                       reply_markup=markup, parse_mode='HTML')
                        break

        tasks_by_intervals = {}
        for row in sheet.iter_rows(min_row=3, values_only=True):
            task = row[1]
            if task == 'Открытие смены Пекатория Цех' and place == 'OLOVO (Достык)':
                # Filter users based on ceh_main before adding this task to the intervals
                for user_id in users_with_place:
                    user_data = get_user_data_from_db(user_id)
                    if not user_data.get('ceh_main', False):
                        continue
            time_obj = row[2]
            description = row[3]
            count_task = row[4]
            if time_obj:
                time_intervals = parse_time_intervals(time_obj)
                for start_time, end_time in time_intervals:
                    # Сохраняем задание в словаре с ключом, являющимся временным интервалом
                    if (start_time, end_time) in tasks_by_intervals:
                        tasks_by_intervals[(start_time, end_time)].append((task, description, count_task))
                    else:
                        tasks_by_intervals[(start_time, end_time)] = [(task, description, count_task)]
        tasks_added = False
        new_task_data = []
        for (start_time, end_time), tasks in tasks_by_intervals.items():
            if start_time == current_time:
                tasks_added = True
                new_task_data.append([tasks, start_time.strftime('%H.%M'), end_time.strftime('%H.%M')])
        if tasks_added:
            update_tasks(new_task_data, place)
            users_with_place = get_users_with_place(place)
            for user_id in users_with_place:
                user_data = get_user_data_from_db(user_id)
                if (user_data['work_shift'] or user_data['ceh_main']) and (user_data['close_only'] == False):
                    # Уведомление пользователей
                    keyboard_tasks = create_task_buttons(user_data['task_queue'])
                    markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                    await bot.send_message(user_id, 'Были добавлены новые задания', reply_markup=markup)
    except Exception as e:
        traceback.print_exc()
        pass
