import asyncio
import locale
from datetime import datetime, timedelta

import openpyxl
from aiogram import Dispatcher, Router, types
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from aiogram.filters import CommandStart, Command, CommandObject

from modules.checker.checker import check_tasks_schedule, parse_time_intervals
from modules.close.close_restaurant import router as router_close
from modules.open.open_restaurant import router as router_open
from modules.ceh.ceh import router as router_ceh
from modules.checker.checker import router as router_checker
from modules.apply_task_photo.apply_photo import router as router_apply_photo

from data import bot, keyboard_places, \
    keyboard_new_places, places

from modules.functions.additional_functions import get_user_data_from_db, \
    load_user_data, add_user_to_db, create_connection, update_tasks, create_task_buttons
import setproctitle

setproctitle.setproctitle('Almaty')
locale.setlocale(locale.LC_TIME, 'ru_RU')

router = Router()


def user_exists_in_db(user_id):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            sql = "SELECT COUNT(*) FROM user_data WHERE user_id = %s"
            cursor.execute(sql, (user_id,))
            result = cursor.fetchone()
            return result[0] > 0
    finally:
        connection.close()


@router.message(CommandStart())
async def command_start_handler(message: types.Message) -> None:
    user_id = str(message.from_user.id)
    if message.chat.id < 0:
        return
    if user_exists_in_db(user_id):
        await message.answer('Ты уже есть у меня в базе, так что тебе будут приходить напоминания, не волнуйся 🥰')
    else:
        add_user_to_db(user_id)
        restaurant_keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_places)
        document = types.FSInputFile(f'Инструкция.docx')
        await bot.send_document(user_id, document)
        await message.answer(
            '👾 Привет, я бот который будет следить за чек-листами. Выбери из списка ресторан в котором ты работаешь',
            reply_markup=restaurant_keyboard)


@router.callback_query(lambda c: c.data.startswith('place_'))
@load_user_data
async def handle_place_selection(query: CallbackQuery, user_data):
    selected_place = query.data.split('_')[1]

    # Установите выбранное место для пользователя в user_data
    user_data['place'] = selected_place

    await query.message.answer('Теперь напиши как тебя зовут ФИО')
    user_data['state'] = 'input'
    await query.answer()


@router.message(lambda message: (data := get_user_data_from_db(str(message.from_user.id))) is not None and data.get('state') == 'input')
@load_user_data
async def save_name(message: types.Message, user_data):
    if message.chat.id < 0:
        return
    user_data['name'] = message.text  # Сохраняем имя в словаре
    await message.answer(f"✅ {message.text}, молодец, теперь тебе будут приходить уведомления о чеклистах")
    await message.answer(f"{message.text}, Также ознакомься с <b>Базой знаний</b>\n\n"
                         f"https://drive.google.com/drive/folders/1Lyos0GEHxvSaCPKPdcLYboP2M8_KCJT_?usp=sharing",
                         parse_mode='HTML')
    kb = [[InlineKeyboardButton(
        text='Да',
        callback_data=f"yes"
    )], [InlineKeyboardButton(
        text='Нет',
        callback_data=f"no"
    )]]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
    await message.answer(f'Сегодня твоя смена? Если да, то выбери "Да", иначе "Нет"',
                         reply_markup=keyboard)
    await message.answer(f"Если ты будешь только закрывать смену, то пропиши команду /only_close",
                         parse_mode='HTML')
    user_data['state'] = None


@router.message(Command('job'))
async def place_reselection(message: types.Message):
    if message.chat.id < 0:
        return
    if message.chat.type != 'group':
        restaurant_keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_new_places)
        await message.answer(
            'Если ты в другом ресторане, то выбери в каком!',
            reply_markup=restaurant_keyboard)


@router.message(Command('open'))
async def place_reselection(message: types.Message):
    if message.chat.id < 0:
        return
    kb = [[InlineKeyboardButton(
        text='Да',
        callback_data=f"yes"
    )], [InlineKeyboardButton(
        text='Нет',
        callback_data=f"no"
    )]]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
    await message.answer(f'Сегодня твоя смена? Если да, то выбери "Да", иначе "Нет"',
                         reply_markup=keyboard)


