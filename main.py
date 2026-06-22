from fastapi import FastAPI, Request, Form, Depends, HTTPException, status, Cookie
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import logging
import os
from typing import Optional

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- База данных ---
DATABASE_URL = "sqlite:///./nepokor.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- Модели ---
class Direction(Base):
    __tablename__ = "directions"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    icon_class = Column(String(100), nullable=False)
    order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

class FAQ(Base):
    __tablename__ = "faq"
    id = Column(Integer, primary_key=True, index=True)
    question = Column(String(500), nullable=False)
    answer = Column(Text, nullable=False)
    order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

class Application(Base):
    __tablename__ = "applications"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    phone = Column(String(50), nullable=False)
    email = Column(String(200), nullable=True)
    about = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    is_processed = Column(Boolean, default=False)

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    hashed_password = Column(String(200), nullable=False)

# Создание таблиц
Base.metadata.create_all(bind=engine)

# --- Функции для паролей ---
def verify_password(plain, hashed):
    return check_password_hash(hashed, plain)

def get_password_hash(password):
    return generate_password_hash(password)

# --- Начальное наполнение БД (направления) ---
def seed_initial_data():
    db = SessionLocal()
    if db.query(Direction).count() == 0:
        directions = [
            {"title": "Поисковая работа", "description": "Вахты памяти, работа с архивами, поиск и подъём останков бойцов, установление имён.", "icon_class": "fas fa-search-location", "order": 1},
            {"title": "Начальная военная подготовка", "description": "Строевая, огневая, тактическая подготовка, современные средства защиты.", "icon_class": "fas fa-user-graduate", "order": 2},
            {"title": "Управление БПЛА", "description": "Обучение пилотированию дронов, сборка и ремонт, разведывательные полёты.", "icon_class": "fas fa-drone", "order": 3},
            {"title": "Тактическая медицина", "description": "Навыки первой помощи, эвакуация, аптечки и действия в экстремальных условиях.", "icon_class": "fas fa-heartbeat", "order": 4},
            {"title": "Волонтёрство", "description": "Помощь ветеранам, благоустройство мемориалов, поддержка семей участников СВО.", "icon_class": "fas fa-hand-holding-heart", "order": 5},
            {"title": "Исторический клуб", "description": "Лекции, реконструкции, изучение военной истории и краеведения Ленинградской области.", "icon_class": "fas fa-history", "order": 6},
        ]
        for d in directions:
            db.add(Direction(**d))
        db.commit()
        logger.info("Добавлены начальные направления")
    db.close()

# --- Создание первого админа ---
def create_first_admin():
    db = SessionLocal()
    if db.query(Admin).count() == 0:
        admin = Admin(username="admin", hashed_password=get_password_hash("admin123"))
        db.add(admin)
        db.commit()
        logger.info("Создан администратор: admin / admin123")
    db.close()

seed_initial_data()
create_first_admin()

# --- FastAPI app ---
app = FastAPI(title="Непокорённый рубеж")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Dependency для получения сессии БД
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Вспомогательная функция проверки администратора ---
def get_current_admin(request: Request, db: Session = Depends(get_db)) -> Optional[Admin]:
    admin_id = request.cookies.get("admin_id")
    if not admin_id:
        return None
    try:
        admin = db.query(Admin).filter(Admin.id == int(admin_id)).first()
        return admin
    except:
        return None

# --- Публичные маршруты ---
@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    directions = db.query(Direction).filter(Direction.is_active == True).order_by(Direction.order).all()
    faqs = db.query(FAQ).filter(FAQ.is_active == True).order_by(FAQ.order).all()
    success = request.query_params.get("success") == "true"
    return templates.TemplateResponse("index.html", {
        "request": request,
        "directions": directions,
        "faqs": faqs,
        "success": success
    })

@app.post("/submit")
async def submit_form(
    name: str = Form(...),
    phone: str = Form(...),
    email: str = Form(None),
    about: str = Form(None),
    db: Session = Depends(get_db)
):
    app = Application(name=name, phone=phone, email=email, about=about)
    db.add(app)
    db.commit()
    return RedirectResponse(url="/?success=true", status_code=303)

# --- Админ-панель ---
@app.get("/admin/login", response_class=HTMLResponse)
async def admin_login_form(request: Request):
    return templates.TemplateResponse("admin_login.html", {"request": request})

@app.post("/admin/login")
async def admin_login(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not verify_password(password, admin.hashed_password):
        return templates.TemplateResponse("admin_login.html", {
            "request": Request,
            "error": "Неверный логин или пароль"
        }, status_code=401)
    response = RedirectResponse(url="/admin/dashboard", status_code=303)
    response.set_cookie(key="admin_id", value=str(admin.id))
    return response

@app.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    directions = db.query(Direction).order_by(Direction.order).all()
    faqs = db.query(FAQ).order_by(FAQ.order).all()
    applications = db.query(Application).order_by(Application.created_at.desc()).all()
    return templates.TemplateResponse("admin_dashboard.html", {
        "request": request,
        "directions": directions,
        "faqs": faqs,
        "applications": applications
    })

# Маршруты управления (CRUD)
@app.post("/admin/direction/add")
async def add_direction(
    title: str = Form(...),
    description: str = Form(...),
    icon_class: str = Form(...),
    order: int = Form(0),
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    direction = Direction(title=title, description=description, icon_class=icon_class, order=order)
    db.add(direction)
    db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.post("/admin/direction/edit/{direction_id}")
async def edit_direction(
    direction_id: int,
    title: str = Form(...),
    description: str = Form(...),
    icon_class: str = Form(...),
    order: int = Form(0),
    is_active: bool = Form(True),
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    direction = db.query(Direction).filter(Direction.id == direction_id).first()
    if direction:
        direction.title = title
        direction.description = description
        direction.icon_class = icon_class
        direction.order = order
        direction.is_active = is_active
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.get("/admin/direction/delete/{direction_id}")
async def delete_direction(direction_id: int, db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    direction = db.query(Direction).filter(Direction.id == direction_id).first()
    if direction:
        db.delete(direction)
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.post("/admin/faq/add")
async def add_faq(question: str = Form(...), answer: str = Form(...), order: int = Form(0), db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    faq = FAQ(question=question, answer=answer, order=order)
    db.add(faq)
    db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.post("/admin/faq/edit/{faq_id}")
async def edit_faq(faq_id: int, question: str = Form(...), answer: str = Form(...), order: int = Form(0), is_active: bool = Form(True), db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if faq:
        faq.question = question
        faq.answer = answer
        faq.order = order
        faq.is_active = is_active
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.get("/admin/faq/delete/{faq_id}")
async def delete_faq(faq_id: int, db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    faq = db.query(FAQ).filter(FAQ.id == faq_id).first()
    if faq:
        db.delete(faq)
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.get("/admin/application/process/{app_id}")
async def process_application(app_id: int, db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    if not admin: return RedirectResponse(url="/admin/login", status_code=303)
    app = db.query(Application).filter(Application.id == app_id).first()
    if app:
        app.is_processed = True
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)


@app.get("/admin/application/delete/{app_id}")
async def delete_application(
        app_id: int,
        db: Session = Depends(get_db),
        admin: Admin = Depends(get_current_admin)
):
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)


    application = db.query(Application).filter(Application.id == app_id).first()
    if application:
        db.delete(application)
        db.commit()

    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.get("/admin/logout")
async def admin_logout():
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie("admin_id")
    return response

@app.get("/health")
async def health():
    return {"status": "ok"}