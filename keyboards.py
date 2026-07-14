from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from texts import t

def main_kb(lang, is_admin, connect_url=None):
    rows=[]
    if connect_url: rows.append([InlineKeyboardButton(text=t(lang,'connect'),url=connect_url)])
    rows.extend([
        [InlineKeyboardButton(text=t(lang,'trial'),callback_data='menu:trial'),
         InlineKeyboardButton(text=t(lang,'buy'),callback_data='menu:buy')],
        [InlineKeyboardButton(text=t(lang,'subscriptions'),callback_data='menu:subscriptions')],
        [InlineKeyboardButton(text=t(lang,'refs'),callback_data='menu:refs'),
         InlineKeyboardButton(text=t(lang,'info'),callback_data='menu:info')],
        [InlineKeyboardButton(text=t(lang,'support'),callback_data='menu:support')],
        [InlineKeyboardButton(text=t(lang,'lang'),callback_data='menu:lang')],
    ])
    if is_admin: rows.append([InlineKeyboardButton(text=t(lang,'admin'),callback_data='menu:admin')])
    return InlineKeyboardMarkup(inline_keyboard=rows)
def plans_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
      [InlineKeyboardButton(text='1 месяц — 200 ₽',callback_data='plan:1'),InlineKeyboardButton(text='3 месяца — 550 ₽',callback_data='plan:3')],
      [InlineKeyboardButton(text='6 месяцев — 1000 ₽',callback_data='plan:6'),InlineKeyboardButton(text='12 месяцев — 2200 ₽',callback_data='plan:12')],
      [InlineKeyboardButton(text='🏷 Ввести промокод',callback_data='promo:enter')],
      [InlineKeyboardButton(text='⬅️ Назад',callback_data='menu:back')]])

def form_back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='⬅️ Назад',callback_data='adm:cancel')]])
def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🎁 Выдать подписку бесплатно',callback_data='adm:grant')],
        [InlineKeyboardButton(text='📊 Статистика',callback_data='adm:stats')],
        [InlineKeyboardButton(text='➕ Добавить админа',callback_data='adm:add'),
         InlineKeyboardButton(text='➖ Удалить админа',callback_data='adm:del')],
        [InlineKeyboardButton(text='🎟 Создать промокод',callback_data='adm:promo')],
        [InlineKeyboardButton(text='📣 Сделать рассылку',callback_data='adm:broadcast')],
        [InlineKeyboardButton(text='⬅️ Назад',callback_data='adm:back')],
    ])
