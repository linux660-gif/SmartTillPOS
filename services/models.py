import sqlalchemy
import time
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from database import Base

class Employee(base):
    __tablename__='employees'

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role =Column(String, default='employee1')#employee1 can be MANAGER, CASHIER, OR ADMIN
    branch_id = Column(Integer, deafult=1)#1 can vary 
    is_active = Column(Boolean, default=True)
    must_change_password = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    