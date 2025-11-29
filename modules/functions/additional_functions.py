import json
import locale
from collections import deque
from datetime import datetime
from functools import wraps

import pymysql
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from data import places_id, bot, zone_details

locale.setlocale(locale.LC_TIME, 'ru_RU')
ENCODING = "utf-8"


def create_connection():
    connection = pymysql.connect(host='91.186.199.107',
                                 user='danilka',
                                 password='12345',
                                 database='users')
    return connection


def save_task_to_db(user_id, user_name, task_text, group_id, message_id):
    connection = create_connection()
    with connection.cursor() as cursor:
        sql = '''
            INSERT INTO tasks (user_id, user_name, task_text, group_id, message_id)
            VALUES (%s, %s, %s, %s, %s)
        '''
        cursor.execute(sql, (user_id, user_name, task_text, group_id, message_id))
    connection.commit()
    connection.close()

def init_db():
    connection = create_connection()
    with connection.cursor() as cursor:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT NOT NULL,
                user_name VARCHAR(255),
                task_text TEXT,
                group_id BIGINT,
                message_id BIGINT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP  -- Время добавления задания
            )
        ''')
    connection.commit()
    connection.close()

init_db()

import aiomysql


async def get_admins():
    conn = await aiomysql.connect(
        host='91.186.199.107',
        user='danilka',
        password='12345',
        db='users'  # замените на название вашей базы данных
    )
    try:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT admin_id FROM admins")
            result = await cursor.fetchall()
            admins = [row[0] for row in result]
    finally:
        conn.close()
    return admins


def load_user_data(func):
    @wraps(func)
    async def wrapper(query, *args, **kwargs):
        if isinstance(query, list):
            # Обработка случая, когда query является списком сообщений
            user_id = str(query[0].from_user.id)
        else:
            # Обработка обычного случая с CallbackQuery
            user_id = str(query.from_user.id)

        user_data = get_user_data_from_db(user_id)
        if not user_data:
            if isinstance(query, list):
                await query[0].answer("Ошибка: не удалось загрузить данные пользователя.")
            else:
                await query.message.answer("Ошибка: не удалось загрузить данные пользователя.")
            return

        result = await func(query, user_data, *args, **kwargs)
        update_user_data_in_db(user_id, user_data)
        return result

    return wrapper


def update_user_data_in_db(user_id, user_data):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            sql = """
                REPLACE INTO user_data (user_id, place, time, current_task, work_shift, close, date, task_queue, close_only, state, name, zal, bar, kitchen,ceh, smoke, karaoke, `Le Dome`, Пекатория, subzone, ceh_main, menedjer)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """

            task_queue_json = json.dumps([list(task) for task in user_data['task_queue']])
            cursor.execute(sql, (
                user_id, user_data['place'], user_data['time'], user_data['current_task'], user_data['work_shift'],
                user_data['close'], user_data['date'], task_queue_json, user_data['close_only'], user_data['state'],
                user_data['name'], user_data['zal'], user_data['bar'], user_data['kitchen'], user_data['ceh'],user_data['smoke'],
                user_data['karaoke'], user_data['Le Dome'], user_data['Пекатория'], user_data['subzone'], user_data['ceh_main'], user_data['menedjer']
            ))
            connection.commit()
    finally:
        connection.close()


def update_tasks(task_queue, place):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            # Получаем всех пользователей на месте
            sql_select_users = """
                SELECT user_id, task_queue
                FROM user_data
                WHERE place = %s AND close_only = %s AND `close` = %s;
            """
            cursor.execute(sql_select_users, (place, False, False))
            users = cursor.fetchall()
            for user in users:
                user_id = user[0]
                user_task_queue_json = user[1]
                if user_task_queue_json:
                    current_task_queue = json.loads(user_task_queue_json)
                    if not isinstance(current_task_queue, list):
                        current_task_queue = []
                else:
                    current_task_queue = []
                # Добавляем новые задания к текущей очереди пользователя
                current_task_queue.extend(task_queue)
                # Обновляем задания в базе данных для этого пользователя
                task_queue_json = json.dumps(current_task_queue)
                sql_update = """
                    UPDATE user_data
                    SET task_queue = %s
                    WHERE user_id = %s;
                """
                cursor.execute(sql_update, (task_queue_json, user_id))
            connection.commit()
    finally:
        connection.close()


def get_user_data_from_db(user_id):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            sql = "SELECT * FROM user_data WHERE user_id=%s"
            cursor.execute(sql, (user_id,))
            result = cursor.fetchone()
            if result:
                user_data = {
                    'user_id': result[0],
                    'place': result[1],
                    'time': result[2],
                    'current_task': result[3],
                    'work_shift': result[4],
                    'close': result[5],
                    'date': result[6],
                    'task_queue': deque(json.loads(result[7])),
                    'close_only': result[8],
                    'state': result[9],
                    'name': result[10],
                    'zal': result[11],
                    'bar': result[12],
                    'kitchen': result[13],
                    'ceh': result[14],  # Добавляем 'ceh' после 'kitchen'
                    'smoke': result[15],
                    'karaoke': result[16],
                    'Le Dome': result[17],
                    'Пекатория': result[18],
                    'subzone': result[19],
                    'ceh_main': result[20],
                    'menedjer': result[21],
                }
                return user_data
            return None
    finally:
        connection.close()


def add_user_to_db(user_id, place=None, time=1, current_task=None, work_shift=False,
                   close=False, date=None, task_queue=None, close_only=False):
    if date is None:
        date = datetime.now().strftime('%d.%m')
    if task_queue is None:
        task_queue = []
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            sql = """
            INSERT INTO user_data (user_id, place, time, current_task, work_shift, close, date, task_queue, close_only)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql, (
                user_id, place, time, current_task, work_shift, close, date, json.dumps(task_queue), close_only))
            connection.commit()
    finally:
        connection.close()


def extract_text_from_message(message_text, message):
    lines = message_text.split('\n')

    # Переменные для хранения извлеченных данных
    task_text = None
    date_text = None
    time_text = None
    place_text = lines[1]
    for place, id in places_id.items():
        if place == place_text:
            sent_message_id = message.message_id
            message_link = f'https://t.me/c/{str(id).replace("-100", "")}/{sent_message_id}'
            break

    zone_text = None
    # Проходим по каждой строке
    for line in lines:
        # Проверяем, начинается ли строка с "Выполнил задание:"
        if line.startswith("Выполнил задание:"):
            # Извлекаем текст после ":"
            task_text = line.split(":", 1)[1].strip()
        # Проверяем, начинается ли строка с "Дата:"
        elif line.startswith("Дата:"):
            # Извлекаем текст после ":"
            date_text = line.split(":", 1)[1].strip()
        elif line.startswith("Время:"):
            # Извлекаем текст после ":"
            time_text = line.split(":", 1)[1].strip()
        elif line.startswith("Зона:"):
            # Извлекаем текст после ":"
            zone_text = line.split(":", 1)[1].strip().split(' (')[0]

    return task_text, date_text, place_text, zone_text, message_link, time_text


def create_task_buttons(task_queue):
    keyboard_tasks = []
    for task_block in task_queue:
        tasks, start_time, end_time = task_block[0], task_block[1], task_block[2]
        for task_descriptions in task_block[0]:
            button_text = f"{task_descriptions[0][:18]} до {end_time}"
            keyboard_tasks.append([InlineKeyboardButton(
                text=button_text,
                callback_data=f"task_{task_descriptions[0][:25]}"
            )])

    return keyboard_tasks


def create_task_buttons_close(task_queue):
    keyboard_tasks = []
    for task_block in task_queue:
        button_text = f"{task_block[0][:25]}"
        keyboard_tasks.append([InlineKeyboardButton(
            text=button_text,
            callback_data=f"task_close_{task_block[0][:18]}"
        )])

    return keyboard_tasks


async def change_task(user_data):
    found = False
    if isinstance(user_data['task_queue'], str):
        user_data['task_queue'] = json.loads(user_data['task_queue'])
    for i, task in enumerate(user_data['task_queue']):
        if user_data['close']:
            main_task = task[0]
            if main_task.startswith(user_data['current_task']):
                del user_data['task_queue'][i]
                user_data['current_task'] = None
                found = True
        else:
            for j, subtask in enumerate(task[0]):
                main_task = subtask[0]  # Описание задачи
                if main_task.startswith(user_data['current_task']):
                    # Задание найдено, теперь нужно его удалить
                    del user_data['task_queue'][i][0][j]
                    if not user_data['task_queue'][i][0]:
                        del user_data['task_queue'][i]
                    user_data['current_task'] = None
                    found = True
                    break
        if found:
            if len(user_data['task_queue']) == 0:
                if user_data['close']:
                    zone_names = {
                        'zal': 'Зал',
                        'bar': 'Бар',
                        'kitchen': 'Кухня',
                        'ceh': 'Цех',
                        'smoke': 'Кальянная',
                        'karaoke': 'Караоке',
                        'Le Dome': 'Le Dome',
                        'Пекатория': 'Пекатория',
                        'menedjer': 'Менеджер'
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
                    kb.append([InlineKeyboardButton(
                        text='Завершить замывку',
                        callback_data='close_restaurant_done'
                    )])

                    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

                    await bot.send_message(user_data['user_id'],
                                           f"<b>Задания для этой подзоны закончились, выбирай следующую</b>",
                                           reply_markup=keyboard,
                                           parse_mode='HTML')
                else:
                    await bot.send_message(user_data['user_id'], f"✅ Заданий нет на это время, жди следующие",
                                           parse_mode='HTML')
                user_data['current_task'] = None
                # Очистите текущее задание
                user_data['task_queue'] = []
            else:
                if user_data['close']:
                    keyboard_tasks = create_task_buttons_close(user_data['task_queue'])
                else:
                    keyboard_tasks = create_task_buttons(user_data['task_queue'])
                markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                await bot.send_message(user_data['user_id'], 'Выбери следующее задание для выполнения',
                                       reply_markup=markup)
            break
