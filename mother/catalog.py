from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, delete
from sqlalchemy.sql.expression import func as sqlfunc

from database import async_session
from models import CatalogProject
from keyboards import catalog_filters_kb, catalog_types_kb, catalog_view_kb, user_menu_kb
from child.states import CatalogStates

router = Router()


async def safe_edit(call: CallbackQuery, text: str, kb=None, photo=None):
    try:
        if photo:
            await call.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            try:
                await call.message.delete()
                if photo:
                    await call.message.answer_photo(photo=photo, caption=text, reply_markup=kb, parse_mode="HTML")
                else:
                    await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
            except:
                pass


@router.callback_query(F.data == "catalog:main")
async def open_catalog_menu(call: CallbackQuery):
    await safe_edit(call, "📖 <b>Каталог проектов</b>\n\nВыбери способ поиска или добавь свой проект!",
                    catalog_filters_kb())
    await call.answer()


@router.callback_query(F.data == "catalog:add")
async def add_project_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(CatalogStates.waiting_title)
    kb = InlineKeyboardBuilder().button(text="⬅️ Отмена", callback_data="catalog:main").as_markup()
    await safe_edit(call, "1/5. Пришли <b>название</b> своего проекта (до 50 символов):", kb)
    await call.answer()


@router.message(CatalogStates.waiting_title)
async def add_project_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(CatalogStates.waiting_type)
    await message.answer("2/5. Выбери <b>тип</b> проекта:", reply_markup=catalog_types_kb())


@router.callback_query(F.data.startswith("catalog:type:"), CatalogStates.waiting_type)
async def add_project_type(call: CallbackQuery, state: FSMContext):
    p_type = call.data.split(":")[2]
    await state.update_data(project_type=p_type)
    await state.set_state(CatalogStates.waiting_fandom)
    await safe_edit(call, "3/5. Пришли <b>фандом</b> (например: Геншин, ХСР, или напиши 'Без фандома'):")
    await call.answer()


@router.message(CatalogStates.waiting_fandom)
async def add_project_fandom(message: Message, state: FSMContext):
    await state.update_data(fandom=message.text)
    await state.set_state(CatalogStates.waiting_desc)
    await message.answer("4/5. Пришли <b>описание</b> проекта (до 300 символов):")


