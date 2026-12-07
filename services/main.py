from fastapi import FastAPI, Depends, HTTPExeption
from fastapi.security import OAuth2passwordBearer
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from jose import JWTError, jwt

from database import Base, engine, get_db
from models import Employee
import schemas
import auth

#setting things up
Base.metadata.create_all(bind=engine)
app = FastAPI(title="Smart Till - Enployee Aunthenticator")
oauth2_scheme = OAuth2passwordBearer(tokenUrl="/login")

def get_current_employee(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    payload = auth.decode_token(token)
    if not payload:
        raise HTTPExeption(status_code= 401, detail="Invalid Token")
    employee = db.querry(Employee).filter(Employee.username == payload.get("sub")).first()
    if not employee or not employee.is_active:
        raise HTTPExeption(status_code=401, detail="Employee not found or innactive")
    return employee
    
@app.post("/employees", response_model=schemas.EployeeCreateResponse)
def create_employee(data: schemas.EployeeCreate, db: Session = Depends(get_db)):
    existing = db.query(Employee).filter(Employee.username == data.username).first()
    if existing:
        raise HTTPExeption(status_code=400, dtail="Username already exists")
    
    new_emp = Employee(
        full_name=data.full_name,
        username=data.username,
        hashed_password= "temp",
        role=data.role,
        branch_id=data.branch_id,
        must_change_password=True
    )
    db.add(new_emp)
    db.flush()
    #the pasword generator fromm auth.py
    temp_password = auth.generate_employee_password(
        role=data.role,
        full_name=data.full_name,
        employee_number=new_emp.id

    )

    new_emp.hashed_password = auth.hash_password(temp_password)
    db.commit()
    db.refresh(new_emp)
    return {**schemas.EmployeeOut.from_orm(new_emp).dict(), "temp_password": temp_password}

@app.post("/login", response_model=schemas.TokenResponse)
def login(data: schemas.LoginRequest, db: Session = Depends(get_db)):
    emp = db.query(Employee).filter(Employee.username == data.usename).first()
    if not emp or not auth.verify_password(data.password, emp.hashed_password):
        raise HTTPExeption(status_code=401, detail="Wrong username or password")
    if not emp.is_active:
        raise HTTPExeption(status_code=403, detail="Account disabled")
    token = auth.create_access_token({"sub": emp.username, "role": emp.role})
    return {"access_token": token, "username" : emp.username, "role": emp.role}

@app.post("/change_password")
def change_password(
    data: schemas.ChangePasswordRequest,
    db: Session = Depends(get_db),
    current: Employee = Depends(get_current_employee)
):
    
    if not auth.verify_password(data.old_password, current.hashed_password):
        raise HTTPExeption(status_code=400, detail="Old password wrong")
    current.hashed_password = auth.hash_password(data.new_password)
    current.must_change_password = False
    db.commit()
    return{"message": "Password changed succesfully"}


@app.get("/me", response_model=schemas.EmployeeOut)
def me(current: Employee = Depends(get_current_employee)):
    return current