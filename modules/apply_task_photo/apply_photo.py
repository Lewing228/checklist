import locale
import os
from datetime import datetime, timedelta, time as time2
from typing import List

import pytz
from aiogram import types, F, Router
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram_media_group import media_group_handler

from data import bot, places_id
from modules.close.close_restaurant import days_checklist_close
from modules.functions.additional_functions import load_user_data, save_task_to_db, create_connection, get_admins
from modules.open.open_restaurant import days_checklist, change_task
locale.setlocale(locale.LC_TIME, 'ru_RU')
router = Router()
months_genitive = {
    1: 'января', 2: 'февраля', 3: 'марта', 4: 'апреля',
    5: 'мая', 6: 'июня', 7: 'июля', 8: 'августа',
    9: 'сентября', 10: 'октября', 11: 'ноября', 12: 'декабря'
}

@router.message(F.media_group_id, F.content_type.in_({'photo'}))
@media_group_handler
@load_user_data
async def album_handler(messages: List[types.Message], user_data):
    user_id = str(messages[0].from_user.id)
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
    if user_data.get('current_task'):
        # Создайте список медиа-группы для отправки
        media_group = []
        current_date = datetime.now()
        month_name = months_genitive[current_date.month]
        year = current_date.year
        selected_zone = None
        if user_data['close']:
            zones = ['zal', 'bar', 'kitchen', 'ceh', 'smoke', 'karaoke', 'Le Dome', 'Пекатория', 'menedjer']
            for zone in zones:
                if user_data[zone]:
                    selected_zone = zone
                    break
        for message in messages:
            media_group.append(types.InputMediaPhoto(media=message.photo[0].file_id))
        if selected_zone == 'ceh' and user_data['close']:
            task_message = await bot.send_media_group(-4690041420, media=media_group)
            if type(user_data['current_task']) == tuple:
                save_task_to_db(
                    user_id=message.from_user.id,
                    user_name=message.from_user.full_name,
                    task_text=user_data["current_task"][0],
                    group_id=-4690041420,
                    message_id=task_message[0].message_id
                )
            else:
                save_task_to_db(
                    user_id=message.from_user.id,
                    user_name=message.from_user.full_name,
                    task_text=user_data["current_task"],
                    group_id=-4690041420,
                    message_id=task_message[0].message_id
                )
        else:
            for place, id in places_id.items():
                if place == user_data['place']:
                    task_message = await bot.send_media_group(id, media=media_group)
                    if type(user_data['current_task']) == tuple:
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"][0],
                            group_id=id,
                            message_id=task_message[0].message_id
                        )
                    else:
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"],
                            group_id=id,
                            message_id=task_message[0].message_id
                        )

        if type(user_data['current_task']) == tuple:
            await bot.send_message(user_id, f'Отлично, ты выполнил задание: {user_data["current_task"][0]}')
            if not user_data['close']:
                caption = ('---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"][0]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'---------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                    import shutil
                    shutil.move(old_file_path_open, file_path_open)
                if not os.path.isfile(file_path_open):
                    days_checklist(file_path_open)
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_message(id, caption, parse_mode='HTML',
                                               reply_markup=keyboard)
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"][0],
                            group_id=id,
                            message_id=task_message.message_id
                        )
                if user_data['current_task'][0] == 'Открытие смены Пекатория Цех':
                    user_data['ceh_main'] = False
            else:
                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"][0]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task_close"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task_close"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_close = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_close = f'Закрытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_close) and os.path.isfile(old_file_path_close):
                    import shutil
                    shutil.move(old_file_path_close, file_path_close)
                if not os.path.isfile(file_path_close):
                    days_checklist_close(file_path_close)
                if selected_zone == 'ceh':
                    task_message = await bot.send_message(-4690041420, caption, parse_mode='HTML',
                                           reply_markup=keyboard)
                    save_task_to_db(
                        user_id=message.from_user.id,
                        user_name=message.from_user.full_name,
                        task_text=user_data["current_task"][0],
                        group_id=-4690041420,
                        message_id=task_message.message_id
                    )
                else:
                    for place, id in places_id.items():
                        if place == user_data['place']:
                            task_message = await bot.send_message(id, caption, parse_mode='HTML',
                                                                  reply_markup=keyboard)
                            save_task_to_db(
                                user_id=message.from_user.id,
                                user_name=message.from_user.full_name,
                                task_text=user_data["current_task"][0],
                                group_id=id,
                                message_id=task_message.message_id
                            )
        else:
            await bot.send_message(user_id, f'Отлично, ты выполнил задание: {user_data["current_task"]}')
            if not user_data['close']:
                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                    import shutil
                    shutil.move(old_file_path_open, file_path_open)
                if not os.path.isfile(file_path_open):
                    days_checklist(file_path_open)
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_message(id, caption, parse_mode='HTML',
                                                              reply_markup=keyboard)
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"],
                            group_id=id,
                            message_id=task_message.message_id
                        )
                if user_data['current_task'] == 'Открытие смены Пекатория Цех':
                    user_data['ceh_main'] = False
            else:
                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task_close"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task_close"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_close = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_close = f'Закрытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_close) and os.path.isfile(old_file_path_close):
                    import shutil
                    shutil.move(old_file_path_close, file_path_close)
                if not os.path.isfile(file_path_close):
                    days_checklist_close(file_path_close)
                if selected_zone == 'ceh':
                    task_message = await bot.send_message(-4690041420, caption, parse_mode='HTML',
                                           reply_markup=keyboard)
                    save_task_to_db(
                        user_id=message.from_user.id,
                        user_name=message.from_user.full_name,
                        task_text=user_data["current_task"],
                        group_id=-4690041420,
                        message_id=task_message.message_id
                    )
                else:
                    for place, id in places_id.items():
                        if place == user_data['place']:
                            task_message = await bot.send_message(id, caption, parse_mode='HTML',
                                                                  reply_markup=keyboard)
                            save_task_to_db(
                                user_id=message.from_user.id,
                                user_name=message.from_user.full_name,
                                task_text=user_data["current_task"],
                                group_id=id,
                                message_id=task_message.message_id
                            )
        if user_data.get('task_queue'):
            await change_task(user_data)


