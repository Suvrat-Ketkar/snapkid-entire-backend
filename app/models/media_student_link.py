from uuid import UUID
from sqlmodel import Field, SQLModel

class MediaStudentLink(SQLModel, table=True):
    """Link table between Media and Student for Many-to-Many relationship."""
    __tablename__ = "media_student_link"
    
    media_id: UUID = Field(foreign_key="media.id", primary_key=True)
    student_id: UUID = Field(foreign_key="student.id", primary_key=True)
