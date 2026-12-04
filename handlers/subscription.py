"""Подписка и оплата в Telegram Stars."""
import time
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery, LabeledPrice
from aiogram.utils.keyboard import InlineKeyboardBuilder

import config
from database.db import Database

router = Router()


def _plans_kb() -> object:
    b = InlineKeyboardBuilder()
    for p in config.SUBSCRIPTION_PLANS:
        label = f"{p['title']} — {p['stars']} ⭐"
        if p.get("badge"):
            label += f" ({p['badge']})"
        b.button(text=label, callback_data=f"sub:{p['id']}")
    b.button(text="⬅️ В меню", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def _status_text(sub) -> str:
    if not sub:
        return "Статус: <b>Бесплатный тариф</b> 🎁"
    if sub["active"]:
        days = (sub["expires_at"] - int(time.time())) // 86400
        return f"Статус: <b>Подписка активна</b> ✅ (осталось ~{days} дн.)"
    return "Статус: <b>Подписка истекла</b> ⏳"


@router.callback_query(F.data == "sub")
async def sub_menu(cq: CallbackQuery, db: Database):
    sub = await db.get_subscription(cq.from_user.id)
    lines = [
        "💎 <b>Подписка</b>\n",
        _status_text(sub),
        "\n<b>Тарифы:</b>",
    ]
    for p in config.SUBSCRIPTION_PLANS:
        badge = f" — {p['badge']}" if p.get("badge") else ""
        lines.append(
            f"• {p['title']}: <b>{p['stars']} ⭐</b> ({p['per_month_note']}){badge}"
        )
    lines.append(
        "\n💰 Чем дольше срок — тем выгоднее за месяц.\n"
        "💳 Оплата звёздами Telegram (Stars).\n\n"
        "Выбери тариф:"
    )
    await cq.message.edit_text("\n".join(lines), reply_markup=_plans_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("sub:"))
async def buy_plan(cq: CallbackQuery, bot: Bot):
    plan_id = cq.data.split(":", 1)[1]
    plan = config.get_plan(plan_id)
    if not plan:
        await cq.answer("Тариф не найден", show_alert=True)
        return
    await bot.send_invoice(
        chat_id=cq.from_user.id,
        title=f"Подписка «{plan['title']}»",
        description=(
            f"Безлимитный доступ к урокам, тестам и ИИ-помощнику "
            f"на {plan['days']} дней."
        ),
        payload=f"sub:{plan_id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"Подписка {plan['title']}", amount=plan["stars"])],
    )
    await cq.answer()


@router.pre_checkout_query()
async def on_pre_checkout(pcq: PreCheckoutQuery):
    await pcq.answer(ok=True)


@router.message(F.successful_payment)
async def on_payment(message: Message, db: Database, bot: Bot):
    payload = message.successful_payment.invoice_payload  # "sub:<plan_id>"
    plan_id = payload.split(":", 1)[1] if payload.startswith("sub:") else None
    plan = config.get_plan(plan_id)
    stars = message.successful_payment.total_amount

    await db.add_payment(message.from_user.id, plan_id or "?", stars,
                         message.successful_payment.telegram_payment_charge_id)

    if plan:
        await db.set_subscription(message.from_user.id, plan_id, plan["days"])
        sub = await db.get_subscription(message.from_user.id)
        days = (sub["expires_at"] - int(time.time())) // 86400
        await message.answer(
            f"🎉 <b>Спасибо за покупку!</b>\n\n"
            f"Подписка «{plan['title']}» активирована.\n"
            f"Доступно до ~{days} дней.\n\n"
            f"Теперь у тебя <b>безлимит</b>: уроки, тесты и ИИ-помощник. 🚀"
        )
    else:
        await message.answer("✅ Оплата получена! Спасибо за поддержку.")

    # уведомление админам
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"💰 Новый платёж: {stars} ⭐ от user_id={message.from_user.id} "
                f"(план {plan_id})",
            )
        except Exception:
            pass
