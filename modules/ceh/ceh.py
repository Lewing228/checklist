import calendar
import json
import locale
import re
import os
from datetime import timedelta, datetime, time as time2
import pytz
import openpyxl
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram import types

from modules.functions.additional_functions import load_user_data, create_task_buttons

router = Router()


@router.message(Command('ceh'))
@load_user_data
async def place_reselection(message: types.Message, user_data):
    if message.chat.id < 0:
        return
    kb = [[InlineKeyboardButton(
        text='Да',
        callback_data=f"yes_ceh"
    )], [InlineKeyboardButton(
        text='Нет',
        callback_data=f"no_ceh"
    )]]
    keyboard = InlineKeyboardMarkup(inline_keyboard=kb)
    await message.answer(f'Ты хочешь открыть смену по цеху?',
                         reply_markup=keyboard)


@router.callback_query(lambda c: c.data == 'yes_ceh')
@load_user_data
async def work_shift_yes(query: CallbackQuery, user_data):
    if user_data:
        if 'ceh_main' not in user_data:
            user_data['ceh_main'] = False
        if user_data['close_only']:
            await query.message.answer(
                'У тебя включена опция only_close, если ты будешь открывать смену, то пропиши команду /only_close и выбери "Нет", чтобы тебе приходили задания по открытию (если к этому времени задания должны были появиться, но у тебя была эта опция включена, то выключи эту опцию и жди следующие задания по времени уже)')
            user_data['date'] = datetime.now().strftime('%d.%m')
        else:
            user_data['work_shift'] = False
            user_data['ceh_main'] = True
            user_data['close'] = False
            user_data['date'] = datetime.now().strftime('%d.%m')
            if not user_data['task_queue']:
                await query.message.answer('Сегодня тебе будут приходить задания по Цеху, ожидай')
            else:
                keyboard_tasks = create_task_buttons(user_data['task_queue'])
                markup = InlineKeyboardMarkup(inline_keyboard=keyboard_tasks)
                await query.message.answer('Отлично, ты открыл смену цеха')
                await query.message.answer('Вот список заданий, который уже надо начать выполнять!',
                                           reply_markup=markup)
        await query.answer()