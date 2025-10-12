# """Seed database with test data."""

# import asyncio
# from uuid import uuid4
# from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy import text
# from app.core.database import AsyncSessionLocal
# from app.services.user_service import UserService
# from app.services.branch_assignment_service import BranchAssignmentService
# from app.services.class_assignment_service import ClassAssignmentService
# from app.models.user import UserRole
# from app.models.school import School
# from app.models.branch import Branch
# from app.models.school_class import SchoolClass

# async def clear_data(session: AsyncSession):
#     print("🧹 Clearing existing data...")
#     await session.execute(text('TRUNCATE TABLE "user" RESTART IDENTITY CASCADE;'))
#     await session.execute(text('TRUNCATE TABLE branch RESTART IDENTITY CASCADE;'))
#     await session.execute(text('TRUNCATE TABLE school RESTART IDENTITY CASCADE;'))
#     await session.execute(text('TRUNCATE TABLE branch_assignment RESTART IDENTITY CASCADE;'))
#     await session.commit()

# async def create_test_data():
#     """Create test schools, branches, and users in logical order."""
    
#     async with AsyncSessionLocal() as session:
        
#         print("🌱 Seeding test data...")

#         user_service = UserService(session)

#         # ✅ 1. Create Global Admin
#         global_admin = await user_service.create_user(
#             name="Super Admin",
#             phone="0000000000",
#             role=UserRole.GLOBAL_ADMIN,
#             email="globaladmin@snapkid.com"
#         )
#         print(f"✅ Created global admin: {global_admin.name} (Phone: {global_admin.phone})")

#         # ✅ 2. Create First School and Related Users
#         print("\n🏫 Creating entries for the first school...")

#         # First school
#         school = School(
#             name="Sunshine Preschool",
#             address="123 Happy Street, Education City",
#             gst_no="12ABCDE3456F7G8",
#             phone="9876543210",
#             email="admin@sunshinepreschool.com",
#             owner_email="owner@sunshinepreschool.com",
#             is_active=True
#         )
#         session.add(school)
#         await session.commit()
#         await session.refresh(school)
#         print(f"✅ Created school: {school.name}")

#         # First branch
#         branch = Branch(
#             name="Main Branch",
#             address="123 Happy Street, Education City",
#             phone="9876543211",
#             email="main@sunshinepreschool.com",
#             school_id=school.id
#         )
#         session.add(branch)
#         await session.commit()
#         await session.refresh(branch)
#         print(f"✅ Created branch: {branch.name}")

#         # Owner of first school
#         owner = await user_service.create_user(
#             name="Owner Sunshine Preschool",
#             phone="1111111111",
#             role=UserRole.OWNER,
#             school_id=school.id,
#             email="owner@sunshinepreschool.com"
#         )
#         print(f"✅ Created owner: {owner.name} (Phone: {owner.phone})")

#         # Additional Owner for first school
#         school_admin = await user_service.create_user(
#             name="Sarah School Owner",
#             phone="2222222222",
#             role=UserRole.OWNER,
#             school_id=school.id,
#             email="schoolowner2@sunshinepreschool.com"
#         )
#         print(f"✅ Created additional owner: {school_admin.name} (Phone: {school_admin.phone})")

#         # Branch Admin for first school
#         branch_admin = await user_service.create_user(
#             name="Jane Branch Admin",
#             phone="3333333333",
#             role=UserRole.BRANCH_ADMIN,
#             school_id=school.id,
#             email="branchadmin@sunshinepreschool.com"
#         )
#         # Assign branch to branch admin
#         await BranchAssignmentService(session).assign_branches_to_user(branch_admin.id, [branch.id])
#         print(f"✅ Created branch admin: {branch_admin.name} (Phone: {branch_admin.phone})")

#         # Teacher for first school
#         teacher = await user_service.create_user(
#             name="Mary Teacher",
#             phone="4444444444",
#             role=UserRole.TEACHER,
#             school_id=school.id,
#             email="teacher@sunshinepreschool.com"
#         )
#         await BranchAssignmentService(session).assign_branches_to_user(teacher.id, [branch.id])
#         # Create some classes and assign the teacher to them
#         class_1 = SchoolClass(name="Nursery A", standard="Nursery", division="A", academic_year="2025-2026", school_id=school.id, branch_id=branch.id)
#         class_2 = SchoolClass(name="Nursery B", standard="Nursery", division="B", academic_year="2025-2026", school_id=school.id, branch_id=branch.id)
#         session.add_all([class_1, class_2])
#         await session.commit()
#         await session.refresh(class_1)
#         await session.refresh(class_2)
#         await ClassAssignmentService(session).assign_classes_to_user(teacher.id, [class_1.id, class_2.id])
#         print(f"✅ Created teacher: {teacher.name} (Phone: {teacher.phone})")

