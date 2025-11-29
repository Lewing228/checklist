import asyncio
import calendar
import logging
import locale
import re
import os
from datetime import timedelta, datetime, time as time2
import pytz
import openpyxl
from aiogram import Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.workbook import Workbook

from data import count_tasks, places, places_id, bot
from modules.functions.additional_functions import extract_text_from_message, \
    change_task, load_user_data, get_admins, save_task_to_db, create_connection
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
        asyncio.create_task(bot.send_message(461493836, f'❌ Ошибка при создании резервной копии\nФайл: {os.path.basename(file_path)}\nОшибка: {e}'))
    return None

def generate_total_weekly_report(workbook):
    sheet = workbook.create_sheet(title='Сводная')
    sheet.cell(row=1, column=3, value='1 - 7.').alignment = Alignment(horizontal='center',
                                                                      vertical='center',
                                                                      wrap_text=True)
    sheet.cell(row=1, column=4, value='8 - 14.').alignment = Alignment(horizontal='center',
                                                                       vertical='center',
                                                                       wrap_text=True)
    sheet.cell(row=1, column=5, value='15 - 21.').alignment = Alignment(horizontal='center',
                                                                        vertical='center',
                                                                        wrap_text=True)
    sheet.cell(row=1, column=6, value='22 - 28.').alignment = Alignment(horizontal='center',
                                                                        vertical='center',
                                                                        wrap_text=True)
    sheet.cell(row=1, column=7, value='29 - (30-31).').alignment = Alignment(horizontal='center',
                                                                             vertical='center',
                                                                             wrap_text=True)
    sheet.cell(row=1, column=8, value='Ежемесячно чек лист открытия %').alignment = Alignment(horizontal='center',
                                                                                              vertical='center',
                                                                                              wrap_text=True)
    sheet.cell(row=1, column=9,
               value='Шкала 1-74% - Провал Штраф 30 000тг\nШкала 75-89% - Проходной\nШкала 90-100% премия').alignment = Alignment(
        horizontal='center', vertical='center',
        wrap_text=True)
    sheet.cell(row=1, column=10, value='Вкладка ежедневных отчетов от куда берутся данные ').alignment = Alignment(
        horizontal='center', vertical='center',
        wrap_text=True)
    sheet.cell(row=2, column=3, value='Cредний балл').alignment = Alignment(
        horizontal='center', vertical='center',
        wrap_text=True)
    sheet.cell(row=2, column=8, value='Cредний балл').alignment = Alignment(
        horizontal='center', vertical='center',
        wrap_text=True)
    # Добавление информации о каждом ресторане
    current_row = 3  # начало с третьей строки
    current_date = datetime.now().replace(day=1)  # Start from the first day of the month
    days_in_month = (current_date.replace(month=current_date.month % 12 + 1, day=1) - timedelta(days=1)).day
    for i in range(days_in_month):
        date_cell = sheet.cell(row=2, column=i + 11, value=current_date.strftime('%d.%m'))
        set_borders(date_cell, max_row=days_in_month + 2, max_col=days_in_month + 2)
        current_date += timedelta(days=1)

    for place in places:
        # Записываем название ресторана
        sheet.cell(row=current_row, column=2, value=place).alignment = Alignment(wrap_text=True)
        sheet.cell(row=current_row, column=1, value=current_row - 2).alignment = Alignment(wrap_text=True)
        # Добавляем отступ в 6 строк
        current_row += 1
    sheet.column_dimensions['B'].width = 30
    sheet.column_dimensions['G'].width = 20
    sheet.column_dimensions['H'].width = 20
    sheet.column_dimensions['I'].width = 25
    sheet.column_dimensions['J'].width = 25
    for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, min_col=1, max_col=sheet.max_column):
        for cell in row:
            cell.border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'),
                                 bottom=Side(style='thin'))
            cell.font = Font(name='Times New Roman', size=12)
    sheet.freeze_panes = sheet.cell(row=2, column=3)
    sheet.merge_cells(start_row=2, start_column=3, end_row=2, end_column=7)


