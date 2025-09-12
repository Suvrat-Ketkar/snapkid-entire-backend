"""Seed database with test data."""

import asyncio
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.services.user_service import UserService
from app.models.user import UserRole
from app.models.school import School
from app.models.branch import Branch


async def create_test_data():
    """Create test schools, branches, and users."""
    
    async with AsyncSessionLocal() as session:
        
        print("🌱 Seeding test data...")
        
        # Create a test school
        school = School(
            name="Sunshine Preschool",
            address="123 Happy Street, Education City",
            gst_no="12ABCDE3456F7G8",
            phone="9876543210",
            email="admin@sunshinepreschool.com",
            owner_email="owner@sunshinepreschool.com",
            is_active=True
        )
        session.add(school)
        await session.commit()
        await session.refresh(school)
        print(f"✅ Created school: {school.name}")
        
        # Create a test branch
        branch = Branch(
            name="Main Branch",
            address="123 Happy Street, Education City",
            phone="9876543211",
            email="main@sunshinepreschool.com",
            school_id=school.id
        )
        session.add(branch)
        await session.commit()
        await session.refresh(branch)
        print(f"✅ Created branch: {branch.name}")
        
        # Create test users
        user_service = UserService(session)
        
        # Create Global Admin (no school_id, no branch_id)
        global_admin = await user_service.create_user(
            name="Super Admin",
            phone="0000000000",
            role=UserRole.GLOBAL_ADMIN,
            email="globaladmin@snapkid.com"
        )
        print(f"✅ Created global admin: {global_admin.name} (Phone: {global_admin.phone})")
        
        # Create Owner (school_id, no branch_id)
        owner = await user_service.create_user(
            name="John Owner",
            phone="1111111111",
            role=UserRole.OWNER,
            school_id=school.id,
            email="owner@sunshinepreschool.com"
        )
        print(f"✅ Created owner: {owner.name} (Phone: {owner.phone})")
        
        # Create additional Owner (school_id, no branch_id)
        school_admin = await user_service.create_user(
            name="Sarah School Owner",
            phone="1234567890",
            role=UserRole.OWNER,
            school_id=school.id,
            email="schoolowner2@sunshinepreschool.com"
        )
        print(f"✅ Created additional owner: {school_admin.name} (Phone: {school_admin.phone})")
        
        # Create Branch Admin (school_id and branch_id)
        branch_admin = await user_service.create_user(
            name="Jane Branch Admin",
            phone="2222222222",
            role=UserRole.BRANCH_ADMIN,
            school_id=school.id,
            branch_id=branch.id,
            email="branchadmin@sunshinepreschool.com"
        )
        print(f"✅ Created branch admin: {branch_admin.name} (Phone: {branch_admin.phone})")
        
        # Create Teacher (school_id and branch_id)
        teacher = await user_service.create_user(
            name="Mary Teacher",
            phone="3333333333",
            role=UserRole.TEACHER,
            school_id=school.id,
            branch_id=branch.id,
            email="teacher@sunshinepreschool.com"
        )
        print(f"✅ Created teacher: {teacher.name} (Phone: {teacher.phone})")
        
        # Create Parent (school_id and branch_id)
        parent = await user_service.create_user(
            name="Bob Parent",
            phone="4444444444",
            role=UserRole.PARENT,
            school_id=school.id,
            branch_id=branch.id,
            email="parent@example.com"
        )
        print(f"✅ Created parent: {parent.name} (Phone: {parent.phone})")
        
        print("\n🎉 Test data seeding complete!")
        print("\n📝 Test Users Created:")
        print("======================")
        print(f"Global Admin:  {global_admin.name} - Phone: {global_admin.phone}")
        print(f"Owner:         {owner.name} - Phone: {owner.phone}")
        print(f"Additional Owner: {school_admin.name} - Phone: {school_admin.phone}")
        print(f"Branch Admin:  {branch_admin.name} - Phone: {branch_admin.phone}")
        print(f"Teacher:       {teacher.name} - Phone: {teacher.phone}")
        print(f"Parent:        {parent.name} - Phone: {parent.phone}")
        print("\n💡 You can now test the authentication API with these phone numbers!")
        print("💡 OTPs will be printed in the console during development.")


if __name__ == "__main__":
    asyncio.run(create_test_data())
