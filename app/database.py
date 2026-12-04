import os   # allows program to interact directly with the os
from dotenv import load_dotenv # this reads the env files in the project
from sqlalchemy import create_engine # builds the core connection to the database
from sqlalchemy.orm import DeclarativeBase,sessionmaker  #orm is object relational mapping , declarative base used to define the base template and sessionmaker used to make sessions for the workspace

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL, pool_pre_ping=True) #pool pre ping is a safety measure sqlalchemy pings b4 establigin conncetions

SessionLocal = sessionmaker(autocommit=False, autoflush=False ,bind= engine)
#  autocommit=False: Changes are not saved automatically; you must explicitly call db.commit() to save data, preventing accidental partial saves.
# autoflush=False: Changes are not automatically sent to the database before queries run, giving you manual control over when data syncs.
# bind=engine: Connects all sessions created by SessionLocal to the engine we created on the previous line.

# makes py class later every db created will inherit from this class
class OrmBase(DeclarativeBase):  
    pass   

def get_db():
    db = SessionLocal()
    try:
        yield db   #pauses function and hands the db to whichever session requested it
    finally:
        db.close()  
    


