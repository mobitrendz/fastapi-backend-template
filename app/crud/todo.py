import uuid
from typing import Any, cast

from sqlalchemy import Select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models.todo import (
    ToDoList,
    ToDoListCreate,
    ToDoListsPublic,
    ToDoListUpdate,
)
from app.models.user import User, UserRole


async def create_todo(
    *, session: AsyncSession, todo_create: ToDoListCreate, current_user: User
) -> ToDoList:
    todo = ToDoList.model_validate(todo_create, update={"user_id": current_user.id})
    session.add(todo)
    await session.commit()
    await session.refresh(todo)
    return todo


def _visible_todos(current_user: User) -> Select[tuple[ToDoList]]:
    """SUPER sees all todos; ADMIN sees their own plus regular users'; USER sees own."""
    if current_user.role == UserRole.SUPER:
        return select(ToDoList)
    if current_user.role == UserRole.ADMIN:
        return (
            select(ToDoList)
            .join(User, cast(Any, ToDoList.user_id) == User.id)
            .where((ToDoList.user_id == current_user.id) | (User.role == UserRole.USER))
        )
    return select(ToDoList).where(ToDoList.user_id == current_user.id)


async def get_todos(
    *,
    session: AsyncSession,
    current_user: User,
    skip: int = 0,
    limit: int = 100,
) -> ToDoListsPublic:
    visible = _visible_todos(current_user)
    total = (
        await session.execute(select(func.count()).select_from(visible.subquery()))
    ).scalar_one()
    statement = (
        visible.order_by(cast(Any, ToDoList.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    todos = (await session.execute(statement)).scalars().all()
    return ToDoListsPublic.model_validate({"data": list(todos), "count": total})


async def get_todo_by_id(
    *, session: AsyncSession, id: uuid.UUID, current_user: User
) -> ToDoList | None:
    statement = select(ToDoList).where(ToDoList.id == id)
    result = await session.execute(statement)
    todo = result.scalars().first()

    if not todo:
        return None

    if current_user.role == UserRole.SUPER:
        return todo

    if todo.user_id == current_user.id:
        return todo

    if current_user.role == UserRole.ADMIN:
        owner = await session.get(User, todo.user_id)
        if owner and owner.role == UserRole.USER:
            return todo

    return None


async def update_todo(
    *,
    session: AsyncSession,
    id: uuid.UUID,
    todo_update: ToDoListUpdate,
    current_user: User,
) -> ToDoList | None:
    todo = await get_todo_by_id(session=session, id=id, current_user=current_user)
    if not todo:
        return None

    update_data = todo_update.model_dump(exclude_unset=True)
    todo.sqlmodel_update(update_data)
    session.add(todo)
    await session.commit()
    await session.refresh(todo)
    return todo


async def delete_todo(
    *, session: AsyncSession, id: uuid.UUID, current_user: User
) -> bool:
    todo = await get_todo_by_id(session=session, id=id, current_user=current_user)
    if not todo:
        return False

    await session.delete(todo)
    await session.commit()
    return True
