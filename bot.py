import asyncio, html, logging
from datetime import datetime, timedelta, timezone
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

from config import config
from database import Database, now_iso
from keyboards import admin_kb, form_back_kb, main_kb, plans_kb
from services import Remnawave, YooKassa, parse_dt
from texts import t

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
log = logging.getLogger("flowvpn")
router = Router()
db = Database(config.database_path, (config.owner_id, config.second_owner_id))
remna = Remnawave(config.remnawave_url, config.remnawave_token, config.squad_uuid)
yoo = YooKassa(
    config.yookassa_shop_id, config.yookassa_secret, config.payment_return_url
)
bot: Bot
PRICES = {1: 200, 3: 550, 6: 1000, 12: 2200}


class Form(StatesGroup):
    promo_code = State()
    add_admin = State()
    del_admin = State()
    create_promo = State()
    grant = State()
    broadcast = State()


async def user_row(tg_id):
    return await db.one("SELECT * FROM users WHERE telegram_id=?", (tg_id,))


async def menu(message: Message, text=None):
    u = await user_row(message.from_user.id)
    lang = u["language"] if u else "ru"
    await message.answer(
        text or t(lang, "welcome"),
        reply_markup=main_kb(
            lang,
            await db.is_admin(message.from_user.id),
            u["subscription_url"] if u else None,
        ),
    )


async def save_access(tg_id, days=0, hours=0):
    u = await user_row(tg_id)
    uid, url, expiry = await remna.provision(
        tg_id, days, hours, u["remna_uuid"], u["expires_at"]
    )
    await db.execute(
        "UPDATE users SET remna_uuid=?,subscription_url=?,expires_at=? WHERE telegram_id=?",
        (uid, url, expiry.isoformat(), tg_id),
    )
    return url, expiry


async def reward_referrer(invited_id: int):
    invited = await user_row(invited_id)
    if not invited or not invited["referrer_id"] or invited["referral_rewarded"]:
        return
    referrer_id = invited["referrer_id"]
    if referrer_id == invited_id or not await user_row(referrer_id):
        return
    claim = await db.execute(
        "UPDATE users SET referral_rewarded=2 WHERE telegram_id=? AND referral_rewarded=0",
        (invited_id,),
    )
    if not claim.rowcount:
        return
    try:
        await save_access(referrer_id, hours=3)
        await db.execute(
            "UPDATE users SET referral_rewarded=1 WHERE telegram_id=?", (invited_id,)
        )
        await bot.send_message(
            referrer_id,
            "Отличные новости! По вашей ссылке пришёл друг, поэтому я добавил вам ещё 3 часа VPN 🎉",
        )
    except Exception:
        await db.execute(
            "UPDATE users SET referral_rewarded=0 WHERE telegram_id=? AND referral_rewarded=2",
            (invited_id,),
        )
        log.exception("Could not award referral %s", referrer_id)


@router.message(CommandStart())
async def start(m: Message, command: CommandStart):
    ref = None
    if command.args and command.args.startswith("ref_"):
        try:
            ref = int(command.args[4:])
        except ValueError:
            pass
    await db.register(m.from_user.id, m.from_user.username, m.from_user.full_name, ref)
    await reward_referrer(m.from_user.id)
    cleanup = await m.answer("Обновляю меню…", reply_markup=ReplyKeyboardRemove())
    try:
        await cleanup.delete()
    except Exception:
        pass
    await menu(m)


@router.callback_query(F.data == "menu:trial")
async def menu_trial(c: CallbackQuery):
    u = await user_row(c.from_user.id)
    lang = u["language"]
    if u["trial_used"]:
        await c.answer(t(lang, "trial_used"), show_alert=True)
        return
    if not remna.ready:
        await c.answer(t(lang, "api_missing"), show_alert=True)
        return
    try:
        await save_access(c.from_user.id, days=3)
        await db.execute(
            "UPDATE users SET trial_used=1 WHERE telegram_id=?", (c.from_user.id,)
        )
        u = await user_row(c.from_user.id)
        await c.message.edit_text(
            t(lang, "trial_ok"),
            reply_markup=main_kb(
                lang, await db.is_admin(c.from_user.id), u["subscription_url"]
            ),
        )
        await c.answer()
    except Exception:
        log.exception("Trial failed")
        await c.answer(t(lang, "api_missing"), show_alert=True)


