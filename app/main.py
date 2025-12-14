from fastapi import FastAPI, Request, Depends, Form, Query
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
import base64
from .database import Base, engine, get_db
from .models import User, Place
from .auth import hash_password, verify_password, create_access_token, COOKIE_NAME
from .deps import get_current_user

Base.metadata.create_all(bind=engine)

app = FastAPI(title="CityBites")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)

def toast_redirect(url: str, msg: str) -> RedirectResponse:
    resp = redirect(url)
    encoded = base64.urlsafe_b64encode(msg.encode("utf-8")).decode("ascii")
    resp.set_cookie("toast", encoded, max_age=10, samesite="lax")
    return resp

@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse("index.html", {"request": request, "user": user})


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    if get_current_user(request, db):
        return redirect("/places")
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@app.post("/register")
def register(
    request: Request,
    email: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    username = username.strip()

    exists = db.query(User).filter(or_(User.email == email, User.username == username)).first()
    if exists:
        return templates.TemplateResponse("register.html", {"request": request, "error": "Email або username вже зайняті."})

    user = User(email=email, username=username, hashed_password=hash_password(password))
    db.add(user)
    db.commit()

    token = create_access_token(subject=email)
    resp = toast_redirect("/places", "Акаунт створено ✅")
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    if get_current_user(request, db):
        return redirect("/places")
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Невірний email або пароль."})

    token = create_access_token(subject=user.email)
    resp = toast_redirect("/places", "Вхід виконано ✅")
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp


@app.post("/logout")
def logout():
    resp = toast_redirect("/", "Вийшли з акаунту 👋")
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.get("/places", response_class=HTMLResponse)
def places(
    request: Request,
    q: str = Query(default=""),
    category: str = Query(default="all"),
    city: str = Query(default=""),
    min_rating: float = Query(default=0.0),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    PAGE_SIZE = 8
    offset = (page - 1) * PAGE_SIZE

    conditions = [Place.owner_id == user.id]

    if q.strip():
        s = f"%{q.strip()}%"
        conditions.append(or_(Place.name.ilike(s), Place.note.ilike(s)))

    if category != "all":
        conditions.append(Place.category == category)

    if city.strip():
        conditions.append(Place.city.ilike(f"%{city.strip()}%"))

    if min_rating > 0:
        conditions.append(Place.rating >= min_rating)

    base = db.query(Place).filter(and_(*conditions))

    total = base.count()
    items = base.order_by(Place.id.desc()).offset(offset).limit(PAGE_SIZE).all()

    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)

    return templates.TemplateResponse("places.html", {
        "request": request,
        "user": user,
        "items": items,
        "q": q,
        "category": category,
        "city": city,
        "min_rating": min_rating,
        "page": page,
        "pages": pages,
        "total": total,
    })


@app.get("/places/new", response_class=HTMLResponse)
def place_new_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")
    return templates.TemplateResponse("place_form.html", {
        "request": request, "user": user, "mode": "create", "place": None, "error": None
    })


@app.post("/places/new")
def place_create(
    request: Request,
    name: str = Form(...),
    city: str = Form(...),
    category: str = Form(...),
    rating: float = Form(...),
    note: str = Form(""),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    name, city, category = name.strip(), city.strip(), category.strip()
    note = note.strip()

    if not name or not city:
        return templates.TemplateResponse("place_form.html", {
            "request": request, "user": user, "mode": "create", "place": None, "error": "Name і City обовʼязкові."
        })

    rating = float(rating)
    if rating < 0 or rating > 5:
        return templates.TemplateResponse("place_form.html", {
            "request": request, "user": user, "mode": "create", "place": None, "error": "Rating має бути від 0 до 5."
        })

    p = Place(name=name, city=city, category=category, rating=rating, note=note, owner_id=user.id)
    db.add(p)
    db.commit()
    return toast_redirect("/places", "Місце додано ✅")


@app.get("/places/{place_id}/edit", response_class=HTMLResponse)
def place_edit_page(place_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    place = db.query(Place).filter(Place.id == place_id, Place.owner_id == user.id).first()
    if not place:
        return toast_redirect("/places", "Не знайдено 🤷")

    return templates.TemplateResponse("place_form.html", {
        "request": request, "user": user, "mode": "edit", "place": place, "error": None
    })


@app.post("/places/{place_id}/edit")
def place_edit(
    place_id: int,
    request: Request,
    name: str = Form(...),
    city: str = Form(...),
    category: str = Form(...),
    rating: float = Form(...),
    note: str = Form(""),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    place = db.query(Place).filter(Place.id == place_id, Place.owner_id == user.id).first()
    if not place:
        return toast_redirect("/places", "Не знайдено 🤷")

    name, city, category = name.strip(), city.strip(), category.strip()
    note = note.strip()

    rating = float(rating)
    if rating < 0 or rating > 5:
        return templates.TemplateResponse("place_form.html", {
            "request": request, "user": user, "mode": "edit", "place": place, "error": "Rating має бути від 0 до 5."
        })

    place.name = name
    place.city = city
    place.category = category
    place.rating = rating
    place.note = note
    db.commit()
    return toast_redirect("/places", "Збережено ✅")


@app.post("/places/{place_id}/delete")
def place_delete(place_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    place = db.query(Place).filter(Place.id == place_id, Place.owner_id == user.id).first()
    if place:
        db.delete(place)
        db.commit()
    return toast_redirect("/places", "Видалено 🗑️")
