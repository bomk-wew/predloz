import asyncio
import uuid
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- НАСТРОЙКИ ---
BOT_TOKEN = "8560351530:AAEU10oxnD44Y4b60gKP0tX5rqfZE64W_ng"
ADMIN_IDS = [5273499795, 5968642851]
TARGET_CHANNEL_ID = "@gfngfgfnggfn"

# Хранилище активных заявок (в памяти)
# Ключ: submission_id, Значение: данные о сообщении
active_submissions = {}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# --- ЛОГИКА ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привет! Пришли фото или видео, и админы рассмотрят их.")


@dp.message(F.photo | F.video)
async def handle_media(message: types.Message):
    # Игнорируем медиа от самих админов, если они просто переписываются
    if message.from_user.id in ADMIN_IDS:
        pass

    submission_id = str(uuid.uuid4())[:8]  # Короткий уникальный ID

    data = {
        "user_chat_id": message.chat.id,
        "user_message_id": message.message_id,
        "admin_messages": []  # Список кортежей (admin_id, media_msg_id, control_msg_id)
    }

    for admin_id in ADMIN_IDS:
        try:
            # 1. Пересылаем медиа админу
            media_msg = await message.copy_to(chat_id=admin_id)

            # 2. Создаем кнопки
            builder = InlineKeyboardBuilder()
            builder.row(
                types.InlineKeyboardButton(text="✅ Одобрить", callback_data=f"ok_{submission_id}"),
                types.InlineKeyboardButton(text="❌ Отклонить", callback_data=f"no_{submission_id}")
            )

            control_msg = await bot.send_message(
                chat_id=admin_id,
                text="Новое предложение:",
                reply_markup=builder.as_markup(),
                reply_to_message_id=media_msg.message_id
            )

            data["admin_messages"].append({
                "admin_id": admin_id,
                "media_id": media_msg.message_id,
                "control_id": control_msg.message_id
            })
        except Exception as e:
            logging.error(f"Не удалось отправить админу {admin_id}: {e}")

    active_submissions[submission_id] = data
    await message.answer("✅ Отправлено админам. Ждите решения.")


@dp.callback_query(F.data.startswith("ok_") | F.data.startswith("no_"))
async def handle_callback(callback: types.CallbackQuery):
    action, submission_id = callback.data.split("_")

    # Извлекаем и сразу удаляем из словаря (чтобы другой админ не успел нажать)
    submission = active_submissions.pop(submission_id, None)

    if not submission:
        await callback.answer("⚠️ Эта заявка уже обработана другим админом.", show_alert=True)
        try:
            await callback.message.delete()
        except:
            pass
        return

    user_chat_id = submission["user_chat_id"]
    user_msg_id = submission["user_message_id"]

    if action == "ok":
        # Публикуем в канал
        await bot.copy_message(
            chat_id=TARGET_CHANNEL_ID,
            from_chat_id=user_chat_id,
            message_id=user_msg_id
        )
        await bot.send_message(user_chat_id, "🎉 Твое медиа опубликовали!")
        res_text = f"✅ Одобрено (адм. {callback.from_user.first_name})"
    else:
        await bot.send_message(user_chat_id, "❌ Твое медиа отклонили.")
        res_text = f"❌ Отклонено (адм. {callback.from_user.first_name})"

    # Очистка у всех админов
    for item in submission["admin_messages"]:
        admin_id = item["admin_id"]
        try:
            # Удаляем фото/видео у админа
            await bot.delete_message(admin_id, item["media_id"])
            # Редактируем сообщение с кнопками (заменяем их на текст)
            await bot.edit_message_text(
                chat_id=admin_id,
                message_id=item["control_id"],
                text=res_text
            )
        except Exception as e:
            logging.error(f"Ошибка очистки у админа {admin_id}: {e}")

    await callback.answer()


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот выключен")