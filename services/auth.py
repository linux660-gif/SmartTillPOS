import secrets
import string
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from jose import JWTError, jwt

SECRET_KEY = "GHANGE_THIS_TO_A_LONG_RANDOM_SECRET_FOR_PRODUCTION"
ALGORITHIM = "HS256"
ACCESS_TOKEN_EPIRE_MINUTES = 60 * 8 #if the shift is only 8 hour long
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password:str)-> str:
    return pwd_context(password)

def verify_password(plain:str, hashed:str)-> bool:
    return pwd_context.verify(plain, hashed)

def create_access_token(data:dict)->str:
    to_encode = data.copy()
    epire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EPIRE_MINUTES)
    to_encode.update({"exp": epire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHIM)

def decode_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=ALGORITHIM)
    except JWTError:
        return None
    
    #user specific password generator
def _first_vowel(name: str) -> str:
        for char in name:
            if char in "aeiouAEIOU":
                return char
        return "X"
    
def middle_letter(name:str)-> str:
    clean = name.replace(" ","")
    if not clean:
        return "X"
    return clean[len(clean)//2]

def generate_employee_password(role:str, full_name:str, employee_number:int) -> str:
    """
    cashier: Csr+ First + Middle + FirstVowel + 2-digit number
    manager: Mng + " + " + " + " + "
    Admin: Adm
    Eample: Brian Kiprop,Cashier,Id 07 -> CsrBKi07
    """

    prefixes = {
        "cashier":"Csr",
        "manager":"Mng",
        "admin":"Adm",
    }
    prefix = prefixes.get(role.lower(), "Emp")

    clean_name = full_name.strip()
    first_letter = clean_name[0] if clean_name else "X"
    middle = middle_letter(clean_name)
    vowel = _first_vowel(clean_name)
    number_part = str(employee_number)[-2:].zfill(2)

    return f"{prefix}{first_letter}{middle}{vowel}{number_part}"

