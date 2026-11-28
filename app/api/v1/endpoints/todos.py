import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser
from app.core.exceptions import NotFoundError
from app.crud import todo as todo_crud
from app.db.database import SessionDependency
from app.models.generic import Message
from app.models.todo import (
    ToDoListCreate,
    ToDoListPublic,
    ToDoListsPublic,
    ToDoListUpdate,
)

router = APIRouter()

TODO_NOT_FOUND = "ToDo not found"


@router.post("/", response_model=ToDoListPublic, status_code=status.HTTP_201_CREATED)
async def create_todo(
    session: SessionDependency, current_user: CurrentUser, todo_create: ToDoListCreate
) -> ToDoListPublic:
    todo = await todo_crud.create_todo(
        session=session, todo_create=todo_create, current_user=current_user
    )
    return ToDoListPublic.model_validate(todo)


@router.get("/", response_model=ToDoListsPublic)
async def read_todos(
    session: SessionDependency,
    current_user: CurrentUser,
    skip: int = Query(default=0, ge=0, le=1_000_000),
    limit: int = Query(default=100, ge=1, le=500),
) -> ToDoListsPublic:
    """List visible todos, newest first. ``count`` is the total, not the page size.

    SUPER sees all todos, ADMIN sees their own and regular users' todos,
    USER sees only their own.
    """
    return await todo_crud.get_todos(
        session=session, current_user=current_user, skip=skip, limit=limit
    )


@router.get("/{id}", response_model=ToDoListPublic)
async def read_todo_by_id(
    session: SessionDependency, current_user: CurrentUser, id: uuid.UUID
) -> ToDoListPublic:
    todo = await todo_crud.get_todo_by_id(
        session=session, id=id, current_user=current_user
    )
    if not todo:
        raise NotFoundError(TODO_NOT_FOUND)
    return ToDoListPublic.model_validate(todo)


@router.patch("/{id}", response_model=ToDoListPublic)
async def update_todo(
    session: SessionDependency,
    current_user: CurrentUser,
    id: uuid.UUID,
    todo_update: ToDoListUpdate,
) -> ToDoListPublic:
    todo = await todo_crud.update_todo(
        session=session, id=id, todo_update=todo_update, current_user=current_user
    )
    if not todo:
        raise NotFoundError(TODO_NOT_FOUND)
    return ToDoListPublic.model_validate(todo)


@router.delete("/{id}", response_model=Message)
async def delete_todo(
    session: SessionDependency, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    if not await todo_crud.delete_todo(
        session=session, id=id, current_user=current_user
    ):
        raise NotFoundError(TODO_NOT_FOUND)
    return Message(message="ToDo deleted successfully")