@router.callback_query(F.data == "menu:buy")
async def menu_buy(c: CallbackQuery, state: FSMContext):
    await state.clear()
    u = await user_row(c.from_user.id)
    await c.message.edit_text(t(u["language"], "choose"), reply_markup=plans_kb())
    await c.answer()


@router.callback_query(F.data == "menu:refs")
async def menu_refs(c: CallbackQuery):
    u = await user_row(c.from_user.id)
    me = await bot.get_me()
    count = (
        await db.one(
            "SELECT count(*) n FROM users WHERE referrer_id=?", (c.from_user.id,)
        )
    )["n"]
    back = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:back")]
        ]
    )
    await c.message.edit_text(
        t(
            u["language"],
            "ref_text",
            link=f"https://t.me/{me.username}?start=ref_{c.from_user.id}",
            count=count,
        ),
        reply_markup=back,
    )
    await c.answer()


@router.callback_query(F.data == "menu:subscriptions")
async def menu_subscriptions(c: CallbackQuery):
    u = await user_row(c.from_user.id)
    lang = u["language"]
    rows = []
    expiry = parse_dt(u["expires_at"])
    if expiry:
        active = expiry > datetime.now(timezone.utc)
        if lang == "en":
            text = f"Your subscription\n\n{'Active' if active else 'Expired'}\nAccess until: {expiry:%d.%m.%Y %H:%M} UTC"
        else:
            text = f"Ваша подписка\n\n{'Активна' if active else 'Срок действия истёк'}\nДоступ до: {expiry:%d.%m.%Y %H:%M} UTC"
        if u["subscription_url"]:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=t(lang, "connect"), url=u["subscription_url"]
                    )
                ]
            )
    else:
        text = (
            "No subscription yet. Select a plan to continue."
            if lang == "en"
            else "Подписки пока нет. Выберите тариф, чтобы продолжить."
        )
        rows.append(
            [InlineKeyboardButton(text=t(lang, "buy"), callback_data="menu:buy")]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="Back" if lang == "en" else "Назад", callback_data="menu:back"
            )
        ]
    )
    await c.message.edit_text(
        text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await c.answer()


@router.callback_query(F.data == "menu:support")
async def menu_support(c: CallbackQuery):
    url = (
        f"https://t.me/{config.support_username.lstrip('@')}"
        if config.support_username
        else f"tg://user?id={config.support_id}"
    )
    u = await user_row(c.from_user.id)
    text = (
        "Describe the issue and include your device model."
        if u["language"] == "en"
        else "Опишите проблему и укажите модель устройства."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Contact support"
                    if u["language"] == "en"
                    else "Написать в поддержку",
                    url=url,
                )
            ],
            [
                InlineKeyboardButton(
                    text="Back" if u["language"] == "en" else "Назад",
                    callback_data="menu:back",
                )
            ],
        ]
    )
    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()


@router.callback_query(F.data == "menu:info")
async def menu_info(c: CallbackQuery):
    u = await user_row(c.from_user.id)
    back = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:back")]
        ]
    )
    await c.message.edit_text(t(u["language"], "info_text"), reply_markup=back)
    await c.answer()


@router.callback_query(F.data == "menu:lang")
async def menu_language(c: CallbackQuery):
    u = await user_row(c.from_user.id)
    lang = "en" if u["language"] == "ru" else "ru"
    await db.execute(
        "UPDATE users SET language=? WHERE telegram_id=?", (lang, c.from_user.id)
    )
    u = await user_row(c.from_user.id)
    await c.message.edit_text(
        t(lang, "welcome"),
        reply_markup=main_kb(
            lang, await db.is_admin(c.from_user.id), u["subscription_url"]
        ),
    )
    await c.answer(t(lang, "language"))


@router.callback_query(F.data.in_(["menu:back", "adm:back"]))
async def menu_back(c: CallbackQuery, state: FSMContext):
    await state.clear()
    u = await user_row(c.from_user.id)
    lang = u["language"]
    await c.message.edit_text(
        t(lang, "welcome"),
        reply_markup=main_kb(
            lang, await db.is_admin(c.from_user.id), u["subscription_url"]
        ),
    )
    await c.answer()


