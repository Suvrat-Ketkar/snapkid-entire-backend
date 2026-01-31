"""Cleanup leftover test data from verify_ai_logic.py and verify_multi_tag.py"""

import asyncio
from sqlalchemy import text
from app.core.database import AsyncSessionLocal


async def cleanup_test_data():
    """Delete all test data created by verification scripts."""
    
    async with AsyncSessionLocal() as session:
        print("🧹 Cleaning up test data from verify scripts...")
        
        # 1. Delete media_student_link entries for test media
        result = await session.execute(text("""
            DELETE FROM media_student_link 
            WHERE media_id IN (
                SELECT id FROM media WHERE filename LIKE 'test_ai_%' OR filename LIKE 'test_multi_%'
            )
        """))
        print(f"✅ Deleted {result.rowcount} media_student_link entries")
        
        # 2. Delete test media
        result = await session.execute(text("""
            DELETE FROM media WHERE filename LIKE 'test_ai_%' OR filename LIKE 'test_multi_%'
        """))
        print(f"✅ Deleted {result.rowcount} test media records")
        
        # 3. Delete ALL StudentFace records for test students first (FK constraint)
        result = await session.execute(text("""
            DELETE FROM student_faces 
            WHERE student_id IN (
                SELECT id FROM student 
                WHERE name LIKE 'Test Student%' OR name LIKE 'Student 1 %' OR name LIKE 'Student 2 %'
            )
        """))
        print(f"✅ Deleted {result.rowcount} test StudentFace records")
        
        # 4. Delete test Students (with name patterns from verify scripts)
        result = await session.execute(text("""
            DELETE FROM student 
            WHERE name LIKE 'Test Student%' OR name LIKE 'Student 1 %' OR name LIKE 'Student 2 %'
        """))
        print(f"✅ Deleted {result.rowcount} test Student records")
        
        # 5. Delete test MediaFolders created by verify_ai_logic
        result = await session.execute(text("""
            DELETE FROM mediafolder WHERE name = 'Test Folder Logic'
        """))
        print(f"✅ Deleted {result.rowcount} test MediaFolder records")
        
        await session.commit()
        print("\n🎉 Cleanup complete! You can now run fresh tests.")


if __name__ == "__main__":
    asyncio.run(cleanup_test_data())