def days_checklist(file_path):
    # Создайте и сохраните данные в одном Excel-файле с разными листами
    temp_file_path = file_path
    # Создаем рабочую книгу
    workbook = Workbook()

    # Удаляем первый лист "Sheet"
    default_sheet = workbook.active
    workbook.remove(default_sheet)
    generate_total_weekly_report(workbook)
    for place in places:
        # Оставляем только один цикл по файлам мест
        file_path = places.get(place)  # Получите путь к файлу для нужного места
        wb = openpyxl.load_workbook(file_path)
        sheet = wb.active
        worksheet = workbook.create_sheet(title=place[:31])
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
        # Копируем данные из существующего листа в новый лист
        for row_index, row in enumerate(filter(lambda x: any(x), sheet.iter_rows(min_row=3, values_only=True)),
                                        start=3):
            task = row[1]
            tasks.append(task)
            task_cell = worksheet.cell(row=row_index, column=2, value=task[:60])
            set_borders(task_cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)

        worksheet.merge_cells(start_row=1, start_column=1, end_row=2, end_column=1)
        worksheet.merge_cells(start_row=1, start_column=2, end_row=2, end_column=2)
        worksheet.merge_cells(start_row=len(tasks) + 3, start_column=1, end_row=len(tasks) + 3, end_column=2)
        for i in range(len(tasks)):
            number_cell = worksheet.cell(row=i + 3, column=1, value=i + 1)
            set_borders(number_cell, max_row=len(tasks) + 3, max_col=days_in_month + 2)

        header_number_cell = worksheet.cell(row=1, column=1, value="№")
        header_task_cell = worksheet.cell(row=1, column=2, value="Задачи")
        header_task_cell.value = f'=HYPERLINK("#\'Сводная\'!A1", "Задачи")'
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


@router.callback_query(lambda c: c.data.startswith('task_'))
@load_user_data
async def complete_task(query: CallbackQuery, user_data):
    if user_data['work_shift'] or user_data['ceh_main']:
        if not user_data['task_queue']:
            await query.message.delete()
            return
        selected_task = query.data.split('_')[1]

        found = False
        kb = [[InlineKeyboardButton(
            text='Да',
            callback_data=f"yes_task_{selected_task}"
        )], [InlineKeyboardButton(
            text='Нет',
            callback_data=f"no_task"
        )]
        ]
        keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

        for task in user_data['task_queue']:
            for subtask in task[0]:  # предполагается что task[0] это список подзадач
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
    else:
        await query.message.answer(
            f'Ой, а ты не указывал что сегодня твоя смена, вернись к моему сообщению про смену и нажми "Да"',
            parse_mode='HTML')


