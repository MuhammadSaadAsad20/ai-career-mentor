"""What route functions can ask for. Tests replace the functions inside Depends()."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.clock import Clock, get_clock
from app.database import get_db
from app.llm import LLMClient, get_llm

Db = Annotated[Session, Depends(get_db)]
Llm = Annotated[LLMClient, Depends(get_llm)]
Now = Annotated[Clock, Depends(get_clock)]