@router.message(Command('only_close'))
async def place_reselection(message: types.Message):
    if message.chat.id < 0:
        return
    if message.chat.type != 'group':
        kb = [[InlineKeyboardButton(
            text='Да',
            callback_data="close_only_yes"
        )], [InlineKeyboardButton(
            text='Нет',
            callback_data="close_only_no"
        )]]
        keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
        await message.answer(
            'Ты будешь только закрывать смену?',
            reply_markup=keyboard)


@router.callback_query(lambda c: c.data == 'close_only_yes')
@load_user_data
async def place_select(query: CallbackQuery, user_data):
    user_data['close_only'] = True
    await query.message.answer('Отлично, для того чтобы начать закрытие, тебе нужно будет прописать команду /close '
                               'мне, но только тогда, когда ты закрываешь смену, лишний раз не беспокой)')
    await query.answer()


@router.callback_query(lambda c: c.data == 'close_only_no')
@load_user_data
async def place_select(query: CallbackQuery, user_data):
    user_data['close_only'] = False
    await query.message.delete()
    await query.answer()


@router.callback_query(lambda c: c.data.startswith('place2_'))
@load_user_data
async def place_select(query: CallbackQuery, user_data):
    selected_place = query.data.split('_')[1]

    # Установите выбранное место для пользователя в user_data
    user_data['place'] = selected_place
    user_data['current_task'] = None
    user_data['task_queue'] = []

    await query.message.answer(
        f'Отлично, теперь тебе будут приходить задания по чеклисту {user_data["place"]}')
    await query.answer()


def load_tasks_from_excel(file_path):
    wb = openpyxl.load_workbook(file_path)
    sheet = wb.active
    tasks_by_intervals = {}
    for row in sheet.iter_rows(min_row=3, values_only=True):
        task = row[1]
        time_obj = row[2]
        description = row[3]
        count_task = row[4]
        if time_obj:
            time_intervals = parse_time_intervals(time_obj)
            for start_time, end_time in time_intervals:
                if (start_time, end_time) in tasks_by_intervals:
                    tasks_by_intervals[(start_time, end_time)].append((task, description, count_task))
                else:
                    tasks_by_intervals[(start_time, end_time)] = [(task, description, count_task)]
    return tasks_by_intervals


def create_start_time_buttons(start_times):
    keyboard_times = []
    for start_time in start_times:
        button_text = start_time.strftime('%H:%M')
        keyboard_times.append([InlineKeyboardButton(
            text=button_text,
            callback_data=f"time_{start_time.strftime('%H:%M')}"
        )])
    return keyboard_times


async def send_task_buttons(user_id, place, selected_time=None):
    selected_file = places.get(place)
    tasks_by_intervals = load_tasks_from_excel(selected_file)
    user_data = get_user_data_from_db(user_id)
    if not user_data['work_shift']:
        await bot.send_message(user_id, 'Для добавления заданий необходимо открыть смену.')
        return
    if selected_time is None:
        start_times = sorted(set(start_time for start_time, _ in tasks_by_intervals.keys()))
        keyboard_times = create_start_time_buttons(start_times)
        markup = InlineKeyboardMarkup(inline_keyboard=keyboard_times)
        await bot.send_message(user_id, 'Выберите время начала задания:', reply_markup=markup)
    else:
        current_datetime = datetime.now() + timedelta(hours=2)
        current_time = current_datetime.time().replace(second=0, microsecond=0)
        new_task_data = []
        tasks_added = False

        for (start_time, end_time), tasks in tasks_by_intervals.items():
            if start_time == selected_time and end_time > current_time and start_time < current_time:
                tasks_added = True
                new_task_data.append([tasks, start_time.strftime('%H.%M'), end_time.strftime('%H.%M')])

        if tasks_added:
            update_tasks(new_task_data, place)
            user_data = get_user_data_from_db(user_id)
            if user_data is None:
                return
            if user_data['work_shift'] and not user_data['close_only']:
                keyboard_tasks = create_task_buttons(user_data['task_queue'])
                markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                await bot.send_message(user_id,
                                       'Были добавлены новые задания\n\nЕсли какие-то задания не добавились, значит время на их выполнение закончилось или еще не началось',
                                       reply_markup=markup)
        else:
            await bot.send_message(user_id,
                                   'Для заданий на это время, истекло время выполнения, либо еще не началось\nВыберите другое время')