@router.message(F.chat.id.in_(places_id.values()), F.reply_to_message)
async def handle_group_reply(message: types.Message):
    admins = await get_admins()
    if message.from_user.id not in admins:
        return
    task_id = message.reply_to_message.message_id

    # Поиск задания в базе данных
    connection = create_connection()
    with connection.cursor() as cursor:
        sql_select = '''
            SELECT user_id, task_text, group_id FROM tasks WHERE message_id = %s AND group_id = %s
        '''
        cursor.execute(sql_select, (task_id, message.chat.id))
        result = cursor.fetchone()

        if result:
            user_id, task_text, group_id = result

            # Формируем ссылку на сообщение в группе
            link_group_id = str(group_id)[4:] if str(group_id).startswith('-100') else str(group_id)
            remark_link = f"https://t.me/c/{link_group_id}/{message.message_id}"

            # Отправляем сообщение пользователю с ссылкой на замечание
            await bot.send_message(
                user_id,
                f"🔔 *Администратор оставил замечание по вашему заданию!*\n\n"
                f"📋 *Ваше задание:* _{task_text}_\n\n"
                f"💬 *Замечание администратора:* {message.text}\n\n"
                f"👉 [Посмотреть замечание в группе]({remark_link})",
                parse_mode='Markdown',
                disable_web_page_preview=True
            )

            await bot.send_message(
                461493836,
                f"🔔 *Администратор оставил замечание по вашему заданию!*\n\n"
                f"📋 *Ваше задание:* _{task_text}_\n\n"
                f"💬 *Замечание администратора:* {message.text}\n\n"
                f"👉 [Посмотреть замечание в группе]({remark_link})",
                parse_mode='Markdown',
                disable_web_page_preview=True
            )

            # Удаляем задание из базы данных после ответа
            sql_delete = 'DELETE FROM tasks WHERE message_id = %s AND group_id = %s'
            cursor.execute(sql_delete, (task_id, message.chat.id))
            connection.commit()

    connection.close()


