from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    status: str  # queued | processing | needs_review | published | failed
    question_count: int
    error: str | None = None
    ocr_used: bool = False  # text read by OCR: the PDF's own text layer was unreadable


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    position: int
    text: str
    context: str | None = None  # setup shared with earlier questions, shown above this one
    topic_names: list[str]
    image_key: str | None = None