@router.callback_query(lambda c: c.data.startswith('yes_task_'))
@load_user_data
async def yes_task(query: CallbackQuery, user_data):
    selected_task = query.data.split('_')[2]
    found = False
    for task in user_data['task_queue']:
        for subtask in task[0]:  # предполагается что task[0] это список подзадач
            main_task = subtask[0]  # Описание задачи
            description = subtask[1]
            count_task = subtask[2]
            if main_task.startswith(selected_task):
                kb = [[InlineKeyboardButton(
                    text='Не актуально!',
                    callback_data=f"no_actual"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                user_data['current_task'] = main_task
                await query.message.edit_text(f'Отлично, давай выполним задание {main_task}\n\n'
                                              f'Тебе нужно сделать {description}\n\n'
                                              f'Количество фото: <b><u>{count_task}</u></b>', reply_markup=keyboard,
                                              parse_mode='HTML')
                found = True
                break
        if found:
            break


@router.callback_query(lambda c: c.data.startswith('no_task'))
async def no_task(query: CallbackQuery):
    await query.message.delete()


reasons = [
    'Нет поломок',
    'Банкет',
    'Нет такой станции',
    'Не выданы хоз товары',
    '1 этаж не работает',
    'Балкон не работает',
    'Нет персонала'
]


@router.callback_query(lambda c: c.data.startswith('no_actual'))
@load_user_data
async def no_actual(query: CallbackQuery, user_data):
    if user_data['current_task'] is None:
        await query.message.delete()
        return
    kb = [[InlineKeyboardButton(text=reason, callback_data=f"reason_{i}")] for i, reason in enumerate(reasons)]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)

    await query.message.edit_text("Выбери причину неактуальности задания:", reply_markup=keyboard)


@router.callback_query(lambda c: c.data.startswith('reason_'))
@load_user_data
async def select_reason(query: CallbackQuery, user_data):
    reason_index = int(query.data.split('_')[1])
    reason = reasons[reason_index]

    if user_data['current_task'] is None:
        await query.message.delete()
        return

    await query.message.edit_text(
        f'Отлично, ты выполнил задание: {user_data["current_task"]}\nПричина неактуальности: {reason}')

    if not user_data['close']:
        caption = ('---------------------------------------------------------------------\n'
                   f'<b>{user_data["place"]}</b>\n'
                   f'{user_data["name"]}\n'
                   f'<b>Выполнил задание:</b> {user_data["current_task"]}\n'
                   f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                   f'<b>Дата:</b> {user_data["date"]}\n\n'
                   f'<b>ЗАДАНИЕ НЕ АКТУАЛЬНО</b>\n'
                   f'<b>Причина:</b> {reason}\n'
                   f'---------------------------------------------------------------------')
        kb = [[InlineKeyboardButton(
            text='✅ Принято!',
            callback_data=f"confirm_task"
        )], [InlineKeyboardButton(
            text='❌ Не принято!',
            callback_data=f"cancel_task"
        )]]
        keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
        for place, id in places_id.items():
            if place == user_data['place']:
                task_message = await bot.send_message(id, caption, parse_mode='HTML', reply_markup=keyboard)
                save_task_to_db(
                    user_id=user_data['user_id'],
                    user_name=query.message.from_user.full_name,
                    task_text=user_data["current_task"],
                    group_id=id,
                    message_id=task_message.message_id
                )
        if user_data['current_task'] == 'Открытие смены Пекатория Цех':
            user_data['ceh_main'] = False
    if user_data.get('task_queue'):
        await change_task(user_data)


@router.callback_query(lambda c: c.data == 'cancel_task')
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

                        # Отправляем сообщение пользователю со ссылкой на замечание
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


file_lock = asyncio.Lock()


@router.callback_query(lambda c: c.data == 'confirm_task')
async def confirm_task(query: CallbackQuery):
    workbook = None
    try:
        async with file_lock:
            admins = await get_admins()
            if query.from_user.id in admins:
                if query.message.caption is not None:
                    caption_text = query.message.caption
                else:
                    caption_text = query.message.text

                task_text, date_text, place_text, zone_text, message_link, time_text = extract_text_from_message(
                    caption_text,
                    query.message)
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
                    new_caption = f'{caption_text}\n НЕ ПРИНЯТО ❌'
                    new_text = f'{caption_text}\n НЕ ПРИНЯТО ❌'
                    if query.message.caption:
                        if query.message.caption != new_caption:
                            await query.message.edit_caption(caption=new_caption)
                    else:
                        if query.message.text != new_text:
                            await query.message.edit_text(text=new_text)
                    await query.answer('Прошло уже больше 24 часов, задание зисчитывается автоматически не принятым!!')
                else:
                    date_obj = datetime.strptime(date_text, "%d.%m")
                    months_genitive = [
                        "", "января", "февраля", "марта", "апреля", "мая", "июня",
                        "июля", "августа", "сентября", "октября", "ноября", "декабря"
                    ]
                    month_name = months_genitive[date_obj.month]
                    year = message_year
                    file_path = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                    # Проверяем старый формат файла (без года)
                    old_file_path = f'Открытие {month_name} итоговый отчет.xlsx'
                    if not os.path.isfile(file_path) and os.path.isfile(old_file_path):
                        # Переименовываем старый файл в новый формат
                        import shutil
                        shutil.move(old_file_path, file_path)
                        logger.info(f"Переименован файл {old_file_path} в {file_path}")
                    
                    if not os.path.isfile(file_path):
                        days_checklist(file_path)
                    else:
                        # Создаем резервную копию существующего файла
                        create_backup(file_path)
                    try:
                        workbook = openpyxl.load_workbook(file_path)
                    except Exception as e:
                        logger.error(f"Ошибка при открытии файла {file_path}: {e}")
                        await bot.send_message(461493836, f'❌ Ошибка при открытии файла отчета: {file_path}\nОшибка: {e}')
                        return
                    sheet = workbook[place_text[:31]]
                    place_count = place_text

                    # Находим столбец с заданиями
                    tasks_column_values = [cell[0] for cell in sheet.iter_rows(min_row=2, min_col=2, values_only=True)
                                           if
                                           cell[0] is not None]
                    task_index = None
                    for i, task_value in enumerate(tasks_column_values):
                        if task_value.strip()[:59] == task_text[:59]:
                            task_index = i + 2
                    percent = None
                    if task_index is not None:
                        current_date = date_text

                        # Теперь находим индекс строки с датой
                        date_index = None
                        for i, date_value in enumerate(sheet['1'][1:], start=1):
                            if date_value.value == current_date:
                                date_index = i + 1
                                break
                        cell = sheet.cell(column=date_index, row=task_index + 1)
                        # Получаем текущее количество выполнений задания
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
                        percent = (i / count_tasks[place_count] * 100)
                        sheet.cell(column=date_index, row=len(tasks_column_values) + 3,
                                   value=f'{percent:.2f}%')

                        # Предположим, что вы хотите изменить стиль ячейки, содержащей процент выполнения, в последней строке
                        percent_cell = sheet.cell(row=len(tasks_column_values) + 3, column=date_index)

                        # Проверка, если значение процента меньше 100
                        if float(percent_cell.value.rstrip('%')) < 100:
                            percent_cell.font = Font(name='Times New Roman', size=14, color='FF3300')
                        else:
                            percent_cell.font = Font(name='Times New Roman', size=14, color='000000')

                    # Получаем текущую дату
                    current_date = datetime.strptime(date_text, "%d.%m")

                    # Определяем начало текущего месяца
                    start_date = datetime(current_date.year, current_date.month, 1)

                    # Вычисляем количество дней в месяце
                    _, last_day_of_month = calendar.monthrange(current_date.year, current_date.month)

                    # Определяем конец текущего месяца
                    end_date = start_date + timedelta(days=last_day_of_month - 1)

                    # Список для хранения периодов по 7 дней
                    periods = []

                    # Делаем цикл по периодам
                    while start_date <= end_date:
                        # Определяем конец текущего периода
                        period_end_date = start_date + timedelta(days=6)

                        # Если конец текущего периода больше конца месяца, обрезаем его
                        if period_end_date > end_date:
                            period_end_date = end_date

                        # Добавляем текущий период в список
                        periods.append((start_date, period_end_date))

                        # Переходим к следующему периоду
                        start_date = period_end_date + timedelta(days=1)

                    sheet_total = workbook['Сводная']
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
                    for period in periods:
                        # Получаем индексы дат за текущий период
                        date_range = [(period[0] + timedelta(days=i)).strftime('%d.%m') for i in range(7) if
                                      period[0] + timedelta(days=i) <= period[1]]
                        # Преобразуем кортеж sheet['1'] в список
                        header_row = list(sheet['1'])
                        header_row_values = [value.value for value in header_row]
                        # Получаем индексы дат за текущий период
                        date_indices = [header_row_values.index(date) + 1 for date in date_range if
                                        date in header_row_values]
                        # Проверяем, есть ли все необходимые данные за текущий период
                        total = sum(
                            float(sheet.cell(row=sheet.max_row, column=date_total).value.rstrip('%')) for date_total in
                            date_indices
                            if
                            sheet.cell(row=sheet.max_row, column=date_total).value is not None)
                        # Вычисляем среднее значение и записываем в сводную таблицу
                        average_percent = total / len(date_indices) if len(date_indices) > 0 else 0
                        weekly_average.append(average_percent)
                        # Записываем результаты в соответствующую строку сводной таблицы
                        sheet_total.cell(row=row_index, column=column_index, value=f'{average_percent:.2f}%')
                        column_index += 1
                        # Теперь находим индекс строки с датой
                    date_index = None
                    current_date_user = date_text
                    for i, date_value in enumerate(sheet_total['2'][1:], start=1):
                        if date_value.value == current_date_user:
                            date_index = i + 1
                            break

                    date_cell = sheet_total.cell(row=row_index, column=date_index)
                    cell_restaurant = sheet.cell(row=1, column=date_index - 8)
                    # Set up hyperlink
                    sheet_name = f"'{place_text[:31]}'"
                    cell_reference = f"{cell_restaurant.column_letter}2"
                    date_cell.value = f'=HYPERLINK("#{sheet_name}!{cell_reference}","{percent:.2f}%")'
                    sheet_total.cell(row=row_index, column=8, value=f'{sum(weekly_average) / 5:.2f}%')
                    if sum(weekly_average) / 5 <= 80:
                        sheet_total.cell(row=row_index, column=9, value=f'Не проходной').font = Font(
                            name='Times New Roman',
                            size=14,
                            color='FF0606')
                    else:
                        sheet_total.cell(row=row_index, column=9, value=f'Проходной').font = Font(
                            name='Times New Roman',
                            size=14,
                            color='19FF06')
                    for col in sheet_total.iter_cols(min_row=row_index, max_row=row_index, min_col=3, max_col=8):
                        for cell in col:
                            cell.font = Font(name='Times New Roman', size=12, bold=True)
                            cell.alignment = Alignment(vertical='center', wrap_text=True)
                    # Сохраняем изменения только один раз после всех манипуляций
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

        # Извлекаем последний кадр трассировки, чтобы получить номер строки
        tb = traceback.extract_tb(e.__traceback__)
        last_traceback = tb[-1]
        line_number = last_traceback.lineno
        filename = last_traceback.filename

        # Логируем с информацией о ресторане и строке
        logger.error(
            f"Ошибка в функции confirm_task "
            f"(ресторан: «{place_text}») в строке {line_number}: {e}"
        )

        # Отправляем админу подробное сообщение
        await bot.send_message(
            461493836,
            (
                f"❌ Общая ошибка в функции confirm_task:\n"
                f"Ресторан: {place_text}\n"
                f"Текст задания: {task_text}\n"
                f"Дата: {date_text}\n"
                f"Время: {time_text}\n"
                f"Файл: {filename}\n"
                f"Строка: {line_number}\n"
                f"Ошибка: {e}"
            )
        )
    finally:
        # Закрываем файл если он был открыт
        if workbook is not None:
            try:
                workbook.close()
            except:
                pass
