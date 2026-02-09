
import asyncio
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from sqlalchemy import text

async def cleanup_benchmarking_data():
    print("=" * 60)
    print("Benchmarking Data Cleanup (Simple)")
    print("=" * 60)
    
    async with AsyncSessionLocal() as session:
        # 1. Count students
        print("\n[1/4] Counting benchmarking students...")
        result = await session.execute(
            text("SELECT COUNT(*) FROM student WHERE name LIKE 'Bench Student%'")
        )
        count = result.scalar()
        print(f"Found {count} benchmarking students")
        
        if count == 0:
            print("Nothing to delete.")
            return
        
        # 2. Delete Media records (to avoid foreign key constraint)
        print("\n[2/4] Deleting Media records...")
        result = await session.execute(
            text("DELETE FROM media WHERE student_id IN (SELECT id FROM student WHERE name LIKE 'Bench Student%')")
        )
        await session.commit()
        print(f"OK: Deleted media records")
        
        # 3. Delete StudentFace records
        print("\n[3/4] Deleting StudentFace records...")
        result = await session.execute(
            text("DELETE FROM student_face WHERE student_id IN (SELECT id FROM student WHERE name LIKE 'Bench Student%')")
        )
        await session.commit()
        print(f"OK: Deleted student_face records")
        
        # 4. Delete Student records
        print("\n[4/4] Deleting Student records...")
        result = await session.execute(
            text("DELETE FROM student WHERE name LIKE 'Bench Student%'")
        )
        await session.commit()
        print(f"OK: Deleted {result.rowcount} student records")
    
    print("\n" + "=" * 60)
    print("Cleanup Complete!")
    print("Note: Rekognition faces should be cleaned manually or via AWS console")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(cleanup_benchmarking_data())