@router.callback_query(F.data == "menu:admin")
async def menu_admin(c: CallbackQuery):
    if not await db.is_admin(c.from_user.id):
        await c.answer("Эта кнопка доступна только администраторам", show_alert=True)
        return
    await c.message.edit_text(
        "⚙️ Панель администратора\n\nЧто хотите сделать?", reply_markup=admin_kb()
    )
    await c.answer()


@router.message(F.text.in_(["🎁 Пробный период", "🎁 Free trial"]))
async def trial(m: Message):
    u = await user_row(m.from_user.id)
    lang = u["language"]
    if u["trial_used"]:
        return await m.answer(t(lang, "trial_used"))
    if not remna.ready:
        return await m.answer(t(lang, "api_missing"))
    try:
        await save_access(m.from_user.id, days=3)
        await db.execute(
            "UPDATE users SET trial_used=1 WHERE telegram_id=?", (m.from_user.id,)
        )
        await menu(m, t(lang, "trial_ok"))
    except Exception:
        log.exception("Trial failed")
        await m.answer(t(lang, "api_missing"))


@router.message(F.text.in_(["💳 Купить подписку", "💳 Buy subscription"]))
async def buy(m: Message):
    u = await user_row(m.from_user.id)
    await m.answer(t(u["language"], "choose"), reply_markup=plans_kb())


@router.callback_query(F.data.startswith("plan:"))
async def plan(c: CallbackQuery, state: FSMContext):
    months = int(c.data.split(":")[1])
    await create_payment(c.message, c.from_user.id, months, None)
    await c.answer()


async def create_payment(message, tg_id, months, promo_code):
    u = await user_row(tg_id)
    base = PRICES[months]
    amount = base
    promo = None
    if promo_code:
        promo = await db.one(
            "SELECT * FROM promo_codes WHERE code=? COLLATE NOCASE", (promo_code,)
        )
        used = await db.one(
            "SELECT 1 FROM promo_uses WHERE code=? COLLATE NOCASE AND telegram_id=?",
            (promo_code, tg_id),
        )
        valid = (
            promo
            and datetime.fromisoformat(promo["valid_until"])
            > datetime.now(timezone.utc)
            and promo["activations"] < promo["max_activations"]
            and not used
        )
        if not valid:
            return await message.answer(
                "Похоже, этот промокод уже использован или срок его действия закончился. Проверьте написание и попробуйте ещё раз."
            )
        amount = max(1, round(base * (100 - promo["discount_percent"]) / 100))
    if not yoo.ready:
        return await message.answer(t(u["language"], "api_missing"))
    try:
        p = await yoo.create(
            amount,
            f"FlowVPN: подписка на {months} мес.",
            {"telegram_id": str(tg_id), "months": str(months)},
        )
        cur = await db.execute(
            "INSERT INTO payments(provider_id,telegram_id,months,amount,base_amount,promo_code,created_at) VALUES(?,?,?,?,?,?,?)",
            (p["id"], tg_id, months, amount, base, promo_code, now_iso()),
        )
        url = p["confirmation"]["confirmation_url"]
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"Перейти к оплате · {amount} ₽", url=url)],
                [
                    InlineKeyboardButton(
                        text="Я уже оплатил", callback_data=f"check:{p['id']}"
                    )
                ],
                [InlineKeyboardButton(text="Назад", callback_data="menu:back")],
            ]
        )
        await message.answer(t(u["language"], "pending"), reply_markup=kb)
    except Exception:
        log.exception("Payment creation failed")
        await message.answer(t(u["language"], "api_missing"))


@router.callback_query(F.data == "promo:enter")
async def promo_enter(c: CallbackQuery, state: FSMContext):
    await state.set_state(Form.promo_code)
    await c.message.edit_text(
        "Отправьте промокод следующим сообщением — я сразу проверю скидку 🏷",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Назад", callback_data="menu:buy")]
            ]
        ),
    )
    await c.answer()


@router.message(Form.promo_code)
async def promo_value(m: Message, state: FSMContext):
    await state.update_data(promo=m.text.strip())
    await state.clear()
    rows = [
        [
            InlineKeyboardButton(
                text=f"{n} мес. — {p} ₽",
                callback_data=f"promoplan:{n}:{m.text.strip()}",
            )
        ]
        for n, p in PRICES.items()
    ]
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:buy")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    await m.answer(
        "Отлично! Теперь выберите тариф, к которому применить промокод:",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("promoplan:"))
