from pydantic import BaseModel


class TaskRunResponse(BaseModel):
    id: int
    taskId: int
    status: str
    newCount: int
    errorMsg: str | None = None
    startedAt: str
    endedAt: str | None = None


class TaskRunListResponse(BaseModel):
    items: list[TaskRunResponse]
    page: int
    pageSize: int
    total: int
