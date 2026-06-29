"""Cleanup leftover test data from verify_ai_logic.py and verify_multi_tag.py"""

import asyncio
from sqlalchemy import text
from app.core.database import AsyncSessionLocal


async def cleanup_test_data():
    """Delete all test data created by verification scripts."""
    
    async with AsyncSessionLocal() as session:
        print("[CLEANUP] Cleaning up test data from verify scripts...")
        
        # Fetch all media records before deletion to delete corresponding S3 objects
        media_result = await session.execute(text("""
            SELECT m.filename, f.branch_id::text
            FROM media m
            JOIN mediafolder f ON m.folder_id = f.id
        """))
        media_items = media_result.fetchall()
        
        if media_items:
            from app.core.storage import storage
            print(f"[CLEANUP] Deleting {len(media_items)} files from S3/local storage...")
            for item in media_items:
                filename = item[0]
                branch_id = item[1]
                try:
                    await storage.delete_file(filename, f"branch_{branch_id}")
                    print(f"[OK] Deleted file {filename} from storage")
                except Exception as e:
                    print(f"[WARN] Failed to delete file {filename} from storage: {e}")
        else:
            print("[INFO] No media files found in database to delete from storage")

        # 1. Delete all media_student_link entries
        result = await session.execute(text("""
            DELETE FROM media_student_link
        """))
        print(f"[OK] Deleted {result.rowcount} media_student_link entries")
        
        # 2. Delete all media records
        result = await session.execute(text("""
            DELETE FROM media
        """))
        print(f"[OK] Deleted {result.rowcount} media records")
        
        # 3. Delete ALL StudentFace records for test students first (FK constraint)
        result = await session.execute(text("""
            DELETE FROM student_faces 
            WHERE student_id IN (
                SELECT id FROM student 
                WHERE name LIKE 'Test Student%' OR name LIKE 'Student 1 %' OR name LIKE 'Student 2 %'
            )
        """))
        print(f"[OK] Deleted {result.rowcount} test StudentFace records")
        
        # 4. Delete test Students (with name patterns from verify scripts)
        result = await session.execute(text("""
            DELETE FROM student 
            WHERE name LIKE 'Test Student%' OR name LIKE 'Student 1 %' OR name LIKE 'Student 2 %'
        """))
        print(f"[OK] Deleted {result.rowcount} test Student records")
        
        # 5. Delete test MediaFolders created by verify_ai_logic
        result = await session.execute(text("""
            DELETE FROM mediafolder WHERE name = 'Test Folder Logic'
        """))
        print(f"[OK] Deleted {result.rowcount} test MediaFolder records")
        
        await session.commit()
        print("\n[DONE] Cleanup complete! You can now run fresh tests.")


if __name__ == "__main__":
    asyncio.run(cleanup_test_data())
