from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from texts import t


def main_kb(lang, is_admin, connect_url=None):
    def action(label, callback):
        return InlineKeyboardButton(
            text=t(lang, label), callback_data=f"menu:{callback}"
        )

    rows = []
    if connect_url:
        rows.append([InlineKeyboardButton(text=t(lang, "connect"), url=connect_url)])
    rows.extend(
        [
            [action("subscriptions", "subscriptions")],
            [action("buy", "buy"), action("trial", "trial")],
            [action("refs", "refs"), action("support", "support")],
            [action("info", "info"), action("lang", "lang")],
        ]
    )
    if is_admin:
        rows.append([action("admin", "admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def plans_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 месяц — 200 ₽", callback_data="plan:1"),
                InlineKeyboardButton(text="3 месяца — 550 ₽", callback_data="plan:3"),
            ],
            [
                InlineKeyboardButton(text="6 месяцев — 1000 ₽", callback_data="plan:6"),
                InlineKeyboardButton(
                    text="12 месяцев — 2200 ₽", callback_data="plan:12"
                ),
            ],
            [InlineKeyboardButton(text="Ввести промокод", callback_data="promo:enter")],
            [InlineKeyboardButton(text="Назад", callback_data="menu:back")],
        ]
    )


def form_back_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="adm:cancel")]
        ]
    )


def admin_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Выдать подписку бесплатно", callback_data="adm:grant"
                )
            ],
            [InlineKeyboardButton(text="Статистика", callback_data="adm:stats")],
            [
                InlineKeyboardButton(text="Добавить админа", callback_data="adm:add"),
                InlineKeyboardButton(text="Удалить админа", callback_data="adm:del"),
            ],
            [InlineKeyboardButton(text="Создать промокод", callback_data="adm:promo")],
            [
                InlineKeyboardButton(
                    text="Сделать рассылку", callback_data="adm:broadcast"
                )
            ],
            [InlineKeyboardButton(text="Назад", callback_data="adm:back")],
        ]
    )