@router.message(Command('tasks'))
async def handle_tasks_command(message: types.Message):
    user_id = message.from_user.id
    place = get_user_data_from_db(user_id)['place']
    await send_task_buttons(user_id, place)


def is_admin(user_id):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            sql = "SELECT COUNT(*) FROM admins WHERE admin_id = %s"
            cursor.execute(sql, (user_id,))
            result = cursor.fetchone()
            return result[0] > 0
    finally:
        connection.close()

def add_admin_to_db(admin_id):
    connection = create_connection()
    try:
        with connection.cursor() as cursor:
            # Проверяем, существует ли администратор с таким ID
            sql_check = "SELECT COUNT(*) FROM admins WHERE admin_id = %s"
            cursor.execute(sql_check, (admin_id,))
            result = cursor.fetchone()
            if result[0] > 0:
                return False  # Администратор уже существует

            # Вставляем нового администратора
            sql_insert = "INSERT INTO admins (admin_id) VALUES (%s)"
            cursor.execute(sql_insert, (admin_id,))
            connection.commit()
            return True
    finally:
        connection.close()

@router.message(Command('add'))
async def handle_admin_command(message: types.Message, command: CommandObject):
    user_id = str(message.from_user.id)
    args = command.args

    # Проверяем, является ли пользователь администратором
    if not is_admin(user_id):
        await message.reply("У вас нет прав для выполнения этой команды.")
        return

    # Проверяем, переданы ли аргументы
    if not args:
        await message.reply("Пожалуйста, укажите ID администратора после команды /add")
        return

    new_admin_id = args.strip()

    # Проверяем, является ли введенный ID числом
    if not new_admin_id.isdigit():
        await message.reply("ID администратора должен быть числом.")
        return

    # Добавляем нового администратора
    if add_admin_to_db(new_admin_id):
        await message.reply(f"Пользователь с ID {new_admin_id} добавлен как администратор.")
    else:
        await message.reply(f"Пользователь с ID {new_admin_id} уже является администратором.")


@router.callback_query(lambda c: c.data.startswith('time_'))
async def handle_time_selection(callback_query: types.CallbackQuery):
    selected_time = datetime.strptime(callback_query.data.split('_')[1], '%H:%M').time()
    user_id = callback_query.from_user.id
    place = get_user_data_from_db(user_id)['place']
    await send_task_buttons(user_id, place, selected_time)


async def wait_for_next_minute():
    """Ожидание до начала следующей минуты."""
    now = datetime.now()
    next_minute = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    wait_seconds = (next_minute - now).total_seconds()
    await asyncio.sleep(wait_seconds)


async def reminder_loop():
    # Сначала ждём до начала следующей минуты
    await wait_for_next_minute()

    while True:
        sender = 0
        for place in places.keys():
            await check_tasks_schedule(place, sender)
            sender += 1

        # Ждём до начала следующей минуты
        await wait_for_next_minute()


async def delete_old_tasks():
    # Сначала ждём до начала следующего часа
    await wait_for_next_minute()

    while True:
        now = datetime.now()
        if now.minute == 0:  # Проверяем только в начале каждого часа
            connection = create_connection()
            with connection.cursor() as cursor:
                sql_delete_old = '''
                    DELETE FROM tasks WHERE created_at < NOW() - INTERVAL 1 DAY
                '''
                cursor.execute(sql_delete_old)
                connection.commit()
            connection.close()

        # Ждём до начала следующей минуты
        await wait_for_next_minute()

async def main():
    dp = Dispatcher()
    dp.include_router(router)
    dp.include_router(router_close)
    dp.include_router(router_open)
    dp.include_router(router_ceh)
    dp.include_router(router_checker)
    dp.include_router(router_apply_photo)
    asyncio.create_task(reminder_loop())
    asyncio.create_task(delete_old_tasks())
    await dp.start_polling(bot)


if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())