async def promo_plan(c: CallbackQuery):
    _, months, code = c.data.split(":", 2)
    await create_payment(c.message, c.from_user.id, int(months), code)
    await c.answer()


async def fulfill(payment):
    try:
        await save_access(payment["telegram_id"], days=payment["months"] * 30)
        await db.execute(
            "UPDATE payments SET status='succeeded',paid_at=? WHERE id=? AND status='processing'",
            (now_iso(), payment["id"]),
        )
        if payment["promo_code"]:
            await db.execute(
                "INSERT OR IGNORE INTO promo_uses VALUES(?,?,?)",
                (payment["promo_code"], payment["telegram_id"], payment["id"]),
            )
            await db.execute(
                "UPDATE promo_codes SET activations=activations+1 WHERE code=? COLLATE NOCASE",
                (payment["promo_code"],),
            )
        u = await user_row(payment["telegram_id"])
        kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=t(u["language"], "connect"), url=u["subscription_url"]
                        )
                    ]
                ]
            )
            if u["subscription_url"]
            else None
        )
        await bot.send_message(
            payment["telegram_id"],
            "Оплата прошла — спасибо! 🎉\n\nVPN уже готов к работе. Нажмите кнопку ниже, чтобы подключиться.",
            reply_markup=kb,
        )
    except Exception:
        await db.execute(
            "UPDATE payments SET status='pending' WHERE id=? AND status='processing'",
            (payment["id"],),
        )
        log.exception(
            "Payment %s paid but provisioning failed; will retry",
            payment["provider_id"],
        )


async def check_one(provider_id):
    p = await db.one("SELECT * FROM payments WHERE provider_id=?", (provider_id,))
    if not p or p["status"] != "pending":
        return p["status"] if p else "missing"
    remote = await yoo.get(provider_id)
    status = remote.get("status")
    if status == "succeeded":
        claim = await db.execute(
            "UPDATE payments SET status='processing' WHERE id=? AND status='pending'",
            (p["id"],),
        )
        if claim.rowcount:
            await fulfill(p)
    elif status == "canceled":
        await db.execute("UPDATE payments SET status='canceled' WHERE id=?", (p["id"],))
    return status


@router.callback_query(F.data.startswith("check:"))
async def check(c: CallbackQuery):
    try:
        status = await check_one(c.data.split(":", 1)[1])
        await c.answer(
            "Всё в порядке, оплата получена ✅"
            if status == "succeeded"
            else "Оплата пока не пришла. Обычно это занимает не больше минуты.",
            show_alert=True,
        )
    except Exception:
        log.exception("Manual payment check failed")
        await c.answer(
            "Не получилось проверить оплату. Попробуйте ещё раз через минуту.",
            show_alert=True,
        )


async def payment_worker():
    while True:
        await asyncio.sleep(config.poll_seconds)
        if not yoo.ready or not remna.ready:
            continue
        for p in await db.all(
            "SELECT provider_id FROM payments WHERE status='pending' ORDER BY id LIMIT 100"
        ):
            try:
                await check_one(p["provider_id"])
            except Exception as e:
                log.warning("Payment check postponed: %s", e)


@router.message(F.text.in_(["👥 Рефералы", "👥 Referrals"]))
async def refs(m: Message):
    u = await user_row(m.from_user.id)
    me = await bot.get_me()
    count = (
        await db.one(
            "SELECT count(*) n FROM users WHERE referrer_id=?", (m.from_user.id,)
        )
    )["n"]
    await m.answer(
        t(
            u["language"],
            "ref_text",
            link=f"https://t.me/{me.username}?start=ref_{m.from_user.id}",
            count=count,
        )
    )


@router.message(F.text.in_(["🛟 Поддержка", "🛟 Support"]))
async def support(m: Message):
    url = (
        f"https://t.me/{config.support_username.lstrip('@')}"
        if config.support_username
        else f"tg://user?id={config.support_id}"
    )
    await m.answer(
        "Поддержка / Support",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Написать", url=url)]]
        ),
    )