@router.message()
@load_user_data
async def complete_task(message: types.Message, user_data):
    if message.content_type != 'photo':
        return
    current_date = datetime.now()
    # Получаем название текущего месяца
    month_name = months_genitive[current_date.month]
    year = current_date.year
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
    # Проверьте, есть ли активное задание для пользователя
    if user_data.get('current_task'):
        file_id = message.photo[-1].file_id
        if type(user_data['current_task']) == tuple:
            await message.answer(f'Отлично, ты выполнил задание: {user_data["current_task"][0]}')
            if not user_data['close']:
                caption = ('---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"][0]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'---------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                    import shutil
                    shutil.move(old_file_path_open, file_path_open)
                if not os.path.isfile(file_path_open):
                    days_checklist(file_path_open)
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_photo(id, file_id, caption=caption, parse_mode='HTML',
                                                            reply_markup=keyboard)
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"][0],
                            group_id=id,
                            message_id=task_message.message_id
                        )
                if user_data['current_task'][0] == 'Открытие смены Пекатория Цех':
                    user_data['ceh_main'] = False
            else:
                zones = ['zal', 'bar', 'kitchen', 'ceh', 'smoke', 'karaoke', 'Le Dome', 'Пекатория', 'menedjer']
                selected_zone = None
                for zone in zones:
                    if user_data[zone]:
                        selected_zone = zone
                        break

                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"][0]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task_close"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task_close"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                if not os.path.isfile(f'Закрытие {month_name} {year} итоговый отчет.xlsx'):
                    days_checklist(f'Закрытие {month_name} {year} итоговый отчет.xlsx')
                if selected_zone == 'ceh':
                    task_message = await bot.send_photo(-4690041420, file_id, caption=caption, parse_mode='HTML',
                                                        reply_markup=keyboard)
                    save_task_to_db(
                        user_id=message.from_user.id,
                        user_name=message.from_user.full_name,
                        task_text=user_data["current_task"][0],
                        group_id=-4690041420,
                        message_id=task_message.message_id
                    )
                else:
                    for place, id in places_id.items():
                        if place == user_data['place']:
                            task_message = await bot.send_photo(id, file_id, caption=caption, parse_mode='HTML',
                                                                reply_markup=keyboard)
                            save_task_to_db(
                                user_id=message.from_user.id,
                                user_name=message.from_user.full_name,
                                task_text=user_data["current_task"][0],
                                group_id=id,
                                message_id=task_message.message_id
                            )
        else:
            await message.answer(f'Отлично, ты выполнил задание: {user_data["current_task"]}')
            if not user_data['close']:
                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')
                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_open = f'Открытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_open = f'Открытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_open) and os.path.isfile(old_file_path_open):
                    import shutil
                    shutil.move(old_file_path_open, file_path_open)
                if not os.path.isfile(file_path_open):
                    days_checklist(file_path_open)
                for place, id in places_id.items():
                    if place == user_data['place']:
                        task_message = await bot.send_photo(id, file_id, caption=caption, parse_mode='HTML',
                                             reply_markup=keyboard)
                        save_task_to_db(
                            user_id=message.from_user.id,
                            user_name=message.from_user.full_name,
                            task_text=user_data["current_task"],
                            group_id=id,
                            message_id=task_message.message_id
                        )
                if user_data['current_task'] == 'Открытие смены Пекатория Цех':
                    user_data['ceh_main'] = False
            else:
                zones = ['zal', 'bar', 'kitchen', 'ceh', 'smoke', 'karaoke', 'Le Dome', 'Пекатория', 'menedjer']
                selected_zone = None
                for zone in zones:
                    if user_data[zone]:
                        selected_zone = zone
                        break
                caption = (f'---------------------------------------------------------------------\n'
                           f'<b>{user_data["place"]}</b>\n'
                           f'{user_data["name"]}\n'
                           f'Зона: {selected_zone} ({user_data["subzone"]})\n'
                           f'<b>Выполнил задание:</b> {user_data["current_task"]}\n'
                           f'<b>Время:</b> {(datetime.now() + timedelta(hours=2)).time().replace(microsecond=0)}\n'
                           f'<b>Дата:</b> {formatted_date}\n'
                           f'----------------------------------------------------------------------')

                kb = [[InlineKeyboardButton(
                    text='✅ Принято!',
                    callback_data=f"confirm_task_close"
                )], [InlineKeyboardButton(
                    text='❌ Не принято!',
                    callback_data=f"cancel_task_close"
                )]]
                keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
                file_path_close = f'Закрытие {month_name} {year} итоговый отчет.xlsx'
                old_file_path_close = f'Закрытие {month_name} итоговый отчет.xlsx'
                if not os.path.isfile(file_path_close) and os.path.isfile(old_file_path_close):
                    import shutil
                    shutil.move(old_file_path_close, file_path_close)
                if not os.path.isfile(file_path_close):
                    days_checklist_close(file_path_close)
                if selected_zone == 'ceh':
                    task_message = await bot.send_photo(-4690041420, file_id, caption=caption, parse_mode='HTML',
                                                        reply_markup=keyboard)
                    save_task_to_db(
                        user_id=message.from_user.id,
                        user_name=message.from_user.full_name,
                        task_text=user_data["current_task"],
                        group_id=-4690041420,
                        message_id=task_message.message_id
                    )
                else:
                    for place, id in places_id.items():
                        if place == user_data['place']:
                            task_message = await bot.send_photo(id, file_id, caption=caption, parse_mode='HTML',
                                                                reply_markup=keyboard)
                            save_task_to_db(
                                user_id=message.from_user.id,
                                user_name=message.from_user.full_name,
                                task_text=user_data["current_task"],
                                group_id=id,
                                message_id=task_message.message_id
                            )
        # Если еще остались задания в очереди, устанавливаем следующее
        if user_data.get('task_queue'):
            await change_task(user_data)
        # Сохраните данные пользователя