#         # Parent for first school
#         parent = await user_service.create_user(
#             name="Bob Parent",
#             phone="5555555555",
#             role=UserRole.PARENT,
#             school_id=school.id,
#             email="parent@example.com"
#         )
#         await BranchAssignmentService(session).assign_branches_to_user(parent.id, [branch.id])
#         print(f"✅ Created parent: {parent.name} (Phone: {parent.phone})")

#         # ✅ 3. Create Second School and Related Users
#         print("\n🏫 Creating entries for the second school...")

#         # Second school
#         school_2 = School(
#             name="Bright Future Academy",
#             address="456 Learning Lane, Knowledge Town",
#             gst_no="98ZYXW7654V3B2A",
#             phone="8765432109",
#             email="admin@brightfuture.com",
#             owner_email="owner@brightfuture.com",
#             is_active=True
#         )
#         session.add(school_2)
#         await session.commit()
#         await session.refresh(school_2)
#         print(f"✅ Created school: {school_2.name}")

#         # Branches for second school
#         branch_2_1 = Branch(
#             name="North Branch",
#             address="789 Success Street, Knowledge Town",
#             phone="8765432110",
#             email="north@brightfuture.com",
#             school_id=school_2.id
#         )
#         session.add(branch_2_1)
#         await session.commit()
#         await session.refresh(branch_2_1)
#         print(f"✅ Created branch: {branch_2_1.name}")

#         branch_2_2 = Branch(
#             name="South Branch",
#             address="321 Achievement Avenue, Knowledge Town",
#             phone="8765432111",
#             email="south@brightfuture.com",
#             school_id=school_2.id
#         )
#         session.add(branch_2_2)
#         await session.commit()
#         await session.refresh(branch_2_2)
#         print(f"✅ Created branch: {branch_2_2.name}")

#         # Owner for second school
#         owner_2 = await user_service.create_user(
#             name="Alice Bright",
#             phone="6666666666",
#             role=UserRole.OWNER,
#             school_id=school_2.id,
#             email="owner@brightfuture.com"
#         )
#         print(f"✅ Created owner: {owner_2.name} (Phone: {owner_2.phone})")

#         print("\n🎉 Test data seeding complete!")
#         print("\n📝 Summary of created users:")
#         print("===========================")
#         print(f"Global Admin:  {global_admin.name} - Phone: {global_admin.phone}")
#         print(f"\nFirst School ({school.name}):")
#         print(f"  Owner:         {owner.name} - Phone: {owner.phone}")
#         print(f"  Additional Owner: {school_admin.name} - Phone: {school_admin.phone}")
#         print(f"  Branch Admin:  {branch_admin.name} - Phone: {branch_admin.phone}")
#         print(f"  Teacher:       {teacher.name} - Phone: {teacher.phone}")
#         print(f"  Parent:        {parent.name} - Phone: {parent.phone}")
#         print(f"\nSecond School ({school_2.name}):")
#         print(f"  Owner:         {owner_2.name} - Phone: {owner_2.phone}")

#         print("\n💡 You can now test the authentication API with these phone numbers!")
#         print("💡 OTPs will be printed in the console during development.")


# if __name__ == "__main__":
#     async def main():
#         async with AsyncSessionLocal() as session:
#             await clear_data(session)
#         await create_test_data()

#     asyncio.run(main())

"""Seed database with test data."""

import asyncio
from uuid import uuid4
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.database import AsyncSessionLocal
from app.services.user_service import UserService
from app.services.branch_assignment_service import BranchAssignmentService
from app.services.class_assignment_service import ClassAssignmentService
from app.models.user import UserRole
from app.models.school import School
from app.models.branch import Branch
from app.models.school_class import SchoolClass
from app.models.student import Student  # ✅ Added Student import


