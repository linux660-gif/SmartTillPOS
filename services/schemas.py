from pydantic import BaseModel, Field
from typing import Optional

class EmployeeCreate(BaseModel):
    full_name : str
    username :str = Field(min_length=3)
    role:str = "cashier"
    branch_id : int = 1

class EmployeeOut(BaseModel):
    id : int
    full_name : str
    role : str
    branch_id : int
    is_active : bool

    class Config:
        from_attributes = True
class EployeeCreateResponse(EmployeeOut):
    temp_password: str

class LoginRequest(BaseModel):
    usename: str
    password: str

class TokenResponse(BaseModel):
    acces_token : str
    token_type : str
    username : str
    role : str

class ChangePasswordRequest(BaseModel):
    old_password : str
    new_password: str = Field(min_length=8)