@router.message(F.text.in_(["ℹ️ Информация", "ℹ️ Information"]))
async def info(m: Message):
    u = await user_row(m.from_user.id)
    await m.answer(t(u["language"], "info_text"))


@router.message(F.text.in_(["🇬🇧 English", "🇷🇺 Русский"]))
async def language(m: Message):
    u = await user_row(m.from_user.id)
    lang = "en" if u["language"] == "ru" else "ru"
    await db.execute(
        "UPDATE users SET language=? WHERE telegram_id=?", (lang, m.from_user.id)
    )
    await menu(m, t(lang, "language"))


@router.message(F.text.in_(["🔗 Подключиться", "🔗 Connect"]))
async def connect(m: Message):
    u = await user_row(m.from_user.id)
    if u["subscription_url"]:
        await m.answer(
            t(u["language"], "connect"),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=t(u["language"], "connect"), url=u["subscription_url"]
                        )
                    ]
                ]
            ),
        )


async def admin_guard(user_id):
    return await db.is_admin(user_id)


@router.message(F.text.in_(["⚙️ Админка", "⚙️ Admin"]))
async def admin(m: Message):
    if await admin_guard(m.from_user.id):
        await m.answer("Панель администратора", reply_markup=admin_kb())


@router.callback_query(F.data == "adm:stats")
async def stats(c: CallbackQuery):
    if not await admin_guard(c.from_user.id):
        return await c.answer()
    s = await db.one(
        "SELECT count(*) users, sum(CASE WHEN trial_used=1 THEN 1 ELSE 0 END) trials FROM users"
    )
    p = await db.one(
        "SELECT count(*) sales,coalesce(sum(amount),0) revenue FROM payments WHERE status='succeeded'"
    )
    active = await db.one(
        "SELECT count(*) n FROM users WHERE expires_at>?", (now_iso(),)
    )
    back = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:admin")]
        ]
    )
    await c.message.edit_text(
        f"📊 Статистика FlowVPN\n\nВсего пользователей: {s['users']}\nПопробовали бесплатно: {s['trials']}\nСейчас с активной подпиской: {active['n']}\nУспешных оплат: {p['sales']}\nОбщая выручка: {p['revenue']} ₽",
        reply_markup=back,
    )
    await c.answer()


async def ask(c, state, new_state, text):
    if not await admin_guard(c.from_user.id):
        return await c.answer()
    await state.set_state(new_state)
    await c.message.edit_text(text, reply_markup=form_back_kb())
    await c.answer()


@router.callback_query(F.data == "adm:cancel")
async def adm_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    if await admin_guard(c.from_user.id):
        await c.message.edit_text(
            "⚙️ Панель администратора\n\nЧто хотите сделать?", reply_markup=admin_kb()
        )
    await c.answer()


@router.callback_query(F.data == "adm:add")
async def adm_add(c: CallbackQuery, state: FSMContext):
    await ask(
        c,
        state,
        Form.add_admin,
        "Отправьте Telegram ID человека, которому хотите открыть доступ к админ-панели.",
    )


@router.message(Form.add_admin)
async def adm_add_value(m: Message, state: FSMContext):
    if await admin_guard(m.from_user.id):
        try:
            await db.execute(
                "INSERT OR IGNORE INTO admins VALUES(?,?,?)",
                (int(m.text), m.from_user.id, now_iso()),
            )
            await m.answer(
                "Готово! Теперь у этого пользователя есть доступ к админ-панели ✅",
                reply_markup=admin_kb(),
            )
        except ValueError:
            await m.answer(
                "Не смог распознать ID. Отправьте только цифры, например: 123456789"
            )
    await state.clear()


@router.callback_query(F.data == "adm:del")
async def adm_del(c: CallbackQuery, state: FSMContext):
    await ask(
        c,
        state,
        Form.del_admin,
        "Отправьте Telegram ID администратора, у которого хотите забрать доступ.",
    )


@router.message(Form.del_admin)
async def adm_del_value(m: Message, state: FSMContext):
    try:
        target = int(m.text)
        if target in (config.owner_id, config.second_owner_id):
            await m.answer(
                "Это главный администратор — у него нельзя забрать доступ.",
                reply_markup=admin_kb(),
            )
        elif await admin_guard(m.from_user.id):
            await db.execute("DELETE FROM admins WHERE telegram_id=?", (target,))
            await m.answer(
                "Готово, доступ к админ-панели закрыт.", reply_markup=admin_kb()
            )
    except ValueError:
        await m.answer(
            "Не смог распознать ID. Отправьте только цифры, например: 123456789"
        )
    await state.clear()