async def clear_data(session: AsyncSession):
    print("🧹 Clearing existing data...")
    await session.execute(text('TRUNCATE TABLE "user" RESTART IDENTITY CASCADE;'))
    await session.execute(text('TRUNCATE TABLE branch RESTART IDENTITY CASCADE;'))
    await session.execute(text('TRUNCATE TABLE school RESTART IDENTITY CASCADE;'))
    await session.execute(text('TRUNCATE TABLE branch_assignment RESTART IDENTITY CASCADE;'))
    await session.execute(text('TRUNCATE TABLE student RESTART IDENTITY CASCADE;'))  # ✅ clear student table
    await session.commit()


async def create_test_data():
    """Create test schools, branches, and users in logical order."""
    
    async with AsyncSessionLocal() as session:
        
        print("🌱 Seeding test data...")

        user_service = UserService(session)

        # ✅ 1. Create Global Admin
        global_admin = await user_service.create_user(
            name="Super Admin",
            phone="0000000000",
            role=UserRole.GLOBAL_ADMIN,
            email="globaladmin@snapkid.com"
        )
        print(f"✅ Created global admin: {global_admin.name} (Phone: {global_admin.phone})")

        # ✅ 2. Create First School and Related Users
        print("\n🏫 Creating entries for the first school...")

        # First school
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

        # First branch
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

        # Owner of first school
        owner = await user_service.create_user(
            name="Owner Sunshine Preschool",
            phone="1111111111",
            role=UserRole.OWNER,
            school_id=school.id,
            email="owner@sunshinepreschool.com"
        )
        print(f"✅ Created owner: {owner.name} (Phone: {owner.phone})")

        # Additional Owner for first school
        school_admin = await user_service.create_user(
            name="Sarah School Owner",
            phone="2222222222",
            role=UserRole.OWNER,
            school_id=school.id,
            email="schoolowner2@sunshinepreschool.com"
        )
        print(f"✅ Created additional owner: {school_admin.name} (Phone: {school_admin.phone})")

        # Branch Admin for first school
        branch_admin = await user_service.create_user(
            name="Jane Branch Admin",
            phone="3333333333",
            role=UserRole.BRANCH_ADMIN,
            school_id=school.id,
            email="branchadmin@sunshinepreschool.com"
        )
        await BranchAssignmentService(session).assign_branches_to_user(branch_admin.id, [branch.id])
        print(f"✅ Created branch admin: {branch_admin.name} (Phone: {branch_admin.phone})")

        # Teacher for first school
        teacher = await user_service.create_user(
            name="Mary Teacher",
            phone="4444444444",
            role=UserRole.TEACHER,
            school_id=school.id,
            email="teacher@sunshinepreschool.com"
        )
        await BranchAssignmentService(session).assign_branches_to_user(teacher.id, [branch.id])

        # Classes
        class_1 = SchoolClass(
            name="Nursery A",
            standard="Nursery",
            division="A",
            academic_year="2025-2026",
            school_id=school.id,
            branch_id=branch.id
        )
        class_2 = SchoolClass(
            name="Nursery B",
            standard="Nursery",
            division="B",
            academic_year="2025-2026",
            school_id=school.id,
            branch_id=branch.id
        )
        session.add_all([class_1, class_2])
        await session.commit()
        await session.refresh(class_1)
        await session.refresh(class_2)
        await ClassAssignmentService(session).assign_classes_to_user(teacher.id, [class_1.id, class_2.id])
        print(f"✅ Created teacher: {teacher.name} (Phone: {teacher.phone})")

        # ✅ Add Students for First School
        print("\n👶 Adding students for Sunshine Preschool...")

        student_1 = Student(
            name="Tommy Bright",
            date_of_birth=datetime(2021, 5, 10),
            gender="Male",
            father_name="Robert Bright",
            father_phone="9999991111",
            mother_name="Lucy Bright",
            mother_phone="9999992222",
            medical_notes="Allergic to peanuts.",
            branch_id=branch.id,
            school_id=school.id,
            school_class_id=class_1.id
        )
        student_2 = Student(
            name="Emma Joy",
            date_of_birth=datetime(2021, 9, 15),
            gender="Female",
            father_name="David Joy",
            father_phone="9999993333",
            mother_name="Sophia Joy",
            mother_phone="9999994444",
            medical_notes=None,
            branch_id=branch.id,
            school_id=school.id,
            school_class_id=class_2.id
        )
        session.add_all([student_1, student_2])
        await session.commit()
        print("✅ Added students for Sunshine Preschool")

        # Parent for first school
        parent = await user_service.create_user(
            name="Bob Parent",
            phone="5555555555",
            role=UserRole.PARENT,
            school_id=school.id,
            email="parent@example.com"
        )
        await BranchAssignmentService(session).assign_branches_to_user(parent.id, [branch.id])
        print(f"✅ Created parent: {parent.name} (Phone: {parent.phone})")

        # ✅ 3. Create Second School and Related Users
        print("\n🏫 Creating entries for the second school...")

        school_2 = School(
            name="Bright Future Academy",
            address="456 Learning Lane, Knowledge Town",
            gst_no="98ZYXW7654V3B2A",
            phone="8765432109",
            email="admin@brightfuture.com",
            owner_email="owner@brightfuture.com",
            is_active=True
        )
        session.add(school_2)
        await session.commit()
        await session.refresh(school_2)
        print(f"✅ Created school: {school_2.name}")

        # Branches for second school
        branch_2_1 = Branch(
            name="North Branch",
            address="789 Success Street, Knowledge Town",
            phone="8765432110",
            email="north@brightfuture.com",
            school_id=school_2.id
        )
        session.add(branch_2_1)
        await session.commit()
        await session.refresh(branch_2_1)
        print(f"✅ Created branch: {branch_2_1.name}")

        branch_2_2 = Branch(
            name="South Branch",
            address="321 Achievement Avenue, Knowledge Town",
            phone="8765432111",
            email="south@brightfuture.com",
            school_id=school_2.id
        )
        session.add(branch_2_2)
        await session.commit()
        await session.refresh(branch_2_2)
        print(f"✅ Created branch: {branch_2_2.name}")

        # Owner for second school
        owner_2 = await user_service.create_user(
            name="Alice Bright",
            phone="6666666666",
            role=UserRole.OWNER,
            school_id=school_2.id,
            email="owner@brightfuture.com"
        )
        print(f"✅ Created owner: {owner_2.name} (Phone: {owner_2.phone})")

        # ✅ Add Students for Second School
        print("\n👶 Adding students for Bright Future Academy...")

        student_3 = Student(
            name="Liam Star",
            date_of_birth=datetime(2020, 3, 8),
            gender="Male",
            father_name="Noah Star",
            father_phone="8888881111",
            mother_name="Mia Star",
            mother_phone="8888882222",
            medical_notes="Asthma history.",
            branch_id=branch_2_1.id,
            school_id=school_2.id,
            school_class_id=None
        )
        student_4 = Student(
            name="Ava Bloom",
            date_of_birth=datetime(2020, 11, 20),
            gender="Female",
            father_name="Ethan Bloom",
            father_phone="8888883333",
            mother_name="Ella Bloom",
            mother_phone="8888884444",
            medical_notes=None,
            branch_id=branch_2_2.id,
            school_id=school_2.id,
            school_class_id=None
        )
        session.add_all([student_3, student_4])
        await session.commit()
        print("✅ Added students for Bright Future Academy")

        print("\n🎉 Test data seeding complete!")
        print("\n📝 Summary of created users:")
        print("===========================")
        print(f"Global Admin:  {global_admin.name} - Phone: {global_admin.phone}")
        print(f"\nFirst School ({school.name}):")
        print(f"  Owner:         {owner.name} - Phone: {owner.phone}")
        print(f"  Additional Owner: {school_admin.name} - Phone: {school_admin.phone}")
        print(f"  Branch Admin:  {branch_admin.name} - Phone: {branch_admin.phone}")
        print(f"  Teacher:       {teacher.name} - Phone: {teacher.phone}")
        print(f"  Parent:        {parent.name} - Phone: {parent.phone}")
        print(f"\nSecond School ({school_2.name}):")
        print(f"  Owner:         {owner_2.name} - Phone: {owner_2.phone}")

        print("\n💡 You can now test the authentication API with these phone numbers!")
        print("💡 OTPs will be printed in the console during development.")


if __name__ == "__main__":
    async def main():
        async with AsyncSessionLocal() as session:
            await clear_data(session)
        await create_test_data()

    asyncio.run(main())
