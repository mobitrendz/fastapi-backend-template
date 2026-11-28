from fastapi import APIRouter

from .endpoints import activities, admin_dashboard, dashboard, login, todos, users

api_router = APIRouter()
api_router.include_router(login.router, prefix="/login", tags=["Login"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(todos.router, prefix="/todos", tags=["ToDos"])
api_router.include_router(
    activities.router, prefix="/activities", tags=["User Activities"]
)
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"])
api_router.include_router(
    admin_dashboard.router, prefix="/admin/dashboard", tags=["Admin Dashboard"]
)
