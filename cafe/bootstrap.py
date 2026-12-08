"""Сборка приложения: БД, сервисы. Используется интерфейсом, скриптами и тестами."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine

from cafe.config import Settings, load_settings
from cafe.db import SessionFactory, create_db_engine, create_schema, create_session_factory
from cafe.seed import seed_reference_data
from cafe.services.auth_service import AuthService
from cafe.services.clock import Clock
from cafe.services.employee_service import EmployeeService
from cafe.services.file_storage import FileStorage
from cafe.services.order_service import OrderService
from cafe.services.payment_service import PaymentService
from cafe.services.report_service import ReportService
from cafe.services.shift_service import ShiftService


@dataclass
class AppContext:
    settings: Settings
    engine: Engine
    session_factory: SessionFactory
    clock: Clock
    storage: FileStorage
    auth: AuthService
    employees: EmployeeService
    shifts: ShiftService
    orders: OrderService
    payments: PaymentService
    reports: ReportService

    def close(self) -> None:
        self.engine.dispose()


def build_context(
    settings: Settings | None = None, clock: Clock | None = None, seed: bool = True
) -> AppContext:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(settings.database_url)
    create_schema(engine)
    session_factory = create_session_factory(engine)
    if seed:
        with session_factory.begin() as session:
            seed_reference_data(session)
    clock = clock or Clock()
    storage = FileStorage(settings.data_dir)
    shifts = ShiftService(session_factory, clock)
    return AppContext(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        clock=clock,
        storage=storage,
        auth=AuthService(session_factory),
        employees=EmployeeService(session_factory, storage, clock, shifts),
        shifts=shifts,
        orders=OrderService(session_factory, clock),
        payments=PaymentService(session_factory, clock),
        reports=ReportService(session_factory, clock),
    )