@router.callback_query(F.data == "adm:promo")
async def adm_promo(c: CallbackQuery, state: FSMContext):
    await ask(
        c,
        state,
        Form.create_promo,
        "Давайте создадим промокод 🏷\n\nОтправьте одной строкой: код, срок в днях, количество активаций и скидку.\n\nНапример: SUMMER 30 100 20",
    )


@router.message(Form.create_promo)
async def adm_promo_value(m: Message, state: FSMContext):
    try:
        code, days, uses, discount = m.text.split()
        days, uses, discount = map(int, (days, uses, discount))
        if not (
            1 <= discount <= 100
            and days > 0
            and uses > 0
            and 1 <= len(code) <= 24
            and code.isalnum()
        ):
            raise ValueError
        until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
        await db.execute(
            "INSERT INTO promo_codes(code,valid_until,max_activations,discount_percent,created_by,created_at) VALUES(?,?,?,?,?,?)",
            (code, until, uses, discount, m.from_user.id, now_iso()),
        )
        await m.answer(
            f"Промокод {code.upper()} готов ✅\nСкидка: {discount}%\nАктиваций: {uses}\nСрок: {days} дн.",
            reply_markup=admin_kb(),
        )
    except Exception:
        await m.answer(
            "Не получилось создать промокод. Проверьте формат и убедитесь, что такого кода ещё нет.",
            reply_markup=admin_kb(),
        )
    await state.clear()


@router.callback_query(F.data == "adm:grant")
async def adm_grant(c: CallbackQuery, state: FSMContext):
    await ask(
        c,
        state,
        Form.grant,
        "Кому выдать подписку?\n\nОтправьте Telegram ID и количество дней через пробел.\nНапример: 123456789 30",
    )


@router.message(Form.grant)
async def adm_grant_value(m: Message, state: FSMContext):
    try:
        tg_id, days = map(int, m.text.split())
        if not await user_row(tg_id):
            raise ValueError("Пользователь сначала должен запустить бота")
        await save_access(tg_id, days=days)
        await m.answer(
            "Готово! Подписка уже добавлена пользователю ✅", reply_markup=admin_kb()
        )
        await bot.send_message(
            tg_id,
            f"Для вас подарок 🎁\n\nМы добавили вам {days} дн. VPN-доступа. Можно подключаться!",
        )
    except Exception as e:
        log.exception("Grant failed")
        await m.answer(
            f"Не получилось выдать подписку. Проверьте данные и попробуйте снова.\n\nПричина: {html.escape(str(e))}",
            reply_markup=admin_kb(),
        )
    await state.clear()


@router.callback_query(F.data == "adm:broadcast")
async def adm_broadcast(c: CallbackQuery, state: FSMContext):
    await ask(
        c,
        state,
        Form.broadcast,
        "Отправьте сообщение, которое получат все пользователи. Можно добавить фото, видео и подпись.",
    )


@router.message(Form.broadcast)
async def adm_broadcast_value(m: Message, state: FSMContext):
    ok = bad = 0
    for u in await db.all("SELECT telegram_id FROM users"):
        try:
            await m.copy_to(u["telegram_id"])
            ok += 1
        except Exception:
            bad += 1
        await asyncio.sleep(0.04)
    await m.answer(
        f"Рассылка готова 📣\n\nПолучили сообщение: {ok}\nНе удалось доставить: {bad}",
        reply_markup=admin_kb(),
    )
    await state.clear()


async def main():
    global bot
    if not config.bot_token:
        raise RuntimeError("Set BOT_TOKEN in .env")
    await db.connect()
    await db.execute("UPDATE users SET referral_rewarded=0 WHERE referral_rewarded=2")
    await db.execute("UPDATE payments SET status='pending' WHERE status='processing'")
    bot = Bot(config.bot_token)
    dp = Dispatcher()
    dp.include_router(router)
    worker = asyncio.create_task(payment_worker())
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