@router.message(CatalogStates.waiting_desc)
async def add_project_desc(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(CatalogStates.waiting_link)
    await message.answer("5/5. Пришли <b>ссылку</b> на твой инфоканал (начиная с https://t.me/...):")


@router.message(CatalogStates.waiting_link)
async def add_project_link(message: Message, state: FSMContext):
    if not message.text.startswith("http"):
        return await message.answer("Ссылка должна начинаться с http:// или https://")

    await state.update_data(link_url=message.text)
    await state.set_state(CatalogStates.waiting_cover)

    kb = InlineKeyboardBuilder()
    kb.button(text="Пропустить (без фото)", callback_data="catalog:skip_cover")
    await message.answer("Пришли <b>обложку</b> для проекта (отправь фото) или нажми кнопку:",
                         reply_markup=kb.as_markup())


@router.message(CatalogStates.waiting_cover, F.photo)
async def add_project_cover(message: Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(cover_file_id=photo_id)
    await save_project(message, state)


@router.callback_query(F.data == "catalog:skip_cover", CatalogStates.waiting_cover)
async def add_project_skip_cover(call: CallbackQuery, state: FSMContext):
    await state.update_data(cover_file_id=None)
    await save_project(call.message, state)
    await call.answer()


async def save_project(message: Message, state: FSMContext):
    data = await state.get_data()
    async with async_session() as session:
        project = CatalogProject(
            owner_id=message.from_user.id if message.from_user else message.chat.id,
            title=data['title'], project_type=data['project_type'],
            fandom=data['fandom'], description=data['description'],
            link_url=data['link_url'], cover_file_id=data.get('cover_file_id')
        )
        session.add(project)
        await session.commit()
    await state.clear()

    kb = InlineKeyboardBuilder()
    kb.button(text="📖 В каталог", callback_data="catalog:main")
    kb.button(text="👤 Мои проекты", callback_data="catalog:my")
    await message.answer("✅ <b>Проект успешно добавлен в каталог!</b>", reply_markup=kb.as_markup())


async def show_project(call: CallbackQuery, projects: list, index: int):
    p = projects[index]
    text = (
        f"📌 <b>{p.title}</b>\n"
        f"🏷 Тип: {p.project_type}\n"
        f"🌐 Фандом: {p.fandom}\n\n"
        f"{p.description}\n\n"
        f"👤 Автор: <a href='tg://user?id={p.owner_id}'>Профиль</a>"
    )

    is_owner = (call.from_user.id == p.owner_id)
    kb = catalog_view_kb(index, len(projects), p.link_url, is_owner, p.id)

    if p.cover_file_id:
        try:
            await call.message.delete()
            await call.message.answer_photo(photo=p.cover_file_id, caption=text, reply_markup=kb, parse_mode="HTML")
            return
        except TelegramBadRequest:
            pass

    await safe_edit(call, text, kb)


@router.callback_query(F.data == "catalog:random")
async def show_random_project(call: CallbackQuery):
    async with async_session() as session:
        projects = (await session.execute(select(CatalogProject).order_by(sqlfunc.random()).limit(1))).scalars().all()
    if not projects: return await call.answer("Каталог пока пуст.", show_alert=True)
    await show_project(call, projects, 0)
    await call.answer()


@router.callback_query(F.data.startswith("catalog:view_all:"))
async def view_all_projects(call: CallbackQuery):
    index = int(call.data.split(":")[2])
    async with async_session() as session:
        projects = (await session.execute(select(CatalogProject).order_by(sqlfunc.random()))).scalars().all()
    if not projects: return await call.answer("Каталог пуст", show_alert=True)
    await show_project(call, projects, index)
    await call.answer()


@router.callback_query(F.data.startswith("catalog:page:"))
async def paginate_projects(call: CallbackQuery):
    index = int(call.data.split(":")[2])
    async with async_session() as session:
        projects = (await session.execute(select(CatalogProject).order_by(sqlfunc.random()))).scalars().all()
    await show_project(call, projects, index)
    await call.answer()


@router.callback_query(F.data == "catalog:my")
async def my_projects(call: CallbackQuery):
    async with async_session() as session:
        projects = (await session.execute(
            select(CatalogProject).where(CatalogProject.owner_id == call.from_user.id))).scalars().all()

    if not projects:
        return await safe_edit(call, "У вас пока нет добавленных проектов.",
                               InlineKeyboardBuilder().button(text="⬅️ Назад",
                                                              callback_data="catalog:main").as_markup())

    kb = InlineKeyboardBuilder()
    for p in projects:
        kb.button(text=f"🗑 Удалить: {p.title[:20]}", callback_data=f"catalog:del:{p.id}")
    kb.button(text="⬅️ Назад", callback_data="catalog:main")
    kb.adjust(1)

    await safe_edit(call, "Ваши проекты (нажмите для удаления):", kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("catalog:del:"))
async def delete_project(call: CallbackQuery):
    project_id = int(call.data.split(":")[2])
    async with async_session() as session:
        project = (
            await session.execute(select(CatalogProject).where(CatalogProject.id == project_id))).scalar_one_or_none()
        if project and (project.owner_id == call.from_user.id):
            await session.execute(delete(CatalogProject).where(CatalogProject.id == project_id))
            await session.commit()
            await call.answer("Проект удален!", show_alert=True)
            await my_projects(call)
        else:
            await call.answer("Вы не можете удалить этот проект.", show_alert=True)


@router.callback_query(F.data == "catalog:filter_type")
async def filter_by_type(call: CallbackQuery):
    await safe_edit(call, "Выбери тип проекта:", catalog_types_kb())
    await call.answer()


@router.callback_query(F.data.startswith("catalog:type:") & ~F.data.startswith("catalog:filter"))
async def view_by_type(call: CallbackQuery):
    pass  # Добавь логику фильтрации, если нужно