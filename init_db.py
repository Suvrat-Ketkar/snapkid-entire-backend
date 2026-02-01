import asyncio
import sys
import os

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import create_db_and_tables
# Import ALL models here to ensure they are registered with SQLModel.metadata
from app.models.user import User
from app.models.school import School
from app.models.branch import Branch
from app.models.school_class import SchoolClass
from app.models.student import Student, StudentFace
from app.models.media import Media, MediaFolder
from app.models.media_student_link import MediaStudentLink

async def main():
    print("🚀 Initializing database tables...")
    try:
        await create_db_and_tables()
        print("✅ All tables created successfully (or already exist).")
    except Exception as e:
        print(f"❌ Error creating tables: {e}")

if __name__ == "__main__":
    asyncio.run(main())
